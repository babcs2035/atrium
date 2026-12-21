"""要求ごとの署名付きトークン（experiment.transport: tls_token．d0010 F2）の付与と検証．

RFC 9421（HTTP Message Signatures）の形に倣う（完全な準拠は主張しない）．送り手は各要求に次の 3 つの頭の欄を付ける．
  Content-Digest: sha-256=:<本文の SHA-256 の base64>:                                   （RFC 9530 の形）
  Signature-Input: sig1=("@method" "@path" "@authority" "content-digest");created=<秒>;nonce="<128 bit の hex>";keyid="<送り手>";alg="hmac-sha256"
  Signature: sig1=:<署名の base64>:
署名は RFC 9421 §2.5 の基の文字列（部品の行と `@signature-params` の行を改行でつなぐ）への HMAC-SHA256（送り手ごとの 32 B の対称鍵）．
受け手は，鍵・Content-Digest と生の本文の一致・署名・|今 − created| ≤ 300 秒・（keyid, nonce）の再使用の無いこと，の順で確かめる．
nonce はプロセスの中の表に created + 300 秒まで覚える（node_workers: 1 のノードだけで有効．複数の worker での共有はしない）．

付ける側は httpx の request の event hook（RequestSigner.hook）で，送る bytes そのものから要約を作る（json= で符号化した本文と同じ bytes）．
https の宛先だけに付ける（同じホストの Ollama の http には付けない）．質問者は 1 問ごとの署名の回数と時間を AUTH_USAGE へ足す．
鍵は deploy が各ホストの /tls/ へ配る（scripts/remote/token_setup.sh が制御点で作る）．HMAC は対称なので，受け手は送り手の名をかたれる．
"""

from __future__ import annotations

import base64
import hashlib
import heapq
import hmac
import json
import re
import secrets
import time
from collections import Counter
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import httpx

from atrium.config import AtriumConfig
from atrium.tls import TLS_DIR

TOKEN_KEY_PATH = TLS_DIR / "token_key.json"  # 自分の {"keyid": ..., "key": <hex>}（送り手が持つ）
TOKEN_KEYS_PATH = (
    TLS_DIR / "token_keys.json"
)  # 全送り手の {keyid: <hex>}（受け手の専門家ノードだけが持つ）
SIGNATURE_LABEL = "sig1"
COVERED_COMPONENTS = '("@method" "@path" "@authority" "content-digest")'
SIGNATURE_ALG = "hmac-sha256"
MAX_SKEW_S = 300
NONCE_BYTES = 16
KEY_BYTES = 32
B64 = "[A-Za-z0-9+/]+={0,2}"
SIGNATURE_INPUT_RE = re.compile(
    rf'^{SIGNATURE_LABEL}={re.escape(COVERED_COMPONENTS)};created=(\d+);nonce="([0-9a-f]{{{2 * NONCE_BYTES}}})";'
    rf'keyid="([A-Za-z0-9._:-]+)";alg="{SIGNATURE_ALG}"$'
)
SIGNATURE_RE = re.compile(rf"^{SIGNATURE_LABEL}=:({B64}):$")
CONTENT_DIGEST_RE = re.compile(rf"^sha-256=:({B64}):$")


@dataclass
class AuthUsage:
    """1 問ぶんの署名の回数と時間の合計（質問者が results.jsonl の auth_requests・auth_sign_s に書く）．"""

    requests: int = 0
    sign_s: float = 0.0


AUTH_USAGE: ContextVar[AuthUsage | None] = ContextVar("auth_usage", default=None)


def content_digest(body: bytes) -> str:
    """Content-Digest の値（本文の全体の SHA-256）．"""
    return f"sha-256=:{base64.b64encode(hashlib.sha256(body).digest()).decode('ascii')}:"


def signature_base(method: str, path: str, authority: str, digest: str, params: str) -> bytes:
    """RFC 9421 §2.5 の署名の基の文字列．params は `("@method" ...);created=...;alg=...` の部分（Signature-Input の `sig1=` より後）．"""
    lines = [
        f'"@method": {method.upper()}',
        f'"@path": {path}',
        f'"@authority": {authority}',
        f'"content-digest": {digest}',
        f'"@signature-params": {params}',
    ]
    return "\n".join(lines).encode("utf-8")


def hmac_signature(key: bytes, base: bytes) -> str:
    """基の文字列への HMAC-SHA256 の base64."""
    return base64.b64encode(hmac.new(key, base, hashlib.sha256).digest()).decode("ascii")


def sign_request(
    keyid: str,
    key: bytes,
    method: str,
    path: str,
    authority: str,
    body: bytes,
    created: int,
    nonce: str,
) -> dict[str, str]:
    """1 つの要求に付ける 3 つの頭の欄を作る．"""
    digest = content_digest(body)
    params = f'{COVERED_COMPONENTS};created={created};nonce="{nonce}";keyid="{keyid}";alg="{SIGNATURE_ALG}"'
    signature = hmac_signature(key, signature_base(method, path, authority, digest, params))
    return {
        "Content-Digest": digest,
        "Signature-Input": f"{SIGNATURE_LABEL}={params}",
        "Signature": f"{SIGNATURE_LABEL}=:{signature}:",
    }


