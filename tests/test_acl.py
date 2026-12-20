"""閲覧権限（d0010 F1．`atrium.acl`・ノードの viewer による絞り込み・experiment.acl_filter）の仕様．

規則 A0〜A2 の純粋関数は直接，ノードの絞り込み（probe・検索・回答）はストアと ASGI のノードで確かめる．
`acl_filter: none` の要求・応答は従来と同じであること（viewer の欄を本文に含めない）も確かめる．
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import numpy as np
import pytest
from pydantic import ValidationError

from atrium.acl import (
    VIEWER_FIELDS,
    Viewer,
    acl_of,
    build_address_table,
    load_roles,
    local_part_words,
    normalize_address,
    visible_rows,
)
from atrium.arrays import F32Array
from atrium.config import AtriumConfig, FusionName
from atrium.data_enronqa import HEADER_SEPARATOR
from atrium.node import create_app
from atrium.protocol import AnswerRequest, ProbeRequest
from atrium.store import FaissShardStore, MailDoc, load_shard
from tests.conftest import ollama_mock, with_experiment, write_faiss_shard

DIM = 4


def mail(sender: str, recipients: list[str], body: str = "alpha beta") -> str:
    """見出し付きのメール（chunk の content と同じ形）．本文の中に転送の見出しの To: 行を含める．"""
    header = f"Subject: s\nSender: {sender}\nRecipients: {recipients!r}\n\n{HEADER_SEPARATOR}\n"
    return f"{header}{body}\nTo: forwarded.person@enron.com\n"


# ── A0：ACL(d) ───────────────────────────────────────────────────────────────


def test_acl_of_reads_sender_and_recipients_of_the_header_only() -> None:
    content = mail("Ken.Lay@Enron.com.", ["a.b@enron.com", "x@outside.org"])
    assert acl_of(content) == {"ken.lay@enron.com", "a.b@enron.com", "x@outside.org"}


def test_acl_of_ignores_forwarded_headers_in_the_body_and_mails_without_a_header() -> None:
    assert "forwarded.person@enron.com" not in acl_of(mail("a@enron.com", ["b@enron.com"]))
    assert acl_of("no header here\nSender: a@enron.com") == frozenset()


def test_normalize_address_lowercases_and_drops_the_trailing_dot() -> None:
    assert normalize_address("Ken.Lay@Enron.COM..") == "ken.lay@enron.com"


# ── A1：持ち主のアドレス ──────────────────────────────────────────────────────


def test_address_table_keeps_addresses_with_the_surname_in_at_least_five_percent_of_mails() -> None:
    own = [frozenset({"ken.lay@enron.com"})] * 5 + [frozenset({"other@enron.com"})] * 95
    rare = [frozenset({"ken.lay@enron.com"})] * 4 + [frozenset({"other@enron.com"})] * 96
    assert build_address_table({"lay-k": own})["lay-k"] == {"ken.lay@enron.com"}
    assert build_address_table({"lay-k": rare})["lay-k"] == frozenset()


def test_address_table_requires_the_enron_domain_and_the_surname_as_a_word() -> None:
    acls = [frozenset({"ken.lay@gmail.com", "layton.x@enron.com", "k_lay@enron.com"})] * 10
    assert build_address_table({"lay-k": acls})["lay-k"] == {"k_lay@enron.com"}


def test_address_table_drops_an_address_assigned_to_two_owners() -> None:
    acls = [frozenset({"j.smith@enron.com"})] * 10
    table = build_address_table({"smith-j": acls, "smith-k": acls})
    assert table == {"smith-j": frozenset(), "smith-k": frozenset()}


def test_local_part_words_split_on_dots_underscores_quotes_plus_and_hyphens() -> None:
    assert local_part_words("o'brien.k_x+y-z@enron.com") == {"o", "brien", "k", "x", "y", "z"}


# ── A2：V(q) ─────────────────────────────────────────────────────────────────


def test_visible_rows_shows_the_whole_own_inbox_and_matches_addresses_elsewhere() -> None:
    acls = [frozenset({"a@enron.com"}), frozenset({"b@enron.com"})]
    viewer = Viewer("q-x", frozenset({"b@enron.com"}))
    assert visible_rows(viewer, "q-x", acls).tolist() == [True, True]
    assert visible_rows(viewer, "other", acls).tolist() == [False, True]
    assert visible_rows(Viewer("q-x", frozenset()), "other", acls).tolist() == [False, False]


def test_load_roles_reads_the_viewer_table(tmp_path: Path) -> None:
    path = tmp_path / "roles.json"
    path.write_text(
        json.dumps({"q1": {"viewer_inbox": "lay-k", "viewer_addresses": ["ken.lay@enron.com"]}})
    )
    assert load_roles(path) == {"q1": Viewer("lay-k", frozenset({"ken.lay@enron.com"}))}


# ── ストア：絞り込み ─────────────────────────────────────────────────────────


def unit_rows(n: int) -> F32Array:
    """先頭の行が質問と同じ向き（内積が最大）で，後ろへ行くほど離れる単位ベクトル．"""
    angles = np.linspace(0.0, 1.2, n)
    rows = np.zeros((n, DIM), dtype=np.float32)
    rows[:, 0], rows[:, 1] = np.cos(angles), np.sin(angles)
    return rows


def write_inbox(root: Path, name: str, contents: list[str]) -> Path:
    """content を差し替えた faiss のシャード（行 i の ID は `<name>/<i>`）を作る．"""
    write_faiss_shard(root, name, name, {"f0": unit_rows(len(contents))})
    chunk = root / name / "chunk" / "f0.jsonl"
    with chunk.open("w", encoding="utf-8") as f:
        for i, content in enumerate(contents):
            f.write(json.dumps({"id": f"{name}/{i}", "title": "t", "content": content}) + "\n")
    return root / name


QUERY = [1.0, 0.0, 0.0, 0.0]
CONTENTS = [
    mail("owner@enron.com", ["a@enron.com"], "alpha one"),
    mail("viewer@enron.com", ["a@enron.com"], "alpha two"),
    mail("owner@enron.com", ["viewer@enron.com"], "alpha three"),
]


def acl_store(tmp_path: Path, fusion: FusionName = "none") -> FaissShardStore:
    store = load_shard(
        write_inbox(tmp_path, "inbox", CONTENTS),
        fusion,
        50,
        True,
        "rrf",
        True,
    )
    assert isinstance(store, FaissShardStore)
    return store


def test_allowed_rows_follow_the_header_addresses_and_exclude_hidden_rows(tmp_path: Path) -> None:
    store = acl_store(tmp_path)
    viewer = Viewer("elsewhere", frozenset({"viewer@enron.com"}))
    assert store.allowed_rows(viewer).tolist() == [False, True, True]
    store.hide(["inbox/2"])
    assert store.allowed_rows(viewer).tolist() == [False, True, False]
    assert store.allowed_rows(Viewer("inbox", frozenset())).tolist() == [True, True, False]


@pytest.mark.parametrize("fusion", ["none", "rrf"])
def test_search_returns_only_allowed_rows(tmp_path: Path, fusion: FusionName) -> None:
    store = acl_store(tmp_path, fusion)
    allowed = store.allowed_rows(Viewer("elsewhere", frozenset({"viewer@enron.com"})))
    docs = store.search(k=3, embedding=QUERY, query_id=None, query_text="alpha", allowed=allowed)
    assert {d.doc_id for d in docs} == {"inbox/1", "inbox/2"}
    everything = store.search(k=3, embedding=QUERY, query_id=None, query_text="alpha")
    assert len(everything) == 3


def test_probe_bm25_scores_only_allowed_documents(tmp_path: Path) -> None:
    store = acl_store(tmp_path)
    allowed = store.allowed_rows(Viewer("elsewhere", frozenset({"viewer@enron.com"})))
    assert store.probe_bm25({"one": 3.0}, 3.0) > 0.0
    assert store.probe_bm25({"one": 3.0}, 3.0, allowed) == 0.0
    assert store.probe_bm25({"two": 3.0}, 3.0, allowed) > 0.0


def test_added_mails_get_their_acl(tmp_path: Path) -> None:
    store = acl_store(tmp_path)
    store.add(
        [MailDoc("new", "t", mail("z@enron.com", ["viewer@enron.com"]))],
        unit_rows(1),
    )
    allowed = store.allowed_rows(Viewer("elsewhere", frozenset({"viewer@enron.com"})))
    assert allowed.tolist() == [False, True, True, True]


def test_allowed_rows_need_a_shard_loaded_with_the_acl(tmp_path: Path) -> None:
    store = load_shard(write_inbox(tmp_path, "inbox", CONTENTS), "none", 50, True)
    assert isinstance(store, FaissShardStore)
    with pytest.raises(ValueError, match="without the ACL"):
        store.allowed_rows(Viewer("x", frozenset()))


# ── ノード：要求の viewer ─────────────────────────────────────────────────────


def node_client(cfg: AtriumConfig, tmp_path: Path, acl_filter: str) -> httpx.AsyncClient:
    shard_dir = write_inbox(tmp_path, "inbox", CONTENTS)
    store = load_shard(shard_dir, "rrf", 50, True, "rrf", acl_filter != "none")
    node_cfg = with_experiment(cfg, acl_filter=acl_filter)
    contexts: list[str] = []

    def reply(request: dict[str, object]) -> str:
        contexts.append(json.dumps(request))
        return "Answer: x"

    app = create_app(
        "node-1",
        {"inbox": store},
        node_cfg,
        "http://ollama",
        httpx.AsyncClient(transport=ollama_mock(reply)),
    )
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://node-1")
    client.contexts = contexts  # type: ignore[attr-defined]
    return client


VIEWER_BODY = {"viewer_inbox": "elsewhere", "viewer_addresses": ["viewer@enron.com"]}
IDF = {"idf": {"one": 3.0, "two": 3.0}, "avg_doc_len": 3.0}


async def test_probe_scores_only_visible_documents_and_stays_silent_without_any(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    async with node_client(cfg, tmp_path, "sender_recipient") as client:
        seen = (
            await client.post(
                "/v1/probe",
                json={"shard_ids": ["inbox"], "embedding": QUERY, "bm25": IDF, **VIEWER_BODY},
            )
        ).json()
        none = (
            await client.post(
                "/v1/probe",
                json={
                    "shard_ids": ["inbox"],
                    "embedding": QUERY,
                    "bm25": IDF,
                    "viewer_inbox": "elsewhere",
                    "viewer_addresses": ["nobody@enron.com"],
                },
            )
        ).json()
    # 見えるのは行 1・2．行 0（最も内積が大きい）は見えないので最高の内積は行 1 の値
    assert seen["scores"]["inbox"] == pytest.approx(
        float(unit_rows(3)[1] @ np.asarray(QUERY)), abs=1e-3
    )
    assert "inbox" in seen["bm25"]
    assert none["scores"] == {} and none["bm25"] == {}


async def test_answer_uses_only_visible_documents_in_the_prompt(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    body = AnswerRequest(
        dataset="enronqa",
        question="alpha?",
        options={},
        shard_ids=["inbox"],
        k=5,
        embedding=QUERY,
        with_features=True,
        viewer_inbox="elsewhere",
        viewer_addresses=["viewer@enron.com"],
    ).model_dump(exclude_none=True)
    async with node_client(cfg, tmp_path, "sender_recipient") as client:
        response = await client.post("/v1/answer", json=body)
        prompt = client.contexts[0]  # type: ignore[attr-defined]
    assert response.status_code == 200
    assert response.json()["features"]["context_doc_ids"] == ["inbox/1", "inbox/2"]
    assert "alpha one" not in prompt and "alpha two" in prompt and "alpha three" in prompt


async def test_node_with_acl_rejects_a_request_without_a_viewer(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    async with node_client(cfg, tmp_path, "sender_recipient") as client:
        response = await client.post("/v1/probe", json={"shard_ids": ["inbox"], "embedding": QUERY})
    assert response.status_code == 400


async def test_node_without_acl_rejects_a_request_with_a_viewer(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    async with node_client(cfg, tmp_path, "none") as client:
        response = await client.post(
            "/v1/probe", json={"shard_ids": ["inbox"], "embedding": QUERY, **VIEWER_BODY}
        )
        plain = await client.post("/v1/probe", json={"shard_ids": ["inbox"], "embedding": QUERY})
    assert response.status_code == 400
    assert plain.status_code == 200 and set(plain.json()["scores"]) == {"inbox"}


def test_requests_without_a_viewer_serialize_exactly_as_before() -> None:
    answer = AnswerRequest(
        dataset="enronqa", question="q", options={}, shard_ids=["a"], k=5
    ).model_dump(exclude=VIEWER_FIELDS)
    assert not VIEWER_FIELDS & set(answer)
    probe = ProbeRequest(shard_ids=["a"], embedding=[0.0]).model_dump(exclude_none=True)
    assert set(probe) == {"shard_ids", "embedding"}


# ── 設定 ─────────────────────────────────────────────────────────────────────


def acl_config(cfg: AtriumConfig, **changes: object) -> AtriumConfig:
    base: dict[str, object] = {
        "dataset": "enronqa",
        "routing": "bm25_probe",
        "answer_mode": "owner_answer",
        "acl_filter": "sender_recipient",
        "acl_roles_path": "acl/roles.json",
    }
    return AtriumConfig.model_validate(
        with_experiment(cfg, **{**base, **changes}).model_dump(mode="json")
    )


def test_default_config_does_not_filter_by_permission(cfg: AtriumConfig) -> None:
    assert cfg.experiment.acl_filter == "none" and cfg.experiment.acl_roles_path is None


def test_acl_filter_needs_the_roles_table_and_the_owner_answer_bm25_probe_path(
    cfg: AtriumConfig,
) -> None:
    assert acl_config(cfg).experiment.acl_filter == "sender_recipient"
    for bad in (
        {"acl_roles_path": None},
        {"answer_mode": "snippet_return"},
        {"routing": "all"},
        {"probe_body": "pre_encoded"},
        {"dataset": "medrag"},
    ):
        with pytest.raises(ValidationError):
            acl_config(cfg, **bad)
    with pytest.raises(ValidationError):
        AtriumConfig.model_validate(
            with_experiment(cfg, acl_roles_path="x.json").model_dump(mode="json")
        )
