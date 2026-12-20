"""公開情報への差分プライバシーの雑音・マスク（d0010 A2．`atrium.dp_advert_eval`）の仕様：感度の上限，ε = ∞ の恒等，種での再現，選び方の規則．合成データだけを使う．"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from atrium.dp_advert_eval import (
    COMBINED,
    GAUSSIAN,
    LAPLACE,
    MASK,
    MAX_TERMS_PER_EMAIL,
    Defense,
    derive_data,
    device_document_frequencies,
    dp_centers,
    dp_lloyd,
    gaussian_sigma,
    laplace_public_stats,
    laplace_scale,
    masked_public_stats,
    published_sum,
    select_s_half,
    select_s_sel,
    truncated_term_matrix,
    zcdp_rho,
)
from atrium.frontier_core import FrontierData
from atrium.frontier_methods import PUBLIC_TERM_STATS_KEY, cori_weights, term_index
from tests.test_frontier import _data

DIM = 4
V = 64_000


def _wide_data(n_docs: int = 6, n_terms: int = 150) -> FrontierData:
    """各メールが重複なしで n_terms 語を持つデータ（寄与の制限 L = 100 を超える）．受信箱ごとに語の一部が共通．"""
    data = _data()
    data.summary_tokens = [
        [[f"term{(i * 7 + j) % 400:03d}" for j in range(n_terms)] for i in range(n_docs)]
        for _ in data.names
    ]
    return data


# ── 感度・雑音の大きさ ───────────────────────────────────────────────────


def test_laplace_scale_is_sensitivity_over_epsilon_and_zero_for_infinite_epsilon() -> None:
    assert laplace_scale(2.0, 100) == 50.0
    assert laplace_scale(math.inf) == 0.0


@pytest.mark.parametrize("epsilon", [0.5, 1.0, 2.0, 4.0, 8.0])
def test_zcdp_rho_converts_back_to_the_requested_epsilon(epsilon: float) -> None:
    rho = zcdp_rho(epsilon, 1e-5)
    assert rho + 2 * math.sqrt(rho * math.log(1e-5**-1)) == pytest.approx(epsilon)


@pytest.mark.parametrize("epsilon", [0.5, 2.0, 8.0])
def test_gaussian_sigma_spends_the_whole_rho_over_two_releases_per_iteration(
    epsilon: float,
) -> None:
    sigma = gaussian_sigma(epsilon, 1e-5, iterations=5)
    # 感度 1 のガウス機構 1 回は 1 / (2σ²)-zCDP．2T = 10 回の合計が ρ
    assert 10 / (2 * sigma**2) == pytest.approx(zcdp_rho(epsilon, 1e-5))
    assert gaussian_sigma(math.inf) == 0.0


def test_one_email_changes_the_truncated_document_frequencies_by_at_most_l_in_l1() -> None:
    data = _wide_data()
    full, share = truncated_term_matrix(data, MAX_TERMS_PER_EMAIL)
    assert share == 1.0
    assert int(np.diff(full.indptr).max()) == MAX_TERMS_PER_EMAIL
    before = device_document_frequencies(data, full).toarray()
    # 1 通のメールを除いた隣接データ（メールの並びは term_index と同じ．先頭のメールを除く）
    without_first = full[1:]
    owner = term_index(data)["owner"][1:]
    after = np.zeros_like(before)
    for dev in range(before.shape[0]):
        after[dev] = np.asarray(without_first[owner == dev].sum(axis=0)).ravel()
    diff = np.abs(before - after)
    assert diff.max() <= 1
    assert diff.sum() <= MAX_TERMS_PER_EMAIL


def test_truncation_keeps_the_first_terms_in_order_of_appearance() -> None:
    data = _wide_data(n_docs=1, n_terms=120)
    matrix, _ = truncated_term_matrix(data, 100)
    vocab = term_index(data)["vocab"]
    kept = set(np.flatnonzero(matrix[0].toarray().ravel()).tolist())
    expected = {vocab[f"term{j % 400:03d}"] for j in range(100)}
    assert kept == expected


def test_laplace_noise_std_matches_the_theoretical_value() -> None:
    data = _wide_data()
    truncated, _ = truncated_term_matrix(data, MAX_TERMS_PER_EMAIL)
    stats = laplace_public_stats(data, truncated, 2.0, seed=50, size=100)
    assert stats["noise_std"] == pytest.approx(stats["noise_expected_std"], rel=0.15)
    assert stats["noise_expected_std"] == pytest.approx(math.sqrt(2) * 100 / 2.0)


def test_laplace_noise_is_reproducible_by_seed_and_differs_across_seeds() -> None:
    data = _wide_data()
    truncated, _ = truncated_term_matrix(data, MAX_TERMS_PER_EMAIL)
    a = laplace_public_stats(data, truncated, 1.0, 50, 100)["df"].toarray()
    b = laplace_public_stats(data, truncated, 1.0, 50, 100)["df"].toarray()
    c = laplace_public_stats(data, truncated, 1.0, 51, 100)["df"].toarray()
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)
    assert (a >= 0).all()


def test_published_sum_adds_the_top_values_of_each_device() -> None:
    dense = np.array([[1.0, 5.0, 3.0], [2.0, 2.0, 9.0]])
    assert published_sum(dense, 2).tolist() == [8.0, 11.0]


# ── ε = ∞ の恒等・マスク ──────────────────────────────────────────────────


def test_injecting_the_exact_statistics_gives_the_default_weights() -> None:
    data = _data()
    default_weights, default_cf = cori_weights(data, V)
    exact = device_document_frequencies(data, term_index(data)["matrix"])
    injected = derive_data(data, {"df": exact, "cw": None}, None)
    weights, cf = cori_weights(injected, V)
    assert (weights != default_weights).nnz == 0
    assert np.array_equal(cf, default_cf)
    assert PUBLIC_TERM_STATS_KEY not in data.cache


def test_mask_drops_terms_whose_device_document_frequency_is_below_k() -> None:
    data = _data()
    vocab = term_index(data)["vocab"]
    # word{i} は受信箱 i の 8 通だけに，common は全メールにある．デバイス 0 は受信箱 0・1 の 16 通
    assert masked_public_stats(data, 8)["df"][0, vocab["word0"]] == 8
    masked = masked_public_stats(data, 9)["df"].toarray()
    assert masked[0, vocab["word0"]] == 0
    assert masked[0, vocab["common"]] == 16
    assert (masked[masked > 0] >= 9).all()


def test_derive_data_does_not_change_the_base_cache_and_replaces_the_centers() -> None:
    data = _data()
    term_index(data)
    centers = [np.eye(DIM, dtype=np.float32)[:1] for _ in data.names]
    derived = derive_data(data, None, centers)
    assert derived.cache["centers_body"] is centers
    assert "centers_body" not in data.cache
    assert "term_index" in derived.cache
    assert dataclasses.is_dataclass(derived)


# ── DPLloyd ─────────────────────────────────────────────────────────────


def _blobs() -> np.ndarray:
    rng = np.random.default_rng(1)
    axes = np.eye(DIM, dtype=np.float32)
    points = np.concatenate([axes[i] + 0.05 * rng.normal(size=(30, DIM)) for i in range(2)])
    return (points / np.linalg.norm(points, axis=1, keepdims=True)).astype(np.float32)


def test_noiseless_dp_lloyd_returns_unit_norm_centers_near_the_cluster_means() -> None:
    points = _blobs()
    centers = dp_lloyd(points, 2, 0.0, np.random.default_rng(0), np.random.default_rng(1))
    assert centers.shape == (2, DIM)
    assert np.linalg.norm(centers, axis=1) == pytest.approx(1.0, abs=1e-5)
    # 2 つの塊それぞれの平均の向きに近い重心がある
    for axis in range(2):
        assert (centers @ np.eye(DIM)[axis]).max() > 0.95


def test_dp_lloyd_noise_has_the_requested_standard_deviation_and_is_reproducible() -> None:
    points = _blobs()
    log_a: list[np.ndarray] = []
    a = dp_lloyd(
        points, 2, 3.0, np.random.default_rng(0), np.random.default_rng(1), noise_log=log_a
    )
    b = dp_lloyd(points, 2, 3.0, np.random.default_rng(0), np.random.default_rng(1))
    assert np.array_equal(a, b)
    assert np.concatenate(log_a).std() == pytest.approx(3.0, rel=0.2)


def test_dp_centers_uses_one_center_per_email_for_a_tiny_inbox_and_is_seeded() -> None:
    data = _data()
    first = dp_centers(data, 4.0, 50)
    again = dp_centers(data, 4.0, 50)
    other = dp_centers(data, 4.0, 51)
    assert [c.shape[0] for c in first] == [8] * 6
    assert all(np.array_equal(x, y) for x, y in zip(first, again, strict=True))
    assert not np.array_equal(first[0], other[0])


# ── S_sel・S_half の選び方（事前登録）──────────────────────────────────────


def _point(
    method: str, eps: float | None, min_df: int, top1: float, hit3: float
) -> dict[str, object]:
    return {
        "name": f"{method}_{eps}_{min_df}",
        "method": method,
        "epsilon": eps,
        "min_df": min_df,
        "summary": {
            "attribution_top1": {"mean": top1},
            "hit3_dev": {"mean": hit3},
        },
    }


def test_s_sel_is_the_lowest_top1_point_within_the_hit3_drop_limit() -> None:
    points = [
        _point(LAPLACE, 8.0, 1, 0.70, 0.89),
        _point(GAUSSIAN, 4.0, 1, 0.55, 0.885),
        _point(COMBINED, 1.0, 1, 0.30, 0.50),
        _point(MASK, None, 5, 0.40, 0.90),
    ]
    chosen = select_s_sel(points, base_hit3=0.90)
    assert chosen is not None
    assert chosen["name"] == f"{MASK}_None_5"


def test_s_sel_prefers_the_weaker_setting_on_a_tie_and_is_none_without_candidates() -> None:
    points = [_point(LAPLACE, 4.0, 1, 0.5, 0.9), _point(LAPLACE, 8.0, 1, 0.5, 0.9)]
    chosen = select_s_sel(points, 0.9)
    assert chosen is not None and chosen["epsilon"] == 8.0
    assert select_s_sel([_point(LAPLACE, 1.0, 1, 0.3, 0.5)], 0.9) is None


def test_s_sel_boundary_of_the_drop_limit_is_inclusive() -> None:
    assert select_s_sel([_point(MASK, None, 2, 0.6, 0.89)], 0.90) is not None
    assert select_s_sel([_point(MASK, None, 2, 0.6, 0.8899)], 0.90) is None


def test_s_half_needs_top1_at_most_half_and_takes_the_highest_hit3() -> None:
    points = [
        _point(LAPLACE, 1.0, 1, 0.363, 0.60),
        _point(COMBINED, 2.0, 1, 0.30, 0.70),
        _point(GAUSSIAN, 8.0, 1, 0.364, 0.89),
    ]
    chosen = select_s_half(points)
    assert chosen is not None and chosen["method"] == COMBINED
    assert select_s_half([_point(GAUSSIAN, 8.0, 1, 0.364, 0.89)]) is None


def test_reference_points_are_never_selected() -> None:
    reference = _point("dpllyod_noiseless", None, 1, 0.1, 0.9)
    assert select_s_sel([reference], 0.9) is None
    assert select_s_half([reference]) is None


def test_defense_names_distinguish_the_settings() -> None:
    assert Defense(LAPLACE, 0.5).name == "laplace_df_eps0.5"
    assert Defense(MASK, min_df=5).name == "mask_rare_terms_k5"
    assert not Defense(MASK, min_df=5).stochastic
    assert Defense(COMBINED, 2.0).stochastic
