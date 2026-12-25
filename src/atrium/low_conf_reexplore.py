"""Iteration 74（p2p.low_confidence_reexplore）：自信の低い質問だけ候補を足して答え直す段の，選択・閾値・対照の純粋な計算．

入出力（生成・検証・採点）は含まない．`scripts/p2p_low_conf/lc_eval.py` が呼ぶ．規則は journal の Iteration 74 の事前登録に固定している．

- 発動：固定の V2 が元の 3 候補から選んだ候補の確率 p̂ が τ 未満（τ は発動率 r の p̂ の分位）．
- R-new：元の 3 候補と新しい候補をまとめて V2 に当て，最大が新しい候補のときだけ替える（元の 3 候補が勝つなら元の V2 の選択のまま）．
- 参考の R-joint（まとめた最大をそのまま選ぶ）・R-sep（新しい候補だけで V2 に当て，最大の確率が元の p̂ を超えたら替える）．
- P_rand：同じ発動率で無作為に発動する腕の期待値．
- C*_re：C* の回答の検証の得点などで発動し，答え直した回答と検証の得点で選ぶ（運用ルール 17）．
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from atrium.answer_select_eval import choose_index
from atrium.arrays import F64Array, I64Array

# 発動率の格子（上限 0.20）・正答率の差がこの値以内なら小さい発動率を優先する・受信箱で束ねる分割の数と種
RATE_GRID: tuple[float, ...] = (0.05, 0.10, 0.15, 0.20)
RATE_TIE_TOLERANCE = 0.002
N_FOLDS = 5
FOLD_SEED = 74
# C* の発動の得点で，検証の得点が取り出せなかった回答（最も自信が低い側）と，「書かれていない」型の回答を先にするための下駄
MISSING_SCORE = -1.0e9
NOT_WRITTEN_OFFSET = 1.0e6


def rnew_choice(probs: Sequence[float], n_original: int, original_choice: int) -> int:
    """R-new：まとめた候補（先頭の n_original 個が元の候補）の確率の最大が新しい候補ならその番号，そうでなければ original_choice を返す．"""
    best = choose_index(probs)
    return best if best >= n_original else original_choice


def rjoint_choice(probs: Sequence[float]) -> int:
    """R-joint：まとめた候補の確率の最大（同点は先）．"""
    return choose_index(probs)


def rsep_choice(
    new_only_probs: Sequence[float],
    original_p_hat: float,
    n_original: int,
    original_choice: int,
) -> int:
    """R-sep：新しい候補だけを V2 に当てた確率の最大が元の p̂ を超えたら，その新しい候補（まとめた番号は n_original から）に替える．"""
    if not new_only_probs:
        return original_choice
    best = choose_index(new_only_probs)
    return n_original + best if new_only_probs[best] > original_p_hat else original_choice


def trigger_threshold(p_hat: F64Array, rate: float) -> float:
    """発動の閾値 τ(r)：p̂ の r 分位（線形補間．発動は p̂ < τ）．"""
    return float(np.quantile(p_hat, rate))


def select_rate(accuracy_by_rate: Mapping[float, float]) -> float:
    """正答率が最大の発動率．最大との差が RATE_TIE_TOLERANCE 以内なら小さい発動率を優先する．"""
    best = max(accuracy_by_rate.values())
    return next(
        r for r in sorted(accuracy_by_rate) if best - accuracy_by_rate[r] <= RATE_TIE_TOLERANCE
    )


def reexplore_outcomes(a_original: F64Array, a_new: F64Array, fired: F64Array) -> F64Array:
    """発動した問は R-new の正誤，発動しない問は元の V2 の正誤．"""
    out: F64Array = np.where(fired > 0, a_new, a_original)
    return out


def rand_expectation(a_original: F64Array, a_new: F64Array, fired_rate: float) -> F64Array:
    """P_rand：問ごとの期待の正誤 (1 − r̂)·a_orig ＋ r̂·a_new（r̂ はその質問集合での実際の発動率）．"""
    out: F64Array = (1.0 - fired_rate) * a_original + fired_rate * a_new
    return out


def question_folds(banks: Sequence[str], seed: int = FOLD_SEED, n_folds: int = N_FOLDS) -> I64Array:
    """問ごとの分割の番号．受信箱（持ち主）の名前を種 seed で並べ替えて n_folds 個に分け，同じ受信箱の問は同じ分割に入れる．"""
    names = sorted(set(banks))
    perm = np.random.default_rng(seed).permutation(len(names))
    fold_of_name: dict[str, int] = {}
    for fold, chunk in enumerate(np.array_split(perm, n_folds)):
        for i in chunk:
            fold_of_name[names[int(i)]] = fold
    return np.asarray([fold_of_name[b] for b in banks], dtype=np.int64)


def pick_rate_and_tau(
    score: F64Array,
    a_original: F64Array,
    a_new: F64Array,
    rows: I64Array,
    grid: Sequence[float] = RATE_GRID,
) -> tuple[float, float, dict[float, float]]:
    """rows の問だけで，各発動率の τ（rows の score の分位）と正答率を求め，選んだ発動率・τ・各発動率の正答率を返す．"""
    acc: dict[float, float] = {}
    taus: dict[float, float] = {}
    for r in grid:
        taus[r] = trigger_threshold(score[rows], r)
        fired = (score[rows] < taus[r]).astype(np.float64)
        acc[r] = float(reexplore_outcomes(a_original[rows], a_new[rows], fired).mean())
    chosen = select_rate(acc)
    return chosen, taus[chosen], acc


def cross_validated_reexplore(
    score: F64Array,
    a_original: F64Array,
    a_new: F64Array,
    fold_of_question: I64Array,
    grid: Sequence[float] = RATE_GRID,
) -> tuple[F64Array, F64Array, list[dict[str, float]]]:
    """受信箱で束ねた交差検証：各分割で訓練の側から r と τ を選び，外側の問に当てる．

    戻り値は，外側の正誤・外側の発動の有無（1/0）・各分割の選択（fold・rate・tau）．
    """
    outcome = np.zeros(len(score), dtype=np.float64)
    fired = np.zeros(len(score), dtype=np.float64)
    folds: list[dict[str, float]] = []
    for f in sorted(set(int(x) for x in fold_of_question)):
        test = np.flatnonzero(fold_of_question == f)
        train = np.flatnonzero(fold_of_question != f)
        rate, tau, _ = pick_rate_and_tau(score, a_original, a_new, train, grid)
        flags = (score[test] < tau).astype(np.float64)
        fired[test] = flags
        outcome[test] = reexplore_outcomes(a_original[test], a_new[test], flags)
        folds.append({"fold": float(f), "rate": rate, "tau": tau, "n_test": float(len(test))})
    return outcome, fired, folds


def cstar_trigger_score(v: float | None, not_written: bool, form: str) -> float:
    """C*_re の発動の得点（小さいほど先に発動）．S1 ＝ v_c，S2 ＝ 「書かれていない」型を先に，その中と外は v_c の昇順．v が無ければ最も低い側．"""
    base = MISSING_SCORE if v is None else float(v)
    if form == "S1":
        return base
    if form == "S2":
        return base - NOT_WRITTEN_OFFSET if not_written else base
    raise ValueError(f"unknown C* trigger form: {form}")


def cstar_prefers_reanswer(
    v_original: float | None,
    v_reanswer: float | None,
    not_written_original: bool,
    not_written_reanswer: bool,
) -> bool:
    """C*_re の選択：「書かれていない」型の回答は当たらない回答に負け，それ以外は v の高い方．同点・v が取り出せないときは元の回答．"""
    if not_written_original != not_written_reanswer:
        return not_written_original
    if v_original is None or v_reanswer is None:
        return False
    return v_reanswer > v_original
