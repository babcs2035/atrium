"""d0010 B2（Iteration 53・値 feature）：答えの有無の得点 a を V2 の特徴量に足した V2a の dev のゲート・H4 の判定・記述の集計（判定の語は書かず，数値と事前登録の条件の真偽だけ）．

使い方（リポジトリの直下．a は Iteration 52 の results/d0010_b2_scores/*/answerability_features.jsonl をそのまま使う．GPU は使わない）:
    uv run python scripts/d0010/b2f_verdict.py dev     # G0・G-A・dev のゲート・記述 → results/d0010_b2_feature/dev.json（gates.json）
    #   ゲートを通ったときだけ固定の重み answer_verifier_a_selector.json を書く．通らなければ以降の段階は進めない
    uv run python scripts/d0010/b2f_verdict.py apply   # H4・H3 に当てはめ，派生の実行 results/d0010_b2_h{4,3}_V2a を書く（dev のゲートを通ったときだけ）
    #   （wafl500〜509 の qwen3:8b で）bash scripts/d0010/b2f_post.sh judge   # 選択が替わった問だけの 3 分類
    uv run python scripts/d0010/b2f_verdict.py final   # h4.json・h3.json・verdict.json（ゲートが落ちていれば「不採用（dev のゲートを通らない）」）

規則（journal の Iteration 53．事前に固定）:
- V2a = V2 の 11 特徴量 ＋ a（1 問の 3 候補の中で標準化．欠損は 0）．ロジスティック回帰・分割・選び方は V2 と同じ．棄権は入れない．
- dev のゲート：V2a − V2 の dev の正答率（交差検証の外側の予測）の増分 ≥ +0.006（2,948 問で 18 問以上．V2a の正解 2,171 問以上）．
- H-B2a（H4．dev のゲートを通ったときだけ）：d0009 B3 と同じ `decide_improvement` で「改善」かつ作り話の割合の増分 ≤ +0.005 なら採用．
統計は既存の実装：`atrium.answer_select_eval.paired_report`・`decide_improvement`（ブートストラップ 10,000 回・種 53．`atrium.verdict`）・
`atrium.analysis.mcnemar_exact`・`atrium.fabrication_eval`（3 分類）・`a2_verdict.paired_accuracy`・`b2_verdict.auroc`．
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import answerability as ab
from atrium import fabrication_eval as fe
from atrium.analysis import read_results
from atrium.select_eval import CANDIDATE_JUDGEMENTS, candidate_ceilings, segment_table

RESULTS = Path("results")
OUT = RESULTS / "d0010_b2_feature"
LABELS = OUT / "labels"
SCORES = RESULTS / "d0010_b2_scores"
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
VERIFY_DEV_JSON = RESULTS / "d0009_b3_verify" / "verify_dev.json"
A_SELECTOR = OUT / "answer_verifier_a_selector.json"
DEV_RUN = RESULTS / "d0009_b3s_dev"
H4_RUN = RESULTS / "d0010_a2_h4_base"
H4_BASE_DERIVED = RESULTS / "d0010_a2_h4_base_V2"
H4_BASE_LABELS = RESULTS / "d0010_a2_dp_adverts" / "labels"
H4_DERIVED = RESULTS / "d0010_b2_h4_V2a"
H3_RUN = RESULTS / "d0009_b3icl_h3_rrf"
H3_BASE_DERIVED = RESULTS / "d0009_b3icl_h3_rrf_V2"
H3_DERIVED = RESULTS / "d0010_b2_h3_V2a"
BOOTSTRAP_SEED = 53
# 事前登録の答えの有無のプロンプトの sha256（tests/test_answerability.py と同じ）
EXPECTED_PROMPT_SHA256 = "ff4b436073dc7ddd873d01eab6acc55197dd1de0f8f42ff3ff0bd8d7b71c0d9d"
# dev のゲート：V2a − V2 の正答率の増分の下限（d0010 B2 の判定の骨子 (a)）
DEV_GATE_MIN_GAIN = 0.006
# G0：dev の V2 の正解数（verify_dev.json）・H4 の V2 の問数
# G-A：得点の無い候補の割合の上限・G-L：H4 で選択が替わった問の 3 分類の失敗・未判定の割合の上限
MAX_NO_SCORE_RATE = 0.005
MAX_UNJUDGED_RATE = 0.01
# 採用の条件：作り話の割合の増分の上限（d0009 B3 の取り込みの条件と同じ）
MAX_FABRICATION_INCREASE = 0.005
COL = {name: i for i, name in enumerate(fe.COLUMNS)}


def passes_dev_gate(v2a_correct: int, v2_correct: int, n: int) -> bool:
    """dev のゲート：V2a − V2 の正答率の増分 ≥ +0.006（2,948 問・V2 が 2,153 問なら V2a は 2,171 問以上で通過，2,170 問は不通過）．"""
    return (v2a_correct - v2_correct) / n >= DEV_GATE_MIN_GAIN


def a_path(run: Path) -> Path:
    """実行の答えの有無の得点のファイル（Iteration 52．計算し直さない）．"""
    return SCORES / run.name / ab.ANSWERABILITY_FEATURES


def load(run: Path) -> list[ase.QuestionCandidates]:
    """実行の候補の特徴量（v と a を含む）．"""
    return ase.load_questions(
        run,
        need_answer_features=False,
        verify_features=run / "verify_features.jsonl"
        if run != DEV_RUN
        else RESULTS / "d0009_b3v_dev" / "verify_features.jsonl",
        answerability_features=a_path(run),
    )


def oof_probabilities(
    rule: str, questions: Sequence[ase.QuestionCandidates]
) -> tuple[list[int | None], list[list[float]]]:
    """受信箱で束ねた 5 分割の外側の選択と候補ごとの確率（`cross_validated_choices` と同じ分割・同じ学習）．"""
    from sklearn.model_selection import GroupKFold

    groups = [q.bank for q in questions]
    chosen: list[int | None] = [None] * len(questions)
    probs: list[list[float]] = [[] for _ in questions]
    for train, test in GroupKFold(n_splits=ase.CV_FOLDS).split(
        np.arange(len(questions)), groups=groups
    ):
        selector = ase.fit_selector(rule, [questions[i] for i in train])
        for i in test:
            q = questions[i]
            if q.sources:
                probs[i] = selector.probabilities(q)
                chosen[i] = ase.choose_index(probs[i])
    return chosen, probs


def raw_a_control(questions: Sequence[ase.QuestionCandidates]) -> int:
    """対照 V2a_raw（dev だけ）：a を 1 問の中で標準化せず生の値のまま V2 の 11 特徴量に足した交差検証の外側の正解数（欠損は 0．同じ設定）．"""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold

    col = ase.FEATURE_NAMES.index(ase.A_FEATURE)

    def design(q: ase.QuestionCandidates) -> Any:
        base = ase.standardize_question(q.raw, ase.V2_FEATURES)
        a = np.nan_to_num(q.raw[:, col], nan=0.0).reshape(-1, 1)
        return np.hstack([base, a])

    groups = [q.bank for q in questions]
    chosen: list[int | None] = [None] * len(questions)
    for train, test in GroupKFold(n_splits=ase.CV_FOLDS).split(
        np.arange(len(questions)), groups=groups
    ):
        usable = [questions[i] for i in train if questions[i].sources]
        x = np.concatenate([design(q) for q in usable])
        y = np.asarray([float(c) for q in usable for c in q.correct])
        model = LogisticRegression(C=ase.LR_C, random_state=ase.LR_SEED, max_iter=ase.LR_MAX_ITER)
        model.fit(x, y)
        for i in test:
            q = questions[i]
            if q.sources:
                chosen[i] = ase.choose_index(list(model.decision_function(design(q))))
    return sum(o.correct for o in ase.outcomes_of(questions, chosen))


def no_score_gate(run: Path) -> dict[str, Any]:
    """G-A：a の無い候補の割合（失敗・文脈長の超過・yes/no が上位に無い・ファイルに無い）．"""
    questions = load(run)
    scores = ase.read_answerability_scores(a_path(run))
    keys = [(q.qid, i) for q in questions for i in range(len(q.sources))]
    missing = sum(scores.get(k) is None for k in keys)
    return {
        "n_candidates": len(keys),
        "n_no_score": missing,
        "no_score_rate": missing / max(1, len(keys)),
        "passed": bool(missing / max(1, len(keys)) < MAX_NO_SCORE_RATE),
    }


def read_chosen(derived: Path) -> dict[str, int | None]:
    """派生の実行の qid → chosen_index．"""
    with (derived / "results.jsonl").open(encoding="utf-8") as f:
        return {j["qid"]: j["chosen_index"] for j in map(json.loads, f) if j}


def fixed_v2_choices(questions: Sequence[ase.QuestionCandidates]) -> list[int | None]:
    """固定した V2 の重み（answer_verifier_selector.json）での選択．"""
    _, selector = ase.load_selector(V2_SELECTOR)
    return ase.choose_for("V2", questions, selector)


def g0_reference(run: Path, base_derived: Path) -> dict[str, Any]:
    """G0 の一部：固定の V2 の選択が既存の派生の実行（V2）と全問で一致するか．"""
    questions = load(run)
    chosen = fixed_v2_choices(questions)
    reference = read_chosen(base_derived)
    differs = [q.qid for q, c in zip(questions, chosen, strict=True) if reference.get(q.qid) != c]
    return {"n": len(questions), "n_differ": len(differs), "identical": not differs}


# ── dev ───────────────────────────────────────────────────────────────────────


def dev_stage() -> dict[str, Any]:
    """G0・G-A・dev のゲート・記述を書く．通ったときだけ全 dev で学習し直した重みを固定する．"""
    # scripts/d0009/b2_verdict.py と同名のため，テストの読み込みで衝突しないよう実行時に読む
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from b2_verdict import auroc

    dev = load(DEV_RUN)
    base = ase.existing_r3p_outcomes(DEV_RUN, dev)
    expected = json.loads(VERIFY_DEV_JSON.read_text(encoding="utf-8"))["G_D"]["dev_accuracy"]["V2"]
    v2_chosen, v2_probs = oof_probabilities("V2", dev)
    v2a_chosen, v2a_probs = oof_probabilities("V2a", dev)
    v2 = ase.outcomes_of(dev, v2_chosen)
    v2a = ase.outcomes_of(dev, v2a_chosen)
    v2_correct, v2a_correct = ase.accuracy_of(v2)["correct"], ase.accuracy_of(v2a)["correct"]
    n = len(dev)
    # G0：a を読んだ状態で V2 が従来と同じ・H4 の固定の V2 の選択が従来の派生の実行と一致（H3 は記述の前提）
    g0 = {
        "dev_v2_correct": v2_correct,
        "dev_v2_correct_expected": expected["correct"],
        "dev_v2_cv_matches_reference": bool(
            v2_chosen == ase.cross_validated_choices("V2", dev)
            and v2_correct == expected["correct"]
        ),
        "h4_fixed_v2_vs_base_V2": g0_reference(H4_RUN, H4_BASE_DERIVED),
        "h3_fixed_v2_vs_base_V2_description_only": g0_reference(H3_RUN, H3_BASE_DERIVED),
    }
    g0["passed"] = bool(
        g0["dev_v2_cv_matches_reference"] and g0["h4_fixed_v2_vs_base_V2"]["identical"]
    )
    g_a = {
        "dev": no_score_gate(DEV_RUN),
        "h4": no_score_gate(H4_RUN),
        "prompt_sha256": ab.prompt_sha256(),
        "prompt_sha256_expected": EXPECTED_PROMPT_SHA256,
    }
    g_a["passed"] = bool(
        g_a["dev"]["passed"]
        and g_a["h4"]["passed"]
        and g_a["prompt_sha256"] == EXPECTED_PROMPT_SHA256
    )
    gate_passed = passes_dev_gate(v2a_correct, v2_correct, n)
    # 記述：候補の水準の AUROC の増分（交差検証の外側の確率．Pencina ら 2012）
    labels = [c for q in dev for c in q.correct]
    owner = [q.sources[i] == q.bank for q in dev for i in range(len(q.sources))]
    p_v2 = [p for ps in v2_probs for p in ps]
    p_v2a = [p for ps in v2a_probs for p in ps]
    auroc_inc = {
        name: {
            "v2": auroc(
                [c for c, o in zip(labels, owner, strict=True) if keep(o)],
                [p for p, o in zip(p_v2, owner, strict=True) if keep(o)],
            ),
            "v2a": auroc(
                [c for c, o in zip(labels, owner, strict=True) if keep(o)],
                [p for p, o in zip(p_v2a, owner, strict=True) if keep(o)],
            ),
        }
        for name, keep in (
            ("all", lambda o: True),
            ("owner", lambda o: o),
            ("non_owner", lambda o: not o),
        )
    }
    full = ase.fit_selector("V2a", dev)
    result: dict[str, Any] = {
        "preregistration": "journal Iteration 53 / d0010 B2 feature",
        "n_dev": n,
        "G0": g0,
        "G_A": g_a,
        "dev_accuracy": {"V2": ase.accuracy_of(v2), "V2a": ase.accuracy_of(v2a)},
        "gain_correct": v2a_correct - v2_correct,
        "gain": (v2a_correct - v2_correct) / n,
        "min_gain": DEV_GATE_MIN_GAIN,
        "gate_min_correct": v2_correct + int(np.ceil(DEV_GATE_MIN_GAIN * n - 1e-12)),
        "dev_gate_passed": bool(gate_passed),
        "paired_v2a_vs_v2": ase.paired_report([o.correct for o in v2a], [o.correct for o in v2]),
        "n_chosen_changed": sum(
            a.chosen_index != b.chosen_index for a, b in zip(v2a, v2, strict=True)
        ),
        "segments": {"V2": segment_table(v2), "V2a": segment_table(v2a)},
        "ceilings": candidate_ceilings(
            read_results(DEV_RUN / "results.jsonl"),
            ase.read_candidate_judgements(DEV_RUN / CANDIDATE_JUDGEMENTS),
            base,
        ),
        "candidate_auroc_oof_v2_vs_v2a": auroc_inc,
        "a_coefficient_full_dev_fit": dict(zip(full.features, full.coef, strict=True)),
        "control_v2a_raw_correct": raw_a_control(dev),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    gates = {
        "G0": g0,
        "G_A": g_a,
        "dev_gate_passed": result["dev_gate_passed"],
        "passed": bool(g0["passed"] and g_a["passed"] and gate_passed),
    }
    (OUT / "gates.json").write_text(json.dumps(gates, indent=1), encoding="utf-8")
    if gates["passed"]:
        doc = {
            "chosen": "V2a",
            "trained_on": f"dev ({n} questions; {DEV_RUN})",
            "model": f"LogisticRegression(C={ase.LR_C}, random_state={ase.LR_SEED}, penalty=l2)",
            "not_written_pattern": ase.NOT_WRITTEN_PATTERN,
            "answerability_prompt_sha256": ab.prompt_sha256(),
            "weights": {"V2a": full.to_json()},
        }
        doc["chosen_sha256"] = hashlib.sha256(
            json.dumps(doc["weights"]["V2a"], sort_keys=True).encode()
        ).hexdigest()
        A_SELECTOR.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    return {k: result[k] for k in ("dev_accuracy", "gain_correct", "gain", "dev_gate_passed")} | {
        "gates_passed": gates["passed"]
    }


def final_stage() -> dict[str, Any]:
    """verdict.json を書く．ゲート（G0・G-A・dev）が落ちていれば H4 に当てはめず「不採用（dev のゲートを通らない）」とする．"""
    gates = json.loads((OUT / "gates.json").read_text(encoding="utf-8"))
    if not gates["passed"]:
        dev = json.loads((OUT / "dev.json").read_text(encoding="utf-8"))
        verdict = {
            "preregistration": "journal Iteration 53 / d0010 B2 feature",
            "gates_passed": False,
            "G0_passed": gates["G0"]["passed"],
            "G_A_passed": gates["G_A"]["passed"],
            "dev_gate_passed": gates["dev_gate_passed"],
            "dev_v2a_minus_v2_correct": dev["gain_correct"],
            "dev_gate_min_correct": dev["gate_min_correct"],
            "applied_to_h4": False,
            "verdict": "不採用（dev のゲートを通らない）",
        }
        (OUT / "verdict.json").write_text(
            json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        return verdict
    raise SystemExit(
        "dev のゲートを通った場合の H4 への当てはめは未実装（journal Iteration 53 の規則に従い実装する）"
    )


def main() -> None:
    """段階（dev・final．apply は dev のゲートを通ったときだけ実装する）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["dev", "final"])
    args = parser.parse_args()
    if args.stage == "dev":
        print(json.dumps(dev_stage(), indent=1, ensure_ascii=False))
    else:
        print(json.dumps(final_stage(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
