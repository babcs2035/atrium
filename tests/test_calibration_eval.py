"""d0010 B3 の較正の指標（atrium.calibration_eval）の仕様：ECE（等幅・等数）・帰無の分布・debiased・Brier の分解・欠けの扱い・事後の較正．"""

from __future__ import annotations

import numpy as np
import pytest

from atrium import calibration_eval as ce


def lin(start: float, stop: float, num: int) -> ce.F64:
    return np.asarray(np.linspace(start, stop, num), dtype=np.float64)


def arr(values: list[float]) -> ce.F64:
    return np.asarray(values, dtype=np.float64)


def test_equal_width_ece_matches_hand_calculation() -> None:
    # 2 区間：[0, 0.5) に 0.2 が 2 件（正答率 0）・[0.5, 1] に 0.8 が 2 件（正答率 0.5）
    conf, y = arr([0.2, 0.2, 0.8, 0.8]), arr([0, 0, 1, 0])
    # (2/4)·|0.2−0| + (2/4)·|0.8−0.5| = 0.1 + 0.15
    assert ce.ece_equal_width(conf, y, bins=2) == pytest.approx(0.25)


def test_equal_mass_ece_matches_hand_calculation() -> None:
    # 確信度の昇順に 2 件ずつ：(0.1, 0.3)・正答率 0.5 → |0.2−0.5|，(0.7, 0.9)・正答率 1 → |0.8−1|
    conf, y = arr([0.9, 0.1, 0.7, 0.3]), arr([1, 0, 1, 1])
    assert ce.ece_equal_mass(conf, y, bins=2) == pytest.approx(0.5 * 0.3 + 0.5 * 0.2)


def test_constant_confidence_gives_gap_to_accuracy() -> None:
    conf, y = np.full(10, 0.7), arr([1, 1, 1, 1, 1, 0, 0, 0, 0, 0])
    assert ce.ece_equal_width(conf, y) == pytest.approx(0.2)
    assert ce.ece_equal_mass(conf, y, bins=1) == pytest.approx(0.2)


def test_confidence_one_falls_in_last_width_bin_and_zero_in_first() -> None:
    index = ce.bin_index_equal_width(arr([0.0, 1.0, 0.5]), bins=10)
    assert index.tolist() == [0, 9, 5]


def test_equal_mass_bins_differ_in_size_by_at_most_one() -> None:
    index = ce.bin_index_equal_mass(lin(0, 1, 17), bins=5)
    sizes = np.bincount(index)
    assert sizes.max() - sizes.min() <= 1


def test_null_distribution_is_positive_for_perfectly_calibrated_confidence() -> None:
    conf = lin(0.05, 0.95, 500)
    summary = ce.null_summary(conf, "width", 15, samples=300)
    assert summary["mean"] > 0.01
    assert summary["p95"] > summary["mean"]


def test_calibrated_synthetic_data_exceeds_null_p95_about_five_percent() -> None:
    rng = np.random.default_rng(0)
    conf = rng.uniform(0.05, 0.95, 800)
    null = ce.null_summary(conf, "width", 15, samples=400, seed=1)
    exceed = 0
    trials = 200
    for _ in range(trials):
        y = (rng.random(len(conf)) < conf).astype(np.float64)
        exceed += ce.ece_equal_width(conf, y, 15) > null["p95"]
    assert 0.0 <= exceed / trials <= 0.15


def test_overconfident_data_is_detected_above_null() -> None:
    rng = np.random.default_rng(2)
    conf = rng.uniform(0.6, 0.99, 2000)
    y = (rng.random(2000) < conf - 0.2).astype(np.float64)
    null = ce.null_summary(conf, "width", 15, samples=300)
    assert ce.ece_equal_width(conf, y, 15) > null["p95"] + 0.1


