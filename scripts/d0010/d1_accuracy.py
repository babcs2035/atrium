"""d0010 D1（Iteration 61・62）：P30 の V2・R3′ の派生の実行と，N ごとの正答率・対応のある差（OTHER − 30．OTHER は 15 か 60）・露出を出す（d1_verdict.py の derive・accuracy から呼ぶ）．

e3_verdict の derive・exposure を，置き場所を D1 の P30 に差し替えて使う（c1_dup_evidence.point_e3_at_hd と同じ方法）．統計量は新しく導出しない：
対応のあるブートストラップは atrium.verdict.paired_bootstrap_ci，McNemar は atrium.analysis.mcnemar_exact，行列は atrium.rerun_variance.build_matrices．
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np

import b1_truthfulness as b1
import e3_verdict as e3
from atrium import rerun_variance as rv
from atrium.analysis import mcnemar_exact
from atrium.verdict import paired_bootstrap_ci

RESULTS = Path("results")
MARGIN = 0.02
ROUNDS_ENV = "D1_P_ROUNDS"


def p_run_dirs(n: int, prefix: str) -> list[Path]:
    """N の P30 の，派生・採点の対象のラウンド（D1_P_ROUNDS．既定は r1 だけ）．prefix は実行名の前の部分（d0010_d1_ か d0010_d1e_）．"""
    rounds = os.environ.get(ROUNDS_ENV, "1").split()
    return [RESULTS / f"{prefix}n{n}_p30_r{k}" for k in rounds]


def point_e3_at_d1(out_dir: Path, other: int, prefix: str) -> None:
    """e3_verdict の P・出力先を D1 の P30 に差し替える．"""
    acc = out_dir / "acc"
    e3.OUT = acc
    e3.DERIVED = acc / "derived"
    e3.REJUDGE = acc / "drift"
    e3.LABELS = acc / "labels"
    e3.GATES = acc / "gates"
    e3.P_RUNS = {"n30": p_run_dirs(30, prefix), f"n{other}": p_run_dirs(other, prefix)}


def derive_main(out_dir: Path, other: int, prefix: str) -> int:
    """V2・R3′ の派生の実行を acc/derived/ へ書く．"""
    point_e3_at_d1(out_dir, other, prefix)
    print(json.dumps(e3.derive()))
    return 0


def crag_section(qids: list[str], other: int) -> dict[str, Any]:
    """CRAG 式の得点（λ = 1）：V2 の N ごとの 3 分類・得点と，（OTHER − 30）の差（2 段のブートストラップ．記述）．

    棄権の判定（d1_post.sh abstain）が無ければ None を返す．e3_verdict.score_section と同じ部品（b1）で，対象を D1 の P30 にしたもの．
    """
    runs = {n: e3.P_RUNS[f"n{n}"] for n in (30, other)}
    if not all((e3.LABELS / d.name).exists() for ds in runs.values() for d in ds):
        return {"available": False}
    tables = {
        n: [
            b1.unjudged_as_incorrect(b1.v2_table(d, e3.derived_dir(d, "V2"), e3.LABELS, qids))
            for d in ds
        ]
        for n, ds in runs.items()
    }
    y = {n: np.stack([b1.score_stat(t, 1.0).num for t in ts]) for n, ts in tables.items()}
    low, high = rv.two_stage_bootstrap(y[other], y[30])
    return {
        "available": True,
        "lambda": 1.0,
        "n_runs": {f"n{n}": len(ts) for n, ts in tables.items()},
        **{
            f"composition_n{n}": b1.mean_composition([b1.composition(t) for t in ts])
            for n, ts in tables.items()
        },
        f"score_n30": float(y[30].mean()),
        f"score_n{other}": float(y[other].mean()),
        f"score_diff_{other}_minus_30": {
            "diff": float(y[other].mean() - y[30].mean()),
            "bootstrap_two_stage_ci95": [low, high],
        },
    }


def accuracy_main(out_dir: Path, other: int, prefix: str) -> int:
    """V2・R3′ の N ごとの正答率と対応のある差の 95% 区間（問の単位）・McNemar・露出を acc_summary.json へ書く．"""
    point_e3_at_d1(out_dir, other, prefix)
    key = f"n{other}"
    result: dict[str, Any] = {}
    for rule in e3.RULES:
        dirs = {n: [e3.derived_dir(d, rule) for d in e3.P_RUNS[f"n{n}"]] for n in (30, other)}
        qids, y, info = rv.build_matrices({"n30": dirs[30], key: dirs[other]})
        diff = y[key].mean(axis=0) - y["n30"].mean(axis=0)
        lo, hi = paired_bootstrap_ci(diff)
        a, b = y[key][0].astype(bool), y["n30"][0].astype(bool)
        only15, only30 = int((a & ~b).sum()), int((~a & b).sum())
        result[rule] = {
            "n_questions": len(qids),
            "acc_n30": float(y["n30"].mean()),
            f"acc_{key}": float(y[key].mean()),
            f"diff_{other}_minus_30": float(diff.mean()),
            "ci95": [lo, hi],
            "ci_contains_zero": lo <= 0.0 <= hi,
            "ci_within_margin": -MARGIN <= lo and hi <= MARGIN,
            "mcnemar_first_round": {
                f"only_{key}": only15,
                "only_n30": only30,
                "p": mcnemar_exact(only15, only30),
            },
            "build_info": info,
        }
    result["crag_score"] = crag_section(qids, other)
    result["exposure"] = {f"n{n}": e3.exposure(e3.P_RUNS[f"n{n}"]) for n in (30, other)}
    (out_dir / "acc_summary.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                r: {
                    k: result[r][k]
                    for k in ("acc_n30", f"acc_{key}", f"diff_{other}_minus_30", "ci95")
                }
                for r in e3.RULES
            },
            ensure_ascii=False,
        )
    )
    return 0
