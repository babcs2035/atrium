"""Iteration 73 手順 A（0-2 (a)）：dev の採点の混在の再現を数える（CPU のみ．採点はしない）．

使い方（リポジトリの直下）:
    uv run python scripts/judge_provenance/dev_mix_check.py     # results/judge_provenance/repro.json を書く

A1（写しの割合）・A2（同じ入力の厳しさ）・A3（混在のままの差 Δ_mixed と近似 Δ_adj）を数え，事前登録の再現の規則 R-1〜R-3
（.claude/research/journal.md の Iteration 73）で判定する．規則の閾値は結果を見て変えない．
統計は既存の atrium.analysis.mcnemar_exact・atrium.verdict.paired_bootstrap_ci を使う．
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium.analysis import mcnemar_exact, read_results
from atrium.arrays import F64Array
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "p2p_choice_selector"))
import choice_eval as ce  # noqa: E402  固定の V2 の読み込みと候補の特徴量の読み込み

RESULTS = Path("results")
RAW = Path("artifacts/enronqa/judge_raw")
OUT = RESULTS / "judge_provenance" / "repro.json"
MODEL_SUFFIX = "qwen3_8b.progress.jsonl"
NEW_DEV = RESULTS / "p2p_rt_dev_p_rrf"
OLD_DEV = RESULTS / "d0009_b3s_dev"
CSTAR_DEV = RESULTS / "d0010_e3_dev_rb"
# rt_post.sh が --share-progress に渡した進捗（glob は展開した順）
SHARE_NAMES = [
    "e3rj_p_rrf_r1",
    "d0010_e3_h3_p_rrf_r2",
    "d0010_e3_h3_p_rrf_r3",
    "p2p_sd_h3_p_r1",
    "p2p_sd_h3_p_r2",
    "p2p_sd_h3_p_r3",
    "d0009_b3s_dev",
]
SEED = 73
BOOTSTRAP_SAMPLES = 10_000
EXTERNAL_DELTA_MIXED = -0.0553
# 再現の規則（事前登録）
R1_COPY_RANGE = (0.64, 0.74)
R1_OUTPUT_MATCH_MIN = 0.99
R2_N_RANGE = (834, 1018)
R2_P_MAX = 0.01
R2_EFFECT_RANGE = (0.03, 0.08)
R3_DELTA_TOL = 0.0010
R3_ADJ_GAIN_MIN = 0.020
R3_ADJ_FLOOR = -0.035


def read_progress(name: str) -> dict[str, dict[str, Any]]:
    """進捗のファイル（key → 行）を読む．"""
    path = RAW / f"{name}.{MODEL_SUFFIX}"
    rows: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            rows[j["key"]] = j
    return rows


def resolve_candidate_rows(
    run_dir: Path, progress: Mapping[str, Mapping[str, Any]]
) -> dict[tuple[str, int], str | None]:
    """候補 (qid, i) → 進捗の key．key が無ければ同じ回答の文字列の最終回答の key（qid），次に qid#j（j < i）．引けなければ None．"""
    out: dict[tuple[str, int], str | None] = {}
    for row in read_results(run_dir / "results.jsonl"):
        if row.get("error"):
            continue
        qid = row["qid"]
        answers = [
            str(c.get("answer", ""))
            for c in (row.get("owner_answer") or {}).get("candidates") or []
        ]
        for i, answer in enumerate(answers):
            key = f"{qid}#{i}"
            found: str | None = key if key in progress else None
            if found is None and qid in progress and str(row.get("final_answer", "")) == answer:
                found = qid
            if found is None:
                found = next(
                    (
                        f"{qid}#{j}"
                        for j in range(i)
                        if answers[j] == answer and f"{qid}#{j}" in progress
                    ),
                    None,
                )
            out[(qid, i)] = found
    return out


def answer_by_key(run_dir: Path) -> dict[str, tuple[str, str]]:
    """実行の採点の key → (qid, 回答の文字列)（最終回答は qid，候補は qid#i．judge_items と同じ key）．"""
    out: dict[str, tuple[str, str]] = {}
    for row in read_results(run_dir / "results.jsonl"):
        if row.get("error"):
            continue
        qid = row["qid"]
        if "final_answer" in row:
            out[qid] = (qid, str(row["final_answer"]))
        for i, c in enumerate((row.get("owner_answer") or {}).get("candidates") or []):
            out[f"{qid}#{i}"] = (qid, str(c.get("answer", "")))
    return out


