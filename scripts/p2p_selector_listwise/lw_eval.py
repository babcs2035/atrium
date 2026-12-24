"""Iteration 71（p2p.answer_selector_listwise_feature）：最終回答の選択器に一覧の検証の選好 lw を足した V2L の評価（CPU のみ）．

使い方（リポジトリの直下．運用ルール 8・14．GPU は使わない．GPU の呼び出しは lw_post.sh が流す）:
    uv run python scripts/p2p_selector_listwise/lw_eval.py smoke       # G-SM（dev の先頭 100 問の試運転．lw と正誤の関係は見ない）
    uv run python scripts/p2p_selector_listwise/lw_eval.py g0          # G0（V2c の外側 2,205/2,948・固定の V2 の P-rrf の 3 回の選択が既存の derived と一致）
    uv run python scripts/p2p_selector_listwise/lw_eval.py describe    # G-L（dev の記述．V2L の全 dev の係数と answer_verifier_selector_v2l.json）
    uv run python scripts/p2p_selector_listwise/lw_eval.py gate-dev    # G-D（g_d.json）
    # ここで G-D の結果を commit・push してから（事前登録．それまで H3 の一覧の検証と当てはめは行わない）
    uv run python scripts/p2p_selector_listwise/lw_eval.py h3-offline  # 主・副・Δ_V2L・DiD・運用ルール 18（G-D を通ったときだけ）
    uv run python scripts/p2p_selector_listwise/lw_eval.py verdict     # verdict.json・analysis_report.md
出力は results/p2p_selector_listwise/ の下だけ．`answer_verifier_selector.json`・既存の run・E3 の派生の実行は書き換えない．
統計・派生の実行・分解・CRAG 式の得点は Iteration 69 の scripts/p2p_choice_selector/choice_eval.py（出力先・種・実行の読み込みだけ差し替える）と
Iteration 70 の scripts/p2p_selector_retrain/rt_eval.py の実装を使う．
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_listwise as aw
from atrium import answer_select_eval as ase
from atrium.analysis import read_results
from atrium.answer_verify import OVERFLOW_ERROR
from atrium.select_eval import segment_table
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "p2p_selector_retrain"))
import rt_eval as rt  # noqa: E402  Iteration 70 の評価（dev の読み込み・G-D の形）

ce = rt.ce  # Iteration 69 の評価（統計・派生・分解・CRAG 式の得点）

RESULTS = Path("results")
OUT = RESULTS / "p2p_selector_listwise"
NEW_DEV = rt.NEW_DEV
DEV_LW = OUT / "dev" / aw.LISTWISE_FEATURES
H3_LW_DIR = OUT / "h3"
V2L_SELECTOR = OUT / "answer_verifier_selector_v2l.json"
V2C_SELECTOR = rt.V2C_SELECTOR
SEED = 71
BOOTSTRAP_SAMPLES = 10_000
GATE_MIN_DIFF = 0.004
DEV_N_EXPECTED = 2948
# G0：Iteration 70 の g_d.json の V2c の交差検証の外側の正解数
V2C_OOF_CORRECT_EXPECTED = 2205
# G-SM の閾値（事前登録）
SMOKE_N_QUESTIONS = 100
SMOKE_MAX_NO_LETTER = 0.02
SMOKE_MAX_OVERFLOW = 0.01
# 運用ルール 18：委託する先の 1 台へ集まる文書の数の記述（3 候補 × 上位 5 通）
DOCS_PER_CANDIDATE = 5


def h3_runs() -> list[Path]:
    """H3 の P-rrf の 3 回（E3 の P_RUNS["rrf"]）．"""
    return list(ce.e3.P_RUNS["rrf"])


def h3_lw_path(run_dir: Path) -> Path:
    """H3 の 1 回の listwise_features.jsonl（run の名前で置く）．"""
    return H3_LW_DIR / run_dir.name / aw.LISTWISE_FEATURES


def dev_questions(with_lw: bool) -> list[ase.QuestionCandidates]:
    """新しい dev の全問の候補の特徴量（v を含む．with_lw なら lw も）．"""
    return ase.load_questions(
        NEW_DEV,
        need_answer_features=False,
        verify_features=NEW_DEV / "verify_features.jsonl",
        listwise_features=DEV_LW if with_lw else None,
    )


def load_h3_questions(run_dir: Path) -> list[ase.QuestionCandidates]:
    """H3 の 1 回の全問の候補の特徴量（v と，lw のファイルがあれば lw）．choice_eval.load_run_questions の差し替え用．"""
    lw = h3_lw_path(run_dir)
    return ase.load_questions(
        run_dir,
        need_answer_features=False,
        verify_features=run_dir / "verify_features.jsonl",
        listwise_features=lw if lw.exists() else None,
    )


def use_listwise_settings() -> None:
    """choice_eval の出力先・種・実行の読み込みを Iteration 71 のものへ差し替える（Iteration 70 の rt_eval と同じ方法）．"""
    ce.OUT = OUT
    ce.DERIVED = OUT / "derived"
    ce.SEED = SEED
    ce.BOOTSTRAP_SAMPLES = BOOTSTRAP_SAMPLES
    ce.load_run_questions = load_h3_questions


def load_v2l_selector() -> ase.LinearSelector:
    """固定した V2L の重み（answer_verifier_selector_v2l.json）．"""
    return ce.selector_from_json(ce.read_json(V2L_SELECTOR)["weights"]["V2L"])


def percentile(values: Sequence[float], q: float) -> float | None:
    """q（0〜100）の百分位（線形補間．空なら None）．"""
    return float(np.percentile(values, q)) if len(values) else None


# ── G-SM ──────────────────────────────────────────────────────────────────────


def cmd_smoke(_args: argparse.Namespace) -> int:
    """G-SM：dev の先頭 100 問の試運転の (i) 記号が上位に無い回 ≤ 2%・(ii) 文脈長の超過 ≤ 1%・(iii) 送り直しの後の HTTP の失敗 0 と所要時間．"""
    # dev の全問が済んだ後でも試運転の 100 問（results.jsonl の先頭の 100 問．`--limit 100` と同じ）だけを見る
    smoke_qids = {
        r["qid"]
        for r in [x for x in read_results(NEW_DEV / "results.jsonl") if x.get("error") is None][
            :SMOKE_N_QUESTIONS
        ]
    }
    rows = [r for r in aw.read_listwise_rows(DEV_LW).values() if r["qid"] in smoke_qids]
    n = len(rows)
    errors: dict[str, int] = {}
    for r in rows:
        if r.get("error"):
            errors[str(r["error"])] = errors.get(str(r["error"]), 0) + 1
    no_letter = errors.get(aw.NO_LETTER_ERROR, 0)
    overflow = errors.get(OVERFLOW_ERROR, 0)
    transient = sum(v for k, v in errors.items() if k not in (aw.NO_LETTER_ERROR, OVERFLOW_ERROR))
    scored = [r for r in rows if r.get("error") is None]
    durations = [
        float(r["total_duration_s"]) for r in rows if r.get("total_duration_s") is not None
    ]
    tokens = [int(r["prompt_eval_count"]) for r in rows if r.get("prompt_eval_count") is not None]
    result: dict[str, Any] = {
        "n_questions": len({r["qid"] for r in rows}),
        "n_calls": n,
        "errors": errors,
        "no_letter_rate": no_letter / max(1, n),
        "overflow_rate": overflow / max(1, n),
        "n_http_failures_after_retry": transient,
        "n_scored": len(scored),
        "total_duration_s": {
            "median": percentile(durations, 50),
            "p90": percentile(durations, 90),
            "mean": float(np.mean(durations)) if durations else None,
        },
        "prompt_eval_count": {
            "median": percentile(tokens, 50),
            "p90": percentile(tokens, 90),
            "p99": percentile(tokens, 99),
            "max": max(tokens) if tokens else None,
        },
        "thresholds": {
            "max_no_letter_rate": SMOKE_MAX_NO_LETTER,
            "max_overflow_rate": SMOKE_MAX_OVERFLOW,
            "http_failures": 0,
        },
        "note": "試運転．lw と正誤の関係は見ない（判定に使わない）",
    }
    result["passed_i"] = bool(result["no_letter_rate"] <= SMOKE_MAX_NO_LETTER)
    result["passed_ii"] = bool(result["overflow_rate"] <= SMOKE_MAX_OVERFLOW)
    result["passed_iii"] = bool(transient == 0)
    result["passed"] = bool(result["passed_i"] and result["passed_ii"] and result["passed_iii"])
    ce.write_json(OUT / "smoke.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── G0 ────────────────────────────────────────────────────────────────────────


def cmd_g0(_args: argparse.Namespace) -> int:
    """G0：新しい dev で V2c の外側が 2,205/2,948，固定の V2 の P-rrf の 3 回の選択が既存の derived と全問一致．lw の列を足しても V2・V2c の選択が変わらない．"""
    dev = dev_questions(with_lw=False)
    oof = ase.cross_validated_choices("V2", dev)
    correct = sum(o.correct for o in ase.outcomes_of(dev, oof))
    v2 = ce.load_v2_selector()
    runs: dict[str, Any] = {}
    for run_dir in ce.e3.P_RUNS["rrf"]:
        questions = ce.load_run_questions(run_dir)
        mine = ase.choose_for("V2", questions, v2)
        existing = {
            r["qid"]: r["chosen_index"]
            for r in read_results(ce.e3.derived_dir(run_dir, "V2") / "results.jsonl")
        }
        mismatched = [q.qid for q, m in zip(questions, mine, strict=True) if existing[q.qid] != m]
        runs[run_dir.name] = {
            "n": len(questions),
            "n_mismatched": len(mismatched),
            "mismatched_qids": mismatched,
        }
    # lw の列を足しても V2・V2c の選択が変わらない（dev の lw があれば実データで，無ければ単体試験の回帰のみ）
    lw_check: dict[str, Any] | None = None
    if DEV_LW.exists():
        dev_lw = dev_questions(with_lw=True)
        lw_check = {
            "v2c_oof_same_with_lw_column": ase.cross_validated_choices("V2", dev_lw) == oof,
            "v2_fixed_same_with_lw_column": ase.choose_for("V2", dev_lw, v2)
            == ase.choose_for("V2", dev, v2),
        }
    result = {
        "dev_n": len(dev),
        "dev_v2c_oof_correct": correct,
        "dev_expected": [V2C_OOF_CORRECT_EXPECTED, DEV_N_EXPECTED],
        "h3_runs_vs_existing_V2_derived": runs,
        "lw_column_check": lw_check,
    }
    result["passed"] = bool(
        correct == V2C_OOF_CORRECT_EXPECTED
        and len(dev) == DEV_N_EXPECTED
        and all(r["n_mismatched"] == 0 for r in runs.values())
        and (lw_check is None or all(lw_check.values()))
    )
    ce.write_json(OUT / "g0.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── G-L ───────────────────────────────────────────────────────────────────────


def pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    """ピアソンの相関係数（標本が 2 未満・分散 0 なら None）．"""
    if len(x) < 2 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def listwise_description(dev: list[ase.QuestionCandidates]) -> dict[str, Any]:
    """G-L：lw の欠損・位置ごとの選ばれる割合・3 回の最大が同じ候補を指す割合・lw の最大の単独の正答率・単変量の AUC・v との相関."""
    rows = aw.read_listwise_rows(DEV_LW)
    by_qid: dict[str, list[dict[str, Any]]] = {}
    for (qid, _), row in rows.items():
        by_qid.setdefault(qid, []).append(row)
    scored_rows = [r for r in rows.values() if r.get("error") is None]
    errors: dict[str, int] = {}
    for r in rows.values():
        if r.get("error"):
            errors[str(r["error"])] = errors.get(str(r["error"]), 0) + 1
    # 巡回の前の偏り：各回で位置 A・B・C の確率が最大の位置の割合（回ごと・全体）
    position_share: dict[str, Any] = {}
    for rotation in range(len(aw.ROTATIONS)):
        picks = [
            int(np.argmax(aw.position_probabilities(r)))
            for r in scored_rows
            if r["rotation"] == rotation
        ]
        position_share[str(rotation)] = {
            "n": len(picks),
            **{L: picks.count(k) / max(1, len(picks)) for k, L in enumerate(aw.LETTERS)},
        }
    all_picks = [int(np.argmax(aw.position_probabilities(r))) for r in scored_rows]
    position_share["all"] = {
        "n": len(all_picks),
        **{L: all_picks.count(k) / max(1, len(all_picks)) for k, L in enumerate(aw.LETTERS)},
    }
    # 順への頑健さ：3 回とも得点があり，各回の最大の記号が指す候補が同じ問の割合
    full = consistent = 0
    for qs in by_qid.values():
        ok = [r for r in qs if r.get("error") is None]
        if len(ok) != len(aw.ROTATIONS):
            continue
        full += 1
        targets = {r["order"][int(np.argmax(aw.position_probabilities(r)))] for r in ok}
        consistent += len(targets) == 1
    col = ase.FEATURE_NAMES.index(ase.L_FEATURE)
    vcol = ase.FEATURE_NAMES.index(ase.V_FEATURE)
    n_missing_questions = sum(not np.isfinite(q.raw[:, col]).any() for q in dev)
    n_partial = sum(
        bool(np.isfinite(q.raw[:, col]).any()) and not np.isfinite(q.raw[:, col]).all() for q in dev
    )
    # lw の最大で選んだ単独の正答率（参考）
    chosen = [
        ase.choose_index([float(x) if np.isfinite(x) else float("-inf") for x in q.raw[:, col]])
        if q.sources
        else None
        for q in dev
    ]
    standalone = ase.accuracy_of(ase.outcomes_of(dev, chosen))
    both = [
        (q.raw[i, col], q.raw[i, vcol])
        for q in dev
        for i in range(len(q.sources))
        if np.isfinite(q.raw[i, col]) and np.isfinite(q.raw[i, vcol])
    ]
    std_both = [
        (a, b)
        for q in dev
        for a, b in zip(
            ase.standardize_question(q.raw, (ase.L_FEATURE,))[:, 0],
            ase.standardize_question(q.raw, (ase.V_FEATURE,))[:, 0],
            strict=True,
        )
        if np.isfinite(q.raw[:, col]).all() and np.isfinite(q.raw[:, vcol]).all()
    ]
    return {
        "n_questions": len(dev),
        "n_calls": len(rows),
        "errors": errors,
        "n_questions_lw_missing": int(n_missing_questions),
        "n_questions_lw_partial_candidates": int(n_partial),
        "position_chosen_share_before_rotation": position_share,
        "uniform_share": 1 / len(aw.LETTERS),
        "n_questions_with_all_rotations_scored": full,
        "rotation_argmax_agreement_rate": consistent / max(1, full),
        "lw_argmax_standalone_accuracy": standalone,
        "v2c_reference_accuracy": 0.7479647218453188,
        "auroc_lw": ase.auroc_by_owner(dev, ase.L_FEATURE),
        "auroc_v": ase.auroc_by_owner(dev, ase.V_FEATURE),
        "feature_stats_lw": rt.feature_column_stats(dev, ase.L_FEATURE),
        "correlation_lw_v_raw": pearson([a for a, _ in both], [b for _, b in both]),
        "correlation_lw_v_within_question_standardised": pearson(
            [a for a, _ in std_both], [b for _, b in std_both]
        ),
        "n_candidates_with_both": len(both),
    }


def cmd_describe(_args: argparse.Namespace) -> int:
    """G-L の記述（判定に使わない）と，V2L の全 dev の係数・固定する重み（answer_verifier_selector_v2l.json）."""
    dev = dev_questions(with_lw=True)
    description = listwise_description(dev)
    v2l = ase.fit_selector("V2L", dev)
    v2 = ase.fit_selector("V2", dev)
    doc: dict[str, Any] = {
        "chosen": "V2L",
        "trained_on": f"new dev ({len(dev)} questions; {NEW_DEV}; verify {NEW_DEV / 'verify_features.jsonl'}; listwise {DEV_LW})",
        "model": f"LogisticRegression(C={ase.LR_C}, random_state={ase.LR_SEED}, penalty=l2)",
        "not_written_pattern": ase.NOT_WRITTEN_PATTERN,
        "listwise_prompt_sha256": aw.prompt_sha256(),
        "truncate_chars": aw.TRUNCATE_CHARS,
        "weights": {"V2L": v2l.to_json()},
    }
    doc["chosen_sha256"] = hashlib.sha256(
        json.dumps(doc["weights"]["V2L"], sort_keys=True).encode()
    ).hexdigest()
    ce.write_json(V2L_SELECTOR, doc)
    result = {
        **description,
        "coef_full_dev": {
            "features": list(ase.V2L_FEATURES),
            "V2L": list(v2l.coef),
            "V2c_full_dev": list(v2.coef),
            "V2L_intercept": v2l.intercept,
            "V2c_intercept": v2.intercept,
        },
        "note": "判定に使わない記述（G-L）",
    }
    ce.write_json(OUT / "describe.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── G-D ───────────────────────────────────────────────────────────────────────


def cmd_gate_dev(_args: argparse.Namespace) -> int:
    """G-D：新しい dev で V2L の 5 分割の外側の正答率 − V2c の外側 ≥ ＋0.004 かつ 問の対応ありのブートストラップ（10,000 回・種 71）の下端 > 0."""
    dev = dev_questions(with_lw=True)
    oof_l = ase.cross_validated_choices("V2L", dev)
    oof_c = ase.cross_validated_choices("V2", dev)
    out_l, out_c = ase.outcomes_of(dev, oof_l), ase.outcomes_of(dev, oof_c)
    c_l = np.asarray([o.correct for o in out_l], dtype=np.float64)
    c_c = np.asarray([o.correct for o in out_c], dtype=np.float64)
    diff = c_l - c_c
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    g_d: dict[str, Any] = {
        "F_star": "V2L",
        "dev_accuracy_V2L_oof": float(c_l.mean()),
        "dev_accuracy_V2c_oof": float(c_c.mean()),
        "n_correct_V2L_oof": int(c_l.sum()),
        "n_correct_V2c_oof": int(c_c.sum()),
        "diff": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "min_diff": GATE_MIN_DIFF,
        "min_correct_V2L_oof": int(math.ceil(GATE_MIN_DIFF * len(diff) + c_c.sum() - 1e-9)),
        "gain": int((diff > 0).sum()),
        "loss": int((diff < 0).sum()),
        "n_chosen_changed": int(sum(a != b for a, b in zip(oof_l, oof_c, strict=True))),
        "segment_c_V2L_oof": ce.segment_c_count(out_l),
        "segment_c_V2c_oof": ce.segment_c_count(out_c),
        "segments_V2L_oof": segment_table(out_l),
        "segments_V2c_oof": segment_table(out_c),
        "n": len(diff),
        "cross_validation": f"GroupKFold({ase.CV_FOLDS}) by the gold inbox",
    }
    g_d["passed"] = bool(g_d["diff"] >= GATE_MIN_DIFF and low > 0)
    ce.write_json(OUT / "g_d.json", g_d)
    print(json.dumps(g_d, indent=1, ensure_ascii=False))
    return 0


# ── H3 のオフライン ─────────────────────────────────────────────────────────────


def mean_docs_per_question(run_dir: Path) -> float:
    """運用ルール 18：1 問で一覧の検証の入力に入る異なる文書の数の平均（3 候補の上位 5 通．質問者が委託先の 1 台へ送る文書の数）."""
    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    counts = [
        len(
            {
                d
                for c in (r.get("owner_answer") or {}).get("candidates") or []
                for d in c.get("context_doc_ids") or []
            }
        )
        for r in rows
    ]
    return float(np.mean(counts)) if counts else 0.0


def listwise_cost(runs: Sequence[Path]) -> dict[str, Any]:
    """H3 の一覧の検証の呼び出しの記述：失敗の数・1 回の total_duration_s の中央値・1 問あたり（× 3）・入力のトークン数."""
    rows = [r for d in runs for r in aw.read_listwise_rows(h3_lw_path(d)).values()]
    durations = [
        float(r["total_duration_s"]) for r in rows if r.get("total_duration_s") is not None
    ]
    tokens = [int(r["prompt_eval_count"]) for r in rows if r.get("prompt_eval_count") is not None]
    errors: dict[str, int] = {}
    for r in rows:
        if r.get("error"):
            errors[str(r["error"])] = errors.get(str(r["error"]), 0) + 1
    median = percentile(durations, 50)
    return {
        "n_calls": len(rows),
        "errors": errors,
        "total_duration_s_median": median,
        "per_question_added_s_median_x3": None if median is None else median * len(aw.ROTATIONS),
        "prompt_eval_count_median": percentile(tokens, 50),
        "prompt_eval_count_p99": percentile(tokens, 99),
        "mean_docs_sent_to_one_host_per_question": float(
            np.mean([mean_docs_per_question(d) for d in runs])
        ),
        "docs_per_candidate": DOCS_PER_CANDIDATE,
    }


def cmd_h3_offline(_args: argparse.Namespace) -> int:
    """主（V2L − 固定の V2 の 2 段の区間・多数決の McNemar・分解）・副（V2L − V2c）・Δ_V2L・DiD・運用ルール 18．G-D を通っていなければ計算しない．"""
    g_d = ce.read_json(OUT / "g_d.json")
    if not g_d["passed"]:
        raise SystemExit("G-D not passed: H3 must not be computed")
    use_listwise_settings()
    missing = [d.name for d in h3_runs() if not h3_lw_path(d).exists()]
    if missing:
        raise SystemExit(f"listwise_features.jsonl missing for: {missing}")
    selector = load_v2l_selector()
    v2c = ce.selector_from_json(ce.read_json(V2C_SELECTOR)["weights"]["V2"])
    gold = ce.read_gold(ce.dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of = {q: g["inbox"] for q, g in gold.items()}
    meta = ce.read_json(ce.sd.SD_RUNS[0] / "run_meta.json")
    n_docs_of = {s["source"]: int(s["n_docs"]) for s in meta["sources"]}
    rrf = h3_runs()
    swaps = {"P_rrf": ce.derive_f(rrf, selector)}
    # 副：全 dev で学んだ V2c の派生の実行
    v2c_der = [OUT / "derived" / f"{d.name}_V2c" for d in rrf]
    for d, out in zip(rrf, v2c_der, strict=True):
        questions = ce.load_run_questions(d)
        ce.write_derived(d, questions, ase.choose_for("V2", questions, v2c), out)
    f_der = [ce.f_derived_dir(d) for d in rrf]
    v2_der = [ce.e3.derived_dir(d, "V2") for d in rrf]
    qids, y, info = ce.rv.build_matrices(
        {"F": f_der, "V2": v2_der, "V2c": v2c_der, "C": ce.e3.C_STAR_RUNS}
    )
    clusters = [inbox_of[q] for q in qids]
    main = ce.interval(y["F"], y["V2"], clusters)
    maj_v2 = ce.e3.majority_mcnemar(y["F"], y["V2"])
    secondary = ce.interval(y["F"], y["V2c"], clusters)
    maj_v2c = ce.e3.majority_mcnemar(y["F"], y["V2c"])
    delta_f = ce.interval(y["F"], y["C"], clusters)
    delta_q = ce.interval(y["V2"], y["C"], clusters)
    maj_c = ce.e3.majority_mcnemar(y["F"], y["C"])
    e3_main = ce.rv.evaluate({"P": f_der, "C": ce.e3.C_STAR_RUNS}, inbox_of, seed=SEED)
    lower, upper = main["bootstrap_two_stage_ci95"]
    if lower > 0:
        decision, label = "adopted", "採用"
    elif upper <= 0:
        decision, label = "rejected", "棄却"
    else:
        decision, label = "undecided", "決まらない（記述）"
    result = {
        "F_star": "V2L",
        "decision": decision,
        "label": label,
        "n_questions": len(qids),
        "matrices_info": info,
        "main_V2L_minus_V2": {**main, "majority_mcnemar_V2L_vs_V2": maj_v2},
        "secondary_V2L_minus_V2c": {**secondary, "majority_mcnemar_V2L_vs_V2c": maj_v2c},
        "swaps_vs_V2": swaps,
        "decomposition_P_rrf_V2L": ce.sd.decomposition(rrf, f_der, qids, n_docs_of),
        "decomposition_P_rrf_V2": ce.sd.decomposition(rrf, v2_der, qids, n_docs_of),
        "research_delta_V2L_minus_C_star": {
            **delta_f,
            "majority_mcnemar": maj_c,
            "decision_rule_E3": ce.e3.decide(e3_main, maj_c),
            "E3_main": {
                "bootstrap_two_stage_ci95": e3_main["bootstrap_two_stage"]["ci95"],
                "analytic_ci95": e3_main["analytic"]["ci95"],
            },
        },
        "delta_Q_V2_minus_C_star_same_questions": delta_q,
        "did_delta_V2L_minus_delta_Q": {
            "note": "C* が共通なので Δ_V2L − Δ_Q は V2L − V2 と同じ量",
            "diff": main["diff"],
            "bootstrap_two_stage_ci95": main["bootstrap_two_stage_ci95"],
        },
        "exposure_P_rrf": ce.sd.exposure(ce.sd.P_RRF_RAW),
        "listwise_cost_and_exposure_if_live": listwise_cost(rrf),
        "crag_score": ce.crag_scores(qids, f_der),
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "note": rt.AGREEMENT_NOTE,
    }
    ce.write_json(OUT / "h3_offline.json", result)
    print(json.dumps({k: result[k] for k in ("decision", "main_V2L_minus_V2")}, indent=1))
    return 0


# ── 判定 ──────────────────────────────────────────────────────────────────────


def cmd_verdict(_args: argparse.Namespace) -> int:
    """verdict.json と analysis_report.md：G-SM・G0 を通らなければ無効．G-D を通らなければ棄却（dev）．通れば H3 の区間で採用・棄却・決まらない."""
    docs = {
        n: ce.read_json(OUT / f"{n}.json")
        for n in ("smoke", "g0", "describe", "g_d", "h3_offline")
        if (OUT / f"{n}.json").exists()
    }
    g_d = docs["g_d"]
    h3 = docs.get("h3_offline")
    if not g_d["passed"]:
        decision, label = "rejected_dev", "棄却（dev）"
    elif h3 is None:
        decision, label = "pending_h3", "H3 のオフラインが未実行"
    else:
        decision, label = h3["decision"], h3["label"]
    verdict = {
        "hypothesis": "H-L3（V2L − V2 の H3 のオフライン）",
        "decision": decision,
        "label": label,
        "g_sm_passed": docs.get("smoke", {}).get("passed"),
        "g0_passed": docs.get("g0", {}).get("passed"),
        "g_d": g_d,
        "h3": None
        if h3 is None
        else {
            "diff": h3["main_V2L_minus_V2"]["diff"],
            "bootstrap_two_stage_ci95": h3["main_V2L_minus_V2"]["bootstrap_two_stage_ci95"],
            "delta_V2L": h3["research_delta_V2L_minus_C_star"]["diff"],
            "delta_V2L_decision": h3["research_delta_V2L_minus_C_star"]["decision_rule_E3"],
        },
        "note": "採用でも config.yaml・実機の経路・answer_verifier_selector.json は変えない（主構成の選択器を替えるかは人間の判断）．"
        + rt.AGREEMENT_NOTE,
    }
    ce.write_json(OUT / "verdict.json", verdict)
    lines = [
        "# Iteration 71（p2p.answer_selector_listwise_feature）：回答の選択器に一覧の検証の選好を足す",
        "",
        f"- 判定：{label}",
        "",
        "## 全ての数値",
        "",
        f"```\n{json.dumps({'verdict': verdict, **docs}, indent=1, ensure_ascii=False)}\n```",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドを振り分ける．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    commands: dict[str, Callable[[argparse.Namespace], int]] = {
        "smoke": cmd_smoke,
        "g0": cmd_g0,
        "describe": cmd_describe,
        "gate-dev": cmd_gate_dev,
        "h3-offline": cmd_h3_offline,
        "verdict": cmd_verdict,
    }
    for name, fn in commands.items():
        sub.add_parser(name).set_defaults(fn=fn)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
