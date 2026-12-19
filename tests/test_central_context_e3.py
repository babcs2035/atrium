"""d0010 E3 の追加の仕様：中央の BM25 だけの文脈（central_context=bm25）・fusion=none の再ランクの表・dev と holdout3 の表の読み書き．"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from atrium import ce_table
from atrium.config import AtriumConfig
from atrium.data_enronqa import QUESTION_FILES
from atrium.paths import dataset_paths
from atrium.routing.central import CentralIndex
from tests.conftest import with_experiment
from tests.test_central_local import DIM, K, central_cfg, write_corpus

BM25_QUESTION = "body inbox"


def bm25_cfg(cfg: AtriumConfig) -> AtriumConfig:
    """central_context=bm25（fusion=rrf・merge=score）の中央の設定．"""
    base = central_cfg(cfg)
    return base.model_copy(
        update={
            "retrieval": base.retrieval.model_copy(
                update={"fusion": "rrf", "merge": "score", "central_context": "bm25"}
            )
        }
    )


def test_bm25_context_orders_documents_by_bm25_and_breaks_ties_by_the_smaller_row(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    write_corpus(tmp_path)
    index = CentralIndex.from_corpus(bm25_cfg(cfg), dataset_paths(tmp_path, "enronqa"))
    # 全文書の本文は "body of <id>" で，質問の語が全文書に同じ回数だけ当たる（IDF が同じ）ので BM25 の差は文書の長さだけになる
    # （長さも同じ）．全て同点なので行の番号の順になる
    rows = index.search_ids(np.ones(DIM, np.float32), K, BM25_QUESTION)
    assert rows == list(range(K))


def test_bm25_context_puts_the_document_matching_a_rare_term_first(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    write_corpus(tmp_path)
    index = CentralIndex.from_corpus(bm25_cfg(cfg), dataset_paths(tmp_path, "enronqa"))
    target = index.doc_ids.index("carol/inbox/6.")
    # 受信箱の名前と番号の語は文書ごとに違う．"carol" と "6" の両方に当たる文書が最上位になる
    rows = index.search_ids(np.zeros(DIM, np.float32), K, "carol 6")
    assert rows[0] == target


def test_bm25_context_requires_the_query_text(cfg: AtriumConfig, tmp_path: Path) -> None:
    write_corpus(tmp_path)
    index = CentralIndex.from_corpus(bm25_cfg(cfg), dataset_paths(tmp_path, "enronqa"))
    with pytest.raises(ValueError, match="query text"):
        index.search_ids(np.ones(DIM, np.float32), K)


def test_default_context_is_unchanged_by_the_new_key(cfg: AtriumConfig) -> None:
    assert cfg.retrieval.central_context == "default"


def test_central_context_bm25_is_rejected_without_rrf_or_score_merge(cfg: AtriumConfig) -> None:
    base = central_cfg(cfg)
    for update in ({"fusion": "none"}, {"merge": "cross_encoder"}):
        retrieval = {"fusion": "rrf", "merge": "score", "central_context": "bm25"} | update
        with pytest.raises(ValidationError, match="central_context=bm25"):
            AtriumConfig.model_validate(
                base.model_copy(
                    update={"retrieval": base.retrieval.model_copy(update=retrieval)}
                ).model_dump()
            )


def test_central_context_is_rejected_for_other_routings(cfg: AtriumConfig) -> None:
    changed = with_experiment(bm25_cfg(cfg), routing="all", answer_mode="retrieval_only")
    with pytest.raises(ValidationError, match="central_context"):
        AtriumConfig.model_validate(changed.model_dump())


class LengthReranker:
    """文書の長さを得点にする（モデルを読まない代わり）．"""

    def scores(self, query: str, texts: list[str]) -> list[float]:
        """文ごとの文字数．"""
        return [float(len(t)) for t in texts]


@pytest.mark.parametrize("split", ["dev", "holdout3"])
def test_ce_table_for_fusion_none_is_written_to_the_dense_file_for_dev_and_holdout3(
    cfg: AtriumConfig, tmp_path: Path, split: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    embs, doc_ids = write_corpus(tmp_path)
    paths = dataset_paths(tmp_path, "enronqa")
    base = central_cfg(cfg)
    config = with_experiment(
        base.model_copy(
            update={
                "retrieval": base.retrieval.model_copy(
                    update={"fusion": "none", "merge": "cross_encoder", "k_ret": 12}
                )
            }
        ),
        question_split=split,
    )
    encoder = config.data.require_enronqa().encoder
    query = np.random.default_rng(8).normal(size=DIM).astype(np.float32)
    # dev は共有の queries/，holdout3 は queries/holdout3/ に置く（experiment._make_embedder と同じ）
    ids_file = paths.query_ids if split == "dev" else paths.split_query_ids(split)
    emb_file = (
        paths.query_embeddings(encoder)
        if split == "dev"
        else paths.split_query_embeddings(split, encoder)
    )
    ids_file.parent.mkdir(parents=True, exist_ok=True)
    ids_file.write_text(json.dumps(["q1"]), encoding="utf-8")
    np.save(emb_file, query[None, :])
    question_file = paths.questions.parent / QUESTION_FILES[split]
    question_file.parent.mkdir(parents=True, exist_ok=True)
    question_file.write_text(
        json.dumps({"qid": "q1", "bank": "alice", "question": "who?", "options": {}, "answer": "x"})
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ce_table, "CrossEncoderReranker", LengthReranker)

    top = ce_table.build_ce_table(config, paths, split)

    dense = np.concatenate(list(embs.values())) @ query
    pool = [doc_ids[i] for i in np.lexsort((np.arange(len(dense)), -dense))[:12]]
    table_file = paths.ce_table(f"{split}_dense")
    assert not paths.ce_table(split).exists()
    assert ce_table.central_table_path(config, paths, split) == table_file
    rows = [json.loads(line) for line in table_file.read_text(encoding="utf-8").splitlines()]
    assert [r["doc_id"] for r in rows] == pool
    assert len(top["q1"]) == K
    assert all(r["qid"] == "q1" and r["query"] == "who?" for r in rows)


def test_ce_table_scores_through_scorer_urls_and_writes_to_the_given_file(
    cfg: AtriumConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_corpus(tmp_path)
    paths = dataset_paths(tmp_path, "enronqa")
    base = central_cfg(cfg)
    config = base.model_copy(
        update={
            "retrieval": base.retrieval.model_copy(
                update={"fusion": "none", "merge": "cross_encoder", "k_ret": 12}
            )
        }
    )
    encoder = config.data.require_enronqa().encoder
    paths.query_ids.parent.mkdir(parents=True, exist_ok=True)
    paths.query_ids.write_text(json.dumps(["q1", "q2"]), encoding="utf-8")
    np.save(paths.query_embeddings(encoder), np.ones((2, DIM), np.float32))
    paths.questions.parent.mkdir(parents=True, exist_ok=True)
    paths.questions.write_text(
        "".join(
            json.dumps({"qid": q, "bank": "alice", "question": q, "options": {}, "answer": "x"})
            + "\n"
            for q in ("q1", "q2")
        ),
        encoding="utf-8",
    )
    urls_seen: list[list[str]] = []

    class FakeRemote(LengthReranker):
        """score-server の代わり（送り先の URL を記録する）．"""

        def __init__(self, urls: list[str]) -> None:
            """送り先を記録する．"""
            urls_seen.append(list(urls))

    monkeypatch.setattr(ce_table, "RemoteCandidateScorer", FakeRemote)
    out = tmp_path / "elsewhere" / "table.jsonl"

    top = ce_table.build_ce_table(
        config, paths, "test", scorer_urls=["http://a", "http://b"], out=out
    )

    assert urls_seen == [["http://a", "http://b"]]
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["qid"] for r in rows] == ["q1"] * 12 + ["q2"] * 12
    assert list(top) == ["q1", "q2"]
    assert not paths.ce_table("test_dense").exists()


def test_ce_table_keeps_the_rrf_file_name(cfg: AtriumConfig, tmp_path: Path) -> None:
    base = central_cfg(cfg)
    config = base.model_copy(
        update={"retrieval": base.retrieval.model_copy(update={"fusion": "rrf"})}
    )
    paths = dataset_paths(tmp_path, "enronqa")
    assert ce_table.central_table_path(config, paths, "test") == paths.ce_table("test")
