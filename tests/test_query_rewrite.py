"""Iteration 67 の質問の書き換え（atrium.query_rewrite）の仕様：切り詰め・空の扱い・語の和・hyde の埋め込みの長さ."""

from __future__ import annotations

import numpy as np
import pytest

from atrium.query_rewrite import (
    MAX_CHARS,
    build_messages,
    clean_output,
    hyde_embedding,
    is_fabricated,
    question_plus_rewrite,
    rewrite_terms,
)


def test_clean_output_strips_whitespace() -> None:
    assert clean_output("kw", "  alpha, beta \n") == "alpha, beta"


def test_clean_output_of_blank_is_empty() -> None:
    assert clean_output("q2d", " \n\t ") == ""


@pytest.mark.parametrize("kind", ["kw", "q2d", "hyde"])
def test_clean_output_keeps_exactly_the_limit_and_cuts_one_over(kind: str) -> None:
    limit = MAX_CHARS[kind]
    assert len(clean_output(kind, "x" * limit)) == limit
    assert len(clean_output(kind, "x" * (limit + 1))) == limit


def test_rewrite_terms_is_union_without_duplicates_in_order() -> None:
    assert rewrite_terms("Who sent the Enron memo?", "memo, Skilling, enron") == [
        "who",
        "sent",
        "the",
        "enron",
        "memo",
        "skilling",
    ]


def test_rewrite_terms_with_empty_rewrite_is_the_original_question_terms() -> None:
    assert rewrite_terms("Gas price in May", "") == ["gas", "price", "in", "may"]


def test_question_plus_rewrite_falls_back_to_question_when_empty() -> None:
    assert question_plus_rewrite("q?", "") == "q?"
    assert question_plus_rewrite("q?", "Subject: x") == "q? Subject: x"


def test_hyde_embedding_rows_are_unit_length() -> None:
    rng = np.random.default_rng(0)
    q = rng.normal(size=(4, 8)).astype(np.float32)
    d = rng.normal(size=(4, 8)).astype(np.float32)
    out = hyde_embedding(q, d)
    assert np.allclose(np.linalg.norm(out, axis=1), 1.0, atol=1e-5)


def test_is_fabricated_detects_capitalized_word_absent_from_question() -> None:
    assert is_fabricated("who wrote it", "From: John Smith")
    assert not is_fabricated("Did John write it", "john wrote it")


def test_build_messages_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError):
        build_messages("nope", "q")


def test_hyde_and_q2d_use_the_same_instruction() -> None:
    assert build_messages("hyde", "q") == build_messages("q2d", "q")
