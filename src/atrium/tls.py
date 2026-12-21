"""ホストをまたぐ HTTP の暗号化（experiment.transport: tls．d0010 F2）で使う，container の中の証明書のパスと SSLContext の作成．

鍵と証明書は scripts/remote/tls_setup.sh が制御点で作り，deploy が各ホストの cluster.remote_dir/tls/ へ配る．
compose が ./tls を /tls に読み取り専用で mount する．クライアント（質問者・ノードの委託の client）は私設の CA だけを信頼し，
証明書の検証（CA の署名と SAN の IP）を有効にする（verify=False は使わない）．
"""

from __future__ import annotations

import ssl
from functools import cache
from pathlib import Path

from atrium.config import AtriumConfig

TLS_DIR = Path("/tls")
CA_CERT_PATH = TLS_DIR / "ca.crt"
NODE_CERT_PATH = TLS_DIR / "node.crt"
NODE_KEY_PATH = TLS_DIR / "node.key"


@cache
def load_ca_ssl_context(ca_path: Path = CA_CERT_PATH) -> ssl.SSLContext:
    """私設の CA だけを信頼する，検証が有効なクライアントの SSLContext（プロセスで 1 回だけ作る）．"""
    return ssl.create_default_context(cafile=str(ca_path))


def client_ssl_context(cfg: AtriumConfig) -> ssl.SSLContext | None:
    """transport が tls のときだけ CA の SSLContext を返す（plain は None．httpx の既定の検証のまま）．"""
    if cfg.experiment.transport != "tls":
        return None
    return load_ca_ssl_context()


def url_scheme(cfg: AtriumConfig) -> str:
    """ノードの URL の scheme（plain は http，tls は https）．"""
    return "https" if cfg.experiment.transport == "tls" else "http"


def uvicorn_tls_files(cfg: AtriumConfig) -> tuple[str | None, str | None]:
    """ノードの uvicorn（run・Config）へ渡す (ssl_keyfile, ssl_certfile)．plain は (None, None)（平文で待ち受ける従来の挙動）．"""
    if cfg.experiment.transport != "tls":
        return None, None
    return str(NODE_KEY_PATH), str(NODE_CERT_PATH)
