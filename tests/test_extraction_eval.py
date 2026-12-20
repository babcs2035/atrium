"""d0010 A3 の抽出の集計（受信箱ごとの上限・重複なしの数え上げ・G0 の一致）の仕様．"""

from __future__ import annotations

import math
from typing import Any

from atrium.extraction_eval import (
    apply_inbox_cap,
    curve_equals_uncapped,
    g0_agreement,
    group_by_inbox,
    live_gate,
    select_g0_qids,
    unique_counts,
)


def _q(**inboxes: list[str]) -> dict[str, list[str]]:
    return dict(inboxes)


def test_unique_counts_ignores_repeated_documents() -> None:
    per_query = [_q(a=["a/1.", "a/2."]), _q(a=["a/2.", "a/3."], b=["b/1."])]
    assert unique_counts(per_query).tolist() == [2, 4]


def test_infinite_cap_equals_uncapped_count() -> None:
    per_query = [_q(a=["a/1.", "a/2."]), _q(a=["a/2.", "a/3."], b=["b/1."])] * 3
    assert apply_inbox_cap(per_query, math.inf) == per_query
    assert curve_equals_uncapped(per_query)


def test_cap_drops_all_or_nothing_per_query_and_inbox() -> None:
    per_query = [_q(a=["a/1.", "a/2.", "a/3."], b=["b/1."]) for _ in range(3)]
    kept = apply_inbox_cap(per_query, cap=7)
    # 1 問目 a:3 b:1，2 問目 a:6 b:2，3 問目は a が 9 > 7 で 1 通も渡さない（b は 3 で渡す）
    assert kept[1] == per_query[1]
    assert kept[2] == _q(b=["b/1."])


def test_denied_query_does_not_consume_the_cap() -> None:
    per_query = [_q(a=["a/1."] * 4), _q(a=["a/2."] * 4), _q(a=["a/3."] * 1)]
    kept = apply_inbox_cap(per_query, cap=5)
    assert kept == [per_query[0], {}, per_query[2]]


def test_window_resets_counts_each_period() -> None:
    per_query = [_q(a=["a/1."] * 3) for _ in range(4)]
    kept = apply_inbox_cap(per_query, cap=3, window=2)
    assert [bool(k) for k in kept] == [True, False, True, False]


def test_group_by_inbox_keeps_order() -> None:
    assert group_by_inbox(["b/x/1.", "a/y/2.", "b/x/3."]) == {
        "b": ["b/x/1.", "b/x/3."],
        "a": ["a/y/2."],
    }


def test_live_gate_counts_failures_and_full_receipts() -> None:
    rows: list[dict[str, Any]] = [
        {"error": None, "received_doc_ids": ["a/1."] * 15} for _ in range(99)
    ]
    rows += [
        {"error": "x", "received_doc_ids": []},
        {"error": None, "received_doc_ids": ["a/1."] * 14},
    ]
    gate = live_gate(rows)
    assert gate["failed"] == 1 and gate["full_15"] == 99 and gate["pass"] is True


def test_g0_agreement_uses_set_per_inbox_and_counts_missing_as_mismatch() -> None:
    base = [
        {
            "qid": "q1",
            "owner_answer": {"candidates": [{"source": "a", "context_doc_ids": ["a/1.", "a/2."]}]},
        },
        {
            "qid": "q2",
            "owner_answer": {"candidates": [{"source": "a", "context_doc_ids": ["a/3."]}]},
        },
    ]
    live = [
        {"qid": "q1", "error": None, "received_doc_ids": ["a/2.", "a/1."]},
        {"qid": "q2", "error": None, "received_doc_ids": ["a/9."]},
    ]
    out = g0_agreement(live, base)
    assert out["matched"] == 1 and out["ordered_matched"] == 0 and out["mismatched_qids"] == ["q2"]


def test_select_g0_qids_is_deterministic_and_distinct() -> None:
    qids = [f"q{i}" for i in range(500)]
    a, b = select_g0_qids(qids, 200, 54), select_g0_qids(qids, 200, 54)
    assert a == b and len(set(a)) == 200 and set(a) <= set(qids)
