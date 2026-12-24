"""d0010 B4（Iteration 65）：判定モデルを替えた再採点の集計の部品（一意の項目へのまとめと展開・一致・DiD の区間）．

事前登録は .claude/research/journal.md の「Iteration 65」と backlog B185．判定そのもの（Ollama への送信）は
`atrium.judge.judge_items` を使い，ここは既存の判定と新しい判定を並べる純粋な関数だけを持つ．
統計は既存の実装を使う：`atrium.judge.cohen_kappa`・`atrium.rerun_variance.two_stage_bootstrap`．
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from atrium import rerun_variance as rv
from atrium.arrays import F64Array
from atrium.judge import cohen_kappa
from atrium.verdict import BOOTSTRAP_SAMPLES

# DiD・κ の区間のブートストラップの種（journal の Iteration 65．E3 の主の区間は `rerun_variance` の既定の種のまま）
B4_SEED = 65

# 項目の key の中で qid と回答の SHA-256 を分ける記号
KEY_SEPARATOR = "|"
# 回答の SHA-256 の先頭から使う文字数（同じ qid の中で回答を区別するだけなので短くてよい）
ANSWER_HASH_CHARS = 16


@dataclass
class UniqueItem:
    """同じ（qid，最終回答の文字列）の 1 件．appearances は（腕，実行の名前）のどこに出たか，existing は実行ごとの既存の判定．"""

    key: str
    qid: str
    answer: str
    appearances: list[tuple[str, str]] = field(default_factory=list)
    existing: dict[str, bool | None] = field(default_factory=dict)


def item_key(qid: str, answer: str) -> str:
    """（qid，回答の文字列）から一意の項目の key を作る．"""
    digest = hashlib.sha256(answer.encode("utf-8")).hexdigest()[:ANSWER_HASH_CHARS]
    return f"{qid}{KEY_SEPARATOR}{digest}"


def collect_unique_items(
    runs: Mapping[str, Mapping[str, Sequence[tuple[str, str, bool | None]]]],
) -> list[UniqueItem]:
    """実行ごとの（qid，最終回答，既存の判定）を（qid，回答の文字列）ごとの一意の項目にまとめる．

    runs は {腕: {実行の名前: [(qid, 回答, 既存の判定), ...]}}．同じ項目が P と C* の両方に出ても 1 件になり，
    appearances に両方が残る．
    """
    items: dict[str, UniqueItem] = {}
    for arm, per_run in runs.items():
        for run_name, rows in per_run.items():
            for qid, answer, verdict in rows:
                key = item_key(qid, answer)
                item = items.setdefault(key, UniqueItem(key, qid, answer))
                item.appearances.append((arm, run_name))
                item.existing[run_name] = verdict
    return list(items.values())


def expand_labels(
    rows: Mapping[str, Sequence[tuple[str, str]]], labels: Mapping[str, bool | None]
) -> dict[str, dict[str, bool | None]]:
    """一意の項目の判定を実行ごとの qid → 判定に展開する．rows は {実行の名前: [(qid, 回答), ...]}．labels に無い項目は None．"""
    return {
        run: {qid: labels.get(item_key(qid, answer)) for qid, answer in pairs}
        for run, pairs in rows.items()
    }


def correct_vector(
    verdicts: Mapping[str, bool | None], qids: Sequence[str]
) -> tuple[F64Array, int]:
    """qid の順の 0/1 の正誤と，None（未判定）の数を返す．None は不正解として数える（既存の判定と同じ扱い）．"""
    values = [verdicts.get(q) for q in qids]
    vector = np.array([float(v is True) for v in values], dtype=np.float64)
    return vector, sum(v is None for v in values)


def agreement(old: Sequence[bool], new: Sequence[bool]) -> dict[str, float | int]:
    """2 つの判定の一致率・Cohen の κ・2 × 2 の表（old 正 / 誤 × new 正 / 誤）．"""
    n = len(old)
    both_true = sum(a and b for a, b in zip(old, new, strict=True))
    old_only = sum(a and not b for a, b in zip(old, new, strict=True))
    new_only = sum(b and not a for a, b in zip(old, new, strict=True))
    both_false = n - both_true - old_only - new_only
    return {
        "n": n,
        "agree": (both_true + both_false) / n if n else 0.0,
        "kappa": cohen_kappa(old, new),
        "both_correct": both_true,
        "old_correct_new_wrong": old_only,
        "old_wrong_new_correct": new_only,
        "both_wrong": both_false,
    }


def did_bootstrap(
    old_p: F64Array,
    old_c: F64Array,
    new_p: F64Array,
    new_c: F64Array,
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = B4_SEED,
) -> tuple[float, float]:
    """DiD = Δ_new − Δ_old の 2 段のブートストラップの 95% 区間．

    Δ の平均は線形なので，（新 − 旧）の行列を `two_stage_bootstrap` に渡せば，同じ再標本（実行 → 問）で
    Δ_new − Δ_old を計算したことになる．
    """
    return rv.two_stage_bootstrap(new_p - old_p, new_c - old_c, samples, seed)


def discordance_rates(old: F64Array, new: F64Array) -> tuple[float, float]:
    """（旧が誤・新が正の割合，旧が正・新が誤の割合）．行列の全要素（実行 × 問）に対する割合．"""
    return float(((old == 0) & (new == 1)).mean()), float(((old == 1) & (new == 0)).mean())


def kappa_from_counts(
    both_true: F64Array, old_only: F64Array, new_only: F64Array, both_false: F64Array
) -> F64Array:
    """2 × 2 の表の件数（同じ形の配列）から Cohen の κ を求める（ブートストラップの再標本ごとに一括で計算する用）．

    式は `atrium.judge.cohen_kappa` と同じ（Cohen 1960．(一致 − 期待) / (1 − 期待)）で，期待が 1 のときは 1 を返す．
    """
    n = both_true + old_only + new_only + both_false
    agree = (both_true + both_false) / n
    pa, pb = (both_true + old_only) / n, (both_true + new_only) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    safe = np.where(expected == 1, 0.5, expected)
    return np.where(expected == 1, 1.0, (agree - safe) / (1 - safe))
