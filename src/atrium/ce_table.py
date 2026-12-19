"""中央の再ランク（C1-RRF-CE）の cross-encoder の得点を事前に計算して表にする（`atrium ce-table`．d0009 A3）．

質問者に GPU が無いとき（制御点 wafl-ctrl5 の GPU の廃止．運用ルール 8）に，実機の質問者が得点の表を引けるようにする
（config.yaml の `retrieval.ce_scores: table`．`atrium.requester.TableReranker`）．表は GPU のある端末（gpu4）で作る．

- 質問ごとに，質問者が実機でやるのと同じ手順で上位 `retrieval.k_ret` 通を取る（中央の索引・全体の BM25 と密ベクトルの RRF・
  質問の埋め込みは事前に計算したもの）．この上位 50 通を `CrossEncoderReranker.scores`（bge-reranker-v2-m3・同じ revision・batch 4）で採点する．
- 表は `<data_dir>/enronqa/ce_table/<split>.jsonl`（1 行 1 組：qid・query・doc_id・score）．
  `retrieval.fusion: none`（密ベクトルの上位 `k_ret` 通の再ランク．d0010 E3 の R_D）の表は `<split>_dense.jsonl` に分け，RRF の表を上書きしない．
  split は test・dev・holdout・holdout2・holdout_q・holdout3（`atrium.data_enronqa.QUESTION_FILES`．クエリ埋め込みがある分割）．
- `--compare-run` を付けると，表から求めた上位 `k_context` 通が，その実行（例：`results/p0007_a5_c1_rrf_ce`）の `top_doc_ids` と
  順序も含めて一致する割合を出す（d0009 A3 のゲート G1）．

使い方：
    uv run atrium ce-table --data-dir <enronqa/ を含む置き場所> --split holdout
    uv run atrium ce-table --data-dir <同> --split test --out-dir results/d0009_a3_rerun_variance/g1 \
        --compare-run results/p0007_a5_c1_rrf_ce
    uv run atrium ce-table --data-dir <同> --split dev --scorer-url http://127.0.0.1:18200 ...   # GPU の PC の score-server で採点（--table-out で既存の表を残す）
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from atrium.benchmarks import Question, load_questions
from atrium.config import AtriumConfig
from atrium.data_enronqa import QUESTION_FILES
from atrium.inbox_context_eval import SCORE_STREAMS_PER_SERVER
from atrium.paths import DatasetPaths
from atrium.requester import (
    CachedQueryEmbedder,
    CandidateScorer,
    CrossEncoderReranker,
    RemoteCandidateScorer,
)
from atrium.routing.central import CentralIndex
from atrium.store import RetrievedDoc

logger = logging.getLogger(__name__)

# 進み具合のログを出す質問の間隔
LOG_EVERY = 100


# test・dev・train のクエリ埋め込みは queries/ に共有で，追加の質問集合は queries/<split>/ にある（experiment._make_embedder と同じ）
EXTRA_QUERY_SPLITS = ("holdout", "holdout2", "holdout_q", "holdout3")
# fusion=none（密ベクトルの上位の再ランク．d0010 E3 の R_D）の表の名前の接尾辞
DENSE_TABLE_SUFFIX = "_dense"


def central_table_path(cfg: AtriumConfig, paths: DatasetPaths, split: str) -> Path:
    """中央の再ランクの表のファイル．fusion=rrf は `<split>.jsonl`（従来），fusion=none は `<split>_dense.jsonl`．"""
    suffix = DENSE_TABLE_SUFFIX if cfg.retrieval.fusion == "none" else ""
    return paths.ce_table(f"{split}{suffix}")


def split_query_embedder(cfg: AtriumConfig, paths: DatasetPaths, split: str) -> CachedQueryEmbedder:
    """分割のクエリ埋め込み（test・dev は queries/，holdout 系は queries/<split>/）を引く埋め込み器．"""
    encoder = cfg.data.require_enronqa().encoder
    if split in EXTRA_QUERY_SPLITS:
        return CachedQueryEmbedder(
            paths.split_query_ids(split), {encoder: paths.split_query_embeddings(split, encoder)}
        )
    return CachedQueryEmbedder(paths.query_ids, {encoder: paths.query_embeddings(encoder)})


def build_ce_table(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    split: str,
    limit: int | None = None,
    scorer_urls: Sequence[str] = (),
    out: Path | None = None,
) -> dict[str, list[str]]:
    """分割の全質問の中央の上位 k_ret 通を採点して表を書く．質問 ID → 表から求めた上位 k_context 通の文書 ID を返す．

    scorer_urls を渡すと，採点を GPU の PC の score-server（`atrium score-server`．fp32・最大長の指定なし＝`CrossEncoderReranker` の既定と同じ得点）
    へ送り，質問を並列に処理する（運用ルール 14：表の作成は wafl500〜509 の GPU）．省略すると，このプロセスの `CrossEncoderReranker` で採点する．
    out を渡すと，既存の表（central_table_path）を上書きせずにそこへ書く（G-TBL の取り直し用）．
    """
    if cfg.retrieval.merge != "cross_encoder" or cfg.retrieval.central_context != "default":
        raise ValueError(
            "ce-table requires retrieval.merge=cross_encoder and retrieval.central_context=default"
        )
    e = cfg.data.require_enronqa()
    questions = load_questions(paths.questions.parent / QUESTION_FILES[split], limit)
    embedder = split_query_embedder(cfg, paths, split)
    index = CentralIndex.from_corpus(cfg, paths)
    scorer: CandidateScorer = (
        RemoteCandidateScorer(scorer_urls) if scorer_urls else CrossEncoderReranker()
    )
    out = central_table_path(cfg, paths, split) if out is None else out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    top: dict[str, list[str]] = {}

    def score_question(q: Question) -> tuple[list[RetrievedDoc], list[float]]:
        """質問の中央の上位 k_ret 通（fusion=none の索引は BM25 を持たず密ベクトルの上位を返す）と，その採点．"""
        found = index.search(embedder.embed(q)[e.encoder], cfg.retrieval.k_ret, q.question)
        return found, scorer.scores(q.question, [f"{d.title}\n{d.content}".strip() for d in found])

    start = time.perf_counter()
    workers = max(1, len(scorer_urls) * SCORE_STREAMS_PER_SERVER)
    with tmp.open("w", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=workers) as pool:
        # map は質問の順に結果を返す（表の行の順は質問の順のまま）．例外は呼び出し元へ出る（黙って欠かさない）
        for n, (q, (found, scores)) in enumerate(
            zip(questions, pool.map(score_question, questions), strict=True), 1
        ):
            for d, score in zip(found, scores, strict=True):
                f.write(
                    json.dumps(
                        {"qid": q.qid, "query": q.question, "doc_id": d.doc_id, "score": score},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            # CrossEncoderReranker.rerank と同じ並べ方（得点の降順の np.argsort）
            order = np.argsort(-np.asarray(scores))[: e.k_context]
            top[q.qid] = [found[int(i)].doc_id for i in order]
            if n % LOG_EVERY == 0:
                logger.info(
                    "scored %d / %d questions (%.0f s)",
                    n,
                    len(questions),
                    time.perf_counter() - start,
                )
    tmp.replace(out)
    return top


def compare_top_doc_ids(top: dict[str, list[str]], run_dir: Path) -> dict[str, Any]:
    """表から求めた上位の文書 ID と，実行の top_doc_ids の一致（順序も含む・集合）の割合（ゲート G1）．"""
    from atrium.analysis import read_results

    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    shared = [r for r in rows if r["qid"] in top]
    same_order = sum(top[r["qid"]] == r["top_doc_ids"] for r in shared)
    same_set = sum(set(top[r["qid"]]) == set(r["top_doc_ids"]) for r in shared)
    mismatched = [r["qid"] for r in shared if top[r["qid"]] != r["top_doc_ids"]]
    n = len(shared)
    return {
        "run": run_dir.name,
        "n_compared": n,
        "n_missing_in_table": len(rows) - n,
        "order_match": same_order / n if n else None,
        "set_match": same_set / n if n else None,
        "mismatched_qids": mismatched,
    }