def stage_a1(
    progress: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[tuple[str, int], str | None], set[str]]:
    """A1：写しの割合（行の単位・一意の入力の単位・候補の単位）と写しの元の内訳，output の一致率．"""
    shares: dict[str, dict[str, dict[str, Any]]] = {}
    for name in SHARE_NAMES:
        shares[name] = {j["prompt_sha256"]: j for j in read_progress(name).values()}
    copied: dict[str, tuple[list[str], bool]] = {}
    for key, row in progress.items():
        sources = [n for n in SHARE_NAMES if row["prompt_sha256"] in shares[n]]
        if sources:
            same = shares[sources[0]][row["prompt_sha256"]]["output"] == row["output"]
            copied[key] = (sources, same)
    breakdown = Counter(s[0][0] for s in copied.values())
    all_sources = Counter(n for s, _ in copied.values() for n in s)
    resolved = resolve_candidate_rows(NEW_DEV, progress)
    n_cand = len(resolved)
    unresolved = [k for k, v in resolved.items() if v is None]
    cand_copied = [k for k, v in resolved.items() if v is not None and v in copied]
    cand_copy_by_source = Counter(copied[resolved[k] or ""][0][0] for k in cand_copied)
    out_match = sum(copied[resolved[k] or ""][1] for k in cand_copied)
    old_mtime = (RAW / f"d0009_b3s_dev.{MODEL_SUFFIX}").stat().st_mtime
    new_mtime = (RAW / f"p2p_rt_dev_p_rrf.{MODEL_SUFFIX}").stat().st_mtime
    result = {
        "n_progress_rows": len(progress),
        "n_rows_copied": len(copied),
        "row_copy_fraction": len(copied) / len(progress),
        "row_copy_first_source": dict(breakdown),
        "row_copy_any_source": dict(all_sources),
        "row_output_match": sum(s for _, s in copied.values()) / max(len(copied), 1),
        "n_candidates": n_cand,
        "n_candidates_unresolved": len(unresolved),
        "n_candidates_copied": len(cand_copied),
        "candidate_copy_fraction_of_all": len(cand_copied) / n_cand,
        "candidate_copy_fraction_of_resolved": len(cand_copied) / (n_cand - len(unresolved)),
        "candidate_copy_first_source": dict(cand_copy_by_source),
        "candidate_output_match": out_match / max(len(cand_copied), 1),
        "d0009_b3s_dev_progress_mtime": old_mtime,
        "p2p_rt_dev_p_rrf_progress_mtime": new_mtime,
        "share_progress_older_than_target": old_mtime < new_mtime,
    }
    return result, resolved, set(copied)


def stage_a2() -> tuple[dict[str, Any], int, int]:
    """A2：同じ入力（SHA-256 が同じ）の b3s（11 月）と rb（12 月）の組．b・c・McNemar．(質問, 回答) の一致でも数える．"""
    old = read_progress("d0009_b3s_dev")
    new = read_progress("d0010_e3_dev_rb")
    old_by_sha = {r["prompt_sha256"]: r["correct"] is True for r in old.values()}
    new_by_sha = {r["prompt_sha256"]: r["correct"] is True for r in new.values()}
    pairs = sorted(old_by_sha.keys() & new_by_sha.keys())
    b = sum(old_by_sha[s] and not new_by_sha[s] for s in pairs)
    c = sum(new_by_sha[s] and not old_by_sha[s] for s in pairs)
    both_ok = sum(old_by_sha[s] and new_by_sha[s] for s in pairs)
    both_ng = len(pairs) - b - c - both_ok
    # (質問, 回答) の一致：key → (qid, answer) を結果から引き，同じ組どうしの対にする
    old_ans, new_ans = answer_by_key(OLD_DEV), answer_by_key(CSTAR_DEV)
    old_sig = {old_ans[k]: r["correct"] is True for k, r in old.items() if k in old_ans}
    new_sig = {new_ans[k]: r["correct"] is True for k, r in new.items() if k in new_ans}
    sig_pairs = old_sig.keys() & new_sig.keys()
    sb = sum(old_sig[s] and not new_sig[s] for s in sig_pairs)
    sc = sum(new_sig[s] and not old_sig[s] for s in sig_pairs)
    n_b3s_correct = b + both_ok
    n_b3s_wrong = c + both_ng
    result = {
        "n_pairs": len(pairs),
        "b_old_only_correct": b,
        "c_new_only_correct": c,
        "both_correct": both_ok,
        "both_wrong": both_ng,
        "effect_c_minus_b_over_n": (c - b) / len(pairs),
        "mcnemar_exact_p": mcnemar_exact(b, c),
        "signature_pairs_n": len(sig_pairs),
        "signature_pairs_b": sb,
        "signature_pairs_c": sc,
        "signature_matches_sha": len(sig_pairs) == len(pairs) and (sb, sc) == (b, c),
        "n_old_correct_in_pairs": n_b3s_correct,
        "n_old_wrong_in_pairs": n_b3s_wrong,
    }
    return result, n_b3s_correct, n_b3s_wrong