class RequestSigner:
    """httpx の client に event hook として渡す署名の付与．https の宛先の要求だけに付ける．"""

    def __init__(self, keyid: str, key: bytes) -> None:
        """送り手の ID と対称鍵．署名した数と時間の累計（ノードの /healthz の追加の欄）も持つ．"""
        self.keyid = keyid
        self._key = key
        self.signed = 0
        self.sign_s = 0.0

    async def hook(self, request: httpx.Request) -> None:
        """送る本文の bytes（request.content）から署名を作って頭の欄を足す．"""
        if request.url.scheme != "https":
            return
        start = time.perf_counter()
        headers = sign_request(
            self.keyid,
            self._key,
            request.method,
            request.url.path,
            request.headers["host"],
            request.content,
            int(time.time()),
            secrets.token_hex(NONCE_BYTES),
        )
        request.headers.update(headers)
        elapsed = time.perf_counter() - start
        self.signed += 1
        self.sign_s += elapsed
        usage = AUTH_USAGE.get()
        if usage is not None:
            usage.requests += 1
            usage.sign_s += elapsed


class RequestVerifier:
    """ノードの検証．失敗は理由の記号だけを返し（外には出さない），数え上げに残す．"""

    def __init__(self, keys: dict[str, bytes], max_skew_s: int = MAX_SKEW_S) -> None:
        """keys は keyid → 鍵．"""
        self._keys = keys
        self._max_skew_s = max_skew_s
        self._nonces: set[tuple[str, str]] = set()
        self._expiry: list[
            tuple[int, tuple[str, str]]
        ] = []  # 期限の早い順の heap（掃除は期限の切れた先頭から）
        self.verified = 0
        self.verify_s = 0.0
        self.rejected: Counter[str] = Counter()

    def check(
        self,
        method: str,
        path: str,
        authority: str,
        body: bytes,
        headers: Mapping[str, str],
        now: float | None = None,
    ) -> str | None:
        """通れば None，拒むなら理由の記号．数え上げ（検証の時間・数・理由ごとの拒否）も更新する．"""
        start = time.perf_counter()
        reason = self._reason(
            method, path, authority, body, headers, time.time() if now is None else now
        )
        self.verify_s += time.perf_counter() - start
        if reason is None:
            self.verified += 1
        else:
            self.rejected[reason] += 1
        return reason

    def _reason(
        self,
        method: str,
        path: str,
        authority: str,
        body: bytes,
        headers: Mapping[str, str],
        now: float,
    ) -> str | None:
        sig_input = headers.get("signature-input")
        sig = headers.get("signature")
        digest = headers.get("content-digest")
        if sig_input is None or sig is None or digest is None:
            return "missing"
        m_input = SIGNATURE_INPUT_RE.match(sig_input)
        m_sig = SIGNATURE_RE.match(sig)
        if m_input is None or m_sig is None or CONTENT_DIGEST_RE.match(digest) is None:
            return "malformed"
        created, nonce, keyid = int(m_input.group(1)), m_input.group(2), m_input.group(3)
        key = self._keys.get(keyid)
        if key is None:
            return "unknown_key"
        if not hmac.compare_digest(content_digest(body), digest):
            return "digest"
        params = sig_input[len(SIGNATURE_LABEL) + 1 :]
        expected = hmac_signature(key, signature_base(method, path, authority, digest, params))
        if not hmac.compare_digest(expected, m_sig.group(1)):
            return "signature"
        if abs(now - created) > self._max_skew_s:
            return "skew"
        # 署名の正しい要求だけ nonce を覚える（誤った要求で表を膨らませない）
        while self._expiry and self._expiry[0][0] < now:
            self._nonces.discard(heapq.heappop(self._expiry)[1])
        entry = (keyid, nonce)
        if entry in self._nonces:
            return "replay"
        self._nonces.add(entry)
        heapq.heappush(self._expiry, (created + self._max_skew_s, entry))
        return None

    def stats(self) -> dict[str, object]:
        """/healthz の追加の欄（起動からの累計）．"""
        return {
            "verified": self.verified,
            "verify_s": self.verify_s,
            "rejected": dict(self.rejected),
            "rejected_total": sum(self.rejected.values()),
        }


def load_own_signer(path: Path = TOKEN_KEY_PATH) -> RequestSigner:
    """このホストの鍵（deploy が /tls/token_key.json に置く）から署名を付ける側を作る．"""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return RequestSigner(raw["keyid"], bytes.fromhex(raw["key"]))


def request_signer(cfg: AtriumConfig) -> RequestSigner | None:
    """transport が tls_token のときだけ署名を付ける側を返す（それ以外は None．従来の挙動）．"""
    return load_own_signer() if cfg.experiment.uses_request_token else None


def load_verifier(path: Path = TOKEN_KEYS_PATH) -> RequestVerifier:
    """全送り手の鍵の表（/tls/token_keys.json）から検証する側を作る．"""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return RequestVerifier({keyid: bytes.fromhex(hexkey) for keyid, hexkey in raw.items()})
