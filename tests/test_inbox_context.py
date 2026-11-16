"""retrieval.inbox_context（d0009 B3_inbox_context_live）の仕様：bm25 の文脈の順・score・hidden の除外・設定の検査・質問集合 holdout3．既定 rrf が従来どおりであること．"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from atrium.config import AtriumConfig
from atrium.hybrid import Bm25Index, ranked_indices
from atrium.node import create_app
from atrium.routing.advert import tokenize
from atrium.store import FaissShardStore, load_shard
from tests.conftest import ollama_mock
from tests.test_hybrid import CONTENTS, QUERY, _with_fusion, _write_shard

K = 3


def _with_inbox_context(cfg: AtriumConfig, fusion: str, inbox_context: str) -> AtriumConfig:
    return _with_fusion(cfg, fusion).model_copy(
        update={
            "retrieval": _with_fusion(cfg, fusion).retrieval.model_copy(
                update={"inbox_context": inbox_context}
            )
        }
    )


def test_inbox_context_defaults_to_rrf(cfg: AtriumConfig) -> None:
    assert cfg.retrieval.inbox_context == "rrf"


def test_inbox_context_bm25_is_rejected_unless_fusion_is_rrf(cfg: AtriumConfig) -> None:
    raw = cfg.model_dump()
    raw["retrieval"]["fusion"] = "none"
    raw["retrieval"]["inbox_context"] = "bm25"
    with pytest.raises(ValidationError, match="requires retrieval.fusion=rrf"):
        AtriumConfig.model_validate(raw)
    raw["retrieval"]["fusion"] = "rrf"
    assert AtriumConfig.model_validate(raw).retrieval.inbox_context == "bm25"


def test_store_bm25_context_is_ordered_by_descending_bm25_with_ties_by_row(tmp_path: Path) -> None:
    _write_shard(tmp_path)
    store = load_shard(tmp_path / "s", "rrf", 50, False, "bm25")
    query_text = "budget"

    docs = store.search(k=K, embedding=QUERY, query_id=None, query_text=query_text)

    scores = Bm25Index([tokenize(t) for t in CONTENTS]).scores(tokenize(query_text))
    expected = [int(i) for i in ranked_indices(scores, K)]
    assert [d.doc_id for d in docs] == [f"s/f/{i}" for i in expected]
    # doc3 は内積が doc0・doc1 より低いが BM25 は最大なので先頭に来る（内積の降順なら 0，1，3）
    assert expected == [3, 0, 1]


def test_store_bm25_context_keeps_the_dense_inner_product_as_score(tmp_path: Path) -> None:
    _write_shard(tmp_path)
    store = load_shard(tmp_path / "s", "rrf", 50, False, "bm25")

    docs = store.search(k=2, embedding=QUERY, query_id=None, query_text="zebra schedule")

    # doc4（zebra）が BM25 の 1 位．score は BM25 ではなく質問との内積（直交なので 0）
    assert docs[0].doc_id == "s/f/4"
    assert docs[0].score == pytest.approx(0.0)
    # 次は BM25 が 0 点の文書の中で行の番号が最小の doc0．score は内積 1.0
    assert docs[1].doc_id == "s/f/0"
    assert docs[1].score == pytest.approx(1.0)


def test_store_bm25_context_excludes_hidden_rows(tmp_path: Path) -> None:
    _write_shard(tmp_path)
    store = load_shard(tmp_path / "s", "rrf", 50, False, "bm25")
    assert isinstance(store, FaissShardStore)
    assert store.hide(["s/f/4"]) == 1

    docs = store.search(k=2, embedding=QUERY, query_id=None, query_text="zebra schedule")

    assert [d.doc_id for d in docs] == ["s/f/0", "s/f/1"]


def test_store_with_rrf_context_is_unchanged_by_the_new_option(tmp_path: Path) -> None:
    _write_shard(tmp_path)
    default = load_shard(tmp_path / "s", "rrf", 50)
    explicit = load_shard(tmp_path / "s", "rrf", 50, False, "rrf")

    a = default.search(k=2, embedding=QUERY, query_id=None, query_text="zebra schedule")
    b = explicit.search(k=2, embedding=QUERY, query_id=None, query_text="zebra schedule")

    assert a == b
    assert [d.doc_id for d in a] == ["s/f/0", "s/f/4"]


def test_store_bm25_context_without_query_text_is_dense_only(tmp_path: Path) -> None:
    """probe は query_text を送らないので，bm25 でも候補の受信箱の選択（密ベクトル）は変わらない．"""
    _write_shard(tmp_path)
    bm25 = load_shard(tmp_path / "s", "rrf", 50, False, "bm25")
    plain = load_shard(tmp_path / "s")

    assert bm25.search(k=2, embedding=QUERY, query_id=None) == plain.search(
        k=2, embedding=QUERY, query_id=None
    )


def test_store_rejects_bm25_context_without_the_bm25_index(tmp_path: Path) -> None:
    _write_shard(tmp_path)
    with pytest.raises(ValueError, match="inbox_context=bm25 requires fusion=rrf"):
        load_shard(tmp_path / "s", "none", 50, False, "bm25")


async def test_node_answer_keeps_the_bm25_order_of_the_context(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    """`_merge_top` は内積の降順に並べ替えるが，bm25 の文脈は並べ替えない（doc4 が BM25 の 1 位で内積は最低）．"""
    _write_shard(tmp_path)
    node_cfg = _with_inbox_context(cfg, "rrf", "bm25")
    store = load_shard(tmp_path / "s", "rrf", 50, False, "bm25")
    app = create_app(
        "n",
        {"s": store},
        node_cfg,
        "http://ollama",
        httpx.AsyncClient(transport=ollama_mock(lambda _: "Answer: x", [-1.0])),
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://n") as c:
        response = await c.post(
            "/v1/answer",
            json={
                "dataset": "enronqa",
                "question": "zebra schedule",
                "options": {},
                "shard_ids": ["s"],
                "k": 2,
                "embedding": QUERY,
                "with_features": True,
            },
        )
    assert response.json()["features"]["context_doc_ids"] == ["s/f/4", "s/f/0"]


def test_holdout3_is_a_valid_question_split(cfg: AtriumConfig) -> None:
    raw = json.loads(cfg.model_dump_json())
    raw["experiment"]["dataset"] = "enronqa"
    raw["experiment"]["question_split"] = "holdout3"
    assert AtriumConfig.model_validate(raw).experiment.question_split == "holdout3"
