"""experiment.transport（plain | tls．d0010 F2）の仕様：既定は plain で従来の挙動が変わらず，tls では https・CA の検証・ノードの鍵と証明書が使われる．"""

from __future__ import annotations

import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import uvicorn
import yaml
from fastapi import FastAPI

from atrium.config import AtriumConfig
from atrium.experiment import build_http_client
from atrium.manifest import Manifest, NodeAssignment, Placement, ShardSpec, plan_placement
from atrium.render import render_compose
from atrium.tls import (
    CA_CERT_PATH,
    NODE_CERT_PATH,
    NODE_KEY_PATH,
    client_ssl_context,
    load_ca_ssl_context,
    url_scheme,
    uvicorn_tls_files,
)
from tests.conftest import REPO_ROOT, with_experiment

TEMPLATE_DIR = REPO_ROOT / "docker"
LOOPBACK = "127.0.0.1"
SERVER_START_TIMEOUT_S = 10.0

requires_openssl = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is required")


def _tls_cfg(cfg: AtriumConfig) -> AtriumConfig:
    return with_experiment(cfg, transport="tls")


def test_default_transport_is_plain(cfg: AtriumConfig) -> None:
    assert cfg.experiment.transport == "plain"
    assert client_ssl_context(cfg) is None
    assert uvicorn_tls_files(cfg) == (None, None)
    assert url_scheme(cfg) == "http"


def test_tls_uses_https_urls_and_passes_node_key_and_certificate(cfg: AtriumConfig) -> None:
    tls = _tls_cfg(cfg)
    assert url_scheme(tls) == "https"
    assert uvicorn_tls_files(tls) == (str(NODE_KEY_PATH), str(NODE_CERT_PATH))


def test_plan_placement_builds_https_urls_only_when_asked() -> None:
    shard = ShardSpec(
        shard_id="s0",
        source="s",
        kind="faiss",
        files=[],
        n_docs=1,
        dim=1,
        encoder="e",
        centroid=[0.0],
        description="",
    )
    manifest = Manifest(dataset="medrag", sources=["s"], shards=[shard])
    assert plan_placement(manifest, ["h0"], 8100).nodes[0].url == "http://h0:8100"
    assert plan_placement(manifest, ["h0"], 8100, "https").nodes[0].url == "https://h0:8100"


def test_tls_is_rejected_with_extra_requesters(cfg: AtriumConfig) -> None:
    cluster = cfg.cluster.model_copy(update={"extra_requesters": [cfg.cluster.requester]})
    with pytest.raises(ValueError, match="extra_requesters"):
        AtriumConfig.model_validate(
            cfg.model_copy(
                update={"cluster": cluster, "experiment": _tls_cfg(cfg).experiment}
            ).model_dump()
        )


@pytest.mark.parametrize("role", ["node", "node_gpu"])
def test_node_compose_mounts_tls_directory_only_for_tls(cfg: AtriumConfig, role: str) -> None:
    kwargs = {"node_id": "192.168.13.100", "shard_ids": "s0", "template_dir": TEMPLATE_DIR}
    plain = yaml.safe_load(render_compose(cfg, role, 1000, 1000, **kwargs))  # type: ignore[arg-type]
    tls = yaml.safe_load(render_compose(_tls_cfg(cfg), role, 1000, 1000, **kwargs))  # type: ignore[arg-type]
    assert "./tls:/tls:ro" not in plain["services"]["node"]["volumes"]
    assert "./tls:/tls:ro" in tls["services"]["node"]["volumes"]


@pytest.mark.parametrize("role", ["requester", "requester_cpu"])
def test_requester_compose_mounts_tls_directory_only_for_tls(cfg: AtriumConfig, role: str) -> None:
    plain = yaml.safe_load(render_compose(cfg, role, 1000, 1000, template_dir=TEMPLATE_DIR))  # type: ignore[arg-type]
    tls = yaml.safe_load(
        render_compose(_tls_cfg(cfg), role, 1000, 1000, template_dir=TEMPLATE_DIR)  # type: ignore[arg-type]
    )
    assert "./tls:/tls:ro" not in plain["services"]["requester"]["volumes"]
    assert "./tls:/tls:ro" in tls["services"]["requester"]["volumes"]


