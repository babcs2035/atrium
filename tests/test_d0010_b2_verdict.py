"""d0010 B2 Iteration 52 の棄権の当てはめ・τ の選び方（scripts/d0010/b2_verdict.py）の仕様：同点は棄権が少ない方・τ = −∞ は何も変えない・棄権は「わからない」として数える．"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType

import numpy as np

from atrium import fabrication_eval as fe
from atrium import prompts

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "d0010" / "b2_verdict.py"


def load_script() -> ModuleType:
    """b2_verdict.py を別のモジュールとして読み込む（他の verdict の試験と同じ方法）．"""
    spec = importlib.util.spec_from_file_location("d0010_b2_verdict", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass が型の解決に sys.modules を引くので，読み込む前に登録する
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


b2 = load_script()


def scenario(labels: list[str], scores: list[float | None]) -> object:
    """labels（correct・fabricated・dont_know）の 1 問ずつの one-hot と A(q) を持つ集まり．"""
    table = np.zeros((len(labels), len(fe.COLUMNS)))
    for n, label in enumerate(labels):
        col = {"correct": "correct", "fabricated": "fabricated", "dont_know": "dk_model"}[label]
        table[n, fe.COLUMNS.index(col)] = 1
    correct = np.asarray([label == "correct" for label in labels])
    return b2.Scenario("t", [f"q{i}" for i in range(len(labels))], table, correct, scores)


def test_abstaining_a_fabrication_raises_crag_and_keeps_accuracy() -> None:
    sc = scenario(["correct", "fabricated", "dont_know", "correct"], [5.0, -9.0, -8.0, 4.0])

    before = b2.metrics_of(sc, [False] * 4)
    after = b2.metrics_of(sc, [False, True, False, False])

    assert (before["crag_sum"], after["crag_sum"]) == (1, 2)
    assert (before["accuracy"], after["accuracy"]) == (0.5, 0.5)
    assert after["fabricated_rate"] == 0.0
    assert after["dont_know_rate"] == 0.5


def test_abstaining_a_correct_answer_lowers_accuracy_and_selective_accuracy_uses_answered_only() -> (
    None
):
    sc = scenario(["correct", "correct", "fabricated"], [1.0, 2.0, 3.0])

    after = b2.metrics_of(sc, [True, False, False])

    assert after["accuracy"] == 1 / 3
    assert after["selective_accuracy"] == 0.5
    assert after["n_abstain"] == 1


def test_best_tau_prefers_the_smaller_abstention_on_ties_and_minus_infinity_when_nothing_helps() -> (
    None
):
    curve = [
        {"tau": -math.inf, "crag_sum": 10, "n_abstain": 0},
        {"tau": -3.0, "crag_sum": 12, "n_abstain": 5},
        {"tau": -1.0, "crag_sum": 12, "n_abstain": 9},
    ]
    worse = [
        {"tau": -math.inf, "crag_sum": 10, "n_abstain": 0},
        {"tau": -3.0, "crag_sum": 9, "n_abstain": 5},
    ]

    assert b2.best_tau(curve)["tau"] == -3.0
    assert b2.best_tau(worse)["tau"] == -math.inf


def test_grid_starts_with_minus_infinity_and_has_sixty_quantile_points() -> None:
    grid = b2.tau_grid([float(i) for i in range(1000)] + [None])

    assert grid[0] == (None, -math.inf)
    assert len(grid) == 61
    assert grid[1][0] == 0.5 and grid[-1][0] == 30.0
    assert all(a[1] <= b[1] for a, b in zip(grid, grid[1:], strict=False))


def test_abstained_rows_switch_only_the_abstained_questions_to_unknown_and_incorrect() -> None:
    rows = [{"qid": "a", "final_answer": "x"}, {"qid": "b", "final_answer": "y"}]
    judgements = [{"qid": "a", "correct": True}, {"qid": "b", "correct": False}]
    labels = [{"qid": "b", "status": "model", "abstain": False}]

    new_rows, new_judgements, new_labels = b2.abstained_rows(rows, judgements, labels, {"a", "b"})

    assert [r["final_answer"] for r in new_rows] == [prompts.UNKNOWN_TOKEN] * 2
    assert [j["correct"] for j in new_judgements] == [False, False]
    assert new_labels == [{"qid": "b", "status": fe.STATUS_LEXICAL, "abstain": True}]
    # 棄権なしなら入力と同じ
    assert b2.abstained_rows(rows, judgements, labels, set()) == (rows, judgements, labels)
