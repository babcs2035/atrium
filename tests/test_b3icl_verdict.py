"""scripts/d0009/b3icl_verdict.py（H3 の実機の 2 腕の G-S・G3・失敗の定義）の単体テスト．"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "d0009" / "b3icl_verdict.py"


def load_script() -> ModuleType:
    """scripts/ はパッケージではないので，パスから読み込む（sys.modules に登録しないと dataclass の解決が失敗する）．"""
    spec = importlib.util.spec_from_file_location("b3icl_verdict", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["b3icl_verdict"] = module
    spec.loader.exec_module(module)
    return module


V = load_script()


def row(
    sources: list[str], fused: list[float] | None = None, error: str | None = None
) -> dict[str, Any]:
    """候補の受信箱が sources で，選ばれた受信箱の融合得点が fused の結果の 1 行．"""
    fused = fused if fused is not None else [1.0 + i for i in range(len(sources))]
    return {
        "error": error,
        "owner_answer": {"candidates": [{"source": s} for s in sources]},
        "probe_selected_scores": {s: {"fused": f} for s, f in zip(sources, fused, strict=True)},
    }


def test_row_with_error_or_fewer_than_three_candidates_is_failed() -> None:
    assert not V.is_failed(row(["a", "b", "c"]))
    assert V.is_failed(row(["a", "b", "c"], error="timeout"))
    assert V.is_failed(row(["a", "b"]))


def test_same_candidate_gate_counts_identical_sets_and_tie_equivalent_sets() -> None:
    rows = {
        "rrf": {
            "q1": row(["a", "b", "c"]),
            "q2": row(["a", "b", "c"], [1.0, 2.0, 3.0]),
            "q3": row(["a", "b", "c"], [1.0, 2.0, 3.0]),
        },
        "bm25": {
            "q1": row(["c", "b", "a"]),
            "q2": row(["a", "b", "d"], [1.0, 2.0, 3.0 + 5e-5]),
            "q3": row(["a", "b", "d"], [1.0, 2.0, 4.0]),
        },
    }

    gate = V.same_candidate_gate(rows)

    # q1 は同じ集合，q2 は集合が違うが融合得点の差 ≤ 1e-4（同点），q3 は本当に違う
    assert (gate["n_identical_sets"], gate["n_tie_equivalent"], gate["n_questions"]) == (1, 1, 3)
    assert gate["differing_examples"] == ["q3"]
    assert not gate["passed"]


def test_failure_gate_counts_missing_rows_as_failures_and_applies_the_one_percent_limit() -> None:
    ok = {f"q{i}": row(["a", "b", "c"]) for i in range(99)}
    rows = {"rrf": dict(ok), "bm25": dict(ok)}

    gate = V.failure_gate(rows, n_expected=100)

    # 結果に無い 1 問は失敗：1 / 100 = 1% は上限を超えない
    assert gate["per_arm"]["rrf"]["n_failed"] == 1
    assert gate["passed"]
    rows["bm25"]["q0"] = row(["a", "b", "c"], error="502")
    assert not V.failure_gate(rows, n_expected=100)["passed"]


def outcome(qid: str, correct: bool) -> Any:
    """問 qid の，正誤だけを意味のある値にした結果．"""
    return V.QuestionOutcome(
        qid=qid, correct=correct, chosen_index=0, owner_in=True, chosen_owner=True
    )


def test_align_new_to_base_pairs_arms_by_qid_when_result_orders_differ() -> None:
    # 再開した腕は流し直しの行が末尾に付き，問の順が他の腕と違う（Iteration 43 の rrf 腕）
    base = [outcome("q1", True), outcome("q2", False), outcome("q3", True)]
    new = [outcome("q2", True), outcome("q3", True), outcome("q1", False)]
    outcomes = {"base": {"V2": base, "R3p": base}, "new": {"V2": new, "R3p": new}}

    aligned = V.align_new_to_base(outcomes)

    for rule in ("V2", "R3p"):
        assert [o.qid for o in aligned["new"][rule]] == ["q1", "q2", "q3"]
        assert [o.correct for o in aligned["new"][rule]] == [False, True, True]
    assert aligned["base"]["V2"] == base


def test_align_new_to_base_rejects_arms_with_different_question_sets() -> None:
    base = [outcome("q1", True), outcome("q2", False)]
    new = [outcome("q1", True), outcome("q3", False)]

    with pytest.raises(ValueError):
        V.align_new_to_base({"base": {"V2": base}, "new": {"V2": new}})
