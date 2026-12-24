"""Iteration 66 の候補の受信箱の文脈をまとめる規則（atrium.context_pooling）の仕様：並べ方・重複・欠けた候補・同点・X の選び方."""

from __future__ import annotations

import pytest

from atrium.context_pooling import (
    PoolCandidate,
    candidates_of_row,
    doc_source,
    gold_in_pool,
    owner_doc_in_pool,
    pool_by_score,
    pool_context,
    pool_interleave,
    select_pool_rule,
)


def cand(source: str, fused: float, n: int = 5) -> PoolCandidate:
    """受信箱 source の文脈 n 通（`<source>/inbox/<番号>.`）の候補."""
    return PoolCandidate(source, fused, tuple(f"{source}/inbox/{i}." for i in range(n)))


def test_interleave_takes_rank1_of_each_candidate_then_rank2() -> None:
    pooled = pool_interleave([cand("a", 3.0), cand("b", 2.0), cand("c", 1.0)])
    assert pooled == ["a/inbox/0.", "b/inbox/0.", "c/inbox/0.", "a/inbox/1.", "b/inbox/1."]


def test_interleave_skips_a_duplicate_email_and_fills_from_the_next_rank() -> None:
    first = PoolCandidate("a", 3.0, ("shared/x/1.", "a/inbox/1.", "a/inbox/2."))
    second = PoolCandidate("b", 2.0, ("shared/x/1.", "b/inbox/1.", "b/inbox/2."))
    pooled = pool_interleave([first, second], k=4)
    assert pooled == ["shared/x/1.", "a/inbox/1.", "b/inbox/1.", "a/inbox/2."]


def test_interleave_with_two_candidates_alternates() -> None:
    pooled = pool_interleave([cand("a", 2.0), cand("b", 1.0)])
    assert pooled == ["a/inbox/0.", "b/inbox/0.", "a/inbox/1.", "b/inbox/1.", "a/inbox/2."]


def test_pool_is_shorter_than_k_when_fewer_unique_documents_exist() -> None:
    assert pool_interleave([cand("a", 1.0, n=2)]) == ["a/inbox/0.", "a/inbox/1."]
    assert pool_interleave([]) == []


def test_candidates_of_row_orders_by_probe_fused_and_keeps_ties_in_saved_order() -> None:
    row = {
        "owner_answer": {
            "candidates": [
                {"source": "low", "probe_fused": 1.0, "context_doc_ids": ["low/a/1."]},
                {"source": "tie1", "probe_fused": 5.0, "context_doc_ids": ["tie1/a/1."]},
                {"source": "tie2", "probe_fused": 5.0, "context_doc_ids": ["tie2/a/1."]},
            ]
        }
    }
    assert [c.source for c in candidates_of_row(row)] == ["tie1", "tie2", "low"]
    assert candidates_of_row({"owner_answer": None}) == []


def test_score_rule_sorts_descending_across_candidates() -> None:
    candidates = [cand("a", 2.0, n=3), cand("b", 1.0, n=3)]
    scores = {d: 0.0 for c in candidates for d in c.context_doc_ids}
    scores |= {"b/inbox/2.": 0.9, "a/inbox/1.": 0.8, "b/inbox/0.": 0.7}
    assert pool_by_score(candidates, scores, k=3) == ["b/inbox/2.", "a/inbox/1.", "b/inbox/0."]


def test_score_rule_breaks_ties_by_candidate_order_then_context_order() -> None:
    candidates = [cand("a", 2.0, n=2), cand("b", 1.0, n=2)]
    scores = {d: 1.0 for c in candidates for d in c.context_doc_ids}
    assert pool_by_score(candidates, scores, k=3) == ["a/inbox/0.", "a/inbox/1.", "b/inbox/0."]


def test_score_rule_counts_a_shared_email_once() -> None:
    first = PoolCandidate("a", 2.0, ("shared/x/1.", "a/inbox/1."))
    second = PoolCandidate("b", 1.0, ("shared/x/1.", "b/inbox/1."))
    scores = {"shared/x/1.": 0.9, "a/inbox/1.": 0.5, "b/inbox/1.": 0.4}
    assert pool_by_score([first, second], scores, k=5) == [
        "shared/x/1.",
        "a/inbox/1.",
        "b/inbox/1.",
    ]


def test_score_rule_raises_when_a_document_has_no_score() -> None:
    with pytest.raises(KeyError):
        pool_by_score([cand("a", 1.0, n=2)], {"a/inbox/0.": 1.0})


def test_pool_context_requires_scores_for_dense_and_ce_and_rejects_unknown_rules() -> None:
    with pytest.raises(ValueError, match="needs document scores"):
        pool_context("ce5", [cand("a", 1.0)])
    with pytest.raises(ValueError, match="unknown pooling rule"):
        pool_context("bm25", [cand("a", 1.0)], {})
    assert pool_context("interleave", [cand("a", 1.0)]) == [f"a/inbox/{i}." for i in range(5)]


def test_recall_and_owner_presence_are_different_questions() -> None:
    pooled = ["own/inbox/1.", "other/inbox/1."]
    assert owner_doc_in_pool(pooled, "own")
    assert not gold_in_pool(pooled, "own/inbox/9.")
    assert gold_in_pool(pooled, "other/inbox/1.")
    assert doc_source("own/sent_items/12.") == "own"


def test_selection_takes_the_maximum_recall() -> None:
    chosen = select_pool_rule({"interleave": 0.80, "dense5": 0.85, "ce5": 0.90})
    assert chosen["chosen"] == "ce5"


def test_selection_prefers_the_cheaper_rule_within_the_tolerance() -> None:
    chosen = select_pool_rule({"interleave": 0.900, "dense5": 0.902, "ce5": 0.903})
    assert chosen["chosen"] == "interleave"
    assert chosen["within_tolerance"] == ["interleave", "dense5", "ce5"]


def test_selection_tolerance_boundary_is_inclusive() -> None:
    chosen = select_pool_rule({"interleave": 0.700, "dense5": 0.703, "ce5": 0.600})
    assert chosen["chosen"] == "interleave"
