"""d0009 B3 Iteration 25 の回答の選択の規則 S1〜S4（atrium.answer_select_eval）の仕様：特徴量の定義・同点の扱い・交差検証の分割・R3′ の再計算・選び方．"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from atrium.answer_select_eval import (
    FEATURE_NAMES,
    NOT_WRITTEN,
    S3_FEATURES,
    S4_FEATURES,
    V2_FEATURES,
    V2A_FEATURES,
    V2L_FEATURES,
    LinearSelector,
    QuestionCandidates,
    agreement_scores,
    apply_to_runs,
    baseline_choices,
    choice_target,
    choose_for,
    choose_index,
    cross_validated_choices,
    decide_improvement,
    fit_choice_selector,
    fit_selector,
    load_questions,
    paired_report,
    select_rule_by_accuracy,
    standardize_question,
    word_f1,
)
from atrium.select_eval import apply_rule, read_candidate_judgements, read_ce_features


def question(
    qid: str, bank: str, sources: list[str], correct: list[bool], **columns: list[float]
) -> QuestionCandidates:
    """特徴量を列ごと（名前 = 候補ごとの値）で渡して 1 問を作る．渡さない列は NaN（欠損）．"""
    raw = np.full((len(sources), len(FEATURE_NAMES)), np.nan)
    for name, values in columns.items():
        raw[:, FEATURE_NAMES.index(name)] = values
    return QuestionCandidates(qid, bank, tuple(sources), raw, tuple(correct), 0)


# ── 特徴量の定義 ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The email does not mention a phone number.", True),
        ("This information is NOT MENTIONED in the email.", True),
        ("There is no record of it.", True),
        ("Unable to find the date.", True),
        ("The phone number is 503/464-3822.", False),
        ("He knows nothing about it.", False),
    ],
)
def test_not_written_pattern_is_fixed_and_case_insensitive(text: str, expected: bool) -> None:
    assert bool(NOT_WRITTEN.search(text)) is expected


def test_word_f1_is_the_f1_of_normalised_word_sets() -> None:
    assert word_f1("Chris Foster, 503", "chris foster 503") == 1.0
    assert word_f1("a b", "c d") == 0.0
    assert word_f1("", "a") == 0.0
    # 集合 {a, b} と {b, c}: 重なり 1，適合率 = 再現率 = 1/2，F1 = 1/2
    assert word_f1("a b", "b c") == pytest.approx(0.5)


def test_agreement_is_the_best_f1_against_the_other_candidates() -> None:
    scores = agreement_scores(["a b", "a b", "x y"])
    assert scores == [1.0, 1.0, 0.0]
    assert agreement_scores(["only one"]) == [0.0]


def test_standardisation_is_within_the_question_with_population_std_and_missing_as_zero() -> None:
    q = question(
        "q",
        "a",
        ["a", "b", "c"],
        [True, False, False],
        ce_max=[1.0, 2.0, 3.0],
        not_written=[1.0, 0.0, 0.0],
        ce_top1=[np.nan, np.nan, np.nan],
    )
    x = standardize_question(q.raw, ("ce_max", "ce_top1", "not_written"))
    std = np.std([1.0, 2.0, 3.0])
    np.testing.assert_allclose(x[:, 0], (np.array([1.0, 2.0, 3.0]) - 2.0) / (std + 1e-9))
    assert x[:, 1].tolist() == [0.0, 0.0, 0.0]
    # 「書かれていない」型の表現は標準化しない
    assert x[:, 2].tolist() == [1.0, 0.0, 0.0]


def test_feature_sets_have_the_registered_sizes() -> None:
    assert len(S3_FEATURES) == 10
    assert len(S4_FEATURES) == 12


# ── 同点の扱い・選択 ──────────────────────────────────────────────────────────


def test_choose_index_treats_differences_within_1e6_as_ties_and_takes_the_earlier() -> None:
    assert choose_index([0.5, 0.5 + 5e-7, 0.1]) == 0
    assert choose_index([0.5, 0.5 + 2e-6, 0.1]) == 1
    assert choose_index([float("-inf"), float("-inf")]) == 0
    assert choose_index([float("-inf"), -3.0]) == 1


def test_s1_picks_the_candidate_with_the_best_answer_aware_score_and_ties_go_first() -> None:
    q = question("q", "a", ["a", "b", "c"], [False, True, False], ce_qa_max=[0.1, 0.9, 0.9])
    assert choose_for("S1", [q], None) == [1]


def test_questions_without_candidates_are_unanswered_and_counted_wrong() -> None:
    empty = question("e", "a", [], [])
    assert choose_for("S2", [empty], None) == [None]


# ── 学習・交差検証 ────────────────────────────────────────────────────────────


def separable_questions(n: int) -> list[QuestionCandidates]:
    """ce_max が高い候補だけが正解の問（学習で必ず選べる）．受信箱は 5 種類を巡る．"""
    out = []
    for i in range(n):
        top = i % 3
        scores = [0.1, 0.2, 0.3]
        scores[top] = 0.95
        out.append(
            question(
                f"q{i}",
                f"inbox{i % 5}",
                ["x", "y", "z"],
                [j == top for j in range(3)],
                ce_max=scores,
                ce_qa_max=scores,
                ce_ans=scores,
            )
        )
    return out


def test_logistic_selector_learns_the_feature_that_separates_correct_candidates() -> None:
    qs = separable_questions(40)
    selector = fit_selector("S3", qs)
    assert choose_for("S3", qs, selector) == [i % 3 for i in range(40)]


def test_cross_validation_never_trains_and_evaluates_on_the_same_inbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import atrium.answer_select_eval as module

    qs = separable_questions(50)
    seen: list[tuple[set[str], set[str]]] = []
    original = module.fit_selector

    def spy(rule: str, questions: Any) -> Any:
        selector = original(rule, questions)
        seen.append(({q.bank for q in questions}, set()))
        return selector

    monkeypatch.setattr(module, "fit_selector", spy)
    chosen = cross_validated_choices("S3", qs)
    assert len(seen) == module.CV_FOLDS
    # 5 種類の受信箱を 5 分割すると，各分割の学習には評価の受信箱が含まれない（学習の受信箱は 4 種類）
    assert all(len(train) == 4 for train, _ in seen)
    assert chosen == [i % 3 for i in range(50)]


# ── R3′ の再計算が select-eval と同じ選択になること ─────────────────────────────


def write_run(
    run: Path, rows: list[dict[str, Any]], ce: list[dict[str, Any]], judged: list[dict[str, Any]]
) -> None:
    """実行のディレクトリ（results.jsonl・ce_features.jsonl・ce_answer_features.jsonl・candidate_judgements.jsonl）を書く．"""
    run.mkdir(parents=True)
    (run / "results.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    (run / "ce_features.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in ce), encoding="utf-8"
    )
    answer = [
        {
            "qid": c["qid"],
            "index": c["index"],
            "source": c["source"],
            "ce_qa_max": c["ce_max"],
            "ce_ans": None,
        }
        for c in ce
    ]
    (run / "ce_answer_features.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in answer), encoding="utf-8"
    )
    (run / "candidate_judgements.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in judged), encoding="utf-8"
    )


def make_run(run: Path) -> None:
    """2 問・各 3 候補の実行．1 問目は ce_max の最高が 2 番目，2 問目は先頭と 2 番目が 1e-7 差の同点（先頭を採る）．"""
    answers = [
        ["Foo is 1", "Foo is 2", "not mentioned"],
        ["Bar is 3", "Bar is 3", "Baz"],
    ]
    rows, ce, judged = [], [], []
    ce_values = [[0.1, 0.8, 0.3], [0.5, 0.5 + 1e-7, 0.2]]
    correct = [[False, True, False], [True, True, False]]
    for qi, qid in enumerate(["q0", "q1"]):
        cands = [
            {
                "source": s,
                "answer": answers[qi][i],
                "unknown": False,
                "top_score": 0.1 * i,
                "probe_fused": 0.0,
                "bm25_max": 1.0,
                "rrf_max": 0.03,
                "avg_logprob": -0.1,
                "context_doc_ids": [],
            }
            for i, s in enumerate(["a", "b", "c"])
        ]
        rows.append({"qid": qid, "bank": "a", "error": None, "owner_answer": {"candidates": cands}})
        for i, s in enumerate(["a", "b", "c"]):
            ce.append(
                {
                    "qid": qid,
                    "index": i,
                    "source": s,
                    "ce_max": ce_values[qi][i],
                    "ce_top1": ce_values[qi][i],
                }
            )
            judged.append({"qid": qid, "index": i, "source": s, "correct": correct[qi][i]})
    write_run(run, rows, ce, judged)


def test_recomputed_r3p_matches_select_eval_up_to_ties(tmp_path: Path) -> None:
    run = tmp_path / "run"
    make_run(run)
    questions = load_questions(run)
    mine = baseline_choices(questions)
    existing = apply_rule(
        [json.loads(line) for line in (run / "results.jsonl").read_text().splitlines()],
        read_candidate_judgements(run / "candidate_judgements.jsonl"),
        "R3",
        read_ce_features(run / "ce_features.jsonl"),
        ignore_unknown=True,
    )
    # 1 問目は同じ．2 問目は 1e-7 差の同点で，新しいコードは先頭，既存の厳密な最大は 2 番目を採る
    assert mine == [1, 0]
    assert [o.chosen_index for o in existing] == [1, 1]


def test_apply_selects_with_the_fixed_rule_and_writes_the_chosen_candidates(tmp_path: Path) -> None:
    run = tmp_path / "run"
    make_run(run)
    selector = tmp_path / "answer_selector.json"
    selector.write_text(json.dumps({"chosen": "S1"}), encoding="utf-8")
    result = apply_to_runs(selector, [run], [], tmp_path / "out", f"{tmp_path}/")
    # S1 は ce_qa_max（このテストでは ce_max と同じ値）の最大．問 q1 の同点は先頭
    derived = [
        json.loads(line)
        for line in (tmp_path / "run_S1" / "results.jsonl").read_text().splitlines()
    ]
    assert [d["chosen_index"] for d in derived] == [1, 0]
    assert result["Q"]["n"] == 2
    assert result["Q"]["acc_new"] == 1.0


# ── 選び方・判定 ──────────────────────────────────────────────────────────────


def test_selection_prefers_unlearned_rules_within_0_002_and_s3_over_s4() -> None:
    acc = {"S1": 0.790, "S2": 0.700, "S3": 0.791, "S4": 0.792}
    assert select_rule_by_accuracy(acc)["chosen"] == "S1"
    acc = {"S1": 0.700, "S2": 0.700, "S3": 0.791, "S4": 0.792}
    assert select_rule_by_accuracy(acc)["chosen"] == "S3"
    acc = {"S1": 0.700, "S2": 0.700, "S3": 0.790, "S4": 0.793}
    assert select_rule_by_accuracy(acc)["chosen"] == "S4"


def test_improvement_needs_both_interval_lower_bounds_above_zero() -> None:
    both = {"bootstrap_ci95": [0.001, 0.01], "analytic_ci95": [0.002, 0.01]}
    assert decide_improvement(both) == "improved"
    assert (
        decide_improvement({"bootstrap_ci95": [0.001, 0.01], "analytic_ci95": [-0.001, 0.01]})
        == "undecided"
    )
    assert (
        decide_improvement({"bootstrap_ci95": [-0.01, -0.001], "analytic_ci95": [-0.01, -0.002]})
        == "worse"
    )


def test_paired_report_counts_discordant_pairs_and_uses_the_extended_interval() -> None:
    new = [True] * 60 + [False] * 40
    base = [True] * 50 + [False] * 10 + [True] * 5 + [False] * 35
    report = paired_report(new, base)
    assert report["b_only_new"] == 10
    assert report["c_only_base"] == 5
    assert report["delta"] == pytest.approx(0.05)
    # 実行の水準の揺れの項（σ²_u,P の 2 倍）を足すので，解析的な区間は問だけの区間より広い
    assert report["se_total"] > report["se_q"]


# ── V2a（Iteration 53：答えの有無の得点 a を V2 に足す） ─────────────────────────────


def test_v2a_features_are_v2_plus_a_at_the_end_and_feature_names_keep_old_indices() -> None:
    assert (*V2_FEATURES, "a") == V2A_FEATURES
    assert len(V2A_FEATURES) == 12
    assert FEATURE_NAMES[-2] == "a"
    assert FEATURE_NAMES.index("v") == len(S4_FEATURES)


def test_adding_the_a_column_does_not_change_the_v2_fit() -> None:
    qs = separable_questions(40)
    with_a = [
        QuestionCandidates(q.qid, q.bank, q.sources, q.raw.copy(), q.correct, q.unparsed)
        for q in qs
    ]
    for q in with_a:
        q.raw[:, FEATURE_NAMES.index("a")] = [3.0, -1.0, 7.0]
    before, after = fit_selector("V2", qs), fit_selector("V2", with_a)
    assert before.coef == after.coef
    assert before.intercept == after.intercept


def test_missing_a_is_zero_after_standardisation() -> None:
    q = question("q", "a", ["a", "b", "c"], [True, False, False])
    x = standardize_question(q.raw, V2A_FEATURES)
    assert x[:, -1].tolist() == [0.0, 0.0, 0.0]


def test_a_is_standardised_within_the_question() -> None:
    q = question("q", "a", ["a", "b", "c"], [True, False, False], a=[-16.8, -17.3, -17.3])
    x = standardize_question(q.raw, V2A_FEATURES)
    std = np.std([-16.8, -17.3, -17.3])
    np.testing.assert_allclose(
        x[:, -1], (np.array([-16.8, -17.3, -17.3]) + 17.1333333) / (std + 1e-9), rtol=1e-5
    )


def test_load_questions_reads_a_only_when_the_file_is_given(tmp_path: Path) -> None:
    run = tmp_path / "run"
    make_run(run)
    a_file = tmp_path / "answerability_features.jsonl"
    rows = [{"qid": "q0", "index": 0, "a": 1.5}, {"qid": "q0", "index": 1, "a": None}]
    a_file.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    col = FEATURE_NAMES.index("a")
    without = load_questions(run, need_answer_features=False)
    with_a = load_questions(run, need_answer_features=False, answerability_features=a_file)
    assert np.isnan(without[0].raw[:, col]).all()
    assert with_a[0].raw[0, col] == 1.5
    assert np.isnan(with_a[0].raw[1, col])


# ── V2L（Iteration 71：一覧の検証の選好 lw を V2 に足す） ─────────────────────────────


def with_lw(qs: list[QuestionCandidates], values: list[float]) -> list[QuestionCandidates]:
    """全問の lw の列を同じ値にした写し．"""
    out = [
        QuestionCandidates(q.qid, q.bank, q.sources, q.raw.copy(), q.correct, q.unparsed)
        for q in qs
    ]
    for q in out:
        q.raw[:, FEATURE_NAMES.index("lw")] = values
    return out


def test_v2l_features_are_v2_plus_lw_at_the_end_and_old_indices_are_kept() -> None:
    assert (*V2_FEATURES, "lw") == V2L_FEATURES
    assert len(V2L_FEATURES) == 12
    assert FEATURE_NAMES[-1] == "lw" and FEATURE_NAMES[-2] == "a"
    assert FEATURE_NAMES.index("v") == len(S4_FEATURES)
    assert FEATURE_NAMES.index("a") == len(S4_FEATURES) + 1


def test_missing_lw_is_zero_after_standardisation_and_lw_is_standardised_within_the_question() -> (
    None
):
    q = question("q", "a", ["a", "b", "c"], [True, False, False])
    assert standardize_question(q.raw, V2L_FEATURES)[:, -1].tolist() == [0.0, 0.0, 0.0]
    q = question("q", "a", ["a", "b", "c"], [True, False, False], lw=[-0.1, -2.3, -3.0])
    x = standardize_question(q.raw, V2L_FEATURES)[:, -1]
    lw = np.array([-0.1, -2.3, -3.0])
    np.testing.assert_allclose(x, (lw - lw.mean()) / (lw.std() + 1e-9), rtol=1e-6)


def test_without_lw_the_v2_choices_are_unchanged_whatever_the_lw_column_holds() -> None:
    # (vi) 回帰：lw の列が無い（欠損）か，どんな値でも，V2 の学習・選択は従来と全問同じ
    qs = separable_questions(40)
    filled = with_lw(qs, [3.0, -1.0, 7.0])
    before, after = fit_selector("V2", qs), fit_selector("V2", filled)
    assert before.coef == after.coef and before.intercept == after.intercept
    assert choose_for("V2", qs, before) == choose_for("V2", filled, after)
    assert cross_validated_choices("V2", qs) == cross_validated_choices("V2", filled)


def test_v2l_with_all_lw_missing_selects_the_same_as_v2_with_zero_weight_on_lw() -> None:
    qs = separable_questions(40)
    v2, v2l = fit_selector("V2", qs), fit_selector("V2L", qs)
    assert v2l.features == V2L_FEATURES
    assert v2l.coef[-1] == 0.0
    assert choose_for("V2L", qs, v2l) == choose_for("V2", qs, v2)
    assert cross_validated_choices("V2L", qs) == cross_validated_choices("V2", qs)


def test_v2l_learns_lw_when_it_separates_the_correct_candidate() -> None:
    qs = []
    for i in range(40):
        top = i % 3
        lw = [-3.0, -3.0, -3.0]
        lw[top] = -0.1
        qs.append(
            question(f"q{i}", f"inbox{i % 5}", ["x", "y", "z"], [j == top for j in range(3)], lw=lw)
        )
    selector = fit_selector("V2L", qs)
    assert selector.coef[-1] > 0.5
    assert choose_for("V2L", qs, selector) == [i % 3 for i in range(40)]


def test_load_questions_reads_lw_only_when_the_file_is_given(tmp_path: Path) -> None:
    run = tmp_path / "run"
    make_run(run)
    lw_file = tmp_path / "listwise_features.jsonl"
    rows = [
        {
            "qid": "q0",
            "rotation": r,
            "order": list(order),
            "logprobs": {"A": -0.1, "B": -3.0, "C": -3.0},
            "floor": -3.0,
            "error": None,
        }
        for r, order in enumerate(((0, 1, 2), (1, 2, 0), (2, 0, 1)))
    ]
    lw_file.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    col = FEATURE_NAMES.index("lw")
    without = load_questions(run, need_answer_features=False)
    with_lw_file = load_questions(run, need_answer_features=False, listwise_features=lw_file)
    assert np.isnan(without[0].raw[:, col]).all()
    # 各候補が各記号に 1 回ずつ置かれるので，A だけが高い入力では 3 候補の lw は等しい
    assert np.isfinite(with_lw_file[0].raw[:, col]).all()
    assert np.ptp(with_lw_file[0].raw[:, col]) < 1e-9
    assert np.isnan(with_lw_file[1].raw[:, col]).all()


def test_dev_gate_boundary_is_2171_of_2948_given_v2_at_2153() -> None:
    import importlib.util

    script = Path(__file__).resolve().parents[1] / "scripts" / "d0010" / "b2f_verdict.py"
    spec = importlib.util.spec_from_file_location("b2f_verdict", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.passes_dev_gate(2170, 2153, 2948) is False
    assert module.passes_dev_gate(2171, 2153, 2948) is True


# ── Iteration 69：条件付きロジット（CLg・CLq）と全体の標準化（PWg） ──────────────────────────


def choice_training_questions(n: int) -> list[QuestionCandidates]:
    """ce_max・ce_top1・log_chars が正解を示す学習用の問（正解は 3 候補の先頭）．"""
    rng = np.random.default_rng(0)
    out = []
    for i in range(n):
        noise = rng.normal(size=(3, 3))
        noise[0] += 1.0
        out.append(
            question(
                f"q{i}",
                f"b{i % 7}",
                ["a", "b", "c"],
                [True, False, False],
                ce_max=list(noise[:, 0]),
                ce_top1=list(noise[:, 1]),
                log_chars=list(noise[:, 2]),
            )
        )
    return out


def candidate_triple(c_ce_max: float, c_ce_top1: float) -> QuestionCandidates:
    """候補 A・B は固定で，3 番目の候補 C の特徴量だけを替えた 1 問（agree などは欠損 → 0）．"""
    return question(
        "q",
        "b",
        ["a", "b", "c"],
        [True, False, False],
        ce_max=[2.0, 0.0, c_ce_max],
        ce_top1=[0.0, 1.5, c_ce_top1],
    )


def test_clg_preference_between_two_candidates_ignores_the_third_candidate() -> None:
    selector = fit_choice_selector("CLg", choice_training_questions(60))
    ratios = []
    for c in [(0.0, 0.0), (10.0, 0.0), (0.0, 10.0), (-5.0, 3.0)]:
        p = selector.probabilities(candidate_triple(*c))
        ratios.append(np.log(p[0] / p[1]))
    assert ratios == pytest.approx([ratios[0]] * len(ratios))


def test_v2_form_flips_the_choice_between_two_candidates_when_the_third_changes() -> None:
    # V2 の 1 問の中の標準化では，3 番目の候補で標準偏差が変わり A と B の順位が入れ替わる（IIA を満たさない）
    selector = LinearSelector("V2", ("ce_max", "ce_top1"), (1.0, 1.0), 0.0)
    p_a_heavy = selector.probabilities(candidate_triple(10.0, 0.0))
    p_b_heavy = selector.probabilities(candidate_triple(0.0, 10.0))
    assert p_a_heavy[0] < p_a_heavy[1]
    assert p_b_heavy[0] > p_b_heavy[1]


def test_choice_target_is_none_without_a_correct_candidate_and_dropped_from_training() -> None:
    questions = choice_training_questions(30)
    no_correct = question(
        "none",
        "b0",
        ["a", "b", "c"],
        [False, False, False],
        ce_max=[9.0, -9.0, 0.0],
        ce_top1=[5.0, 1.0, 3.0],
        log_chars=[1.0, 2.0, 3.0],
    )
    assert choice_target(no_correct) is None
    # CLq の標準化は 1 問の中で閉じるので，正解の無い問を足しても係数は変わらない
    base = fit_choice_selector("CLq", questions)
    with_extra = fit_choice_selector("CLq", [*questions, no_correct])
    assert with_extra.coef == pytest.approx(base.coef)


def test_choice_target_is_uniform_over_the_correct_candidates() -> None:
    two_correct = question("q", "b", ["a", "b", "c"], [True, False, True])
    target = choice_target(two_correct)
    assert target is not None
    assert list(target) == pytest.approx([0.5, 0.0, 0.5])


def test_clg_picks_the_first_candidate_when_all_features_are_identical() -> None:
    selector = fit_choice_selector("CLg", choice_training_questions(40))
    same = question(
        "q",
        "b",
        ["a", "b", "c"],
        [False, True, False],
        ce_max=[1.0, 1.0, 1.0],
        ce_top1=[2.0, 2.0, 2.0],
    )
    assert choose_index(selector.probabilities(same)) == 0


def test_choice_forms_record_form_and_global_statistics_in_json() -> None:
    questions = choice_training_questions(40)
    clg = fit_choice_selector("CLg", questions).to_json()
    clq = fit_choice_selector("CLq", questions).to_json()
    assert clg["form"] == "CLg"
    assert len(clg["mean"]) == len(clg["std"]) == len(V2_FEATURES)
    assert clq["form"] == "CLq"
    assert "mean" not in clq
    assert "form" not in fit_selector("V2", questions).to_json()
