"""採点の一致のゲート G-JC：差を出す比較の前に，比べる腕の採点の出どころと，同じ入力の採点の一致を確かめる（Iteration 73）．

腕 1 つ ＝ 採点の進捗のファイル（`atrium judge --resume` の `*.progress.jsonl`．行は key・prompt_sha256・correct・output）．
- 出どころ：進捗の行のうち，その実行に渡した `--share-progress` の進捗に同じ入力（prompt_sha256）があった行は「写し」，無い行は「新規」．
  写した行は元の行の正誤をそのまま持つので，新規に採点した行だけが採点の環境（段・Ollama の版・モデルの digest）を反映する．
- 一致：2 つの腕で入力が同一で，どちらも新規に採点した組を C とする．|C| ≥ MIN_PAIRS なら食い違いの率 ψ ＝ (b + c) / |C|・向き (c − b) / |C|・
  McNemar の正確検定の p が基準を満たすことを通過の条件にする（ψ_max ＝ max(PSI_FLOOR, 2·ψ0)）．|C| < MIN_PAIRS では一致を確かめられないので，
  両方の腕の新規の行が同じ段・同じ環境の記録（版と digest）であることを通過の条件にする．
どちらも外れたら，比べる腕を 1 つの段で採点し直してから差を出す．
統計は既存の `atrium.analysis.mcnemar_exact` を使う．使い方は scripts/judge_provenance/judge_agreement_eval.py と tests/test_judge_agreement.py を参照．
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atrium.analysis import mcnemar_exact

# 一致を統計で確かめる最小の組の数（Connor の近似で，ψ = 0.03 のとき検出力 0.8 で向きの偏り約 0.028 を検出できる大きさ）
MIN_PAIRS = 300
# ψ_max ＝ max(PSI_FLOOR, 2·ψ0)．ψ0 は同じ段・同じ環境の揺れ（temperature 0 でも起きる）の実測
PSI_FLOOR = 0.03
PSI0_FACTOR = 2.0
# |c − b| / |C| の上限（混在の無いときの偏りの標準誤差の 2 倍）
MAX_DIRECTION_BIAS = 0.02
MIN_P_VALUE = 0.05


@dataclass(frozen=True)
class ProgressRow:
    """採点の進捗の 1 行．correct は取り出せなかったとき None（不正解として数える）．"""

    key: str
    prompt_sha256: str
    correct: bool | None


@dataclass(frozen=True)
class EnvRecord:
    """新規の行を採点した環境の記録（段の名前と，Ollama の版・モデルの digest の組）．未記録は None．"""

    stage: str
    ollama_version: str | None = None
    model_digest: str | None = None

    def is_recorded(self) -> bool:
        """版と digest が両方記録されている．"""
        return self.ollama_version is not None and self.model_digest is not None


@dataclass
class Arm:
    """比べる腕 1 つの採点（進捗の行と，その行が写しかどうか）．"""

    name: str
    rows: dict[str, ProgressRow]
    copied_keys: frozenset[str]
    env: EnvRecord
    copy_sources: dict[str, str] = field(default_factory=dict)

    def new_by_sha(self) -> dict[str, bool]:
        """新規に採点した行の，入力の SHA-256 → 正誤（None は不正解）．"""
        return {
            r.prompt_sha256: r.correct is True
            for k, r in self.rows.items()
            if k not in self.copied_keys
        }


def read_progress_rows(path: Path) -> dict[str, ProgressRow]:
    """進捗のファイルの key → 行（最後の行が途中で切れていれば捨てる．`JudgeResume._read_lines` と同じ扱い）．"""
    rows: dict[str, ProgressRow] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        try:
            j = json.loads(line)
        except json.JSONDecodeError:
            if i == len(lines) - 1:
                continue
            raise
        rows[j["key"]] = ProgressRow(j["key"], j["prompt_sha256"], j["correct"])
    return rows


def build_arm(
    name: str,
    progress: Path,
    share_from: Sequence[Path],
    env: EnvRecord,
) -> Arm:
    """進捗のファイルと，その実行に渡した share の進捗から腕を作る．share の進捗に同じ入力がある行を写しとする．"""
    rows = read_progress_rows(progress)
    sources: dict[str, str] = {}
    for other in share_from:
        if other == progress:
            continue
        for row in read_progress_rows(other).values():
            sources.setdefault(row.prompt_sha256, other.name)
    copied = {k: sources[r.prompt_sha256] for k, r in rows.items() if r.prompt_sha256 in sources}
    return Arm(name, rows, frozenset(copied), env, copied)


def provenance_summary(arm: Arm) -> dict[str, Any]:
    """腕の出どころ：行数・写しの数・写しの元の内訳・新規の行の環境の記録．"""
    by_source: dict[str, int] = {}
    for source in arm.copy_sources.values():
        by_source[source] = by_source.get(source, 0) + 1
    return {
        "arm": arm.name,
        "n_rows": len(arm.rows),
        "n_copied": len(arm.copied_keys),
        "n_new": len(arm.rows) - len(arm.copied_keys),
        "copied_from": by_source,
        "new_rows_env": {
            "stage": arm.env.stage,
            "ollama_version": arm.env.ollama_version,
            "model_digest": arm.env.model_digest,
        },
    }


def pair_agreement(a: Arm, b: Arm) -> dict[str, Any]:
    """2 つの腕で入力が同一で，どちらも新規に採点した組 C の，食い違い b（a だけ正解）・c（b だけ正解）と検定．"""
    new_a, new_b = a.new_by_sha(), b.new_by_sha()
    shared = sorted(new_a.keys() & new_b.keys())
    only_a = sum(new_a[s] and not new_b[s] for s in shared)
    only_b = sum(new_b[s] and not new_a[s] for s in shared)
    n = len(shared)
    return {
        "arms": [a.name, b.name],
        "n_pairs": n,
        "b_only_first_correct": only_a,
        "c_only_second_correct": only_b,
        "psi": (only_a + only_b) / n if n else None,
        "direction": (only_b - only_a) / n if n else None,
        "mcnemar_exact_p": mcnemar_exact(only_a, only_b) if n else None,
    }


def same_environment(a: Arm, b: Arm) -> bool:
    """新規の行を採点した環境が，同じ段で，版と digest が記録され，かつ同じ．片方に新規の行が無ければ制約は無い（True）．"""
    if not a.new_by_sha() or not b.new_by_sha():
        return True
    return a.env == b.env and a.env.is_recorded()


def check_pair(a: Arm, b: Arm, psi0: float) -> dict[str, Any]:
    """1 組の通過：|C| ≥ MIN_PAIRS なら ψ・向き・p の基準，そうでなければ同じ段・同じ環境の記録．"""
    result = pair_agreement(a, b)
    psi_max = max(PSI_FLOOR, PSI0_FACTOR * psi0)
    if result["n_pairs"] >= MIN_PAIRS:
        result["criterion"] = "agreement"
        result["psi_max"] = psi_max
        result["passed"] = bool(
            result["psi"] <= psi_max
            and abs(result["direction"]) <= MAX_DIRECTION_BIAS
            and result["mcnemar_exact_p"] >= MIN_P_VALUE
        )
    else:
        result["criterion"] = "same_stage_and_environment"
        result["env"] = [
            {
                "stage": x.env.stage,
                "ollama_version": x.env.ollama_version,
                "model_digest": x.env.model_digest,
            }
            for x in (a, b)
        ]
        result["passed"] = same_environment(a, b)
    return result


def estimate_psi0(arms: Sequence[Arm]) -> dict[str, Any]:
    """同じ段・同じ環境の揺れ ψ0：全ての組で入力が同一の新規の行の食い違いの率（組を合算）．"""
    n = disagree = 0
    for a, b in itertools.combinations(arms, 2):
        r = pair_agreement(a, b)
        n += r["n_pairs"]
        disagree += r["b_only_first_correct"] + r["c_only_second_correct"]
    return {"n_pairs": n, "n_disagreements": disagree, "psi0": disagree / n if n else 0.0}


def gate_jc(arms: Sequence[Arm], psi0: float) -> dict[str, Any]:
    """G-JC：比べる全ての腕の組が通れば通過．腕ごとの出どころと，組ごとの結果を返す．"""
    pairs = [check_pair(a, b, psi0) for a, b in itertools.combinations(arms, 2)]
    return {
        "psi0": psi0,
        "provenance": [provenance_summary(a) for a in arms],
        "pairs": pairs,
        "passed": bool(all(p["passed"] for p in pairs)),
    }
