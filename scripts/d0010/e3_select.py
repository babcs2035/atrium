"""d0010 E3（Iteration 48）：dev の 4 規則の正答率から C*（比べる中央の文脈の規則）を事前登録の規則で選び，R_A との対応ありの差を併記する．

使い方（リポジトリの直下．4 規則の実機・`atrium judge` の後．GPU は使わない）:
    uv run python scripts/d0010/e3_select.py [--prefix results/d0010_e3_dev_] [--out results/d0010_e3_fair_central/dev_selection.json]
選択の規則（journal の Iteration 48）：dev の全問（dev_questions.jsonl の行数）を分母に，判定不能・失敗・未判定を不正解として，
正答率が最大の規則を C* とする．同率なら R_A → R_C → R_B → R_D の順で先の規則．R_A との差・区間（問だけの対応あり bootstrap．
10,000 回・種 12．`atrium.verdict.paired_bootstrap_ci`）と McNemar の正確検定の p は記述で，選択には使わない．
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from atrium.analysis import mcnemar_exact, read_results
from atrium.arrays import F64Array
from atrium.benchmarks import load_questions
from atrium.data_enronqa import QUESTION_FILES
from atrium.rerun_variance import read_outcomes
from atrium.verdict import BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED, paired_bootstrap_ci

DATA_DIR = Path("artifacts/enronqa")
# 同率のときの優先の順（今の C1-RRF-CE を先に，次に表の要らない規則）
TIE_ORDER = ("ra", "rc", "rb", "rd")


def correct_vector(run_dir: Path, qids: list[str]) -> tuple[F64Array, dict[str, int]]:
    """dev の全問を分母にした正誤（正解 1・不正解・判定不能・失敗・未実行 0）と，件数の内訳．"""
    outcomes, counts = read_outcomes(run_dir)
    present = {r["qid"] for r in read_results(run_dir / "results.jsonl")}
    counts["missing"] = sum(q not in present for q in qids)
    return np.array([1.0 if outcomes.get(q) else 0.0 for q in qids]), counts


def main() -> None:
    """4 規則の正答率の表と C* を書き出す．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", default="results/d0010_e3_dev_")
    parser.add_argument("--out", default="results/d0010_e3_fair_central/dev_selection.json")
    args = parser.parse_args()
    qids = [q.qid for q in load_questions(DATA_DIR / "benchmark" / QUESTION_FILES["dev"])]
    vectors: dict[str, F64Array] = {}
    table: dict[str, Any] = {}
    for rule in TIE_ORDER:
        vectors[rule], counts = correct_vector(Path(f"{args.prefix}{rule}"), qids)
        table[rule] = {
            "accuracy": float(vectors[rule].mean()),
            "n_correct": int(vectors[rule].sum()),
            "n_dev": len(qids),
            **counts,
        }
    best = max(table[r]["accuracy"] for r in TIE_ORDER)
    chosen = next(r for r in TIE_ORDER if table[r]["accuracy"] == best)
    versus_ra: dict[str, Any] = {}
    for rule in TIE_ORDER[1:]:
        diff = vectors[rule] - vectors["ra"]
        low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
        b = int(((vectors[rule] == 1) & (vectors["ra"] == 0)).sum())
        c = int(((vectors[rule] == 0) & (vectors["ra"] == 1)).sum())
        versus_ra[rule] = {
            "delta": float(diff.mean()),
            "ci95": [low, high],
            "b_only_rule": b,
            "c_only_ra": c,
            "mcnemar_p": mcnemar_exact(b, c),
        }
    result = {
        "n_dev": len(qids),
        "rules": table,
        "chosen": chosen,
        "tie_order": list(TIE_ORDER),
        "versus_ra": versus_ra,
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "unit": "question"},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
