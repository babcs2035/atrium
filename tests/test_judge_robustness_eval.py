"""d0010 B4 の判定モデル替えの集計（atrium.judge_robustness_eval）の仕様：一意の項目へのまとめと展開・κ・DiD・未判定の扱い．"""

from __future__ import annotations

import numpy as np
import pytest

from atrium import judge_robustness_eval as jr
from atrium import rerun_variance as rv


def test_same_answer_in_two_arms_becomes_one_item_with_both_appearances() -> None:
    runs = {
        "P": {"p1": [("q1", "ans", True), ("q2", "x", False)]},
        "C": {"c1": [("q1", "ans", True), ("q2", "y", True)]},
    }
    items = jr.collect_unique_items(runs)
    assert len(items) == 3  # (q1, ans) は 1 件，q2 は回答が違うので 2 件
    shared = next(i for i in items if i.answer == "ans")
    assert shared.appearances == [("P", "p1"), ("C", "c1")]
    assert shared.existing == {"p1": True, "c1": True}


def test_same_answer_for_different_questions_stays_separate() -> None:
    items = jr.collect_unique_items({"P": {"p1": [("q1", "a", None), ("q2", "a", None)]}})
    assert len(items) == 2


def test_expand_labels_returns_label_per_run_and_none_when_missing() -> None:
    rows = {"p1": [("q1", "a"), ("q2", "b")], "c1": [("q1", "a")]}
    labels = {jr.item_key("q1", "a"): True}
    out = jr.expand_labels(rows, labels)
    assert out == {"p1": {"q1": True, "q2": None}, "c1": {"q1": True}}


def test_correct_vector_counts_none_as_wrong_and_reports_count() -> None:
    vector, n_none = jr.correct_vector({"a": True, "b": None, "c": False}, ["a", "b", "c"])
    assert vector.tolist() == [1.0, 0.0, 0.0]
    assert n_none == 1


def test_agreement_kappa_matches_hand_calculation() -> None:
    # 10 件：両方正 4・旧だけ正 1・新だけ正 1・両方誤 4 → 一致 0.8，pa = pb = 0.5，期待 0.5，κ = (0.8 − 0.5) / 0.5 = 0.6
    old = [True] * 5 + [False] * 5
    new = [True] * 4 + [False] + [True] + [False] * 4
    result = jr.agreement(old, new)
    assert result["agree"] == pytest.approx(0.8)
    assert result["kappa"] == pytest.approx(0.6)
    assert (result["old_correct_new_wrong"], result["old_wrong_new_correct"]) == (1, 1)


def test_did_interval_is_zero_when_new_judge_equals_old() -> None:
    rng = np.random.default_rng(0)
    y_p = (rng.random((3, 200)) < 0.8).astype(np.float64)
    y_c = (rng.random((3, 200)) < 0.82).astype(np.float64)
    low, high = jr.did_bootstrap(y_p, y_c, y_p.copy(), y_c.copy(), samples=500)
    assert (low, high) == (0.0, 0.0)


def test_did_point_estimate_matches_difference_of_deltas() -> None:
    rng = np.random.default_rng(1)
    old_p, old_c = (
        (rng.random((3, 300)) < 0.8).astype(np.float64),
        (rng.random((3, 300)) < 0.8).astype(np.float64),
    )
    new_p, new_c = np.clip(old_p + 0.0, 0, 1), old_c.copy()
    new_p[:, :30] = 1.0  # 新しい判定だけ P の 30 問を正解にする
    did = (new_p.mean() - new_c.mean()) - (old_p.mean() - old_c.mean())
    low, high = jr.did_bootstrap(old_p, old_c, new_p, new_c, samples=2000)
    assert low <= did <= high
    assert did > 0
    # 既存の 2 段のブートストラップに（新 − 旧）の行列を渡した値と同じ（同じ種）
    assert (low, high) == rv.two_stage_bootstrap(new_p - old_p, new_c - old_c, 2000, jr.B4_SEED)


def test_discordance_rates_split_by_direction() -> None:
    old = np.array([[0.0, 1.0, 1.0, 0.0]])
    new = np.array([[1.0, 0.0, 1.0, 0.0]])
    assert jr.discordance_rates(old, new) == (0.25, 0.25)


def test_kappa_from_counts_equals_cohen_kappa() -> None:
    old = [True] * 5 + [False] * 5
    new = [True] * 4 + [False] + [True] + [False] * 4
    k = jr.kappa_from_counts(*(np.array([c], dtype=np.float64) for c in (4, 1, 1, 4)))
    assert float(k[0]) == pytest.approx(float(jr.agreement(old, new)["kappa"]))
