"""Iteration 71 の一覧の検証（atrium.answer_listwise）の仕様：プロンプトの固定・巡回の順・記号から候補への写像・下限の扱い・本文の切り詰め．"""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest

from atrium.answer_listwise import (
    LISTWISE_PROMPT,
    NO_LETTER_ERROR,
    ROTATIONS,
    build_jobs,
    build_listwise_messages,
    is_final_row,
    letter_scores,
    listwise_job,
    listwise_scores,
    position_probabilities,
    prompt_sha256,
    read_listwise_scores,
    truncated_context,
)
from atrium.answer_verify import OVERFLOW_ERROR, verify_llm_config
from atrium.config import AtriumConfig
from atrium.store import RetrievedDoc

# 事前登録（journal の Iteration 71）の一覧の検証のプロンプトの sha256．文面を変えたらこの値が変わる
PROMPT_SHA256 = "f912fa560335f7efb693b7854a8ae2f16fa86009f08a5da94de3e9a9634c82df"


def row(order: tuple[int, ...], a: float | None, b: float | None, c: float | None, floor: float):
    """1 回の行（得点あり）．a・b・c は位置 A・B・C の記号の対数確率（None は上位に無い）．"""
    return {
        "qid": "q",
        "rotation": 0,
        "order": list(order),
        "logprobs": {"A": a, "B": b, "C": c},
        "floor": floor,
        "error": None,
    }


def test_listwise_prompt_text_is_fixed() -> None:
    assert prompt_sha256() == PROMPT_SHA256


def test_messages_are_one_user_turn_with_candidates_in_the_given_order() -> None:
    messages = build_listwise_messages(
        "Who?", ["ctx0", "ctx1", "ctx2"], ["ans0", "ans1", "ans2"], (1, 2, 0)
    )

    assert [m["role"] for m in messages] == ["user"]
    content = messages[0]["content"]
    assert "Candidate A\nEmails:\nctx1\nAnswer: ans1" in content
    assert "Candidate B\nEmails:\nctx2\nAnswer: ans2" in content
    assert "Candidate C\nEmails:\nctx0\nAnswer: ans0" in content
    assert (
        content.index("Candidate A") < content.index("Candidate B") < content.index("Candidate C")
    )
    assert content.startswith("Question: Who?\n\nBelow are 3 candidate answers")
    assert content.endswith("Answer with the letter only (A, B, or C).")
    assert LISTWISE_PROMPT.count("{question}") == 2


def test_three_rotations_put_every_candidate_on_every_letter_once() -> None:
    assert ROTATIONS == ((0, 1, 2), (1, 2, 0), (2, 0, 1))
    for candidate in range(3):
        positions = sorted(order.index(candidate) for order in ROTATIONS)
        assert positions == [0, 1, 2]


def test_letter_probability_goes_back_to_the_candidate_placed_there() -> None:
    # 回 (1,2,0)：記号 A の位置には候補 1 がいるので，A の確率が候補 1 に入る
    only_a = row((1, 2, 0), -0.01, -9.0, -9.0, -9.0)
    scores = listwise_scores([only_a])

    assert max(scores, key=lambda i: scores[i]) == 1
    p = position_probabilities(only_a)
    assert sum(p) == pytest.approx(1.0)
    assert scores[1] == pytest.approx(math.log(p[0]))
    assert scores[2] == pytest.approx(math.log(p[1]))
    assert scores[0] == pytest.approx(math.log(p[2]))


def test_lw_is_the_log_of_the_mean_probability_over_rotations() -> None:
    r0 = row((0, 1, 2), -0.1, -2.0, -3.0, -3.0)
    r1 = row((1, 2, 0), -0.5, -0.7, -4.0, -4.0)
    p0, p1 = position_probabilities(r0), position_probabilities(r1)

    scores = listwise_scores([r0, r1])

    assert scores[0] == pytest.approx(math.log((p0[0] + p1[2]) / 2))
    assert scores[1] == pytest.approx(math.log((p0[1] + p1[0]) / 2))
    assert scores[2] == pytest.approx(math.log((p0[2] + p1[1]) / 2))


def test_letter_missing_from_the_top_list_takes_the_smallest_logprob_of_the_list() -> None:
    top = [("A", -0.2), ("x", -1.5), ("B", -3.0)]
    score = letter_scores(top)

    assert score.logprobs == {"A": -0.2, "B": -3.0, "C": None}
    assert score.floor == -3.0
    # C は下限 −3.0 で代えて 3 記号の中で正規化する
    r = row((0, 1, 2), -0.2, -3.0, None, -3.0)
    total = math.log(math.exp(-0.2) + math.exp(-3.0) + math.exp(-3.0))
    assert position_probabilities(r)[2] == pytest.approx(math.exp(-3.0 - total))


def test_letters_match_ignoring_case_and_surrounding_spaces_and_sum_duplicates() -> None:
    score = letter_scores([(" a", -1.0), ("A", -1.0), ("b", -2.0)])

    assert score.logprobs["A"] == pytest.approx(-1.0 + math.log(2))
    assert score.logprobs["B"] == -2.0


