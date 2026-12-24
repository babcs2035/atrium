"""bm25_probe の 2 段目の得点（CombMAX）から受信箱の大きさ log(通数) の項を引く補正（Iteration 68．p2p.probe_size_debias）．

オフラインの評価（問 × 受信箱の配列）と実機の質問者（1 問分の配列）が同じ関数を呼ぶ．mask は probe に答えた受信箱．
lin は f − β·z_m(log n)，resid は問ごとに f を log n へ回帰した傾きの分を γ 倍して引く．β ＝ 0・γ ＝ 0 は f そのもの．
"""

from __future__ import annotations

import numpy as np

from atrium.arrays import F32Array, F64Array
from atrium.frontier_core import BoolMat
from atrium.frontier_methods import Z_EPSILON

# 回帰の分母（答えた受信箱の log n の分散の和）がこれ以下なら傾き 0 として扱う
VARIANCE_FLOOR = 1e-12


def debias_lin(fused: F32Array, mask: BoolMat, log_n: F64Array, beta: float) -> F32Array:
    """f − β·z_m(log n)．z_m は問ごとに答えた受信箱の中で標準化する（zscore_masked と同じ式・分母．float64 で計算）．

    fused・mask は (問, 受信箱)，log_n は (受信箱,)．
    """
    weight = mask.astype(np.float64)
    count = np.maximum(weight.sum(axis=1, keepdims=True), 1.0)
    size = np.broadcast_to(log_n, fused.shape).astype(np.float64)
    size_c = size - (size * weight).sum(axis=1, keepdims=True) / count
    std = np.sqrt((weight * size_c**2).sum(axis=1, keepdims=True) / count)
    # float64 で標準化する：全て同じ大きさのとき float32 の丸め誤差を Z_EPSILON で割ると 1 近い値が出るため
    out: F32Array = (fused - beta * size_c / (std + Z_EPSILON)).astype(np.float32)
    return out


def debias_resid(fused: F32Array, mask: BoolMat, log_n: F64Array, gamma: float) -> F32Array:
    """f − γ·b_q·(log n − 平均)．b_q は問ごとに，答えた受信箱の上で f を log n に最小 2 乗で回帰した傾き．

    答えた受信箱が 1 個，または log n の分散が 0 なら傾き 0（得点は変えない）．mask 外は回帰に入れない．
    """
    weight = mask.astype(np.float64)
    count = np.maximum(weight.sum(axis=1, keepdims=True), 1.0)
    size = np.broadcast_to(log_n, fused.shape).astype(np.float64)
    size_c = size - (size * weight).sum(axis=1, keepdims=True) / count
    f64 = fused.astype(np.float64)
    f_c = f64 - (f64 * weight).sum(axis=1, keepdims=True) / count
    var = (weight * size_c**2).sum(axis=1, keepdims=True)
    cov = (weight * size_c * f_c).sum(axis=1, keepdims=True)
    slope = np.where(var > VARIANCE_FLOOR, cov / np.maximum(var, VARIANCE_FLOOR), 0.0)
    out: F32Array = (f64 - gamma * slope * size_c).astype(np.float32)
    return out
