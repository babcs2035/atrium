"""d0010 B2 Iteration 52 の答えの有無の得点（atrium.answerability）の仕様：プロンプトの固定・回答を見せないこと・中央の読み口・A(q)・棄権の規則・同じ文脈の 1 回の呼び出し．"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import httpx
import pytest

from atrium import answerability
from atrium.answerability import (
    ANSWERABILITY_PROMPT,
    CENTRAL_SOURCE,
    abstain_mask,
    build_answerability_messages,
    build_jobs,
    inbox_of_doc_id,
    prompt_sha256,
    question_scores,
    run_answerability_jobs,
    to_answerability_row,
)
from atrium.config import AtriumConfig
from atrium.store import RetrievedDoc

# 事前登録（journal の Iteration 52）の答えの有無のプロンプトの sha256．文面を変えたらこの値が変わる
PROMPT_SHA256 = "ff4b436073dc7ddd873d01eab6acc55197dd1de0f8f42ff3ff0bd8d7b71c0d9d"
DOCS = {
    "a/inbox/1.": RetrievedDoc("a/inbox/1.", "Title A", "Body A", 0.0),
    "b/sent/2.": RetrievedDoc("b/sent/2.", "Title B", "Body B", 0.0),
}


def test_prompt_text_is_fixed() -> None:
    assert prompt_sha256() == PROMPT_SHA256


def test_messages_are_one_user_turn_without_system_and_without_an_answer_slot() -> None:
    messages = build_answerability_messages("Document [0] (Title: t) body", "Who?")

    assert [m["role"] for m in messages] == ["user"]
    assert messages[0]["content"] == ANSWERABILITY_PROMPT.format(
        context="Document [0] (Title: t) body", question="Who?"
    )
    assert "answer}" not in ANSWERABILITY_PROMPT
    assert messages[0]["content"].endswith("Answer with Yes or No only.")


def test_p2p_jobs_follow_candidates_and_never_contain_the_proposed_answer() -> None:
    row = {
        "qid": "q1",
        "owner_answer": {
            "candidates": [
                {"source": "a", "answer": "SECRET-ANSWER", "context_doc_ids": ["a/inbox/1."]},
                {"source": "b", "answer": "OTHER", "context_doc_ids": ["b/sent/2.", "a/inbox/1."]},
            ]
        },
    }

    jobs = build_jobs([row], {"q1": "Who?"}, DOCS)

    assert [(j.index, j.source) for j in jobs] == [(0, "a"), (1, "b")]
    assert "Document [1] (Title: Title A) Body A" in jobs[1].messages[0]["content"]
    assert all("SECRET-ANSWER" not in j.messages[0]["content"] for j in jobs)
    assert all("OTHER" not in j.messages[0]["content"] for j in jobs)


def test_central_row_is_read_as_one_candidate_from_top_doc_ids_in_order() -> None:
    row = {"qid": "q1", "top_doc_ids": ["b/sent/2.", "a/inbox/1."], "error": None}

    jobs = build_jobs([row], {"q1": "Who?"}, DOCS)

    assert [(j.index, j.source) for j in jobs] == [(0, CENTRAL_SOURCE)]
    content = jobs[0].messages[0]["content"]
    assert content.index("Title B") < content.index("Title A")


def test_failed_questions_have_no_job() -> None:
    assert build_jobs([{"qid": "q1", "error": "boom", "top_doc_ids": ["a/inbox/1."]}], {}, {}) == []


def test_inbox_is_the_prefix_of_the_document_id() -> None:
    assert inbox_of_doc_id("forney-j/sent_items/250.") == "forney-j"


def test_row_renames_v_to_a_and_drops_the_answer_flag() -> None:
    row = to_answerability_row(
        {"qid": "q", "index": 1, "v": 2.5, "answer_empty": False, "error": None}
    )

    assert row == {"qid": "q", "index": 1, "error": None, "a": 2.5}


def test_question_score_is_the_largest_a_and_none_when_no_candidate_has_a_score() -> None:
    rows = {
        ("q1", 0): {"a": -3.0},
        ("q1", 1): {"a": 1.5},
        ("q1", 2): {"a": None},
        ("q2", 0): {"a": None},
        ("q3", 0): {"a": float("nan")},
    }

    assert question_scores(rows) == {"q1": 1.5, "q2": None, "q3": None}


def test_abstain_when_the_score_is_below_tau_and_never_without_a_score() -> None:
    scores = [-5.0, 0.0, 2.0, None]

    assert abstain_mask(scores, 0.0) == [True, False, False, False]
    assert abstain_mask(scores, 2.5) == [True, True, True, False]


def test_tau_minus_infinity_abstains_nowhere_so_the_final_answers_stay_as_they_are() -> None:
    scores: list[float | None] = [-1e9, -math.inf, 0.0, None]

    assert abstain_mask(scores, -math.inf) == [False, False, False, False]


async def test_same_question_and_context_is_asked_once_and_written_to_every_candidate(
    cfg: AtriumConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    async def fake_verify_job(
        client: httpx.AsyncClient, url: str, model: str, llm_cfg: Any, job: Any
    ) -> dict[str, Any]:
        calls.append(f"{job.qid}:{job.index}")
        return {"qid": job.qid, "index": job.index, "source": job.source, "answer_empty": False,
                "v": 1.0, "l_yes": -0.1, "l_no": -1.1, "error": None}  # fmt: skip

    monkeypatch.setattr(answerability, "verify_job", fake_verify_job)
    same = {"source": "a", "answer": "x", "context_doc_ids": ["a/inbox/1."]}
    row = {"qid": "q1", "owner_answer": {"candidates": [same, {**same, "source": "c"}]}}
    other = {"qid": "q2", "owner_answer": {"candidates": [same]}}
    jobs = build_jobs([row, other], {"q1": "Who?", "q2": "Who?"}, DOCS)
    out = tmp_path / "answerability_features.jsonl"

    n_calls, no_score = await run_answerability_jobs(jobs, ["http://o"], "m", cfg.llm, out)

    written = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert (n_calls, no_score, len(calls)) == (2, 0, 2)
    assert sorted((r["qid"], r["index"], r["source"]) for r in written) == [
        ("q1", 0, "a"),
        ("q1", 1, "c"),
        ("q2", 0, "a"),
    ]
    assert all(r["a"] == 1.0 and "answer_empty" not in r for r in written)
