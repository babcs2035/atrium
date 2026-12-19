"""d0010 E3（Iteration 48）：中央の実行の G-CTX（文脈の一致）と，実行の組の G0（検索の決定性）・G3（失敗）を計算する．

使い方（リポジトリの直下．GPU は使わない．データは artifacts/）:
    uv run python scripts/d0010/e3_gates.py gctx <run_dir> <ra|rb|rc|rd> <dev|holdout3> --out <json>
        実行の top_doc_ids（中央の上位 5 通）を，同じ規則のオフラインの計算（`CentralIndex` と，ra・rd は事前に作った表）と順まで比べる（>= 0.98）．
    uv run python scripts/d0010/e3_gates.py same-top <run_dir>... --out <json>
        中央の同じ設定の実行の間の top_doc_ids の一致（G0．>= 0.999）．
    uv run python scripts/d0010/e3_gates.py same-p <run_dir>... --out <json>
        P の実行の間の，候補の受信箱の集合と文脈の doc ID（`owner_answer.candidates`）の一致（G0．>= 0.999）．
    uv run python scripts/d0010/e3_gates.py place <dev_ra_run> <smoke_dev_run> --out <json>
        G-PLACE（記述）：同じ問（150 問）の最終回答の文字列の一致率と正誤の一致率（置き場所と時点の違いの両方を含む）．
    uv run python scripts/d0010/e3_gates.py jt <old_run> <rejudged_run> --out <json>
        G-JT（記述）：既存の r1 の候補の判定と最終回答の判定の，今回の採点し直しとの一致率（>= 0.97．食い違いの向きも）．
    uv run python scripts/d0010/e3_gates.py failures <run_dir>... --out <json>
        実行ごとの失敗（error が null でない最後の行）の数と割合（G3．<= 0.01）．
規則：ra = RRF 上位 50 の cross-encoder 並べ替えの上位 5（表 <split>.jsonl），rb = BM25 上位 5，rc = RRF 上位 5，
rd = 密ベクトル上位 50 の並べ替えの上位 5（表 <split>_dense.jsonl）．
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from atrium.analysis import read_results
from atrium.benchmarks import load_questions
from atrium.ce_table import split_query_embedder
from atrium.config import AtriumConfig, load_config
from atrium.data_enronqa import QUESTION_FILES
from atrium.paths import dataset_paths
from atrium.routing.central import CentralIndex

DATA_DIR = Path("artifacts")
CTX_MIN_AGREEMENT = 0.98
SAME_MIN_AGREEMENT = 0.999
FAILURE_MAX_SHARE = 0.01
JT_MIN_AGREEMENT = 0.97
# 規則 → (fusion, merge, central_context)
RULES = {
    "ra": ("rrf", "cross_encoder", "default"),
    "rb": ("rrf", "score", "bm25"),
    "rc": ("rrf", "score", "default"),
    "rd": ("none", "cross_encoder", "default"),
}


def last_rows(run_dir: Path) -> dict[str, dict[str, Any]]:
    """qid ごとの最後の行（再開で重複した行は最後を使う．B143 の X5）．"""
    return {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}


def rule_config(rule: str) -> AtriumConfig:
    """config.yaml（実行の後に元へ戻したもの）を，規則の検索の設定に替えた設定．"""
    fusion, merge, context = RULES[rule]
    base = load_config()
    retrieval = base.retrieval.model_copy(
        update={
            "fusion": fusion,
            "merge": merge,
            "central_context": context,
            "ce_scores": "table" if merge == "cross_encoder" else "live",
        }
    )
    # central_context は routing=central_local の時だけ許されるので，検証を通すために routing も替える
    experiment = base.experiment.model_copy(
        update={
            "routing": "central_local",
            "answer_mode": "snippet_return",
            "dataset": "enronqa",
            "central_generation": "gpu_nodes",
        }
    )
    return AtriumConfig.model_validate(
        base.model_copy(update={"retrieval": retrieval, "experiment": experiment}).model_dump()
    )


def table_top(table_path: Path, k: int) -> dict[str, list[str]]:
    """表（行の順は質問ごとに索引の上位 k_ret 通の順）から，得点の降順（np.argsort）の上位 k 通の文書 ID を質問ごとに求める．"""
    docs: dict[str, list[str]] = defaultdict(list)
    scores: dict[str, list[float]] = defaultdict(list)
    with table_path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            docs[row["qid"]].append(row["doc_id"])
            scores[row["qid"]].append(float(row["score"]))
    return {
        qid: [docs[qid][int(i)] for i in np.argsort(-np.asarray(scores[qid]))[:k]] for qid in docs
    }


def offline_top(rule: str, split: str, qids: set[str]) -> dict[str, list[str]]:
    """規則のオフラインの上位 k_context 通（質問 ID → 文書 ID）．ra・rd は表，rb・rc は索引から求める．"""
    cfg = rule_config(rule)
    paths = dataset_paths(DATA_DIR, "enronqa")
    k = cfg.data.require_enronqa().k_context
    if rule in ("ra", "rd"):
        name = split if rule == "ra" else f"{split}_dense"
        return {q: t for q, t in table_top(paths.ce_table(name), k).items() if q in qids}
    encoder = cfg.data.require_enronqa().encoder
    embedder = split_query_embedder(cfg, paths, split)
    index = CentralIndex.from_corpus(cfg, paths)
    questions = [
        q for q in load_questions(paths.questions.parent / QUESTION_FILES[split]) if q.qid in qids
    ]
    return {
        q.qid: [
            index.doc_ids[i] for i in index.search_ids(embedder.embed(q)[encoder], k, q.question)
        ]
        for q in questions
    }


def gctx(run_dir: Path, rule: str, split: str) -> dict[str, Any]:
    """実行の top_doc_ids とオフラインの計算の，順まで一致する割合と集合として一致する割合（成功した問）．"""
    rows = {q: r for q, r in last_rows(run_dir).items() if r.get("error") is None}
    expected = offline_top(rule, split, set(rows))
    shared = [q for q in rows if q in expected]
    same_order = sum(rows[q]["top_doc_ids"] == expected[q] for q in shared)
    same_set = sum(set(rows[q]["top_doc_ids"]) == set(expected[q]) for q in shared)
    n = len(shared)
    return {
        "run": run_dir.name,
        "rule": rule,
        "split": split,
        "n_compared": n,
        "n_missing_offline": len(rows) - n,
        "order_match": same_order / n if n else None,
        "set_match": same_set / n if n else None,
        "pass": bool(n) and same_order / n >= CTX_MIN_AGREEMENT,
        "mismatched_qids": [q for q in shared if rows[q]["top_doc_ids"] != expected[q]][:20],
    }


def same_top(run_dirs: list[Path]) -> dict[str, Any]:
    """先頭の実行を基準に，他の実行の top_doc_ids（順まで）が一致する割合（両方で成功した問）．"""
    base = {q: r for q, r in last_rows(run_dirs[0]).items() if r.get("error") is None}
    out: dict[str, Any] = {"base": run_dirs[0].name, "pairs": []}
    for run_dir in run_dirs[1:]:
        other = {q: r for q, r in last_rows(run_dir).items() if r.get("error") is None}
        shared = [q for q in base if q in other]
        same = sum(base[q]["top_doc_ids"] == other[q]["top_doc_ids"] for q in shared)
        agree = same / len(shared) if shared else None
        out["pairs"].append(
            {
                "run": run_dir.name,
                "n_compared": len(shared),
                "order_match": agree,
                "pass": agree is not None and agree >= SAME_MIN_AGREEMENT,
            }
        )
    return out


def p_signature(row: dict[str, Any]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """P の 1 行の，候補の（受信箱，文脈の doc ID の列）の並び（受信箱の名前で並べて，候補の順の揺れを除く）．"""
    candidates = (row.get("owner_answer") or {}).get("candidates") or []
    return tuple(
        sorted((str(c["source"]), tuple(c.get("context_doc_ids") or [])) for c in candidates)
    )


def same_p(run_dirs: list[Path]) -> dict[str, Any]:
    """P の先頭の実行を基準に，他の実行の候補の受信箱の集合と文脈の doc ID の一致する割合．"""
    base = {q: r for q, r in last_rows(run_dirs[0]).items() if r.get("error") is None}
    out: dict[str, Any] = {"base": run_dirs[0].name, "pairs": []}
    for run_dir in run_dirs[1:]:
        other = {q: r for q, r in last_rows(run_dir).items() if r.get("error") is None}
        shared = [q for q in base if q in other]
        same_inboxes = sum(
            {s for s, _ in p_signature(base[q])} == {s for s, _ in p_signature(other[q])}
            for q in shared
        )
        same_ctx = sum(p_signature(base[q]) == p_signature(other[q]) for q in shared)
        n = len(shared)
        out["pairs"].append(
            {
                "run": run_dir.name,
                "n_compared": n,
                "inbox_set_match": same_inboxes / n if n else None,
                "context_match": same_ctx / n if n else None,
                "pass": bool(n) and same_ctx / n >= SAME_MIN_AGREEMENT,
            }
        )
    return out


def failures(run_dirs: list[Path]) -> dict[str, Any]:
    """実行ごとの qid の数・失敗の数・割合（qid ごとの最後の行）．"""
    out: dict[str, Any] = {}
    for run_dir in run_dirs:
        rows = last_rows(run_dir)
        failed = [q for q, r in rows.items() if r.get("error") is not None]
        out[run_dir.name] = {
            "n": len(rows),
            "n_failed": len(failed),
            "share": len(failed) / len(rows) if rows else None,
            "pass": bool(rows) and len(failed) / len(rows) <= FAILURE_MAX_SHARE,
        }
    return out


def read_final_judgements(run_dir: Path) -> dict[str, bool | None]:
    """judgements.jsonl の qid → 正誤（null は None）．"""
    with (run_dir / "judgements.jsonl").open(encoding="utf-8") as f:
        return {j["qid"]: j["correct"] for j in map(json.loads, f) if j}


def place(run_dir: Path, smoke_dir: Path) -> dict[str, Any]:
    """G-PLACE：dev の R_A の実行と smoke の実行（同じ 150 問）の，最終回答の文字列の一致率と正誤の一致率．"""
    new, old = last_rows(run_dir), last_rows(smoke_dir)
    shared = [
        q for q in old if q in new and new[q].get("error") is None and old[q].get("error") is None
    ]
    same_text = sum(new[q].get("final_answer") == old[q].get("final_answer") for q in shared)
    j_new, j_old = read_final_judgements(run_dir), read_final_judgements(smoke_dir)
    judged = [q for q in shared if q in j_new and q in j_old]
    same_correct = sum(j_new[q] == j_old[q] for q in judged)
    return {
        "n_shared": len(shared),
        "answer_text_match": same_text / len(shared) if shared else None,
        "n_judged_both": len(judged),
        "correct_match": same_correct / len(judged) if judged else None,
    }


def jt(old_dir: Path, new_dir: Path) -> dict[str, Any]:
    """G-JT：同じ (質問，候補の番号) の既存の判定と今回の判定の一致率と，食い違いの向き（既存 true → 今回 false など）．"""
    from collections import Counter

    from atrium.select_eval import read_candidate_judgements

    out: dict[str, Any] = {}
    pairs: tuple[tuple[str, Mapping[Any, bool | None], Mapping[Any, bool | None]], ...] = (
        (
            "candidates",
            read_candidate_judgements(old_dir / "candidate_judgements.jsonl"),
            read_candidate_judgements(new_dir / "candidate_judgements.jsonl"),
        ),
        ("final_answers", read_final_judgements(old_dir), read_final_judgements(new_dir)),
    )
    for name, old, new in pairs:
        keys = [k for k in old if k in new]
        flips = Counter(f"{old[k]}->{new[k]}" for k in keys if old[k] != new[k])
        agree = sum(old[k] == new[k] for k in keys)
        out[name] = {
            "n": len(keys),
            "agreement": agree / len(keys) if keys else None,
            "pass": bool(keys) and agree / len(keys) >= JT_MIN_AGREEMENT,
            "disagreements": dict(flips),
        }
    return out


def main() -> None:
    """サブコマンドの結果を JSON で --out に書き，標準出力にも出す．"""
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("gctx")
    p.add_argument("run_dir")
    p.add_argument("rule", choices=sorted(RULES))
    p.add_argument("split", choices=["dev", "holdout3"])
    for name in ("place", "jt"):
        p = sub.add_parser(name)
        p.add_argument("first_dir")
        p.add_argument("second_dir")
    for name in ("same-top", "same-p", "failures"):
        p = sub.add_parser(name)
        p.add_argument("run_dir", nargs="+")
    for p in sub.choices.values():
        p.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.cmd == "gctx":
        result = gctx(Path(args.run_dir), args.rule, args.split)
    elif args.cmd == "place":
        result = place(Path(args.first_dir), Path(args.second_dir))
    elif args.cmd == "jt":
        result = jt(Path(args.first_dir), Path(args.second_dir))
    elif args.cmd == "same-top":
        result = same_top([Path(d) for d in args.run_dir])
    elif args.cmd == "same-p":
        result = same_p([Path(d) for d in args.run_dir])
    else:
        result = failures([Path(d) for d in args.run_dir])
    text = json.dumps(result, indent=1, ensure_ascii=False)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
