"""Iteration 66（p2p.context_pooling）：候補の受信箱の文脈 15 通をまとめて 1 回で答える P2P の再生と判定．

使い方（リポジトリの直下．段階ごとに順に流す．駆動は scripts/p2p_pool/pool_chain.sh．gpu4 の GPU は使わない．運用ルール 13・14）:
    uv run python scripts/p2p_pool/pool_replay.py ce-scores --split dev --scorer-url URL...   # dev の 15 通の cross-encoder の得点
    uv run python scripts/p2p_pool/pool_replay.py select-dev                                  # 3 規則の dev の Recall@5・X の選択（G-X）
    uv run python scripts/p2p_pool/pool_replay.py plan --split dev|h3                         # まとめた 5 通と生成の入力の一覧
    uv run python scripts/p2p_pool/pool_replay.py g-prompt --node-url URL...                  # 文脈の再構成の確かめ（保存した prompt_tokens との一致．記述）
    uv run python scripts/p2p_pool/pool_replay.py generate --node-url URL...                  # 未生成の入力を node の /v1/generate へ
    uv run python scripts/p2p_pool/pool_replay.py build --split dev|h3                        # 実行のディレクトリ（results.jsonl）を書く
    #   → `atrium judge --run-dir results/p2p_context_pooling/<run>`（判定は chain が流す）
    uv run python scripts/p2p_pool/pool_replay.py verdict-dev                                 # G-D（まとめた − V2．点推定 ≥ −0.010 で H3 へ）
    uv run python scripts/p2p_pool/pool_replay.py g0                                          # G0（H3 の Δ_Q の再現）
    uv run python scripts/p2p_pool/pool_replay.py verdict-h3                                  # H3 の主・副・併記・採否
出力は results/p2p_context_pooling/ の下だけ．既存の run の judgements.jsonl・results.jsonl は書き換えない（`atrium judge` は新しい実行のディレクトリにだけ流す）．
統計は既存の実装：`atrium.rerun_variance`（2 段の bootstrap・分散の分解の区間・非劣性の判定）・`atrium.verdict.paired_bootstrap_ci`・
`atrium.analysis.mcnemar_exact`・`scripts/d0010/e3_verdict.py`（判定の規則・分解・CRAG 式の得点）・`e2_decomposition_flows.py`（分解 (a)(b)(c)）．
これはオフラインの再生であり，`answer.aggregate` の実機の経路には載せていない（運用ルール 11）．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import fabrication_eval as fe
from atrium import prompts
from atrium import rerun_variance as rv
from atrium.advert_eval import load_inboxes, load_query_set
from atrium.analysis import mcnemar_exact, read_results
from atrium.arrays import F32Array, F64Array
from atrium.config import load_config
from atrium.context_pooling import (
    POOL_RULES,
    POOL_SIZE,
    PoolCandidate,
    candidates_of_row,
    doc_source,
    gold_in_pool,
    owner_doc_in_pool,
    pool_context,
    select_pool_rule,
)
from atrium.data_enronqa import read_gold
from atrium.dp_advert_replay import question_inputs
from atrium.inbox_context_eval import (
    GenItem,
    ScoreJob,
    read_ce_cache,
    read_gen_records,
    run_generation,
    run_score_jobs,
    scorer_conditions,
)
from atrium.paths import DatasetPaths, dataset_paths
from atrium.protocol import DocOut
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0010"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
import a4_exposure_total as a4  # noqa: E402  質問者・GPU の PC の受け手ごとの文書（d0009 A4）
import b1_truthfulness as b1  # noqa: E402  CRAG 式の得点の部品（d0010 B1）
import e2_decomposition_flows as e2  # noqa: E402  流れに依らない分解（d0010 E2）
import e3_verdict as e3  # noqa: E402  H3 の P-rrf・C* の実行の一覧と判定の規則（d0010 E3）

RESULTS = Path("results")
OUT = RESULTS / "p2p_context_pooling"
PLAN = OUT / "plan"
LABELS = OUT / "labels"
DEV_SELECTION = OUT / "dev_selection.json"
POOL_PLAN = PLAN / "pool_plan.jsonl"
GEN_RECORDS = PLAN / "gen_records.jsonl"
DATA_DIR = Path("artifacts")
# dev の候補（p0007_a6_dev の写し．bm25_probe）・V2 の交差検証の外側の最終回答・dev の中央 C*（E3 の dev の規則 rb）
DEV_RUN = RESULTS / "d0009_b3s_dev"
DEV_V2 = RESULTS / "d0010_b2_dev_V2oof"
DEV_CSTAR = RESULTS / "d0010_e3_dev_rb"
# H3 の P-rrf の 3 回の元の実行（r1 は E3 の rejudge/e3rj_p_rrf_r1 が symlink で指す元．確かめは `g0`）
H3_P_ORIGINAL = [
    RESULTS / "d0009_b3icl_h3_rrf",
    RESULTS / "d0010_e3_h3_p_rrf_r2",
    RESULTS / "d0010_e3_h3_p_rrf_r3",
]
H3_RUN_NAMES = [f"h3_pool_r{i}" for i in (1, 2, 3)]
DEV_RUN_NAME = "dev_pool"
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 66
# G-D：まとめた回答 − V2 の点推定の下限
G_D_MIN_DELTA = -0.010
# G0：journal の Iteration 66 の値と許容
G0_EXPECTED = {"n": 2683, "delta": -0.0125, "low": -0.0281, "high": 0.0029, "tol": 0.0005}
# G-T：生成の失敗・取り出せない率の上限
G_T_MAX_RATE = 0.01
# CRAG 式の得点の併記の下限（まとめた − V2）
SCORE_FLAG_DIFF = -0.01
EXIT_INCOMPLETE = 3
# g-prompt で比べる件数
G_PROMPT_SAMPLE = 30
ABSTAIN_FILE = fe.ABSTAIN


def write_json(path: Path, obj: Any) -> None:
    """JSON を整形して書く（親ディレクトリも作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """jsonl を読む（無ければ空）．"""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


