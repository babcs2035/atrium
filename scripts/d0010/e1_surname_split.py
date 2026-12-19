"""d0010 E1（Iteration 45）：持ち主の姓を含む質問（A 群）と含まない質問（A 以外）で，P2P と中央の差・持ち主の特定・分解を分けて再集計する．

実機・GPU は使わない（既存の results の再集計．運用ルール 13）．判定は置かない（記述）．事前登録は journal の Iteration 45．

使い方（リポジトリの直下）:
    # 1. 質問の本文と受信箱の名前は制御点 wafl-ctrl5 のデータディレクトリにだけあるので，分類は wafl-ctrl5 の CPU で行う
    #    （GPU は使わない．この script を wafl-ctrl5 の repo の同じパスへ置いて実行し，出力を手元の results/ へ持ち帰る）
    ssh wafl-ctrl5 'cd ~/workspace/ktakahashi/atrium && .venv/bin/python scripts/d0010/e1_surname_split.py classify'
    # 2. 手元（gpu4．CPU のみ）で集計．G-CLS が不一致なら集計せずに止まる
    uv run python scripts/d0010/e1_surname_split.py aggregate
- classify：`header_eval.classify_question` をそのまま使い（`name_words` は Iteration 2 と同じく全受信箱の `address_words` の
  名前の語，`surname` は質問の受信箱の `owner_surname`），test・holdout・holdout2 の質問の群を
  `results/d0010_e1_surname_split/question_groups.jsonl`（qid・split・bank・group・matched）へ書く．
- aggregate：`question_groups.jsonl` と既存の results から，群 A・B・C・A 以外（B+C）・全体ごとに
  正答率・中央との差（95% 区間）・持ち主の特定 hit@3・分解 (a)(b)(c) を `e1_groups.json`・`analysis_report.md` へ書く．
  データ：test（p0007_a6_test の R3′ 対 p0007_a5_c1_rrf_ce）・H（d0009_a3_p{1,2,3}_R3p 対 d0009_a3_c{1,2,3}）・
  Q（V2 の 4 腕．中央は無いので中央との差は Q ∩ H だけ）．
- 全ての組は qid で作る（B143 の X5）．統計量は既存の実装を使う：`atrium.verdict.paired_bootstrap_ci`・
  `atrium.rerun_variance.{build_matrices,two_stage_bootstrap}`・`atrium.select_eval`・`atrium.answer_select_eval`．
  群の間の差の差（A − A 以外）の区間だけは既存の実装が無いので，各群の質問ごとの差を群の中で独立に復元抽出する
  百分位ブートストラップ（10,000 回・種 12．`paired_bootstrap_ci` と同じ回数・種・分位）を新しく書いた（参考．判定に使わない）．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium.analysis import merge_judgements, paired_correctness, read_results
from atrium.arrays import F64Array
from atrium.select_eval import (
    CANDIDATE_JUDGEMENTS,
    CE_FEATURES,
    QuestionOutcome,
    apply_rule,
    read_candidate_judgements,
    read_ce_features,
    segment_table,
)
from atrium.verdict import (
    ALPHA,
    BOOTSTRAP_CHUNK,
    BOOTSTRAP_SAMPLES,
    BOOTSTRAP_SEED,
    paired_bootstrap_ci,
)

RESULTS = Path("results")
OUT_DIR = RESULTS / "d0010_e1_surname_split"
GROUPS_FILE = OUT_DIR / "question_groups.jsonl"
SPLITS = ("test", "holdout", "holdout2")
GROUP_NAMES = ("A", "B", "C", "nonA", "all")
GROUP_LABELS = {"A": "A", "B": "B", "C": "C", "nonA": "A 以外（B+C）", "all": "全体"}
SEGMENT_NAMES = ("a_owner_out", "b_owner_chosen", "c_owner_in_not_chosen")
# G-CLS：Iteration 2 の test の群の大きさ（results/20261014_iter2_header_eval/metrics.json の r2.group_sizes）
EXPECTED_TEST_GROUP_SIZES = {"A": 757, "B": 1880, "C": 303}
# G-TOT の許容誤差
TOTAL_TOLERANCE = 1e-9
# G-TOT の既存の全体の値（それぞれの出典は journal の Iteration 45）
EXPECTED_TEST_DIFFERENCE = -0.023477373256209595  # results/p0007_a6_verdict/verdict.json
EXPECTED_H_DELTA = -0.009790209790209614  # results/d0009_a3_rerun_variance/rerun_variance.json
# テスト・H の実行
TEST_P2P_SOURCE = RESULTS / "p0007_a6_test"
TEST_P2P_DERIVED = RESULTS / "p0007_a6_test_R3p"
TEST_CENTRAL = RESULTS / "p0007_a5_c1_rrf_ce"
H_P2P_SOURCES = [RESULTS / f"d0009_a3_p{r}" for r in (1, 2, 3)]
H_P2P_DERIVED = [RESULTS / f"d0009_a3_p{r}_R3p" for r in (1, 2, 3)]
H_CENTRAL = [RESULTS / f"d0009_a3_c{r}" for r in (1, 2, 3)]
H_V2_DERIVED = RESULTS / "d0009_a3_p1_V2"
RERUN_VARIANCE = RESULTS / "d0009_a3_rerun_variance" / "rerun_variance.json"
# Q の腕（名前 → 実行．inbox_context.json の判定の値）
Q_ARMS = {
    "41_base": (RESULTS / "d0009_b3ic_q_base", RESULTS / "d0009_b3_inbox_context"),
    "41_ce50": (RESULTS / "d0009_b3ic_q_new", RESULTS / "d0009_b3_inbox_context"),
    "42_base": (RESULTS / "d0009_b3ic42_q_base", RESULTS / "d0009_b3_inbox_context_bm25"),
    "42_bm25": (RESULTS / "d0009_b3ic42_q_new", RESULTS / "d0009_b3_inbox_context_bm25"),
}
Q_ARM_ACCURACY_KEY = {
    "41_base": "acc_base",
    "41_ce50": "acc_new",
    "42_base": "acc_base",
    "42_bm25": "acc_new",
}
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
# inbox_context_eval.VERIFY_FEATURES と同じ名前（その module は重い依存を持つので定数だけ写す）
VERIFY_FEATURES = "verify_features.jsonl"
OWNER_M = 3  # 候補の受信箱の数（hit@3．owner_in の割合）

# ── 分類（wafl-ctrl5 の CPU） ────────────────────────────────────────────────


def classify_questions(config_path: Path) -> list[dict[str, Any]]:
    """test・holdout・holdout2 の全質問を `classify_question` で A・B・C に分ける（Iteration 2 と同じ入力）．"""
    from atrium.benchmarks import load_questions
    from atrium.config import load_config
    from atrium.data_enronqa import QUESTION_FILES, read_inbox
    from atrium.header_eval import address_words, classify_question, owner_surname
    from atrium.paths import dataset_paths

    cfg = load_config(config_path)
    paths = dataset_paths(Path(cfg.cluster.data_dir), "enronqa")
    texts = [
        d["content"] for name in cfg.data.require_enronqa().sources for d in read_inbox(paths, name)
    ]
    _, name_words = address_words(texts)
    rows: list[dict[str, Any]] = []
    for split in SPLITS:
        for q in load_questions(paths.questions.parent / QUESTION_FILES[split]):
            group, matched = classify_question(q.question, owner_surname(q.bank), name_words)
            rows.append(
                {"qid": q.qid, "split": split, "bank": q.bank, "group": group, "matched": matched}
            )
    return rows


def classify_main(config_path: Path) -> None:
    """分類して question_groups.jsonl を書く．"""
    rows = classify_questions(config_path)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    GROUPS_FILE.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    counts = Counter((r["split"], r["group"]) for r in rows)
    print(json.dumps({f"{s}/{g}": n for (s, g), n in sorted(counts.items())}, indent=1))


# ── 集計の部品 ────────────────────────────────────────────────────────────────


def in_group(group: str, label: str) -> bool:
    """質問の群 label（A・B・C）が，集計の群 group（A・B・C・nonA・all）に入るか．"""
    return {"nonA": label != "A", "all": True}.get(group, label == group)


def read_run_rows(run_dir: Path) -> list[dict[str, Any]]:
    """結果の行に judgements.jsonl の判定を合わせる．"""
    return merge_judgements(read_results(run_dir / "results.jsonl"), run_dir / "judgements.jsonl")


def r3p_outcomes(source_dir: Path) -> list[QuestionOutcome]:
    """R3′（R3・UNKNOWN の除外なし）の 1 問ごとの結果（`a6_report.segments` と同じ当てはめ．失敗は不正解）．"""
    ce_path = source_dir / CE_FEATURES
    return apply_rule(
        read_results(source_dir / "results.jsonl"),
        read_candidate_judgements(source_dir / CANDIDATE_JUDGEMENTS),
        "R3",
        read_ce_features(ce_path) if ce_path.exists() else None,
        ignore_unknown=True,
    )


def segments_vs_central(
    outcomes: Sequence[QuestionOutcome], central: Mapping[str, float]
) -> dict[str, Any]:
    """区分 (a)(b)(c) の問の数・割合・P2P と中央の正答率・差への寄与（割合 × 正答率の差．`a6_report.segments` と同じ式）．

    central は質問 ID → 中央の正誤（0〜1．複数回の実行の平均でもよい）．outcomes の質問は全て central にあること．
    """
    n = len(outcomes)
    parts = {
        "a_owner_out": [o for o in outcomes if not o.owner_in],
        "b_owner_chosen": [o for o in outcomes if o.owner_in and o.chosen_owner],
        "c_owner_in_not_chosen": [o for o in outcomes if o.owner_in and not o.chosen_owner],
    }
    out: dict[str, Any] = {}
    for name, items in parts.items():
        share = len(items) / n if n else 0.0
        p2p = sum(o.correct for o in items) / len(items) if items else 0.0
        cen = sum(central[o.qid] for o in items) / len(items) if items else 0.0
        out[name] = {
            "n": len(items),
            "share": share,
            "p2p_accuracy": p2p,
            "central_accuracy": cen,
            "contribution_to_diff": share * (p2p - cen),
        }
    out["hit_at_3"] = sum(o.owner_in for o in outcomes) / n if n else 0.0
    return out


def mean_segments(per_run: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """P2P の実行ごとの segments_vs_central の，数値の実行間の平均と hit@3 の最小・最大．"""
    out: dict[str, Any] = {
        name: {k: float(np.mean([r[name][k] for r in per_run])) for k in per_run[0][name]}
        for name in SEGMENT_NAMES
    }
    hits = [float(r["hit_at_3"]) for r in per_run]
    out["hit_at_3"] = {"mean": float(np.mean(hits)), "min": min(hits), "max": max(hits)}
    return out


def difference_of_differences(
    s_a: F64Array, s_other: F64Array, samples: int = BOOTSTRAP_SAMPLES, seed: int = BOOTSTRAP_SEED
) -> dict[str, Any]:
    """群の間の差の差 mean(s_a) − mean(s_other) と，群の中で質問を独立に復元抽出する百分位 95% 区間（参考．判定に使わない）．"""
    rng = np.random.default_rng(seed)
    parts: list[F64Array] = []
    for start in range(0, samples, BOOTSTRAP_CHUNK):
        size = min(BOOTSTRAP_CHUNK, samples - start)
        a = s_a[rng.integers(0, len(s_a), size=(size, len(s_a)))].mean(axis=1)
        o = s_other[rng.integers(0, len(s_other), size=(size, len(s_other)))].mean(axis=1)
        parts.append(a - o)
    draws = np.concatenate(parts)
    return {
        "difference": float(s_a.mean() - s_other.mean()),
        "ci95": [
            float(np.percentile(draws, 100 * ALPHA / 2)),
            float(np.percentile(draws, 100 * (1 - ALPHA / 2))),
        ],
        "n_a": len(s_a),
        "n_other": len(s_other),
        "bootstrap": {"samples": samples, "seed": seed, "paired": False, "stratified": True},
    }


def interaction(s: F64Array, labels: Sequence[str]) -> dict[str, Any]:
    """質問ごとの差 s と群のラベル（A・B・C）から A − A 以外の差の差を出す．どちらかが空なら None．"""
    is_a = np.array([g == "A" for g in labels])
    if is_a.all() or not is_a.any():
        return {"difference": None}
    return difference_of_differences(s[is_a], s[~is_a])


# ── test ──────────────────────────────────────────────────────────────────────


def test_section(label_of: Mapping[str, str]) -> dict[str, Any]:
    """test：P2P（R3′）対 中央（C1-RRF-CE）の群ごとの値．差は両方成功・採点済みの問（verdict と同じ），分解は全問（失敗は不正解）．"""
    rows_p = read_run_rows(TEST_P2P_DERIVED)
    rows_c = read_run_rows(TEST_CENTRAL)
    shared, p, c = paired_correctness(rows_p, rows_c)
    y_p, y_c = np.asarray(p, dtype=np.float64), np.asarray(c, dtype=np.float64)
    labels = [label_of[q] for q in shared]
    outcomes = r3p_outcomes(TEST_P2P_SOURCE)
    central_all = {r["qid"]: float(bool(r.get("correct", False))) for r in rows_c}
    derived = {r["qid"]: bool(r["correct"]) for r in rows_p if "correct" in r}
    # 既存の R3′ の派生の正誤と，選択の当てはめ直しの正誤が一致することの確認（G-QID の一部）
    mismatched = sum(
        derived[o.qid] != o.correct for o in outcomes if o.qid in derived and o.qid in set(shared)
    )
    groups: dict[str, Any] = {}
    for g in GROUP_NAMES:
        mask = np.array([in_group(g, lab) for lab in labels])
        group_outcomes = [o for o in outcomes if in_group(g, label_of[o.qid])]
        entry: dict[str, Any] = {
            "n_questions": len(group_outcomes),
            "n_paired": int(mask.sum()),
            "segments": segments_vs_central(group_outcomes, central_all),
        }
        if mask.any():
            diff = y_p[mask] - y_c[mask]
            low, high = paired_bootstrap_ci(diff)
            entry.update(
                accuracy_p2p=float(y_p[mask].mean()),
                accuracy_central=float(y_c[mask].mean()),
                difference=float(diff.mean()),
                ci95=[low, high],
            )
        groups[g] = entry
    return {
        "p2p": str(TEST_P2P_DERIVED),
        "central": str(TEST_CENTRAL),
        "n_paired_total": len(shared),
        "n_selection_mismatch": int(mismatched),
        "interval": "問だけの対応ありブートストラップ（10,000 回・種 12．verdict と同じ）",
        "groups": groups,
        "interaction_A_minus_nonA": interaction(y_p - y_c, labels),
    }


# ── H ─────────────────────────────────────────────────────────────────────────


def h_section(label_of: Mapping[str, str]) -> tuple[dict[str, Any], list[str], F64Array]:
    """H：P2P（R3′ の 3 回）対 中央（3 回）．2,860 問（全 6 回で成功し判定の付いた問）．返す配列は（qid の列，中央 3 回の行列）．"""
    from atrium.rerun_variance import build_matrices, two_stage_bootstrap

    qids, y, info = build_matrices({"P": H_P2P_DERIVED, "C": H_CENTRAL})
    y_p, y_c = y["P"], y["C"]
    index = {q: i for i, q in enumerate(qids)}
    labels = [label_of[q] for q in qids]
    central_mean = {q: float(y_c[:, i].mean()) for q, i in index.items()}
    per_run_outcomes = [
        [o for o in r3p_outcomes(d) if o.qid in index and in_group("all", label_of[o.qid])]
        for d in H_P2P_SOURCES
    ]
    mismatched = sum(
        y_p[r, index[o.qid]] != float(o.correct)
        for r, outcomes in enumerate(per_run_outcomes)
        for o in outcomes
    )
    v2 = _h_v2_matrix(qids)
    groups: dict[str, Any] = {}
    for g in GROUP_NAMES:
        mask = np.array([in_group(g, lab) for lab in labels])
        entry: dict[str, Any] = {"n_questions": int(mask.sum())}
        runs = [[o for o in outs if in_group(g, label_of[o.qid])] for outs in per_run_outcomes]
        entry["segments"] = mean_segments([segments_vs_central(o, central_mean) for o in runs])
        if mask.any():
            low, high = two_stage_bootstrap(y_p[:, mask], y_c[:, mask])
            v_low, v_high = two_stage_bootstrap(v2[:, mask], y_c[:, mask])
            entry.update(
                accuracy_p2p_by_run=[float(a) for a in y_p[:, mask].mean(axis=1)],
                accuracy_central_by_run=[float(a) for a in y_c[:, mask].mean(axis=1)],
                difference=float(y_p[:, mask].mean() - y_c[:, mask].mean()),
                ci95=[low, high],
                v2_reference={
                    "accuracy_p2p": float(v2[:, mask].mean()),
                    "difference": float(v2[:, mask].mean() - y_c[:, mask].mean()),
                    "ci95": [v_low, v_high],
                    "n_p2p_runs": 1,
                },
            )
        groups[g] = entry
    result = {
        "p2p": [str(d) for d in H_P2P_DERIVED],
        "central": [str(d) for d in H_CENTRAL],
        "n_questions": len(qids),
        "n_selection_mismatch": int(mismatched),
        "build_info": info,
        "interval": "2 段のブートストラップ（`rerun_variance.two_stage_bootstrap`．10,000 回・種 12）",
        "groups": groups,
        "interaction_A_minus_nonA": interaction(y_p.mean(axis=0) - y_c.mean(axis=0), labels),
    }
    return result, qids, y_c


def _h_v2_matrix(qids: Sequence[str]) -> F64Array:
    """H の V2 の 1 回（d0009_a3_p1_V2）の正誤（1 × 問．qids の順．無い問があれば誤りとして止める）．"""
    from atrium.rerun_variance import read_outcomes

    outcomes, _ = read_outcomes(H_V2_DERIVED)
    missing = [q for q in qids if q not in outcomes]
    if missing:
        raise ValueError(f"{len(missing)} H questions have no V2 outcome in {H_V2_DERIVED}")
    return np.array([[float(outcomes[q]) for q in qids]], dtype=np.float64)


# ── Q ─────────────────────────────────────────────────────────────────────────


def q_arm_outcomes(arm_dir: Path) -> list[QuestionOutcome]:
    """Q の腕の V2 の 1 問ごとの結果（`b3ic_verdict.dir_outcomes` と同じ．V2 の選択器は固定したもの）．"""
    _, selector = ase.load_selector(V2_SELECTOR)
    questions = ase.load_questions(
        arm_dir, need_answer_features=False, verify_features=arm_dir / VERIFY_FEATURES
    )
    return ase.outcomes_of(questions, ase.choose_for("V2", questions, selector))


def q_section(
    label_of: Mapping[str, str], h_qids: Sequence[str], h_central: F64Array
) -> dict[str, Any]:
    """Q：V2 の 4 腕の群ごとの正答率・hit@3・分解（全体）と，Q ∩ H の中央との差（中央は H の 3 回）．"""
    from atrium.rerun_variance import two_stage_bootstrap

    h_index = {q: i for i, q in enumerate(h_qids)}
    central_mean = {q: float(h_central[:, i].mean()) for q, i in h_index.items()}
    arms: dict[str, Any] = {}
    for name, (arm_dir, reference_dir) in Q_ARMS.items():
        outcomes = q_arm_outcomes(arm_dir)
        accuracy = sum(o.correct for o in outcomes) / len(outcomes)
        reference = json.loads((reference_dir / "inbox_context.json").read_text(encoding="utf-8"))
        expected = reference["accuracy"]["V2"]["Q"][Q_ARM_ACCURACY_KEY[name]]
        overlap = [o for o in outcomes if o.qid in h_index]
        cols = np.array([h_index[o.qid] for o in overlap])
        y_p = np.array([[float(o.correct) for o in overlap]], dtype=np.float64)
        y_c = h_central[:, cols]
        overlap_labels = [label_of[o.qid] for o in overlap]
        groups: dict[str, Any] = {}
        for g in GROUP_NAMES:
            all_g = [o for o in outcomes if in_group(g, label_of[o.qid])]
            mask = np.array([in_group(g, lab) for lab in overlap_labels])
            overlap_g = [o for o in overlap if in_group(g, label_of[o.qid])]
            entry: dict[str, Any] = {
                "n_questions": len(all_g),
                "accuracy_p2p": sum(o.correct for o in all_g) / len(all_g) if all_g else None,
                "hit_at_3": sum(o.owner_in for o in all_g) / len(all_g) if all_g else None,
                "segments": segment_table(all_g),
                "overlap_h": {
                    "n_questions": len(overlap_g),
                    "segments": segments_vs_central(overlap_g, central_mean),
                },
            }
            if mask.any():
                low, high = two_stage_bootstrap(y_p[:, mask], y_c[:, mask])
                entry["overlap_h"].update(
                    accuracy_p2p=float(y_p[:, mask].mean()),
                    accuracy_central=float(y_c[:, mask].mean()),
                    difference=float(y_p[:, mask].mean() - y_c[:, mask].mean()),
                    ci95=[low, high],
                )
            groups[g] = entry
        arms[name] = {
            "run": str(arm_dir),
            "n_questions": len(outcomes),
            "accuracy_v2": accuracy,
            "accuracy_v2_expected": expected,
            "n_overlap_h": len(overlap),
            "groups": groups,
            "interaction_A_minus_nonA_overlap_h": interaction(
                y_p[0] - y_c.mean(axis=0), overlap_labels
            ),
        }
    return {
        "interval": "Q ∩ H：`two_stage_bootstrap` に P 1 回・C 3 回（P の 1 回は重み 1．10,000 回・種 12）",
        "arms": arms,
    }


# ── ゲート・出力 ──────────────────────────────────────────────────────────────


def group_size_table(rows: Sequence[Mapping[str, Any]], h_qids: Sequence[str]) -> dict[str, Any]:
    """分割ごと（test・H の 2,860 問・H 全体・H2・Q = H ∪ H2）の群の大きさ（問の数と割合）．"""
    h_set = set(h_qids)
    sets: dict[str, list[Mapping[str, Any]]] = {
        "test": [r for r in rows if r["split"] == "test"],
        "H_common_2860": [r for r in rows if r["qid"] in h_set],
        "H_holdout_all": [r for r in rows if r["split"] == "holdout"],
        "H2_holdout2": [r for r in rows if r["split"] == "holdout2"],
        "Q_holdout_plus_holdout2": [r for r in rows if r["split"] in ("holdout", "holdout2")],
    }
    out: dict[str, Any] = {}
    for name, items in sets.items():
        counts = Counter(r["group"] for r in items)
        n = len(items)
        sizes = {
            "A": counts["A"],
            "B": counts["B"],
            "C": counts["C"],
            "nonA": n - counts["A"],
            "all": n,
        }
        out[name] = {g: {"n": sizes[g], "share": sizes[g] / n if n else 0.0} for g in GROUP_NAMES}
    return out


def weighted_sum(
    groups: Mapping[str, Any], n_key: str, value: Callable[[Mapping[str, Any]], float]
) -> float:
    """A・B・C の値を問の数で重みづけして合わせた値（全体の値と一致するはずである．空の群は飛ばす）．"""
    parts = [(g[n_key], value(g)) for name, g in groups.items() if name in "ABC" and g[n_key]]
    return float(sum(n * v for n, v in parts) / sum(n for n, _ in parts))


def check_totals(report: Mapping[str, Any]) -> dict[str, Any]:
    """G-TOT：群の値の重みづけ合計が既存の全体の値と TOTAL_TOLERANCE 以内で一致するか．"""
    test, h, q = report["test"], report["H"], report["Q"]
    checks: dict[str, tuple[float, float]] = {}
    checks["test_difference"] = (
        weighted_sum(test["groups"], "n_paired", lambda g: g["difference"]),
        EXPECTED_TEST_DIFFERENCE,
    )
    for seg in SEGMENT_NAMES:
        expected = json.loads(
            (RESULTS / "p0007_a6_live" / "a6_report_vs_c1_rrf_ce.json").read_text(encoding="utf-8")
        )["segments_rule"][seg]["contribution_to_diff"]

        def segment_contribution(g: Mapping[str, Any], s: str = seg) -> float:
            """群の分解の区分 s の差への寄与（ループの変数を既定値で束縛する）．"""
            return float(g["segments"][s]["contribution_to_diff"])

        checks[f"test_{seg}_contribution"] = (
            weighted_sum(test["groups"], "n_questions", segment_contribution),
            expected,
        )
    checks["H_delta"] = (
        weighted_sum(h["groups"], "n_questions", lambda g: g["difference"]),
        EXPECTED_H_DELTA,
    )
    accuracy_by_run = json.loads(RERUN_VARIANCE.read_text(encoding="utf-8"))["accuracy_by_run"]
    for cond, key in (("P", "accuracy_p2p_by_run"), ("C", "accuracy_central_by_run")):
        for r in range(3):

            def run_accuracy(g: Mapping[str, Any], r: int = r, k: str = key) -> float:
                """群の r 回目の実行の正答率（ループの変数を既定値で束縛する）．"""
                return float(g[k][r])

            checks[f"H_accuracy_{cond}_run{r + 1}"] = (
                weighted_sum(h["groups"], "n_questions", run_accuracy),
                accuracy_by_run[cond][r],
            )
    for name, arm in q["arms"].items():
        checks[f"Q_{name}_accuracy_v2"] = (
            weighted_sum(arm["groups"], "n_questions", lambda g: g["accuracy_p2p"]),
            arm["accuracy_v2_expected"],
        )
    results = {
        k: {
            "grouped": a,
            "expected": b,
            "abs_diff": abs(a - b),
            "ok": abs(a - b) <= TOTAL_TOLERANCE,
        }
        for k, (a, b) in checks.items()
    }
    return {"checks": results, "all_ok": all(r["ok"] for r in results.values())}


def same_config_noise() -> dict[str, Any]:
    """H の同じ設定の 2 回の差の絶対値の最大（P・C．併記用．`rerun_variance.json` の same_config_pairs）．"""
    pairs = json.loads(RERUN_VARIANCE.read_text(encoding="utf-8"))["same_config_pairs"]
    return {c: max(abs(p["d"]) for p in pairs[c]) for c in ("P", "C")}


def read_groups() -> list[dict[str, Any]]:
    """question_groups.jsonl を読む．"""
    with GROUPS_FILE.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def aggregate_main() -> int:
    """ゲート G-CLS を確かめてから全ての群・データを集計して e1_groups.json・analysis_report.md を書く（終了コードを返す）．"""
    rows = read_groups()
    label_of = {r["qid"]: r["group"] for r in rows}
    if len(label_of) != len(rows):
        raise ValueError("question_groups.jsonl has duplicated qids")
    test_counts = Counter(r["group"] for r in rows if r["split"] == "test")
    g_cls = {g: test_counts[g] for g in "ABC"}
    if g_cls != EXPECTED_TEST_GROUP_SIZES:
        print(f"G-CLS NOT PASSED: {g_cls} != {EXPECTED_TEST_GROUP_SIZES}", file=sys.stderr)
        return 2
    test = test_section(label_of)
    h, h_qids, h_central = h_section(label_of)
    q = q_section(label_of, h_qids, h_central)
    report: dict[str, Any] = {
        "iteration": 45,
        "gates": {
            "G_CLS": {"test_group_sizes": g_cls, "expected": EXPECTED_TEST_GROUP_SIZES, "ok": True}
        },
        "group_sizes": group_size_table(rows, h_qids),
        "test": test,
        "H": h,
        "Q": q,
        "same_config_noise_max_abs_d": same_config_noise(),
    }
    report["gates"]["G_TOT"] = check_totals(report)
    report["gates"]["G_QID"] = {
        "ok": test["n_selection_mismatch"] == 0 and h["n_selection_mismatch"] == 0,
        "paired_questions": {
            "test": test["n_paired_total"],
            "H": h["n_questions"],
            "Q_overlap_H": {n: a["n_overlap_h"] for n, a in q["arms"].items()},
        },
        "n_selection_mismatch": {
            "test": test["n_selection_mismatch"],
            "H": h["n_selection_mismatch"],
        },
    }
    (OUT_DIR / "e1_groups.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "analysis_report.md").write_text(render_report(report), encoding="utf-8")
    ok = report["gates"]["G_TOT"]["all_ok"] and report["gates"]["G_QID"]["ok"]
    print(
        f"written {OUT_DIR}; G-CLS ok, G-TOT {report['gates']['G_TOT']['all_ok']}, G-QID {report['gates']['G_QID']['ok']}"
    )
    return 0 if ok else 1


# ── 報告書 ────────────────────────────────────────────────────────────────────


def fmt(v: float | None, digits: int = 4, signed: bool = False) -> str:
    """数値を桁を揃えて文字列にする（None は -）．"""
    if v is None:
        return "-"
    return f"{v:+.{digits}f}" if signed else f"{v:.{digits}f}"


def fmt_ci(ci: Sequence[float] | None) -> str:
    """区間を [低, 高] の文字列にする．"""
    return "-" if ci is None else f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def diff_table(
    groups: Mapping[str, Any],
    n_key: str,
    acc_p: Callable[[Mapping[str, Any]], float | None],
    acc_c: Callable[[Mapping[str, Any]], float | None],
) -> list[str]:
    """群ごとの n・P2P 正答率・中央の正答率・差・区間の表（md）．"""
    lines = [
        "| 群 | n | P2P | 中央 | 差（P2P − 中央） | 95% 区間 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for g in GROUP_NAMES:
        e = groups[g]
        lines.append(
            f"| {GROUP_LABELS[g]} | {e[n_key]} | {fmt(acc_p(e))} | {fmt(acc_c(e))} | "
            f"{fmt(e.get('difference'), signed=True)} | {fmt_ci(e.get('ci95'))} |"
        )
    return lines


def segment_table_lines(
    groups: Mapping[str, Any], pick: Callable[[Mapping[str, Any]], Mapping[str, Any]]
) -> list[str]:
    """群ごとの hit@3 と分解 (a)(b)(c) の割合・正答率・寄与の表（md）．"""
    lines = [
        "| 群 | hit@3 | (a) 割合 | (a) P2P / 中央 | (a) 寄与 | (b) 割合 | (b) P2P / 中央 | (b) 寄与 | (c) 割合 | (c) P2P / 中央 | (c) 寄与 |",
        "|---|---:|---:|---|---:|---:|---|---:|---:|---|---:|",
    ]
    for g in GROUP_NAMES:
        s = pick(groups[g])
        hit = s["hit_at_3"]
        hit_v = hit["mean"] if isinstance(hit, dict) else hit
        cells = [GROUP_LABELS[g], fmt(hit_v)]
        for seg in SEGMENT_NAMES:
            x = s[seg]
            cells += [
                fmt(x["share"]),
                f"{fmt(x['p2p_accuracy'], 3)} / {fmt(x['central_accuracy'], 3)}",
                fmt(x["contribution_to_diff"], signed=True),
            ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def render_report(report: Mapping[str, Any]) -> str:
    """analysis_report.md の本文（記述．判定は無い）．"""
    test, h, q = report["test"], report["H"], report["Q"]
    noise = report["same_config_noise_max_abs_d"]
    out = [
        "# d0010 E1（Iteration 45）持ち主の姓を含む質問を除いたときの中央との差",
        "",
        "既存の results の再集計（実機・GPU なし）．**記述であり判定は無い**．群は `header_eval.classify_question`（A＝持ち主の姓を単語として含む，"
        "B＝A でなく大文字で始まる語がアドレスの名前の語に一致，C＝どちらでもない）．",
        "",
        "## ゲート",
        "",
        f"- G-CLS：test の群の大きさ {report['gates']['G_CLS']['test_group_sizes']}（期待 {EXPECTED_TEST_GROUP_SIZES}）→ 一致",
        f"- G-TOT：群の重みづけ合計と既存の全体の値の差が {TOTAL_TOLERANCE:g} 以内：{report['gates']['G_TOT']['all_ok']}（最大の差 "
        f"{max(c['abs_diff'] for c in report['gates']['G_TOT']['checks'].values()):.3g}，{len(report['gates']['G_TOT']['checks'])} 項目）",
        f"- G-QID：全ての組を qid で作った．組にした問の数 {report['gates']['G_QID']['paired_questions']}．"
        f"R3′ の当てはめ直しと派生の正誤の不一致 {report['gates']['G_QID']['n_selection_mismatch']}",
        "",
        "## 群の大きさ",
        "",
        "| 集合 | " + " | ".join(GROUP_LABELS[g] for g in GROUP_NAMES) + " |",
        "|---|" + "---:|" * len(GROUP_NAMES),
    ]
    for name, sizes in report["group_sizes"].items():
        out.append(
            f"| {name} | "
            + " | ".join(f"{sizes[g]['n']}（{100 * sizes[g]['share']:.1f}%）" for g in GROUP_NAMES)
            + " |"
        )
    out += [
        "",
        "## 主の数値：A 以外（B+C）の差",
        "",
        f"- test：A 以外 {fmt(test['groups']['nonA'].get('difference'), signed=True)} {fmt_ci(test['groups']['nonA'].get('ci95'))}"
        f"（全体 {fmt(test['groups']['all'].get('difference'), signed=True)} {fmt_ci(test['groups']['all'].get('ci95'))}．A {fmt(test['groups']['A'].get('difference'), signed=True)}）",
        f"- H：A 以外 {fmt(h['groups']['nonA'].get('difference'), signed=True)} {fmt_ci(h['groups']['nonA'].get('ci95'))}"
        f"（全体 {fmt(h['groups']['all'].get('difference'), signed=True)} {fmt_ci(h['groups']['all'].get('ci95'))}．A {fmt(h['groups']['A'].get('difference'), signed=True)}）",
        f"- H の同じ設定の流し直しの差の最大：P {fmt(noise['P'])}・C {fmt(noise['C'])}（区間の読み方の目安）",
        "",
        "## test（P2P R3′ 対 中央 C1-RRF-CE）",
        "",
        f"区間：{test['interval']}．差と正答率は P2P・中央とも成功し採点済みの {test['n_paired_total']} 問，分解は全問（失敗は不正解）．",
        "",
        *diff_table(
            test["groups"],
            "n_paired",
            lambda e: e.get("accuracy_p2p"),
            lambda e: e.get("accuracy_central"),
        ),
        "",
        "分解（割合は群の中の割合，寄与＝割合 × （P2P − 中央），数え方は `a6_report.segments`）：",
        "",
        *segment_table_lines(test["groups"], lambda e: e["segments"]),
        "",
        f"差の差（A − A 以外）：{fmt(test['interaction_A_minus_nonA']['difference'], signed=True)} "
        f"{fmt_ci(test['interaction_A_minus_nonA'].get('ci95'))}（参考．質問を群の中で独立に復元抽出．判定に使わない）",
        "",
        "## H（P2P R3′ 3 回 対 中央 3 回）",
        "",
        f"区間：{h['interval']}．{h['n_questions']} 問．正答率は 3 回の平均．",
        "",
        *diff_table(
            h["groups"],
            "n_questions",
            lambda e: (
                float(np.mean(e["accuracy_p2p_by_run"])) if "accuracy_p2p_by_run" in e else None
            ),
            lambda e: (
                float(np.mean(e["accuracy_central_by_run"]))
                if "accuracy_central_by_run" in e
                else None
            ),
        ),
        "",
        "分解（P2P の 3 回の平均．hit@3 は 3 回の平均）：",
        "",
        *segment_table_lines(h["groups"], lambda e: e["segments"]),
        "",
        "参考：V2（`d0009_a3_p1_V2` の 1 回）と中央 3 回の差：",
        "",
        "| 群 | V2 の正答率 | 差 | 95% 区間（P 1 回・C 3 回） |",
        "|---|---:|---:|---|",
    ]
    for g in GROUP_NAMES:
        v = h["groups"][g].get("v2_reference")
        out.append(
            f"| {GROUP_LABELS[g]} | {fmt(v and v['accuracy_p2p'])} | {fmt(v and v['difference'], signed=True)} | {fmt_ci(v and v['ci95'])} |"
        )
    out += [
        "",
        f"差の差（A − A 以外）：{fmt(h['interaction_A_minus_nonA']['difference'], signed=True)} "
        f"{fmt_ci(h['interaction_A_minus_nonA'].get('ci95'))}（参考．実行の揺れを含まない問だけの区間．判定に使わない）",
        "",
        "## Q（V2 の 4 腕）",
        "",
        "**中央の Q の実行は無い**ので，中央との差は Q ∩ H（holdout の部分．中央は H の 3 回）だけで出す．群ごとの正答率・hit@3・分解は Q の全体（5,669 問）でも出す（中央なし）．",
        f"区間：{q['interval']}．",
    ]
    for name, arm in q["arms"].items():
        out += [
            "",
            f"### 腕 {name}（{arm['run']}．V2 の正答率 {fmt(arm['accuracy_v2'], 6)}）",
            "",
            "| 群 | n（Q 全体） | 正答率 | hit@3 | (a) 割合 | (a) 正答率 | (b) 割合 | (b) 正答率 | (c) 割合 | (c) 正答率 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for g in GROUP_NAMES:
            e = arm["groups"][g]
            s = e["segments"]
            out.append(
                f"| {GROUP_LABELS[g]} | {e['n_questions']} | {fmt(e['accuracy_p2p'])} | {fmt(e['hit_at_3'])} | "
                + " | ".join(
                    f"{fmt(s[k]['share'])} | {fmt(s[k]['accuracy'])}" for k in SEGMENT_NAMES
                )
                + " |"
            )
        out += [
            "",
            f"Q ∩ H（{arm['n_overlap_h']} 問）の中央との差：",
            "",
            *diff_table(
                {g: {**arm["groups"][g]["overlap_h"]} for g in GROUP_NAMES},
                "n_questions",
                lambda e: e.get("accuracy_p2p"),
                lambda e: e.get("accuracy_central"),
            ),
            "",
            "Q ∩ H の分解：",
            "",
            *segment_table_lines(
                {g: arm["groups"][g]["overlap_h"] for g in GROUP_NAMES}, lambda e: e["segments"]
            ),
            "",
            f"差の差（A − A 以外．Q ∩ H）：{fmt(arm['interaction_A_minus_nonA_overlap_h']['difference'], signed=True)} {fmt_ci(arm['interaction_A_minus_nonA_overlap_h'].get('ci95'))}（参考）",
        ]
    out += [
        "",
        "## 読み方の限界",
        "",
        "- B 群は，enron・energy・houston のように人名でない固有名詞も広く拾う（Iteration 2）．B と C の差は「質問が人名を含むか」と読めないので，主の読みは A と A 以外（B+C）に置く．",
        "- 群の間の差の差は参考であり，判定には使わない．群ごとの区間だけで「この群では差がある・無い」と結論しない．",
        "- test は P2P の構成を設計する過程で何度も結果を見た質問集合である（運用ルール 10）．",
        "- 中央の Q の実行は無いので，Q の P2P と中央の差は Q ∩ H（H の 3 回）だけで出した．",
        "- test の区間は問だけ，H・Q ∩ H の区間は実行の揺れを含む 2 段である．test の区間には H の流し直しの揺れ（上の最大値）が入っていない．",
        "",
    ]
    return "\n".join(out)


def main() -> int:
    """サブコマンド classify・aggregate を実行する．"""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("classify", help="質問を A・B・C に分ける（wafl-ctrl5 の CPU）")
    c.add_argument("--config", default="config.yaml")
    sub.add_parser("aggregate", help="既存の results を群ごとに集計する")
    args = parser.parse_args()
    if args.command == "classify":
        classify_main(Path(args.config))
        return 0
    return aggregate_main()


if __name__ == "__main__":
    sys.exit(main())
