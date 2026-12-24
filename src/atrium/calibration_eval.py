"""d0010 B3：確信度（0〜1）と正誤（0/1）の較正の指標（ECE・Brier の分解・帰無の分布・事後の較正）．既存の results の再集計で使い，GPU・実機は使わない．

事前登録は .claude/research/journal.md の「Iteration 64」と backlog B183．指標の定義と出典：

- ECE（L1）：区間 b の問の数 n_b で重み付けた |平均の確信度 − 正答率| の和（Guo ほか，ICML 2017）．区間は等幅（確信度 1 は最後の区間に入る）か
  等数（確信度の順に分けた同じ大きさの区間）．
- ECE_sweep：等数の区間で，区間ごとの正答率が確信度の順に単調（非減少）である最大の区間の数を選ぶ（Roelofs ほか，AISTATS 2022，PMLR 151）．
- debiased ECE：2 乗の較正誤差の推定量から区間の中の正答率の分散を引き，平方根を取る（Kumar・Liang・Ma，NeurIPS 2019，
  "Verified Uncertainty Calibration" の debiased 推定量．区間は等数）．区間の問が 1 件の区間は補正を付けない．
- 帰無の分布：同じ確信度 c を持つ問で y ～ Bernoulli(c) を引き直したときの ECE（完全に較正された確信度でも有限標本では ECE が 0 にならない）．
- Brier と Murphy の分解：Brier = 信頼性 − 分解能 + 不確かさ（区間の中の確信度が一定のときに等号．残りは `residual`）．
- 事後の較正：Platt（1 次元のロジスティック回帰．入力は logit(c)・または得点そのもの）と isotonic（sklearn）．

統計量の計算は numpy・sklearn の標準の関数と上の定義だけを使う（`analysis`・`verdict` の既存の統計とは別の量）．
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

F64 = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.intp]

# 主の区間の数（Guo ほか 2017 の慣例）と，感度の区間の数
PRIMARY_BINS = 15
SENSITIVITY_WIDTH_BINS = 10
# 帰無の分布・ブートストラップの既定（事前登録）
NULL_SAMPLES = 1000
BOOTSTRAP_SAMPLES = 10_000
CALIBRATION_SEED = 64
# ブートストラップの標本ごとに ECE − 帰無の平均を出すときの帰無の標本数（標本の数が大きいので小さくする）
INNER_NULL_SAMPLES = 50
# logit の端を丸める値（c が 0・1 のとき logit が無限大にならないように）
LOGIT_EPS = 1e-6
# Platt の L2 の正則化をほぼ外す（1 次元・2 係数の当てはめ）
PLATT_C = 1e6
# ECE_sweep の区間の数の探索の上限
SWEEP_MAX_BINS = 200
# 95% 区間・95% 点
CI_LOW, CI_HIGH, NULL_QUANTILE = 2.5, 97.5, 95.0


def sigmoid(x: Sequence[float] | F64) -> F64:
    """ロジスティック関数（桁あふれを避ける形）．"""
    z = np.asarray(x, dtype=np.float64)
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


def logit(c: Sequence[float] | F64) -> F64:
    """確信度の logit（端は LOGIT_EPS で丸める）．"""
    p = np.clip(np.asarray(c, dtype=np.float64), LOGIT_EPS, 1.0 - LOGIT_EPS)
    return np.log(p / (1.0 - p))


def finite_index(conf: Sequence[float | None]) -> list[int]:
    """確信度が欠け（None・非有限）でない問の位置．"""
    return [i for i, c in enumerate(conf) if c is not None and np.isfinite(c)]


def drop_missing(conf: Sequence[float | None], correct: Sequence[bool]) -> tuple[F64, F64, int]:
    """確信度の欠け（None・非有限）の問を除く．（確信度，正誤の 0/1，除いた数）を返す．"""
    if len(conf) != len(correct):
        raise ValueError("conf and correct must have the same length")
    keep = finite_index(conf)
    c_arr = np.asarray([conf[i] for i in keep], dtype=np.float64)
    y_arr = np.asarray([bool(correct[i]) for i in keep], dtype=np.float64)
    return c_arr, y_arr, len(conf) - len(keep)


# ── 区間の割り当て ──────────────────────────────────────────────────────────


def bin_index_equal_width(conf: F64, bins: int) -> IntArray:
    """等幅の区間の番号（[0, 1/bins), ... , [(bins-1)/bins, 1]．確信度 1 は最後の区間）．"""
    return np.minimum((conf * bins).astype(np.intp), bins - 1)


def bin_index_equal_mass(conf: F64, bins: int) -> IntArray:
    """等数の区間の番号（確信度の昇順．同じ値は並びの順で分け，区間の問の数は高々 1 違う）．"""
    order = np.argsort(conf, kind="stable")
    index = np.empty(len(conf), dtype=np.intp)
    for b, part in enumerate(np.array_split(order, bins)):
        index[part] = b
    return index


# ── ECE ────────────────────────────────────────────────────────────────────


def ece_from_bins(conf: F64, y: F64, index: IntArray, bins: int) -> float:
    """区間の割り当てを与えた ECE（L1）．"""
    n_b = np.bincount(index, minlength=bins).astype(np.float64)
    sum_c = np.bincount(index, weights=conf, minlength=bins)
    sum_y = np.bincount(index, weights=y, minlength=bins)
    return float(np.abs(sum_c - sum_y).sum() / len(conf)) if n_b.sum() else float("nan")


def ece_equal_width(conf: F64, y: F64, bins: int = PRIMARY_BINS) -> float:
    """等幅の区間の ECE．"""
    return ece_from_bins(conf, y, bin_index_equal_width(conf, bins), bins)


def ece_equal_mass(conf: F64, y: F64, bins: int = PRIMARY_BINS) -> float:
    """等数の区間の ECE．"""
    return ece_from_bins(conf, y, bin_index_equal_mass(conf, bins), bins)


def ece_sweep(conf: F64, y: F64) -> tuple[float, int]:
    """等数の区間の数を 2 から増やし，区間ごとの正答率が非減少でなくなる直前の最大の数での ECE と，その区間の数を返す．"""
    order = np.argsort(conf, kind="stable")
    c_sorted, y_sorted = conf[order], y[order]
    best_bins = 1
    for bins in range(2, min(SWEEP_MAX_BINS, len(conf)) + 1):
        accuracy = [p.mean() for p in np.array_split(y_sorted, bins)]
        if any(b < a for a, b in zip(accuracy, accuracy[1:], strict=False)):
            break
        best_bins = bins
    gaps = [
        abs(pc.mean() - py.mean()) * len(pc)
        for pc, py in zip(
            np.array_split(c_sorted, best_bins), np.array_split(y_sorted, best_bins), strict=True
        )
    ]
    return float(sum(gaps) / len(conf)), best_bins


def ece_debiased(conf: F64, y: F64, bins: int = PRIMARY_BINS) -> float:
    """Kumar ほか 2019 の debiased 推定量（等数の区間）．sqrt(max(0, Σ w_b[(ȳ_b − c̄_b)² − ȳ_b(1−ȳ_b)/(n_b−1)]))．"""
    order = np.argsort(conf, kind="stable")
    total = 0.0
    for pc, py in zip(
        np.array_split(conf[order], bins), np.array_split(y[order], bins), strict=True
    ):
        n_b = len(pc)
        if n_b == 0:
            continue
        mean_y = float(py.mean())
        term = (mean_y - float(pc.mean())) ** 2
        if n_b > 1:
            term -= mean_y * (1.0 - mean_y) / (n_b - 1)
        total += n_b / len(conf) * term
    return float(np.sqrt(max(0.0, total)))


# ── 帰無の分布・ブートストラップ ────────────────────────────────────────────


def null_ece_samples(
    conf: F64, index: IntArray, bins: int, samples: int, rng: np.random.Generator
) -> F64:
    """区間の割り当て（確信度だけで決まる）を固定し，y ～ Bernoulli(c) を samples 回引いたときの ECE の標本．"""
    onehot = np.zeros((len(conf), bins), dtype=np.float64)
    onehot[np.arange(len(conf)), index] = 1.0
    sum_c = conf @ onehot
    draws = (rng.random((samples, len(conf))) < conf).astype(np.float64)
    return np.asarray(np.abs(draws @ onehot - sum_c).sum(axis=1) / len(conf))


def null_summary(
    conf: F64, mode: str, bins: int, samples: int = NULL_SAMPLES, seed: int = CALIBRATION_SEED
) -> dict[str, float]:
    """帰無の ECE の平均・95% 点（mode は "width"・"mass"）．"""
    index = (
        bin_index_equal_width(conf, bins) if mode == "width" else bin_index_equal_mass(conf, bins)
    )
    draws = null_ece_samples(conf, index, bins, samples, np.random.default_rng(seed))
    return {"mean": float(draws.mean()), "p95": float(np.percentile(draws, NULL_QUANTILE))}


def bootstrap_interval(
    statistic: Callable[[F64, F64], float],
    conf: F64,
    y: F64,
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = CALIBRATION_SEED,
    groups: Sequence[str] | None = None,
) -> list[float]:
    """問の単位の対応なしのブートストラップの 95% 区間．groups（受信箱）を渡すと受信箱 → 問の 2 段．statistic は標本ごとに呼ぶ．"""
    rng = np.random.default_rng(seed)
    n = len(conf)
    values = np.empty(samples, dtype=np.float64)
    if groups is None:
        for s in range(samples):
            pick = rng.integers(0, n, n)
            values[s] = statistic(conf[pick], y[pick])
    else:
        members: dict[str, list[int]] = {}
        for i, g in enumerate(groups):
            members.setdefault(g, []).append(i)
        arrays = [np.asarray(v, dtype=np.intp) for v in members.values()]
        for s in range(samples):
            chosen = rng.integers(0, len(arrays), len(arrays))
            pick = np.concatenate(
                [arrays[g][rng.integers(0, len(arrays[g]), len(arrays[g]))] for g in chosen]
            )
            values[s] = statistic(conf[pick], y[pick])
    return [float(np.percentile(values, CI_LOW)), float(np.percentile(values, CI_HIGH))]


def excess_over_null_interval(
    conf: F64,
    y: F64,
    bins: int = PRIMARY_BINS,
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = CALIBRATION_SEED,
) -> list[float]:
    """（等幅 ECE − その標本の確信度の下の帰無の平均）の問の単位のブートストラップの 95% 区間（帰無の平均は標本ごとに INNER_NULL_SAMPLES 回で見積もる）．"""
    rng = np.random.default_rng(seed)
    n = len(conf)
    values = np.empty(samples, dtype=np.float64)
    for s in range(samples):
        pick = rng.integers(0, n, n)
        c, yy = conf[pick], y[pick]
        index = bin_index_equal_width(c, bins)
        null = null_ece_samples(c, index, bins, INNER_NULL_SAMPLES, rng).mean()
        values[s] = ece_from_bins(c, yy, index, bins) - null
    return [float(np.percentile(values, CI_LOW)), float(np.percentile(values, CI_HIGH))]


# ── Brier・信頼性図・AUROC ──────────────────────────────────────────────────


def reliability_table(conf: F64, y: F64, bins: int = PRIMARY_BINS) -> list[dict[str, Any]]:
    """等幅の区間ごとの（区間の端・問の数・平均の確信度・正答率）．問が無い区間の平均は None．"""
    index = bin_index_equal_width(conf, bins)
    rows: list[dict[str, Any]] = []
    for b in range(bins):
        mask = index == b
        n_b = int(mask.sum())
        rows.append(
            {
                "bin": b,
                "low": b / bins,
                "high": (b + 1) / bins,
                "n": n_b,
                "mean_conf": float(conf[mask].mean()) if n_b else None,
                "accuracy": float(y[mask].mean()) if n_b else None,
            }
        )
    return rows


def brier_decomposition(conf: F64, y: F64, bins: int = PRIMARY_BINS) -> dict[str, float]:
    """Brier ＝ 平均の (c − y)² と Murphy の分解（等幅の区間．信頼性・分解能・不確かさ・分解の残り）．"""
    index = bin_index_equal_width(conf, bins)
    base = float(y.mean())
    reliability = resolution = 0.0
    for b in range(bins):
        mask = index == b
        n_b = int(mask.sum())
        if n_b:
            weight = n_b / len(conf)
            reliability += weight * (float(conf[mask].mean()) - float(y[mask].mean())) ** 2
            resolution += weight * (float(y[mask].mean()) - base) ** 2
    brier = float(np.mean((conf - y) ** 2))
    uncertainty = base * (1.0 - base)
    return {
        "brier": brier,
        "reliability": reliability,
        "resolution": resolution,
        "uncertainty": uncertainty,
        "residual": brier - (reliability - resolution + uncertainty),
    }


def auroc(conf: F64, y: F64) -> float | None:
    """正誤に対する確信度の AUROC（どちらかの正誤だけなら None）．"""
    if not 0 < y.sum() < len(y):
        return None
    return float(roc_auc_score(y, conf))


@dataclass(frozen=True)
class CalibrationSummary:
    """1 つの（確信度，集合）の指標の一覧（区間付きの値は呼び出し側が足す）．"""

    n: int
    accuracy: float
    mean_conf: float
    gap: float
    ece_width_15: float
    ece_mass_15: float
    ece_width_10: float
    ece_sweep: float
    sweep_bins: int
    ece_debiased: float
    null_width_15: dict[str, float]
    null_mass_15: dict[str, float]
    null_width_10: dict[str, float]
    brier: dict[str, float]
    auroc: float | None


def summarize(conf: F64, y: F64) -> CalibrationSummary:
    """主・感度の ECE・帰無の分布・Brier の分解・AUROC・平均の確信度 − 正答率をまとめる．"""
    sweep, sweep_bins = ece_sweep(conf, y)
    return CalibrationSummary(
        n=len(conf),
        accuracy=float(y.mean()),
        mean_conf=float(conf.mean()),
        gap=float(conf.mean() - y.mean()),
        ece_width_15=ece_equal_width(conf, y, PRIMARY_BINS),
        ece_mass_15=ece_equal_mass(conf, y, PRIMARY_BINS),
        ece_width_10=ece_equal_width(conf, y, SENSITIVITY_WIDTH_BINS),
        ece_sweep=sweep,
        sweep_bins=sweep_bins,
        ece_debiased=ece_debiased(conf, y, PRIMARY_BINS),
        null_width_15=null_summary(conf, "width", PRIMARY_BINS),
        null_mass_15=null_summary(conf, "mass", PRIMARY_BINS),
        null_width_10=null_summary(conf, "width", SENSITIVITY_WIDTH_BINS),
        brier=brier_decomposition(conf, y, PRIMARY_BINS),
        auroc=auroc(conf, y),
    )


# ── 事後の較正 ──────────────────────────────────────────────────────────────


def fit_platt(feature: F64, y: F64) -> tuple[float, float]:
    """Platt：P(y=1) = sigmoid(a·feature + b)．（a，b）を返す．"""
    model = LogisticRegression(C=PLATT_C, max_iter=1000)
    model.fit(feature.reshape(-1, 1), y.astype(int))
    return float(model.coef_[0][0]), float(model.intercept_[0])


def apply_platt(feature: F64, coef: tuple[float, float]) -> F64:
    """当てはめた Platt を適用した確信度．"""
    return sigmoid(coef[0] * feature + coef[1])


def fit_isotonic(conf: F64, y: F64) -> IsotonicRegression:
    """isotonic（確信度 → 正誤の単調な写像．範囲外は端に丸める）．"""
    model = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
    model.fit(conf, y)
    return model