def test_a_call_without_any_of_the_three_letters_has_no_score_and_is_final() -> None:
    score = letter_scores([("Yes", -0.1), ("No", -2.0)])

    assert score.no_letter and score.first_token == "Yes"
    assert is_final_row({"error": NO_LETTER_ERROR})
    assert is_final_row({"error": OVERFLOW_ERROR})
    assert is_final_row({"error": None})
    assert not is_final_row({"error": "http_500"})


def test_rows_without_a_score_are_excluded_and_no_scored_row_means_missing() -> None:
    good = row((0, 1, 2), -0.1, -3.0, -3.0, -3.0)
    bad = {"qid": "q", "rotation": 1, "order": [1, 2, 0], "error": NO_LETTER_ERROR}
    overflow = {"qid": "q", "rotation": 2, "order": [2, 0, 1], "error": OVERFLOW_ERROR}

    assert listwise_scores([good, bad, overflow]) == listwise_scores([good])
    assert listwise_scores([bad, overflow]) == {}
    assert listwise_scores([]) == {}


def test_read_listwise_scores_keeps_the_later_row_and_marks_missing_candidates_as_none(
    tmp_path: Path,
) -> None:
    path = tmp_path / "listwise_features.jsonl"
    stale = {"qid": "q0", "rotation": 0, "order": [0, 1, 2], "error": "http_500"}
    fresh = row((0, 1, 2), -0.1, -3.0, -3.0, -3.0) | {"qid": "q0"}
    unscored = {"qid": "q1", "rotation": 0, "order": [0, 1, 2], "error": NO_LETTER_ERROR}
    path.write_text("".join(json.dumps(r) + "\n" for r in (stale, fresh, unscored)))

    scores = read_listwise_scores(path)

    assert scores[("q0", 0)] is not None and scores[("q0", 0)] > scores[("q0", 1)]  # type: ignore[operator]
    assert [scores[("q1", i)] for i in range(3)] == [None, None, None]


def test_email_bodies_are_cut_to_the_first_2000_chars_but_titles_are_kept() -> None:
    long_title = "T" * 3000
    docs = [RetrievedDoc("d0", long_title, "x" * 2500 + "TAIL", 0.0)]

    context = truncated_context(docs, 2000)

    assert context == f"Document [0] (Title: {long_title}) " + "x" * 2000
    assert "TAIL" not in context
    short = [RetrievedDoc("d1", "t", "short body", 0.0)]
    assert truncated_context(short, 2000) == "Document [0] (Title: t) short body"


def test_jobs_make_three_rotations_per_three_candidate_question_and_skip_others() -> None:
    def cands(n: int) -> list[dict[str, object]]:
        return [{"source": f"s{i}", "answer": f"a{i}", "context_doc_ids": ["d"]} for i in range(n)]

    rows = [
        {"qid": "q3", "error": None, "owner_answer": {"candidates": cands(3)}},
        {"qid": "q2", "error": None, "owner_answer": {"candidates": cands(2)}},
        {"qid": "qe", "error": "x", "owner_answer": {"candidates": cands(3)}},
    ]
    docs = {"d": RetrievedDoc("d", "T", "B" * 2500, 0.0)}

    jobs = build_jobs(rows, {"q3": "Q?", "q2": "Q?", "qe": "Q?"}, docs)

    assert [(j.qid, j.rotation, j.order) for j in jobs] == [
        ("q3", 0, (0, 1, 2)),
        ("q3", 1, (1, 2, 0)),
        ("q3", 2, (2, 0, 1)),
    ]
    assert "B" * 2000 in jobs[0].messages[0]["content"]
    assert "B" * 2001 not in jobs[0].messages[0]["content"]


async def test_listwise_job_records_letter_logprobs_and_does_not_write_texts(
    cfg: AtriumConfig,
) -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        top = [("B", -0.1), ("A", -2.5), ("C", -4.0)]
        first = {
            "token": "B",
            "logprob": -0.1,
            "bytes": [],
            "top_logprobs": [{"token": t, "logprob": lp, "bytes": []} for t, lp in top],
        }
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "B"},
                "logprobs": [first],
                "prompt_eval_count": 9000,
                "total_duration": 3_000_000_000,
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    jobs = build_jobs(
        [
            {
                "qid": "q",
                "error": None,
                "owner_answer": {
                    "candidates": [
                        {"source": s, "answer": "SECRET ANSWER", "context_doc_ids": ["d"]}
                        for s in "abc"
                    ]
                },
            }
        ],
        {"q": "Q?"},
        {"d": RetrievedDoc("d", "T", "SECRET BODY", 0.0)},
    )

    result = await listwise_job(client, "http://o", "gemma", verify_llm_config(cfg.llm), jobs[1])

    assert result["order"] == [1, 2, 0]
    assert result["logprobs"] == {"A": -2.5, "B": -0.1, "C": -4.0}
    assert (result["prompt_eval_count"], result["total_duration_s"], result["error"]) == (
        9000,
        3.0,
        None,
    )
    assert "SECRET" not in json.dumps(result)
    assert seen[0]["options"]["num_predict"] == 1  # type: ignore[index]
    assert seen[0]["options"]["seed"] == 12  # type: ignore[index]
    assert seen[0]["top_logprobs"] == 20 and seen[0]["think"] is False