# ── 入力：質問・候補・文書 ────────────────────────────────────────────────────


class Inputs:
    """質問（文・埋め込み・受信箱）・正解のメール・全受信箱の文書（題・本文・埋め込み）を分割ごとに引く．"""

    def __init__(self, split: str) -> None:
        """設定・データを読む（全受信箱の埋め込みを読むので数十秒かかる）．split は dev か h3（holdout3）．"""
        self.cfg = load_config(Path("config.yaml"))
        self.paths: DatasetPaths = dataset_paths(DATA_DIR, "enronqa")
        self.gold = read_gold(self.paths)
        if split == "dev":
            queries = load_query_set(self.cfg, self.paths, "dev")
            self.qids: list[str] = list(queries.qids)
            self.text: dict[str, str] = dict(zip(queries.qids, queries.texts, strict=True))
            self.emb: dict[str, F32Array] = dict(zip(queries.qids, queries.emb, strict=True))
        else:
            # holdout3 のクエリ埋め込みは分割ごとの置き場所（queries/holdout3/）にある
            h3 = question_inputs(self.cfg, self.paths, "holdout3")
            self.qids = list(h3)
            self.text = {q: v["question"] for q, v in h3.items()}
            self.emb = {q: v["emb"] for q, v in h3.items()}
        self.inbox: dict[str, Any] = {ib.name: ib for ib in load_inboxes(self.cfg, self.paths)}
        self.row_of: dict[str, dict[str, int]] = {
            name: {p: i for i, p in enumerate(ib.paths)} for name, ib in self.inbox.items()
        }

    def locate(self, doc_id: str) -> tuple[Any, int]:
        """文書 ID → （受信箱，行の番号）．"""
        name = doc_source(doc_id)
        return self.inbox[name], self.row_of[name][doc_id]

    def doc_out(self, doc_id: str) -> DocOut:
        """生成の要求に載せる文書（`inbox_context_eval.generation_items` と同じ題・本文．score は使われない）．"""
        ib, row = self.locate(doc_id)
        return DocOut(doc_id=doc_id, title=ib.titles[row], content=ib.texts[row], score=0.0)

    def ce_text(self, doc_id: str) -> str:
        """cross-encoder に渡す文（再ランクと同じ「題 + 改行 + 本文」）．"""
        ib, row = self.locate(doc_id)
        return f"{ib.titles[row]}\n{ib.texts[row]}".strip()

    def dense_score(self, qid: str, doc_id: str) -> float:
        """質問と文書の内積（ノードの密ベクトルの得点と同じ fp16 → float32 の埋め込み）．"""
        ib, row = self.locate(doc_id)
        return float(ib.emb[row] @ self.emb[qid])


def candidate_rows(split: str) -> list[tuple[str, list[dict[str, Any]]]]:
    """（実行の名前，候補の行）の一覧．dev は 1 実行，h3 は P-rrf の元の 3 回．"""
    if split == "dev":
        return [(DEV_RUN_NAME, list(read_results(DEV_RUN / "results.jsonl")))]
    return [
        (name, list(read_results(src / "results.jsonl")))
        for name, src in zip(H3_RUN_NAMES, H3_P_ORIGINAL, strict=True)
    ]


def usable(row: Mapping[str, Any]) -> bool:
    """まとめる元の候補が揃っている行（error が無く，候補が 1 つ以上）．"""
    return row.get("error") is None and bool(candidates_of_row(row))


# ── cross-encoder の得点（ce5 の入力と dev の Recall の比較） ──────────────────────


def score_jobs(split: str, inputs: Inputs) -> list[ScoreJob]:
    """質問ごとの採点の要求：全ての実行の全候補の文脈の文書の和（`ScoreJob.source` は "pool" で固定）．"""
    docs_of: dict[str, dict[str, None]] = {}
    for _, rows in candidate_rows(split):
        for row in rows:
            if usable(row):
                bag = docs_of.setdefault(row["qid"], {})
                for c in candidates_of_row(row):
                    bag.update(dict.fromkeys(c.context_doc_ids))
    return [
        ScoreJob(
            qid,
            "pool",
            inputs.text[qid],
            list(docs),
            [inputs.ce_text(d) for d in docs],
        )
        for qid, docs in docs_of.items()
    ]