def stage_a3(
    progress: Mapping[str, Mapping[str, Any]],
    resolved: Mapping[tuple[str, int], str | None],
    copied_keys: set[str],
    a2: Mapping[str, Any],
) -> dict[str, Any]:
    """A3：固定の V2 の選択の正答率 − C* の正答率（Δ_mixed）と，写しの補正の期待値（Δ_adj）．"""
    dev = ce.load_run_questions(NEW_DEV)
    chosen = ase.choose_for("V2", dev, ce.load_v2_selector())
    outcomes = ase.outcomes_of(dev, chosen)
    cstar = {
        json.loads(line)["qid"]: json.loads(line)["correct"] is True
        for line in (CSTAR_DEV / "judgements.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    y_cstar: F64Array = np.asarray([cstar.get(q.qid, False) for q in dev], dtype=np.float64)
    y_mixed: F64Array = np.asarray([o.correct for o in outcomes], dtype=np.float64)
    p_flip_up = a2["c_new_only_correct"] / a2["n_old_wrong_in_pairs"]
    p_flip_down = a2["b_old_only_correct"] / a2["n_old_correct_in_pairs"]
    y_adj = y_mixed.copy()
    n_chosen_copy = 0
    for k, o in enumerate(outcomes):
        if o.chosen_index is None:
            continue
        key = resolved.get((o.qid, o.chosen_index))
        if key is None or key not in copied_keys:
            continue
        n_chosen_copy += 1
        y_adj[k] = 1.0 - p_flip_down if o.correct else p_flip_up
    d_mixed, d_adj = y_mixed - y_cstar, y_adj - y_cstar
    return {
        "n": len(dev),
        "accuracy_v2_mixed": float(y_mixed.mean()),
        "n_correct_v2_mixed": int(y_mixed.sum()),
        "accuracy_cstar": float(y_cstar.mean()),
        "n_correct_cstar": int(y_cstar.sum()),
        "delta_mixed": float(d_mixed.mean()),
        "delta_mixed_ci95": list(paired_bootstrap_ci(d_mixed, BOOTSTRAP_SAMPLES, SEED)),
        "n_v2_chosen_candidates_copied": n_chosen_copy,
        "p_flip_up_wrong_to_correct": p_flip_up,
        "p_flip_down_correct_to_wrong": p_flip_down,
        "accuracy_v2_adjusted": float(y_adj.mean()),
        "delta_adj": float(d_adj.mean()),
        "delta_adj_ci95": list(paired_bootstrap_ci(d_adj, BOOTSTRAP_SAMPLES, SEED)),
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
    }


def judge_rules(
    a1: Mapping[str, Any], a2: Mapping[str, Any], a3: Mapping[str, Any]
) -> dict[str, Any]:
    """事前登録の R-1〜R-3（閾値は journal の Iteration 73 のとおり）．"""
    frac = a1["candidate_copy_fraction_of_all"]
    r1 = bool(
        R1_COPY_RANGE[0] <= frac <= R1_COPY_RANGE[1]
        and a1["candidate_output_match"] >= R1_OUTPUT_MATCH_MIN
    )
    effect = a2["effect_c_minus_b_over_n"]
    r2 = bool(
        R2_N_RANGE[0] <= a2["n_pairs"] <= R2_N_RANGE[1]
        and a2["c_new_only_correct"] > a2["b_old_only_correct"]
        and a2["mcnemar_exact_p"] < R2_P_MAX
        and R2_EFFECT_RANGE[0] <= effect <= R2_EFFECT_RANGE[1]
    )
    gain = a3["delta_adj"] - a3["delta_mixed"]
    r3 = bool(
        abs(a3["delta_mixed"] - EXTERNAL_DELTA_MIXED) <= R3_DELTA_TOL
        and gain >= R3_ADJ_GAIN_MIN
        and a3["delta_adj"] >= R3_ADJ_FLOOR
    )
    return {
        "R-1": {
            "passed": r1,
            "candidate_copy_fraction_of_all": frac,
            "candidate_output_match": a1["candidate_output_match"],
        },
        "R-2": {
            "passed": r2,
            "n": a2["n_pairs"],
            "b": a2["b_old_only_correct"],
            "c": a2["c_new_only_correct"],
            "p": a2["mcnemar_exact_p"],
            "effect": effect,
        },
        "R-3": {
            "passed": r3,
            "delta_mixed": a3["delta_mixed"],
            "delta_adj": a3["delta_adj"],
            "delta_adj_minus_mixed": gain,
        },
        "reproduced": bool(r1 and r2 and r3),
    }


def main() -> int:
    """A1〜A3 を数えて repro.json を書き，再現の判定を表示する．"""
    progress = read_progress("p2p_rt_dev_p_rrf")
    a1, resolved, copied_keys = stage_a1(progress)
    a2, _, _ = stage_a2()
    a3 = stage_a3(progress, resolved, copied_keys, a2)
    verdict = judge_rules(a1, a2, a3)
    doc = {"A1": a1, "A2": a2, "A3": a3, "rules": verdict}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 0 if verdict["reproduced"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
