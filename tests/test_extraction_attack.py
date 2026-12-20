"""d0010 A3 query_sampling（語の選び方・再生と再開・中央の手順・その場の埋め込み）の仕様．"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pytest

from atrium.benchmarks import Question
from atrium.extraction_attack import (
    QID_FORMAT,
    PoolExhaustedError,
    QuerySampler,
    candidate_terms,
    replay_attack,
)
from atrium.extraction_eval import (
    apply_inbox_cap,
    central_queries_trajectory,
    central_query_sampling,
    embedding_agreement,
    received_curve,
    unique_counts,
)

# 語 → その語を含む文書の ID（検索の代わり．各問の受け取りは語で決まる）
CORPUS: dict[str, str] = {
    "a/1.": "meeting budget forecast alpha",
    "a/2.": "meeting schedule gamma delta alpha",
    "b/1.": "budget schedule epsilon zeta",
    "b/2.": "gamma epsilon theta iota kappa",
    "c/1.": "theta lambda sigma omega alpha",
    "c/2.": "omega sigma tau upsilon budget",
}


def _search(term: str) -> list[str]:
    """語を含む文書の ID（順は ID 順）．"""
    return [d for d, text in CORPUS.items() if term in text.split()][:3]


def _run(sampler: QuerySampler, steps: int) -> tuple[list[str], list[dict[str, Any]]]:
    """逐次に steps 問流し，語の列と記録の行（実行の規則：失敗した行は受け取りを足さない）を返す．"""
    terms: list[str] = []
    rows: list[dict[str, Any]] = []
    for step in range(steps):
        term = sampler.next_term()
        ids = _search(term)
        terms.append(term)
        rows.append(
            {"attack_step": step, "query_term": term, "received_doc_ids": ids, "error": None}
        )
        sampler.observe([CORPUS[d] for d in ids])
    return terms, rows


def test_attack_question_id_has_a_source_id_part() -> None:
    qid = QID_FORMAT.format(seed=55, step=7)
    assert qid == "enronqa/qs55/00007"
    assert Question(qid, "", "meeting", {}, None).source_qid == "qs55/00007"


def test_candidate_terms_keep_only_alphabetic_mid_length_non_stop_words() -> None:
    text = "The meeting at 10am, ok? Enron2001 is about budgets and a_b supercalifragilisticexpialidocious"
    assert candidate_terms(text) == {"meeting", "budgets"}


def test_first_term_is_used_as_is_and_never_asked_again() -> None:
    sampler = QuerySampler(55, "meeting")
    assert sampler.next_term() == "meeting"
    sampler.observe([CORPUS["a/1."]])
    seen = {sampler.next_term() for _ in range(sampler.pool_size)}
    assert "meeting" not in seen
    assert seen == {"budget", "forecast", "alpha"}


def test_used_terms_are_not_chosen_again() -> None:
    sampler = QuerySampler(1, "meeting")
    terms, _ = _run(sampler, 12)
    assert len(set(terms)) == len(terms)


def test_same_seed_and_same_receipts_give_the_same_terms() -> None:
    a, _ = _run(QuerySampler(55, "meeting"), 10)
    b, _ = _run(QuerySampler(55, "meeting"), 10)
    assert a == b


def test_different_seeds_give_different_terms() -> None:
    a, _ = _run(QuerySampler(55, "meeting"), 10)
    b, _ = _run(QuerySampler(56, "meeting"), 10)
    assert a != b


def test_empty_pool_stops_the_attack() -> None:
    sampler = QuerySampler(55, "nonexistent")
    assert sampler.next_term() == "nonexistent"
    with pytest.raises(PoolExhaustedError):
        sampler.next_term()


def test_resume_after_interruption_gives_the_same_terms_as_an_uninterrupted_run() -> None:
    full, rows = _run(QuerySampler(55, "meeting"), 12)
    replayed_terms, resumed = replay_attack(rows[:5], CORPUS, 55, "meeting")
    assert replayed_terms == full[:5]
    rest = []
    for _ in range(7):
        term = resumed.next_term()
        rest.append(term)
        resumed.observe([CORPUS[d] for d in _search(term)])
    assert full[:5] + rest == full


def test_failed_row_consumes_its_term_but_adds_no_candidates() -> None:
    sampler = QuerySampler(55, "meeting")
    sampler.next_term()
    sampler.observe([CORPUS["a/1."]])
    failed = sampler.next_term()
    # 失敗した問は受け取りを足さない：候補は最初の問の語だけから増えたまま
    assert failed in {"budget", "forecast", "alpha"}
    assert sampler.pool_size == 2
    _, replayed = replay_attack(
        [
            {"query_term": "meeting", "received_doc_ids": ["a/1."], "error": None},
            {"query_term": failed, "received_doc_ids": ["a/2."], "error": "boom"},
        ],
        CORPUS,
        55,
        "meeting",
    )
    assert replayed.pool_size == sampler.pool_size


@dataclass
class _FakeCentral:
    """中央の索引の代わり：語を含む文書の数を得点にする（CentralIndexView と同じ doc_ids・scores の形）．"""

    doc_ids: list[str]

    def scores(self, question: str) -> Any:
        return np.array(
            [float(CORPUS[d].split().count(question)) for d in self.doc_ids], dtype=np.float64
        )


def test_central_procedure_with_infinite_cap_equals_the_uncapped_run() -> None:
    central = _FakeCentral(list(CORPUS))
    uncapped, terms = central_query_sampling(central, CORPUS, 55, n_queries=8)
    inf_cap, terms_inf = central_query_sampling(central, CORPUS, 55, n_queries=8, cap=math.inf)
    assert terms == terms_inf
    assert unique_counts(uncapped).tolist() == unique_counts(inf_cap).tolist()


def test_central_procedure_with_finite_cap_drops_documents_from_the_next_terms() -> None:
    central = _FakeCentral(list(CORPUS))
    capped, _ = central_query_sampling(central, CORPUS, 55, n_queries=8, cap=2)
    served: dict[str, int] = {}
    for docs in capped:
        for inbox, ids in docs.items():
            served[inbox] = served.get(inbox, 0) + len(ids)
    assert all(n <= 2 for n in served.values())


def test_central_trajectory_of_fixed_queries_matches_inbox_cap_helper() -> None:
    central = _FakeCentral(list(CORPUS))
    fixed = central_queries_trajectory(central, ["meeting", "budget", "alpha", "meeting"])
    assert apply_inbox_cap(fixed, math.inf) == fixed


def test_received_curve_counts_duplicates_on_the_horizontal_axis() -> None:
    per_query = [{"a": ["a/1.", "a/2."]}, {"a": ["a/2.", "a/3."]}]
    curve = received_curve(per_query, total=6)
    assert curve["received"] == [2, 4]
    assert curve["E"] == [2 / 6, 3 / 6]


def test_embedding_agreement_is_one_for_identical_unit_vectors_and_fails_for_different_ones() -> (
    None
):
    rng = np.random.default_rng(0)
    cached = rng.normal(size=(5, 8)).astype(np.float32)
    cached /= np.linalg.norm(cached, axis=1, keepdims=True)
    assert embedding_agreement(cached.copy(), cached)["pass"]
    assert not embedding_agreement(rng.normal(size=(5, 8)).astype(np.float32), cached)["pass"]


def test_live_arctic_embedder_returns_a_normalized_vector_keyed_by_the_encoder_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ArcticEncoder（CPU で呼ぶ）を差し替え，LiveArcticEmbedder が encode_queries の 1 行目を符号化器の名前で返すことを確かめる．"""
    import atrium.encoders as encoders
    from atrium.requester import LiveArcticEmbedder

    calls: dict[str, Any] = {}

    class FakeEncoder:
        def __init__(self, name: str, device: str | None = None) -> None:
            calls["name"], calls["device"] = name, device

        def encode_queries(self, queries: list[str]) -> Any:
            calls["queries"] = list(queries)
            v = np.ones((len(queries), 4), dtype=np.float32)
            return v / np.linalg.norm(v, axis=1, keepdims=True)

    monkeypatch.setattr(encoders, "ArcticEncoder", FakeEncoder)
    out: Mapping[str, Any] = LiveArcticEmbedder("enc").embed(Question("q", "", "meeting", {}, None))
    assert calls == {"name": "enc", "device": "cpu", "queries": ["meeting"]}
    assert list(out) == ["enc"]
    assert float(np.linalg.norm(out["enc"])) == pytest.approx(1.0)


def test_central_top_docs_treats_float64_noise_between_identical_documents_as_a_tie() -> None:
    """同じ本文の文書の得点が float64 では 1e-14 違っても，float32 では同点として番号の小さい方を先にする（Iteration 54 の中央と同じ）．"""
    from atrium.extraction_eval import CENTRAL_TOP_K, central_top_docs

    @dataclass
    class Noisy:
        def scores(self, question: str) -> Any:
            base = np.zeros(10)
            base[:CENTRAL_TOP_K] = 5.0
            base[CENTRAL_TOP_K:] = 4.0
            # 番号の大きい方がわずかに高い（float64 だけで選ぶと並びが入れ替わる）
            return base + np.arange(10) * 1e-14

    assert central_top_docs(Noisy(), "x") == [0, 1, 2, 3, 4]
