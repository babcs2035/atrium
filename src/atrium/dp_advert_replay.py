"""公開情報への防御（d0010 A2．`atrium.dp_advert_eval`）の再生：H4 の基準・S_sel・S_half の選択から，候補ごとの回答・特徴量・実行のディレクトリを作る．

Iteration 41・42（`inbox_context_eval`）と同じ考え方で，実機の質問者・ノードを流さず，保存した選択（`a2_selection.json`）の受信箱ごとに
文脈・得点をオフラインで計算し，回答だけを GPU の PC の node の `POST /v1/generate`（委託と同じ経路）で作る．保存した実行が無い H4 では
基準の腕も同じ方法で作る（実機の H3 の実行との照合が `validate_against_live`）．

腕（base・sel・half）の候補は大半が同じ（質問，受信箱）で，回答・採点・検証は文脈と質問だけで決まるので，3 腕の候補の和（`cands`）に対して 1 回だけ作る．

- `replay-plan`：候補の和の表（`cands.jsonl`）・生成の入力・各腕の新しい候補の数（`plan.json`）．
- `replay-generate`：未生成の候補を node へ送る（`gen_records.jsonl`．再実行は済んだ件を飛ばす）．
- `replay-build`：候補の和の実行のディレクトリ（`<prefix>cands`）と，各腕の実行のディレクトリ（`<prefix>{base,sel,half}`．probe の得点だけが腕ごとに違う）．
  ce_features・candidate_judgements・verify_features は和の実行のディレクトリへ既存の CLI で作り，`replay-assemble` が各腕へ番号を写す．
- `replay-validate`：基準の腕を実機の H3 の実行と照合する（G-REP．選択・probe の得点・文脈・bm25_max・rrf_max）．
- 派生（V2 の選択）・判定は `scripts/d0010/a2_verdict.py`．
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import prompts
from atrium.analysis import read_results
from atrium.benchmarks import load_questions
from atrium.config import AtriumConfig
from atrium.data_enronqa import QUESTION_FILES
from atrium.hybrid import rrf_scores
from atrium.inbox_context_eval import (
    GEN_RECORDS,
    VERIFY_FEATURES,
    GenItem,
    InboxView,
    Retrieval,
    load_inbox_views,
    read_gen_records,
    read_jsonl,
    retrieve,
    rrf_context,
    run_generation,
)
from atrium.paths import DatasetPaths
from atrium.protocol import DocOut
from atrium.select_eval import CE_FEATURES

logger = logging.getLogger(__name__)

# 腕の名前（a2_selection.json の settings・selections の鍵と同じ）
ARM_LABELS = ("base", "sel", "half")
CANDS = "cands.jsonl"
PLAN_JSON = "plan.json"
CANDIDATE_JUDGEMENTS = "candidate_judgements.jsonl"
GEN_KEY_ARM = "cand"
# 実機の 1 問あたりの要求の数（probe 24 台 + 回答 3 台．防御で変わらない固定の値．G で記録する）
REQUESTS_PER_QUESTION = 27
# 実機の H3 との照合の許容
VALIDATE_SCORE_TOLERANCE = 1e-3
VALIDATE_CONTEXT_MIN_AGREEMENT = 0.98
VALIDATE_SELECTION_MIN_AGREEMENT = 0.999


def question_inputs(
    cfg: AtriumConfig, paths: DatasetPaths, split: str
) -> dict[str, dict[str, Any]]:
    """質問 ID → {question, bank, gold（正解の文）, emb}（分割の質問のファイルと queries/<split>/ から）．"""
    e = cfg.data.require_enronqa()
    ids: list[str] = json.loads(paths.split_query_ids(split).read_text(encoding="utf-8"))
    matrix = np.load(paths.split_query_embeddings(split, e.encoder), mmap_mode="r")
    row_of = {q: i for i, q in enumerate(ids)}
    return {
        q.qid: {
            "question": q.question,
            "bank": q.bank,
            "gold": q.answer,
            "emb": np.asarray(matrix[row_of[q.qid]], dtype=np.float32),
        }
        for q in load_questions(paths.questions.parent / QUESTION_FILES[split])
    }


def candidate_features(
    view: InboxView, retrieval: Retrieval, k: int, fusion_depth: int
) -> dict[str, Any]:
    """受信箱・質問だけで決まる候補の値：文脈（RRF の上位 k 通を内積の降順）・top_score・bm25_max・rrf_max（ノードの `fusion_maxima` と同じ）．"""
    rows = rrf_context(retrieval, k)
    fused = rrf_scores(retrieval.dense, retrieval.bm25, fusion_depth)
    return {
        "context_doc_ids": [view.paths[i] for i in rows],
        "top_score": float(retrieval.dense[rows[0]]) if rows else None,
        "bm25_max": float(retrieval.bm25.max()) if retrieval.bm25.size else 0.0,
        "rrf_max": max(fused.values(), default=0.0),
    }


def union_candidates(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    views: Mapping[str, InboxView],
    selection_doc: Mapping[str, Any],
    split: str,
    labels: Sequence[str] = ARM_LABELS,
) -> list[dict[str, Any]]:
    """腕の候補の和：（質問，受信箱）ごとに 1 行（腕を横断して 1 回だけ）．番号 uid は質問の順・名前の順．"""
    inputs = question_inputs(cfg, paths, split)
    k = cfg.data.require_enronqa().k_context
    depth = cfg.retrieval.fusion_depth
    arms = {
        label: selection_doc["selections"][label][split]
        for label in labels
        if label in selection_doc["selections"]
    }
    out: list[dict[str, Any]] = []
    for qid in selection_doc["selections"]["base"][split]:
        sources = sorted({s for sel in arms.values() for s in sel[qid]})
        for source in sources:
            view = views[source]
            r = retrieve(view, inputs[qid]["emb"], inputs[qid]["question"], depth)
            out.append(
                {
                    "uid": len(out),
                    "qid": qid,
                    "source": source,
                    "arms": [label for label, sel in arms.items() if source in sel[qid]],
                    **candidate_features(view, r, k, depth),
                }
            )
    return out


def generation_items_of(
    cands: Sequence[Mapping[str, Any]],
    views: Mapping[str, InboxView],
    questions: Mapping[str, Mapping[str, Any]],
) -> list[GenItem]:
    """候補の和の生成の入力（腕に依らない．key は `cand|<質問 ID>|<uid>`）．"""
    items = []
    for c in cands:
        view = views[c["source"]]
        docs = [
            DocOut(
                doc_id=d,
                title=view.titles[view.row_of[d]],
                content=view.contents[view.row_of[d]],
                score=0.0,
            )
            for d in c["context_doc_ids"]
        ]
        items.append(
            GenItem(GEN_KEY_ARM, c["qid"], int(c["uid"]), questions[c["qid"]]["question"], docs)
        )
    return items


def plan_summary(
    cands: Sequence[Mapping[str, Any]], selection_doc: Mapping[str, Any], split: str
) -> dict[str, Any]:
    """候補の和の大きさ・腕ごとの候補の数・基準にない候補（新しく作る）の数．"""
    by_arm = {
        label: sum(label in c["arms"] for c in cands)
        for label in ARM_LABELS
        if label in selection_doc["selections"]
    }
    only_base = sum(c["arms"] == ["base"] for c in cands)
    return {
        "split": split,
        "n_candidates_union": len(cands),
        "n_questions": len({c["qid"] for c in cands}),
        "n_candidates_by_arm": by_arm,
        "n_candidates_not_in_base": {
            label: sum(label in c["arms"] and "base" not in c["arms"] for c in cands)
            for label in ARM_LABELS
            if label != "base" and label in selection_doc["selections"]
        },
        "n_base_only": only_base,
    }


def read_cands(plan_dir: Path) -> list[dict[str, Any]]:
    """cands.jsonl を読む（replay-plan の後）．"""
    path = plan_dir / CANDS
    if not path.exists():
        raise SystemExit(f"{path} is missing; run --stage replay-plan first")
    return read_jsonl(path)


def generated_candidate(
    cand: Mapping[str, Any], record: Mapping[str, Any] | None
) -> dict[str, Any]:
    """候補の和の 1 件に，生成の結果（回答・unknown・avg_logprob）を足した候補の欄．失敗・欠損は空の回答（不正解）にして `generation_failed` を立てる．"""
    base = {
        "source": cand["source"],
        "top_score": cand["top_score"],
        "context_doc_ids": list(cand["context_doc_ids"]),
        "bm25_max": cand["bm25_max"],
        "rrf_max": cand["rrf_max"],
    }
    if record is None or record["error"] is not None:
        return {
            **base,
            "answer": "",
            "unknown": False,
            "avg_logprob": None,
            "n_logprob_tokens": 0,
            "generation_failed": True,
        }
    free = prompts.extract_free_answer(record["answer"])
    return {
        **base,
        "answer": free,
        "unknown": prompts.is_unknown_answer(free),
        "avg_logprob": record["avg_logprob"],
        "n_logprob_tokens": record["n_logprob_tokens"],
        "generation_failed": False,
    }


def arm_row(
    qid: str,
    question: Mapping[str, Any],
    sources: Sequence[str],
    probe: Mapping[str, Mapping[str, float]],
    built: Mapping[str, Mapping[str, Any]],
    routing: str = "bm25_probe",
) -> dict[str, Any]:
    """腕の results.jsonl の 1 行（実機の主構成の行と同じ欄のうち，下流の CLI が読むもの）．

    候補は sources（名前の順）．最終回答は実機の既定（max_score = 先頭の内積が最大の候補）の仮の値で，V2 の派生がやり直す．
    """
    cands = []
    for source in sources:
        c = dict(built[source])
        p = probe[source]
        c["probe_dense"], c["probe_bm25"], c["probe_fused"] = p["dense"], p["bm25"], p["fused"]
        cands.append(c)
    ranked = sorted(range(len(cands)), key=lambda i: (-(cands[i]["top_score"] or 0.0), i))
    chosen = ranked[0] if cands else None
    final = str(cands[chosen]["answer"]) if chosen is not None else ""
    return {
        "qid": qid,
        "bank": question["bank"],
        "gold": question["gold"],
        "routing": routing,
        "answer_mode": "owner_answer",
        "error": None,
        "probe_selected_scores": {s: dict(probe[s]) for s in sources},
        "selected_sources": list(sources),
        "n_shards_queried": len(sources),
        "answer": final,
        "final_answer": final,
        "docs_exposed_by_source": {c["source"]: len(c["context_doc_ids"]) for c in cands},
        "owner_answer": {
            "aggregate": "max_score",
            "candidate_sources": list(sources),
            "n_candidates": len(cands),
            "n_requests_total": REQUESTS_PER_QUESTION,
            "n_generations": len(cands),
            "chosen_source": None if chosen is None else cands[chosen]["source"],
            "chosen_index": chosen,
            "candidates": cands,
        },
    }


def build_runs(
    selection_doc: Mapping[str, Any],
    cands: Sequence[Mapping[str, Any]],
    records: Mapping[str, Mapping[str, Any]],
    questions: Mapping[str, Mapping[str, Any]],
    split: str,
    prefix: str,
    labels: Sequence[str] = ARM_LABELS,
) -> dict[str, Any]:
    """候補の和の実行のディレクトリ `<prefix>cands` と，各腕の実行のディレクトリ `<prefix><label>` の results.jsonl を書く．"""
    built = {
        (c["qid"], c["source"]): generated_candidate(
            c, records.get(f"{GEN_KEY_ARM}|{c['qid']}|{c['uid']}")
        )
        for c in cands
    }
    union_dir = Path(f"{prefix}cands")
    union_dir.mkdir(parents=True, exist_ok=True)
    by_qid: dict[str, list[str]] = {}
    for c in cands:
        by_qid.setdefault(c["qid"], []).append(c["source"])
    union_rows = []
    for qid, sources in by_qid.items():
        row = arm_row(
            qid,
            questions[qid],
            sources,
            {s: {"dense": 0.0, "bm25": 0.0, "fused": 0.0} for s in sources},
            {s: built[(qid, s)] for s in sources},
        )
        union_rows.append(row)
    write_jsonl(union_dir / "results.jsonl", union_rows)
    summary: dict[str, Any] = {
        "n_generation_failed_candidates": sum(c["generation_failed"] for c in built.values()),
        "n_candidates_union": len(cands),
        "union_dir": str(union_dir),
    }
    for label in labels:
        if label not in selection_doc["selections"]:
            continue
        sel = selection_doc["selections"][label][split]
        probes = selection_doc["probe_scores"][label][split]
        rows = [
            arm_row(
                qid,
                questions[qid],
                sel[qid],
                probes[qid],
                {s: built[(qid, s)] for s in sel[qid]},
            )
            for qid in by_qid
        ]
        arm_dir = Path(f"{prefix}{label}")
        arm_dir.mkdir(parents=True, exist_ok=True)
        write_jsonl(arm_dir / "results.jsonl", rows)
        summary[label] = {"n_rows": len(rows), "dir": str(arm_dir)}
    return summary


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """jsonl を書く（1 行 1 件）．"""
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


def assemble_arm_features(
    union_dir: Path,
    arm_dir: Path,
    union_rows: Sequence[Mapping[str, Any]],
    arm_rows: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    """和の実行のディレクトリで作った ce_features・candidate_judgements・verify_features を，各腕の候補の番号へ写して腕のディレクトリへ書く．

    腕の候補（質問，受信箱）が和の何番目かを results.jsonl の受信箱の名前で引く．和に無い行は写さない（欠損として下流が扱う）．
    """
    union_index = {
        (r["qid"], str(c["source"])): i
        for r in union_rows
        for i, c in enumerate(r["owner_answer"]["candidates"])
    }
    counts: dict[str, int] = {}
    for name in (CE_FEATURES, CANDIDATE_JUDGEMENTS, VERIFY_FEATURES):
        path = union_dir / name
        by_key = {(j["qid"], int(j["index"])): j for j in read_jsonl(path)} if path.exists() else {}
        out: list[dict[str, Any]] = []
        for r in arm_rows:
            for i, c in enumerate(r["owner_answer"]["candidates"]):
                j = by_key.get((r["qid"], union_index[(r["qid"], str(c["source"]))]))
                if j is not None:
                    out.append({**j, "index": i})
        write_jsonl(arm_dir / name, out)
        counts[name] = len(out)
    return counts


def validate_against_live(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    views: Mapping[str, InboxView],
    selection_doc: Mapping[str, Any],
    live_run: Path,
    split: str = "holdout3",
) -> dict[str, Any]:
    """G-REP：基準の腕（オフラインの選択・probe の得点・文脈・bm25_max・rrf_max）を，実機の主構成の実行（rrf の文脈）と照合する．"""
    inputs = question_inputs(cfg, paths, split)
    k = cfg.data.require_enronqa().k_context
    depth = cfg.retrieval.fusion_depth
    selection = selection_doc["selections"]["base"][split]
    probes = selection_doc["probe_scores"]["base"][split]
    n_rows = same_selection = 0
    n_cand = same_context = 0
    diffs: dict[str, list[float]] = {key: [] for key in ("dense", "bm25", "fused")}
    feature_diffs: dict[str, list[float]] = {
        key: [] for key in ("top_score", "bm25_max", "rrf_max")
    }
    for row in read_results(live_run / "results.jsonl"):
        if row.get("error") is not None or row["qid"] not in selection:
            continue
        n_rows += 1
        live_sources = [str(c["source"]) for c in row["owner_answer"]["candidates"]]
        same_selection += sorted(live_sources) == sorted(selection[row["qid"]])
        for c in row["owner_answer"]["candidates"]:
            source = str(c["source"])
            if source not in probes.get(row["qid"], {}):
                continue
            n_cand += 1
            view = views[source]
            r = retrieve(view, inputs[row["qid"]]["emb"], inputs[row["qid"]]["question"], depth)
            mine = candidate_features(view, r, k, depth)
            same_context += mine["context_doc_ids"] == list(c["context_doc_ids"])
            offline = probes[row["qid"]][source]
            for key, live_key in (
                ("dense", "probe_dense"),
                ("bm25", "probe_bm25"),
                ("fused", "probe_fused"),
            ):
                diffs[key].append(abs(offline[key] - float(c[live_key])))
            for key in feature_diffs:
                if c.get(key) is not None:
                    feature_diffs[key].append(abs(float(mine[key]) - float(c[key])))
    selection_agreement = same_selection / n_rows if n_rows else 0.0
    context_agreement = same_context / n_cand if n_cand else 0.0
    max_diff = {k_: (max(v) if v else None) for k_, v in {**diffs, **feature_diffs}.items()}
    share_within = {
        k_: (float(np.mean(np.asarray(v) <= VALIDATE_SCORE_TOLERANCE)) if v else None)
        for k_, v in {**diffs, **feature_diffs}.items()
    }
    return {
        "live_run": str(live_run),
        "split": split,
        "n_rows": n_rows,
        "n_candidates": n_cand,
        "selection_agreement": selection_agreement,
        "context_agreement": context_agreement,
        "max_abs_diff": max_diff,
        "share_within_tolerance": share_within,
        "tolerance": VALIDATE_SCORE_TOLERANCE,
        "passed": bool(
            selection_agreement >= VALIDATE_SELECTION_MIN_AGREEMENT
            and context_agreement >= VALIDATE_CONTEXT_MIN_AGREEMENT
            and all(v is not None and v >= 0.99 for v in share_within.values())
        ),
    }


def run_replay_stage(
    stage: str,
    cfg: AtriumConfig,
    paths: DatasetPaths,
    out_dir: Path,
    plan_dir: Path,
    prefix: str,
    node_urls: Sequence[str],
    live_run: Path | None,
    split: str,
) -> dict[str, Any]:
    """再生の段階 stage を実行して要約（標準出力に出す JSON）を返す．"""
    selection_doc = json.loads((out_dir / "a2_selection.json").read_text(encoding="utf-8"))
    if stage == "replay-generate" and not node_urls:
        raise SystemExit("--stage replay-generate requires --node-url")
    views = load_inbox_views(cfg, paths) if stage != "replay-assemble" else {}
    questions = question_inputs(cfg, paths, split) if stage != "replay-assemble" else {}
    if stage == "replay-validate":
        if live_run is None:
            raise SystemExit("--stage replay-validate requires --live-run")
        result = validate_against_live(cfg, paths, views, selection_doc, live_run)
        (plan_dir / "g_rep.json").parent.mkdir(parents=True, exist_ok=True)
        (plan_dir / "g_rep.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result
    plan_dir.mkdir(parents=True, exist_ok=True)
    if stage == "replay-plan":
        cands = union_candidates(cfg, paths, views, selection_doc, split)
        write_jsonl(plan_dir / CANDS, cands)
        result = plan_summary(cands, selection_doc, split)
        (plan_dir / PLAN_JSON).write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result
    if stage == "replay-generate":
        items = generation_items_of(read_cands(plan_dir), views, questions)
        return run_generation(items, node_urls, plan_dir / GEN_RECORDS)
    if stage == "replay-build":
        cands = read_cands(plan_dir)
        records = read_gen_records(plan_dir / GEN_RECORDS)
        result = build_runs(selection_doc, cands, records, questions, split, prefix)
        (plan_dir / "build.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result
    # replay-assemble
    union_dir = Path(f"{prefix}cands")
    union_rows = read_results(union_dir / "results.jsonl")
    summary: dict[str, Any] = {}
    for label in ARM_LABELS:
        arm_dir = Path(f"{prefix}{label}")
        if not (arm_dir / "results.jsonl").exists():
            continue
        summary[label] = assemble_arm_features(
            union_dir, arm_dir, union_rows, read_results(arm_dir / "results.jsonl")
        )
    return summary