def _openssl(*args: str, cwd: Path) -> None:
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603, S607


def _make_ca_and_leaf(directory: Path) -> None:
    """tls_setup.sh と同じ形（ECDSA P-256 の私設の CA と，SAN が IP の葉）の証明書を作る．"""
    _openssl(
        "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-days", "1", "-subj", "/CN=test-ca", "-keyout", "ca.key", "-out", "ca.crt",
        "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign",
        cwd=directory,
    )  # fmt: skip
    (directory / "leaf.ext").write_text(
        f"subjectAltName=IP:{LOOPBACK}\nextendedKeyUsage=serverAuth\n", encoding="utf-8"
    )
    _openssl(
        "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-subj", f"/CN={LOOPBACK}", "-keyout", "node.key", "-out", "node.csr",
        cwd=directory,
    )  # fmt: skip
    _openssl(
        "x509", "-req", "-in", "node.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
        "-days", "1", "-extfile", "leaf.ext", "-out", "node.crt",
        cwd=directory,
    )  # fmt: skip


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind((LOOPBACK, 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def tls_server(tmp_path: Path, cfg: AtriumConfig) -> Iterator[tuple[int, Path]]:
    """transport: tls のノードと同じ引数（鍵と証明書）で uvicorn を立てる（ポートと CA の証明書のパスを返す）．"""
    _make_ca_and_leaf(tmp_path)
    app = FastAPI()

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """疎通の確認用の応答．"""
        return {"status": "ok"}

    port = _free_port()
    assert None not in uvicorn_tls_files(_tls_cfg(cfg))
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=LOOPBACK,
            port=port,
            log_level="warning",
            ssl_keyfile=str(tmp_path / "node.key"),
            ssl_certfile=str(tmp_path / "node.crt"),
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + SERVER_START_TIMEOUT_S
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    yield port, tmp_path / "ca.crt"
    server.should_exit = True
    thread.join(timeout=SERVER_START_TIMEOUT_S)


@requires_openssl
@pytest.mark.asyncio
async def test_https_with_ca_verification_passes_and_negotiates_tls13(
    tls_server: tuple[int, Path],
) -> None:
    port, ca_path = tls_server
    context = load_ca_ssl_context.__wrapped__(ca_path)  # type: ignore[attr-defined]
    placement = Placement(
        dataset="enronqa",
        nodes=[NodeAssignment(host=LOOPBACK, url=f"https://{LOOPBACK}:{port}", shard_ids=["s0"])],
    )
    for pool in ("shared", "shared_unlimited", "per_node"):
        async with build_http_client(pool, placement, ssl_context=context) as client:  # type: ignore[arg-type]
            response = await client.get(f"https://{LOOPBACK}:{port}/healthz")
            assert response.status_code == 200
            stream = response.extensions["network_stream"]
            assert stream.get_extra_info("ssl_object").version() == "TLSv1.3"


@requires_openssl
@pytest.mark.asyncio
async def test_https_without_the_private_ca_is_rejected(tls_server: tuple[int, Path]) -> None:
    port, _ = tls_server
    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.ConnectError, match="CERTIFICATE_VERIFY_FAILED"):
            await client.get(f"https://{LOOPBACK}:{port}/healthz")


@requires_openssl
@pytest.mark.asyncio
async def test_plain_http_is_refused_by_a_tls_node(tls_server: tuple[int, Path]) -> None:
    port, _ = tls_server
    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.HTTPError):
            await client.get(f"http://{LOOPBACK}:{port}/healthz")


def test_ca_path_constants_are_under_the_mounted_directory() -> None:
    assert CA_CERT_PATH.parent == NODE_CERT_PATH.parent == NODE_KEY_PATH.parent == Path("/tls")