def test_debiased_ece_is_near_zero_for_calibrated_data_and_not_above_plugin() -> None:
    rng = np.random.default_rng(3)
    conf = rng.uniform(0.05, 0.95, 2000)
    y = (rng.random(2000) < conf).astype(np.float64)
    assert ce.ece_debiased(conf, y) < ce.ece_equal_mass(conf, y)
    assert ce.ece_debiased(conf, y) < 0.03


def test_ece_sweep_uses_one_bin_when_accuracy_is_decreasing_in_confidence() -> None:
    conf = lin(0.1, 0.9, 40)
    y = (conf < 0.5).astype(np.float64)
    value, bins = ce.ece_sweep(conf, y)
    assert bins == 1
    assert value == pytest.approx(abs(conf.mean() - y.mean()))


def test_ece_sweep_increases_bins_when_accuracy_is_monotone() -> None:
    conf = lin(0.05, 0.95, 100)
    y = (conf > 0.5).astype(np.float64)
    _, bins = ce.ece_sweep(conf, y)
    assert bins > 2


def test_brier_decomposition_is_exact_when_confidence_is_constant_within_bins() -> None:
    conf, y = arr([0.25, 0.25, 0.75, 0.75, 0.75]), arr([0, 1, 1, 1, 0])
    parts = ce.brier_decomposition(conf, y, bins=2)
    assert parts["residual"] == pytest.approx(0.0, abs=1e-12)
    assert parts["brier"] == pytest.approx(float(np.mean((conf - y) ** 2)))


def test_reliability_table_counts_every_question_once() -> None:
    conf = arr([0.0, 0.1, 0.55, 1.0])
    rows = ce.reliability_table(conf, arr([0, 0, 1, 1]), bins=4)
    assert sum(r["n"] for r in rows) == 4
    assert rows[1]["mean_conf"] is None


def test_drop_missing_removes_none_and_nan_and_counts_them() -> None:
    conf, y, dropped = ce.drop_missing([0.2, None, float("nan"), 0.9], [True, False, True, False])
    assert conf.tolist() == [0.2, 0.9]
    assert y.tolist() == [1.0, 0.0]
    assert dropped == 2


def test_platt_fit_removes_a_constant_overconfidence() -> None:
    rng = np.random.default_rng(4)
    conf = rng.uniform(0.5, 0.99, 3000)
    y = (rng.random(3000) < conf - 0.25).astype(np.float64)
    coef = ce.fit_platt(ce.logit(conf), y)
    after = ce.apply_platt(ce.logit(conf), coef)
    assert abs(after.mean() - y.mean()) < 0.01
    assert ce.ece_equal_width(after, y) < ce.ece_equal_width(conf, y)


def test_isotonic_output_is_monotone_and_in_unit_interval() -> None:
    rng = np.random.default_rng(5)
    conf = rng.uniform(0, 1, 500)
    y = (rng.random(500) < conf).astype(np.float64)
    model = ce.fit_isotonic(conf, y)
    out = model.predict(lin(-0.2, 1.2, 50))
    assert np.all(np.diff(out) >= -1e-12)
    assert out.min() >= 0.0
    assert out.max() <= 1.0


def test_bootstrap_interval_contains_point_estimate_and_is_reproducible() -> None:
    rng = np.random.default_rng(6)
    conf = rng.uniform(0.05, 0.95, 300)
    y = (rng.random(300) < conf).astype(np.float64)
    point = ce.ece_equal_width(conf, y)
    first = ce.bootstrap_interval(ce.ece_equal_width, conf, y, samples=200, seed=7)
    again = ce.bootstrap_interval(ce.ece_equal_width, conf, y, samples=200, seed=7)
    assert first == again
    assert first[0] <= first[1]
    assert first[0] < point + 0.05


def test_grouped_bootstrap_runs_with_groups() -> None:
    conf = lin(0.1, 0.9, 60)
    y = (conf > 0.5).astype(np.float64)
    groups = [f"g{i % 6}" for i in range(60)]
    low, high = ce.bootstrap_interval(ce.ece_equal_width, conf, y, samples=50, groups=groups)
    assert low <= high
