"""Iteration 74 の自信の低い質問だけ答え直す段（atrium.low_conf_reexplore）の仕様：発動・R-new・発動率の選び方・交差検証・C*_re の選択."""

from __future__ import annotations

import numpy as np
import pytest

from atrium.low_conf_reexplore import (
    RATE_GRID,
    cross_validated_reexplore,
    cstar_prefers_reanswer,
    cstar_trigger_score,
    pick_rate_and_tau,
    question_folds,
    rand_expectation,
    reexplore_outcomes,
    rjoint_choice,
    rnew_choice,
    rsep_choice,
    select_rate,
    trigger_threshold,
)


def test_rnew_switches_only_when_the_best_of_the_pooled_set_is_new() -> None:
    assert rnew_choice([0.2, 0.3, 0.1, 0.9, 0.4], n_original=3, original_choice=1) == 3


def test_rnew_keeps_original_choice_when_another_original_candidate_tops() -> None:
    # 標準化の集合が変わって元の候補の間で順位が入れ替わっても，元の V2 の選択（番号 1）のまま
    assert rnew_choice([0.9, 0.3, 0.1, 0.5, 0.4], n_original=3, original_choice=1) == 1


def test_rjoint_takes_the_pooled_maximum_and_prefers_the_earlier_on_ties() -> None:
    assert rjoint_choice([0.5, 0.5, 0.1]) == 0


def test_rsep_switches_when_the_new_only_probability_exceeds_the_original_p_hat() -> None:
    assert rsep_choice([0.3, 0.8], original_p_hat=0.6, n_original=3, original_choice=2) == 4
    assert rsep_choice([0.3, 0.5], original_p_hat=0.6, n_original=3, original_choice=2) == 2
    assert rsep_choice([], original_p_hat=0.6, n_original=3, original_choice=2) == 2


def test_trigger_threshold_fires_the_requested_share_with_strict_inequality() -> None:
    p = np.arange(100, dtype=np.float64) / 100
    tau = trigger_threshold(p, 0.10)
    assert int((p < tau).sum()) == 10


def test_select_rate_prefers_the_smaller_rate_within_the_tolerance() -> None:
    assert select_rate({0.05: 0.800, 0.10: 0.8015, 0.15: 0.8019, 0.20: 0.7}) == 0.05
    assert select_rate({0.05: 0.800, 0.10: 0.803, 0.15: 0.8019, 0.20: 0.7}) == 0.10


def test_reexplore_outcomes_uses_the_new_outcome_only_for_fired_questions() -> None:
    a_orig = np.array([1.0, 0.0, 1.0, 0.0])
    a_new = np.array([0.0, 1.0, 0.0, 1.0])
    fired = np.array([1.0, 1.0, 0.0, 0.0])
    assert reexplore_outcomes(a_orig, a_new, fired).tolist() == [0.0, 1.0, 1.0, 0.0]


def test_rand_expectation_mixes_the_two_outcomes_by_the_fired_rate() -> None:
    a_orig = np.array([1.0, 0.0])
    a_new = np.array([0.0, 1.0])
    assert rand_expectation(a_orig, a_new, 0.25).tolist() == pytest.approx([0.75, 0.25])


def test_question_folds_keep_each_inbox_in_one_fold_and_use_all_folds() -> None:
    banks = [f"inbox{i % 10}" for i in range(100)]
    folds = question_folds(banks)
    for name in set(banks):
        assert len({int(f) for b, f in zip(banks, folds, strict=True) if b == name}) == 1
    assert set(folds.tolist()) == {0, 1, 2, 3, 4}
    assert question_folds(banks).tolist() == folds.tolist()


def test_pick_rate_and_tau_chooses_the_rate_whose_fired_questions_gain_most() -> None:
    n = 200
    score = np.arange(n, dtype=np.float64) / n
    a_orig = np.ones(n)
    a_new = np.ones(n)
    # 下位 10% までは新しい回答が正しく，元の回答は誤り．10% を超える範囲では新しい回答が誤り
    a_orig[:20] = 0.0
    a_new[20:] = 0.0
    a_orig[20:] = 1.0
    rate, tau, acc = pick_rate_and_tau(score, a_orig, a_new, np.arange(n), RATE_GRID)
    assert rate == 0.10
    assert int((score < tau).sum()) == 20
    assert acc[0.10] > acc[0.20]


def test_cross_validated_reexplore_applies_train_selected_tau_to_outer_questions() -> None:
    n = 100
    score = np.arange(n, dtype=np.float64) / n
    a_orig = np.zeros(n)
    a_new = np.ones(n)
    folds = np.arange(n) % 5
    outcome, fired, chosen = cross_validated_reexplore(score, a_orig, a_new, folds)
    assert len(chosen) == 5
    # 常に新しい回答が正しいので，各分割は最大の発動率 0.20 を選び，外側の問の下位 20% 前後だけが発動する
    assert all(c["rate"] == 0.20 for c in chosen)
    assert 0.1 <= fired.mean() <= 0.3
    assert outcome.sum() == fired.sum()


def test_cstar_trigger_score_puts_not_written_answers_first_and_missing_scores_lowest() -> None:
    assert cstar_trigger_score(2.0, True, "S2") < cstar_trigger_score(-5.0, False, "S2")
    assert cstar_trigger_score(2.0, True, "S1") == 2.0
    assert cstar_trigger_score(None, False, "S1") < cstar_trigger_score(-1000.0, False, "S1")
    with pytest.raises(ValueError):
        cstar_trigger_score(0.0, False, "S3")


def test_cstar_reanswer_loses_when_it_is_a_not_written_answer() -> None:
    assert cstar_prefers_reanswer(1.0, 9.0, False, True) is False
    assert cstar_prefers_reanswer(-9.0, -10.0, True, False) is True


def test_cstar_reanswer_needs_strictly_higher_score_else_keeps_original() -> None:
    assert cstar_prefers_reanswer(1.0, 1.0, False, False) is False
    assert cstar_prefers_reanswer(1.0, 1.5, False, False) is True
    assert cstar_prefers_reanswer(None, 1.5, False, False) is False
    assert cstar_prefers_reanswer(1.0, None, False, False) is False