def stage_ce_scores(split: str, urls: Sequence[str], limit: int | None) -> int:
    """cross-encoder（score-server）で採点して ce_scores_<split>.jsonl に追記する．未採点が残れば終了コード 3．"""
    inputs = Inputs(split)
    jobs = score_jobs(split, inputs)
    if limit is not None:
        jobs = jobs[:limit]
    cache = PLAN / f"ce_scores_{split}.jsonl"
    summary = run_score_jobs(jobs, urls, cache)
    summary["conditions"] = scorer_conditions(urls)
    write_json(PLAN / f"ce_scores_{split}_summary.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return EXIT_INCOMPLETE if summary["n_failed"] or summary["n_nonfinite"] else 0


def pooled_ids(
    rule: str,
    candidates: Sequence[PoolCandidate],
    qid: str,
    inputs: Inputs,
    ce_cache: Mapping[tuple[str, str], tuple[list[str], list[float]]],
) -> list[str]:
    """規則 rule のまとめた 5 通の文書 ID（順を含む）．"""
    if rule == "interleave":
        return pool_context(rule, candidates)
    docs = {d for c in candidates for d in c.context_doc_ids}
    if rule == "dense5":
        return pool_context(rule, candidates, {d: inputs.dense_score(qid, d) for d in docs})
    ids, scores = ce_cache[(qid, "pool")]
    return pool_context(rule, candidates, dict(zip(ids, scores, strict=True)))


# ── 段階：select-dev（G-X） ─────────────────────────────────────────────────


def stage_select_dev() -> int:
    """dev の 3 規則の Recall@5 と，持ち主の受信箱の文書が入る割合を出し，X を選んで dev_selection.json に書く．"""
    inputs = Inputs("dev")
    ce_cache = read_ce_cache(PLAN / "ce_scores_dev.jsonl")
    rows = {r["qid"]: r for r in read_results(DEV_RUN / "results.jsonl")}
    flags: dict[str, list[float]] = {r: [] for r in POOL_RULES}
    owner_flags: dict[str, list[float]] = {r: [] for r in POOL_RULES}
    owner_in_candidates = []
    ceiling = []
    top5_rrf = []
    for qid in inputs.qids:
        row = rows.get(qid)
        gold_path = inputs.gold[qid]["path"]
        owner = inputs.gold[qid]["inbox"]
        candidates = candidates_of_row(row) if row is not None and usable(row) else []
        in_candidates = any(c.source == owner for c in candidates)
        owner_in_candidates.append(float(in_candidates))
        ceiling.append(float(any(gold_path in c.context_doc_ids for c in candidates)))
        top5_rrf.append(
            float(any(c.source == owner and gold_path in c.context_doc_ids for c in candidates))
        )
        for rule in POOL_RULES:
            pooled = pooled_ids(rule, candidates, qid, inputs, ce_cache) if candidates else []
            flags[rule].append(float(gold_in_pool(pooled, gold_path)))
            owner_flags[rule].append(float(in_candidates and owner_doc_in_pool(pooled, owner)))
    n = len(inputs.qids)
    recall = {r: float(np.mean(v)) for r, v in flags.items()}
    owner_given = {
        r: float(np.sum(owner_flags[r]) / np.sum(owner_in_candidates)) for r in POOL_RULES
    }
    result = {
        "n_dev": n,
        "recall_at_5": recall,
        "owner_doc_in_pool_given_owner_in_candidates": owner_given,
        "owner_in_candidates_rate": float(np.mean(owner_in_candidates)),
        "gold_in_any_candidate_context_rate": float(np.mean(ceiling)),
        "gold_in_owner_candidate_context_rate": float(np.mean(top5_rrf)),
        "selection": select_pool_rule(recall),
        "n_ce_scored_questions": len(ce_cache),
    }
    result["chosen"] = result["selection"]["chosen"]
    write_json(DEV_SELECTION, result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── 段階：plan・generate・g-prompt・build ──────────────────────────────────────


def chosen_rule() -> str:
    """dev で選んだ X（dev_selection.json）．"""
    return str(json.loads(DEV_SELECTION.read_text("utf-8"))["chosen"])


def stage_plan(split: str) -> int:
    """まとめた 5 通と生成の入力の一覧（pool_plan.jsonl に split の行を追記．同じ split の行は置き換える）を書く．"""
    rule = chosen_rule()
    inputs = Inputs(split)
    ce_cache = read_ce_cache(PLAN / f"ce_scores_{split}.jsonl") if rule == "ce5" else {}
    next_index: dict[str, int] = {}
    seen: dict[tuple[str, tuple[str, ...]], int] = {}
    plan_rows: list[dict[str, Any]] = []
    for run, rows in candidate_rows(split):
        for row in rows:
            qid = row["qid"]
            if not usable(row):
                plan_rows.append({"split": split, "run": run, "qid": qid, "ids": [], "index": None})
                continue
            candidates = candidates_of_row(row)
            ids = pooled_ids(rule, candidates, qid, inputs, ce_cache)
            key = (qid, tuple(ids))
            if key not in seen:
                seen[key] = next_index.get(qid, 0)
                next_index[qid] = seen[key] + 1
            plan_rows.append(
                {"split": split, "run": run, "qid": qid, "ids": ids, "index": seen[key]}
            )
    kept = [r for r in read_jsonl(POOL_PLAN) if r["split"] != split]
    PLAN.mkdir(parents=True, exist_ok=True)
    POOL_PLAN.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept + plan_rows),
        encoding="utf-8",
    )
    n_inputs = len(seen)
    summary = {
        "split": split,
        "rule": rule,
        "n_rows": len(plan_rows),
        "n_rows_without_candidates": sum(r["index"] is None for r in plan_rows),
        "n_unique_generations": n_inputs,
        "pool_size": POOL_SIZE,
    }
    write_json(PLAN / f"plan_{split}.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


def generation_items(inputs_of: Mapping[str, Inputs]) -> list[GenItem]:
    """pool_plan.jsonl の重複のない入力を生成の入力（腕は "pool"．候補の番号は質問内の入力の通し番号）にする."""
    items: dict[str, GenItem] = {}
    for r in read_jsonl(POOL_PLAN):
        if r["index"] is None or r["split"] not in inputs_of:
            continue
        inputs = inputs_of[r["split"]]
        item = GenItem(
            "pool",
            r["qid"],
            int(r["index"]),
            inputs.text[r["qid"]],
            [inputs.doc_out(d) for d in r["ids"]],
        )
        items.setdefault(item.key, item)
    return list(items.values())


def stage_generate(urls: Sequence[str], splits: Sequence[str]) -> int:
    """未生成の入力を node の /v1/generate へ送る（gen_records.jsonl．済んだ件は飛ばす）．未生成が残れば終了コード 3．"""
    plan_splits = {r["split"] for r in read_jsonl(POOL_PLAN)}
    inputs_of = {s: Inputs(s) for s in splits if s in plan_splits}
    items = generation_items(inputs_of)
    summary = run_generation(items, urls, GEN_RECORDS)
    write_json(PLAN / "generate_summary.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return EXIT_INCOMPLETE if summary["n_missing"] else 0


def stage_g_prompt(urls: Sequence[str]) -> int:
    """文脈の再構成の確かめ（記述）：H3 の P-rrf r2 の先頭の候補を保存した文脈 5 通のまま生成し，保存した prompt_tokens と比べる．"""
    inputs = Inputs("h3")
    rows = [r for r in read_results(H3_P_ORIGINAL[1] / "results.jsonl") if usable(r)]
    items: list[GenItem] = []
    expected: dict[str, int] = {}
    for row in rows[:G_PROMPT_SAMPLE]:
        cand = (row["owner_answer"]["candidates"])[0]
        na = next(n for n in row["node_answers"] if n["source"] == cand["source"])
        item = GenItem(
            "gprompt",
            row["qid"],
            0,
            inputs.text[row["qid"]],
            [inputs.doc_out(d) for d in cand["context_doc_ids"]],
        )
        items.append(item)
        expected[item.key] = int(na["prompt_tokens"])
    path = PLAN / "g_prompt_records.jsonl"
    summary = run_generation(items, urls, path)
    records = read_gen_records(path)
    same = [
        records[k]["prompt_tokens"] == v
        for k, v in expected.items()
        if k in records and records[k]["error"] is None
    ]
    out = {
        **summary,
        "n_compared": len(same),
        "n_prompt_tokens_equal": int(sum(same)),
        "max_abs_diff": max(
            (
                abs(records[k]["prompt_tokens"] - v)
                for k, v in expected.items()
                if k in records and records[k]["error"] is None
            ),
            default=None,
        ),
    }
    write_json(PLAN / "g_prompt.json", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


def stage_build(split: str) -> int:
    """実行のディレクトリ（results.jsonl）を書く．生成の失敗・候補の無い問は，前者は空の最終回答（不正解），後者は error（除外）にする．"""
    inputs = Inputs(split)
    records = read_gen_records(GEN_RECORDS)
    plan_by_run: dict[str, list[dict[str, Any]]] = {}
    for r in read_jsonl(POOL_PLAN):
        if r["split"] == split:
            plan_by_run.setdefault(r["run"], []).append(r)
    rule = chosen_rule()
    summary: dict[str, Any] = {"rule": rule, "runs": {}}
    for run, plan_rows in plan_by_run.items():
        n_failed = n_no_answer_line = 0
        out_rows: list[dict[str, Any]] = []
        for p in plan_rows:
            qid = p["qid"]
            base = {
                "qid": qid,
                "bank": inputs.gold[qid]["inbox"],
                "gold": inputs.gold[qid]["gold_answer"],
                "routing": "p2p_context_pooling",
                "answer_mode": f"pool_{rule}",
                "pool_rule": rule,
            }
            if p["index"] is None:
                out_rows.append({**base, "error": "no_candidates", "pooled_doc_ids": []})
                continue
            rec = records.get(f"pool|{qid}|{p['index']}")
            if rec is None or rec["error"] is not None:
                n_failed += 1
                out_rows.append(
                    {
                        **base,
                        "error": None,
                        "generation_failed": True,
                        "pooled_doc_ids": p["ids"],
                        "final_answer": "",
                    }
                )
                continue
            answer = str(rec["answer"])
            no_line = prompts.extract_free_answer(answer) == answer.strip()
            n_no_answer_line += int(no_line)
            out_rows.append(
                {
                    **base,
                    "error": None,
                    "pooled_doc_ids": p["ids"],
                    "docs_sent_to_generator": len(p["ids"]),
                    "generated_by": rec["node"],
                    "answer": answer,
                    "prompt_tokens": rec["prompt_tokens"],
                    "output_tokens": rec["output_tokens"],
                    "final_answer": prompts.extract_free_answer(answer),
                }
            )
        run_dir = OUT / run
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "results.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out_rows), encoding="utf-8"
        )
        n_generated = sum(1 for r in out_rows if "final_answer" in r)
        summary["runs"][run] = {
            "n_rows": len(out_rows),
            "n_generated_rows": n_generated,
            "n_generation_failed": n_failed,
            "generation_failed_rate": n_failed / max(n_generated, 1),
            "n_no_answer_line": n_no_answer_line,
            "no_answer_line_rate": n_no_answer_line / max(n_generated, 1),
        }
    write_json(OUT / f"build_{split}.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


# ── 判定の部品 ───────────────────────────────────────────────────────────────


def outcome_map(run_dir: Path) -> dict[str, bool]:
    """実行の質問 ID → 正誤（成功し判定の付いた問．`rerun_variance.read_outcomes`）．"""
    outcomes, _ = rv.read_outcomes(run_dir)
    return outcomes


def counts_of(run_dir: Path) -> dict[str, int]:
    """実行の件数（成功・判定不能・失敗）．"""
    return rv.read_outcomes(run_dir)[1]


def vector(outcomes: Mapping[str, bool], qids: Sequence[str]) -> F64Array:
    """qids の順の正誤（0 / 1）．"""
    return np.array([float(outcomes[q]) for q in qids], dtype=np.float64)


# ── 段階：verdict-dev（G-D） ────────────────────────────────────────────────


def stage_verdict_dev() -> int:
    """G-D：dev の，まとめた回答 − V2（交差検証の外側）の対応ありの差．点推定 ≥ −0.010 なら H3 へ進む．"""
    pooled = outcome_map(OUT / DEV_RUN_NAME)
    # V2oof の judgements.jsonl は answer_overlap_lcs を持たず merge_judgements が読めないので，正誤（null は不正解）を直接読む
    v2 = {j["qid"]: bool(j["correct"]) for j in read_jsonl(DEV_V2 / "judgements.jsonl")}
    cstar = outcome_map(DEV_CSTAR)
    qids = sorted(set(pooled) & set(v2))
    diff = vector(pooled, qids) - vector(v2, qids)
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
    b = int(((vector(pooled, qids) == 1) & (vector(v2, qids) == 0)).sum())
    c = int(((vector(pooled, qids) == 0) & (vector(v2, qids) == 1)).sum())
    delta = float(diff.mean())
    both = sorted(set(qids) & set(cstar))
    versus_c = vector(pooled, both) - vector(cstar, both)
    c_low, c_high = paired_bootstrap_ci(versus_c, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
    result = {
        "rule": chosen_rule(),
        "n_questions_paired": len(qids),
        "acc_pooled": float(vector(pooled, qids).mean()),
        "acc_V2_oof": float(vector(v2, qids).mean()),
        "delta_D": delta,
        "bootstrap_ci95_question_only": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "paired": True},
        "mcnemar": {"b_only_pooled": b, "c_only_V2": c, "p": mcnemar_exact(b, c)},
        "min_delta": G_D_MIN_DELTA,
        "G_D_passed": bool(delta >= G_D_MIN_DELTA),
        "counts_pooled": counts_of(OUT / DEV_RUN_NAME),
        "descriptive_vs_central_rb": {
            "n": len(both),
            "acc_C_star": float(vector(cstar, both).mean()),
            "delta": float(versus_c.mean()),
            "ci95_question_only": [c_low, c_high],
        },
        "decision": "proceed_to_H3" if delta >= G_D_MIN_DELTA else "rejected_dev",
    }
    write_json(OUT / "g_d.json", result)
    if not result["G_D_passed"]:
        write_json(
            OUT / "verdict.json",
            {
                "hypothesis": "H-PC（Iteration 66．dev のゲート）",
                "verdict": "rejected_dev",
                "reason": f"G-D 不通過（Δ_D = {delta:+.4f} < {G_D_MIN_DELTA}）．H3 は流さない．",
                "G_D": result,
            },
        )
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── 段階：g0・verdict-h3 ────────────────────────────────────────────────────


def inbox_of_qid() -> dict[str, str]:
    """問の受信箱（束ねた bootstrap の記述用）．"""
    gold = read_gold(dataset_paths(DATA_DIR, "enronqa"))
    return {q: g["inbox"] for q, g in gold.items()}


def stage_g0() -> int:
    """G0：H3 の P-rrf の V2（3 回）対 C*（3 回）の Δ_Q と区間（E3 の既定の種）が journal の値を ±0.0005 で再現するか．また r1 の元の実行の確かめ．"""
    main = rv.evaluate(
        {"P": [e3.derived_dir(d, "V2") for d in e3.P_RUNS["rrf"]], "C": e3.C_STAR_RUNS},
        inbox_of_qid(),
    )
    ci = main["bootstrap_two_stage"]["ci95"]
    g = G0_EXPECTED
    checks = {
        "n": main["n_questions"] == g["n"],
        "delta": abs(main["delta"] - g["delta"]) <= g["tol"],
        "low": abs(ci[0] - g["low"]) <= g["tol"],
        "high": abs(ci[1] - g["high"]) <= g["tol"],
    }
    r1_alias = e3.REJUDGE / "e3rj_p_rrf_r1" / "results.jsonl"
    r1_target = H3_P_ORIGINAL[0] / "results.jsonl"
    result = {
        "n_questions": main["n_questions"],
        "delta": main["delta"],
        "bootstrap_two_stage_ci95": ci,
        "analytic_ci95": main["analytic"]["ci95"],
        "expected": g,
        "checks": checks,
        "G0_passed": all(checks.values()),
        "r1_original_run": {
            "alias_points_to": str(r1_alias.resolve()),
            "assumed_original": str(r1_target.resolve()),
            "confirmed": r1_alias.resolve() == r1_target.resolve(),
        },
    }
    write_json(OUT / "g0.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


def recall_of_central(run_dir: Path, qids: Sequence[str], gold: Mapping[str, Any]) -> float:
    """中央 C* の 5 通（top_doc_ids）に正解のメールが入る割合（qids を分母）．"""
    rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
    return float(
        np.mean([gold_in_pool(rows[q].get("top_doc_ids", []), gold[q]["path"]) for q in qids])
    )


def pooled_diagnostics(qids: Sequence[str]) -> dict[str, Any]:
    """まとめた 5 通の Recall@5・持ち主の文書の入る割合（持ち主が候補にいる問）・C* の Recall@5．3 回の平均と各回."""
    gold = read_gold(dataset_paths(DATA_DIR, "enronqa"))
    per_run = []
    for name, src in zip(H3_RUN_NAMES, H3_P_ORIGINAL, strict=True):
        rows = {r["qid"]: r for r in read_results(OUT / name / "results.jsonl")}
        cand_rows = {r["qid"]: r for r in read_results(src / "results.jsonl")}
        recall: list[float] = []
        owner_hits: list[float] = []
        owner_in_candidates = 0
        for q in qids:
            pooled = rows[q]["pooled_doc_ids"]
            recall.append(float(gold_in_pool(pooled, gold[q]["path"])))
            sources = {c.source for c in candidates_of_row(cand_rows[q])}
            if gold[q]["inbox"] in sources:
                owner_in_candidates += 1
                owner_hits.append(float(owner_doc_in_pool(pooled, gold[q]["inbox"])))
        per_run.append(
            {
                "run": name,
                "recall_at_5_pooled": float(np.mean(recall)),
                "owner_in_candidates": owner_in_candidates,
                "owner_doc_in_pool_given_owner_in_candidates": float(np.mean(owner_hits)),
            }
        )
    return {
        "per_run": per_run,
        "recall_at_5_pooled_mean": float(np.mean([r["recall_at_5_pooled"] for r in per_run])),
        "owner_doc_in_pool_mean": float(
            np.mean([r["owner_doc_in_pool_given_owner_in_candidates"] for r in per_run])
        ),
        "recall_at_5_C_star": {c.name: recall_of_central(c, qids, gold) for c in e3.C_STAR_RUNS},
    }


def pooled_decomposition(qids: Sequence[str]) -> dict[str, Any]:
    """まとめた P2P の流れに依らない分解 (a)(b)(c)（E2 の定義）．根拠の受信箱は，まとめた 5 通の並べ替えの 1 位の文書の受信箱（代わりの量）．"""
    central = {q: float(np.mean([outcome_map(c)[q] for c in e3.C_STAR_RUNS])) for q in qids}
    per_run = []
    for name, src in zip(H3_RUN_NAMES, H3_P_ORIGINAL, strict=True):
        rows = {r["qid"]: r for r in read_results(OUT / name / "results.jsonl")}
        cand_rows = {r["qid"]: r for r in read_results(src / "results.jsonl")}
        outcomes = outcome_map(OUT / name)
        records = [
            e2.FlowRecord(
                q,
                str(rows[q]["bank"]),
                bool(outcomes[q]),
                tuple(c.source for c in candidates_of_row(cand_rows[q])),
                doc_source(rows[q]["pooled_doc_ids"][0]) if rows[q]["pooled_doc_ids"] else None,
            )
            for q in qids
        ]
        per_run.append(e2.decompose(records, central))
    return {
        "per_run": per_run,
        "mean_total_difference": float(np.mean([d["total"]["difference"] for d in per_run])),
        "mean_contribution": {
            s: float(np.mean([d[s]["contribution_to_diff"] for d in per_run]))
            for s in e2.SEGMENT_NAMES
        },
    }


def pooled_exposure() -> dict[str, Any]:
    """露出（運用ルール 18）：質問者へ渡る重複なしの文書（15 通の和．元の P-rrf と同じ）・まとめた 5 通の和・生成の GPU の PC を受け手に含めた E_pair_total・E_any_total."""
    total = a4.total_docs_of(RESULTS / "d0009_a3_p1")
    out: dict[str, Any] = {"total_docs": total, "runs": {}}
    for name, src in zip(H3_RUN_NAMES, H3_P_ORIGINAL, strict=True):
        pool_rows = {r["qid"]: r for r in read_results(OUT / name / "results.jsonl")}
        cand_rows = [r for r in read_results(src / "results.jsonl") if r.get("error") is None]
        requester: set[str] = set()
        for r in cand_rows:
            requester |= a4.candidate_doc_ids(r)
        pooled_union: set[str] = set()
        by_gpu: dict[str, set[str]] = {}
        for r in pool_rows.values():
            if r.get("error") is not None:
                continue
            pooled_union |= set(r["pooled_doc_ids"])
            if r.get("generated_by"):
                by_gpu.setdefault(str(r["generated_by"]), set()).update(r["pooled_doc_ids"])
        # 元の P-rrf（委託あり）の同じ数え方（d0009 A4）
        reference: dict[str, set[str]] = {}
        for r in cand_rows:
            for recipient, docs in a4.recipient_docs_of_row(r).items():
                reference.setdefault(recipient, set()).update(docs)
        everyone = [requester, *by_gpu.values()]
        union_all = set().union(*everyone)
        ref_union = set().union(*reference.values()) if reference else set()
        out["runs"][name] = {
            "E_any_requester_15": len(requester) / total,
            "E_any_pooled_union_5": len(pooled_union) / total,
            "E_any_total_pooled": len(union_all) / total,
            "E_pair_total_pooled": sum(len(s) for s in everyone) / total,
            "E_any_total_P_rrf_V2": len(ref_union) / total,
            "E_pair_total_P_rrf_V2": sum(len(s) for s in reference.values()) / total,
            "n_generator_pcs": len(by_gpu),
        }
    return out


def crag_scores(qids: Sequence[str]) -> dict[str, Any] | None:
    """CRAG 式の得点（λ = 1）：まとめた P2P（3 回）・P-rrf の V2・C* の差（2 段の bootstrap．記述）．まとめた実行の棄権の判定（labels/）が無ければ None."""
    if not all((LABELS / n / ABSTAIN_FILE).exists() for n in H3_RUN_NAMES):
        return None
    pool_t = [
        b1.unjudged_as_incorrect(fe.build_central_table(OUT / n, LABELS, qids))
        for n in H3_RUN_NAMES
    ]
    v2_t = [
        b1.unjudged_as_incorrect(b1.v2_table(d, e3.derived_dir(d, "V2"), e3.LABELS, qids))
        for d in e3.P_RUNS["rrf"]
    ]
    c_t = [
        b1.unjudged_as_incorrect(fe.build_central_table(d, e3.LABELS, qids)) for d in e3.C_STAR_RUNS
    ]

    def per_question(tables: Sequence[F64Array]) -> F64Array:
        """実行 × 問 の得点（λ = 1）．"""
        return np.stack([b1.score_stat(t, 1.0).num for t in tables])

    y_pool, y_v2, y_c = per_question(pool_t), per_question(v2_t), per_question(c_t)
    out: dict[str, Any] = {
        "lambda": 1.0,
        "pooled": b1.mean_composition([b1.composition(t) for t in pool_t]),
        "P_V2": b1.mean_composition([b1.composition(t) for t in v2_t]),
        "C_star": b1.mean_composition([b1.composition(t) for t in c_t]),
    }
    for name, other in (("pooled_minus_P_V2", y_v2), ("pooled_minus_C_star", y_c)):
        low, high = rv.two_stage_bootstrap(y_pool, other, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
        out[name] = {
            "diff": float(y_pool.mean() - other.mean()),
            "bootstrap_two_stage_ci95": [low, high],
        }
    return out


def stage_verdict_h3() -> int:
    """H3 の主（まとめた − C*）・副（まとめた − P-rrf の V2）・分解・露出・CRAG 式の得点・採否を計算して書く．"""
    inbox = inbox_of_qid()
    pool_dirs = [OUT / n for n in H3_RUN_NAMES]
    v2_dirs = [e3.derived_dir(d, "V2") for d in e3.P_RUNS["rrf"]]
    main = rv.evaluate(
        {"P": pool_dirs, "C": e3.C_STAR_RUNS}, inbox, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED
    )
    qids, y, _ = rv.build_matrices({"P": pool_dirs, "C": e3.C_STAR_RUNS})
    majority = e3.majority_mcnemar(y["P"], y["C"])
    decision = e3.decide(main, majority)
    sec = rv.evaluate({"P": pool_dirs, "C": v2_dirs}, inbox, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
    qids_v2, y_v2, _ = rv.build_matrices({"P": pool_dirs, "C": v2_dirs})
    majority_v2 = e3.majority_mcnemar(y_v2["P"], y_v2["C"])
    counts = {n: counts_of(OUT / n) for n in H3_RUN_NAMES}
    boot_main, ana_main = main["bootstrap_two_stage"]["ci95"], main["analytic"]["ci95"]
    boot_sec, ana_sec = sec["bootstrap_two_stage"]["ci95"], sec["analytic"]["ci95"]
    adopt_i = decision["non_inferiority"]["verdict"] == rv.VERDICT_NON_INFERIOR
    adopt_ii = boot_sec[0] > 0
    reject = (not adopt_i) and (not adopt_ii) and boot_sec[1] < 0
    scores = crag_scores(qids)
    verdict = "adopted" if (adopt_i or adopt_ii) else ("rejected" if reject else "undecided")
    result: dict[str, Any] = {
        "rule": chosen_rule(),
        "n_questions_main": len(qids),
        "main_pooled_vs_C_star": {
            "delta_pool": main["delta"],
            "bootstrap_two_stage_ci95": boot_main,
            "analytic_ci95": ana_main,
            "accuracy_by_run": main["accuracy_by_run"],
            "decision": decision,
            "majority_mcnemar": majority,
            "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED},
            "H_V1_same_config": main["H_V1"],
        },
        "secondary_pooled_vs_P_rrf_V2": {
            "n_questions": len(qids_v2),
            "delta": sec["delta"],
            "bootstrap_two_stage_ci95": boot_sec,
            "analytic_ci95": ana_sec,
            "accuracy_by_run": sec["accuracy_by_run"],
            "majority_mcnemar_pooled_vs_V2": majority_v2,
        },
        "decomposition_pooled": pooled_decomposition(qids),
        "diagnostics": pooled_diagnostics(qids),
        "exposure": pooled_exposure(),
        "crag_score": scores,
        "counts": counts,
        "gate_T_rates": json.loads((OUT / "build_h3.json").read_text("utf-8"))["runs"],
        "adoption": {
            "i_non_inferior_vs_C_star": adopt_i,
            "i_bootstrap_low_above_minus_0.02": bool(boot_main[0] > -0.02),
            "ii_secondary_low_above_0": bool(adopt_ii),
            "rejected_secondary_high_below_0": bool(boot_sec[1] < 0),
            "verdict": verdict,
            "crag_flag_pooled_minus_V2_below_minus_0.01": bool(
                scores is not None and scores["pooled_minus_P_V2"]["diff"] < SCORE_FLAG_DIFF
            ),
            "note": "採用でも config.yaml の既定・主構成は変えない（人間の判断）．オフラインの再生（運用ルール 11）",
        },
    }
    write_json(OUT / "h3_pool.json", result)
    write_json(
        OUT / "verdict.json",
        {
            "hypothesis": "H-PC2/H-PC3（Iteration 66）",
            "verdict": verdict,
            "delta_pool": main["delta"],
            "bootstrap_ci95": boot_main,
            "analytic_ci95": ana_main,
            "decision": decision,
            "secondary_delta": sec["delta"],
            "secondary_bootstrap_ci95": boot_sec,
            "rule": chosen_rule(),
        },
    )
    (OUT / "analysis_report.md").write_text(build_report(result), encoding="utf-8")
    print(json.dumps(json.loads((OUT / "verdict.json").read_text("utf-8")), indent=1))
    return 0


def build_report(result: Mapping[str, Any]) -> str:
    """主の数値を Markdown にする（解釈は書かない）．"""
    sel = json.loads(DEV_SELECTION.read_text("utf-8"))
    g_d = json.loads((OUT / "g_d.json").read_text("utf-8"))
    g0 = json.loads((OUT / "g0.json").read_text("utf-8")) if (OUT / "g0.json").exists() else None
    main, sec = result["main_pooled_vs_C_star"], result["secondary_pooled_vs_P_rrf_V2"]
    lines = [
        "# Iteration 66：候補の受信箱の文脈をまとめて 1 回で答える P2P（p2p.context_pooling）",
        "",
        "オフラインの再生（運用ルール 11）．`answer.aggregate` の実機の経路には載せていない．",
        "",
        f"- X（dev で選んだ規則）：{sel['chosen']}．dev の Recall@5：{json.dumps(sel['recall_at_5'])}",
        f"- G-D：Δ_D = {g_d['delta_D']:+.4f}（n = {g_d['n_questions_paired']}）→ {g_d['decision']}",
        f"- G0：{json.dumps(g0['checks']) if g0 else '未実行'}",
        f"- 主：Δ_pool = {main['delta_pool']:+.4f}．2 段の bootstrap {[round(v, 4) for v in main['bootstrap_two_stage_ci95']]}"
        f"，解析的 {[round(v, 4) for v in main['analytic_ci95']]}．n = {result['n_questions_main']}",
        f"- 判定：{json.dumps(main['decision'], ensure_ascii=False)}",
        f"- 3 回の多数決の McNemar（まとめた vs C*）：{json.dumps(main['majority_mcnemar'])}",
        f"- 副：まとめた − P-rrf V2 = {sec['delta']:+.4f}．2 段の bootstrap {[round(v, 4) for v in sec['bootstrap_two_stage_ci95']]}",
        f"- 採否：{json.dumps(result['adoption'], ensure_ascii=False)}",
        "",
        "## 詳細",
        "",
        f"```\n{json.dumps({k: result[k] for k in ('decomposition_pooled', 'diagnostics', 'exposure', 'crag_score', 'counts', 'gate_T_rates')}, indent=1, ensure_ascii=False)}\n```",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    """段階（上のモジュールの説明）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "stage",
        choices=[
            "ce-scores",
            "select-dev",
            "plan",
            "g-prompt",
            "generate",
            "build",
            "verdict-dev",
            "g0",
            "verdict-h3",
        ],
    )
    parser.add_argument("--split", choices=["dev", "h3"])
    parser.add_argument("--scorer-url", action="append", default=[])
    parser.add_argument("--node-url", action="append", default=[])
    parser.add_argument(
        "--limit", type=int, default=None, help="ce-scores の先頭の件数（確かめ用）"
    )
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.stage == "ce-scores":
        return stage_ce_scores(args.split, args.scorer_url, args.limit)
    if args.stage == "select-dev":
        return stage_select_dev()
    if args.stage == "plan":
        return stage_plan(args.split)
    if args.stage == "g-prompt":
        return stage_g_prompt(args.node_url)
    if args.stage == "generate":
        return stage_generate(args.node_url, [args.split] if args.split else ["dev", "h3"])
    if args.stage == "build":
        return stage_build(args.split)
    if args.stage == "verdict-dev":
        return stage_verdict_dev()
    if args.stage == "g0":
        return stage_g0()
    return stage_verdict_h3()


if __name__ == "__main__":
    sys.exit(main())
