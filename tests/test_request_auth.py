"""experiment.transport: tls_token（d0010 F2）の仕様：RFC 9421 の形の署名の付与と，ノードの検証（401 の統一）．tls・plain は従来のまま．"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path

import httpx
import numpy as np
import pytest

import atrium.node as node_module
from atrium.config import AtriumConfig
from atrium.experiment import build_http_client
from atrium.manifest import Placement
from atrium.node import create_app
from atrium.request_auth import (
    AUTH_USAGE,
    AuthUsage,
    RequestSigner,
    RequestVerifier,
    content_digest,
    sign_request,
    signature_base,
)
from atrium.store import load_shard
from tests.conftest import ollama_mock, with_experiment, write_faiss_shard

DIM = 8
KEY = bytes(range(32))
OTHER_KEY = bytes(range(1, 33))
NONCE = "00112233445566778899aabbccddeeff"
NODE = "node-1"


@pytest.fixture
def shard_root(tmp_path: Path) -> Path:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(5, DIM)).astype(np.float32)
    write_faiss_shard(
        tmp_path, "pubmed-00", "pubmed", {"f0": x / np.linalg.norm(x, axis=1, keepdims=True)}
    )
    return tmp_path


def _token_app(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[object, RequestVerifier]:
    verifier = RequestVerifier({"requester": KEY})
    monkeypatch.setattr(node_module, "load_verifier", lambda: verifier)
    stores = {"pubmed-00": load_shard(shard_root / "pubmed-00")}
    app = create_app(
        NODE,
        stores,
        with_experiment(cfg, transport="tls_token"),
        "http://ollama",
        httpx.AsyncClient(transport=ollama_mock(lambda _: '"answer_choice": "B"')),
    )
    return app, verifier


def _client(app: object, signer: RequestSigner | None) -> httpx.AsyncClient:
    hooks = {} if signer is None else {"request": [signer.hook]}
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=f"https://{NODE}",
        event_hooks=hooks,
    )


RETRIEVE_BODY = {"shard_id": "pubmed-00", "k": 2, "embedding": [0.1] * DIM}


def test_signature_base_follows_rfc9421_section_2_5() -> None:
    headers = sign_request(
        "requester", KEY, "post", "/v1/probe", "10.0.0.1:8000", b"{}", 1700000000, NONCE
    )
    params = headers["Signature-Input"].removeprefix("sig1=")
    assert params == (
        '("@method" "@path" "@authority" "content-digest");created=1700000000;'
        f'nonce="{NONCE}";keyid="requester";alg="hmac-sha256"'
    )
    base = signature_base(
        "POST", "/v1/probe", "10.0.0.1:8000", content_digest(b"{}"), params
    ).decode()
    assert base.split("\n") == [
        '"@method": POST',
        '"@path": /v1/probe',
        '"@authority": 10.0.0.1:8000',
        f'"content-digest": sha-256=:{base64.b64encode(hashlib.sha256(b"{}").digest()).decode()}:',
        f'"@signature-params": {params}',
    ]
    expected = base64.b64encode(hmac.new(KEY, base.encode(), hashlib.sha256).digest()).decode()
    assert headers["Signature"] == f"sig1=:{expected}:"


async def test_signed_request_passes_and_body_is_parsed_from_the_same_bytes(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, RequestSigner("requester", KEY)) as client:
        response = await client.post("/v1/retrieve", json=RETRIEVE_BODY)
    assert response.status_code == 200
    assert len(response.json()["docs"]) == 2
    assert verifier.verified == 1


async def test_digest_covers_the_bytes_httpx_sends() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200)

    signer = RequestSigner("requester", KEY)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), event_hooks={"request": [signer.hook]}
    ) as client:
        await client.post("https://node-1:8000/v1/probe", json={"a": "日本語", "b": [1.5]})
    request = seen[0]
    assert request.headers["content-digest"] == content_digest(request.content)
    assert (
        request.content
        == json.dumps(
            {"a": "日本語", "b": [1.5]}, ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


async def test_http_destination_is_not_signed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200)

    signer = RequestSigner("requester", KEY)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), event_hooks={"request": [signer.hook]}
    ) as client:
        await client.post("http://ollama:11434/api/chat", json={})
    assert "signature" not in seen[0].headers
    assert signer.signed == 0


@pytest.mark.parametrize("path", ["/v1/retrieve", "/v1/probe", "/v1/answer", "/v1/generate"])
async def test_post_routes_reject_a_request_without_token(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, None) as client:
        response = await client.post(path, json=RETRIEVE_BODY)
    assert response.status_code == 401
    assert verifier.rejected["missing"] == 1


@pytest.mark.parametrize("path", ["/v1/alive", "/v1/profile"])
async def test_get_routes_require_a_token(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    app, _ = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, None) as unsigned:
        assert (await unsigned.get(path)).status_code == 401
    async with _client(app, RequestSigner("requester", KEY)) as signed:
        assert (await signed.get(path)).status_code == 200


async def test_healthz_and_agent_card_need_no_token_and_healthz_reports_counters(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, None) as client:
        await client.get("/v1/alive")
        health = await client.get("/healthz")
        card = await client.get("/.well-known/agent-card.json")
    assert health.status_code == 200
    assert card.status_code == 200
    assert health.json()["auth"]["rejected"] == {"missing": 1}
    assert health.json()["auth"]["rejected_total"] == 1


async def test_wrong_key_is_rejected_with_signature_reason(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, RequestSigner("requester", OTHER_KEY)) as client:
        response = await client.post("/v1/retrieve", json=RETRIEVE_BODY)
    assert response.status_code == 401
    assert response.json()["title"] == "Unauthorized"
    assert verifier.rejected["signature"] == 1


async def test_unknown_keyid_is_rejected(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    async with _client(app, RequestSigner("stranger", KEY)) as client:
        response = await client.post("/v1/retrieve", json=RETRIEVE_BODY)
    assert response.status_code == 401
    assert verifier.rejected["unknown_key"] == 1


async def test_one_byte_body_tampering_is_rejected(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    body = json.dumps(RETRIEVE_BODY).encode()
    headers = sign_request(
        "requester", KEY, "POST", "/v1/retrieve", NODE, body, int(time.time()), NONCE
    )
    tampered = body.replace(b'"k": 2', b'"k": 3')
    assert len(tampered) == len(body)
    async with _client(app, None) as client:
        response = await client.post(
            "/v1/retrieve",
            content=tampered,
            headers={**headers, "Content-Type": "application/json"},
        )
    assert response.status_code == 401
    assert verifier.rejected["digest"] == 1


async def test_created_outside_the_window_is_rejected_and_inside_is_accepted(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    body = json.dumps(RETRIEVE_BODY).encode()
    status: dict[int, int] = {}
    async with _client(app, None) as client:
        for offset in (-600, -299, 299, 600):
            headers = sign_request(
                "requester", KEY, "POST", "/v1/retrieve", NODE, body,
                int(time.time()) + offset, f"{offset + 1000:032x}",
            )  # fmt: skip
            response = await client.post(
                "/v1/retrieve",
                content=body,
                headers={**headers, "Content-Type": "application/json"},
            )
            status[offset] = response.status_code
    assert status == {-600: 401, -299: 200, 299: 200, 600: 401}
    assert verifier.rejected["skew"] == 2


async def test_reused_nonce_is_rejected_the_second_time(
    cfg: AtriumConfig, shard_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, verifier = _token_app(cfg, shard_root, monkeypatch)
    body = json.dumps(RETRIEVE_BODY).encode()
    headers = sign_request(
        "requester", KEY, "POST", "/v1/retrieve", NODE, body, int(time.time()), NONCE
    )
    send_headers = {**headers, "Content-Type": "application/json"}
    async with _client(app, None) as client:
        first = await client.post("/v1/retrieve", content=body, headers=send_headers)
        second = await client.post("/v1/retrieve", content=body, headers=send_headers)
    assert (first.status_code, second.status_code) == (200, 401)
    assert verifier.rejected["replay"] == 1


def test_expired_nonces_are_forgotten() -> None:
    verifier = RequestVerifier({"requester": KEY})
    headers = sign_request("requester", KEY, "GET", "/v1/alive", NODE, b"", 1000, NONCE)
    lower = {k.lower(): v for k, v in headers.items()}
    assert verifier.check("GET", "/v1/alive", NODE, b"", lower, now=1000) is None
    assert verifier.check("GET", "/v1/alive", NODE, b"", lower, now=1001) == "replay"
    later = sign_request("requester", KEY, "GET", "/v1/alive", NODE, b"", 1400, "f" * 32)
    assert (
        verifier.check(
            "GET", "/v1/alive", NODE, b"", {k.lower(): v for k, v in later.items()}, now=1400
        )
        is None
    )
    assert verifier._nonces == {
        ("requester", "f" * 32)
    }  # created 1000 + 300 < 1400 の nonce は掃除される


def test_malformed_headers_are_rejected() -> None:
    verifier = RequestVerifier({"requester": KEY})
    good = {
        k.lower(): v
        for k, v in sign_request(
            "requester", KEY, "GET", "/v1/alive", NODE, b"", 1000, NONCE
        ).items()
    }
    bad_input = {
        **good,
        "signature-input": good["signature-input"].replace("hmac-sha256", "ed25519"),
    }
    assert verifier.check("GET", "/v1/alive", NODE, b"", bad_input, now=1000) == "malformed"


@pytest.mark.parametrize("transport", ["plain", "tls"])
async def test_plain_and_tls_do_not_ask_for_a_token(
    cfg: AtriumConfig, shard_root: Path, transport: str
) -> None:
    stores = {"pubmed-00": load_shard(shard_root / "pubmed-00")}
    app = create_app(
        NODE,
        stores,
        with_experiment(cfg, transport=transport),
        "http://ollama",
        httpx.AsyncClient(transport=ollama_mock(lambda _: "x")),
    )
    async with _client(app, None) as client:
        assert (await client.post("/v1/retrieve", json=RETRIEVE_BODY)).status_code == 200
        assert "auth" not in (await client.get("/healthz")).json()


def test_transport_predicates(cfg: AtriumConfig) -> None:
    flags = {
        t: (
            with_experiment(cfg, transport=t).experiment.uses_tls,
            with_experiment(cfg, transport=t).experiment.uses_request_token,
        )
        for t in ("plain", "tls", "tls_token")
    }
    assert flags == {"plain": (False, False), "tls": (True, False), "tls_token": (True, True)}


async def test_build_http_client_signs_every_pool_kind_and_counts_per_question() -> None:
    placement = Placement(dataset="enronqa", nodes=[])
    for pool in ("shared", "shared_unlimited", "per_node"):
        signer = RequestSigner("requester", KEY)
        client = build_http_client(pool, placement, signer=signer)
        usage = AuthUsage()
        AUTH_USAGE.set(usage)
        client._transport = httpx.MockTransport(lambda _: httpx.Response(200))  # noqa: SLF001
        async with client:
            await client.get("https://node-1:8000/v1/alive")
        assert (signer.signed, usage.requests) == (1, 1), pool
        assert usage.sign_s > 0
