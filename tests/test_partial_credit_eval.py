"""d0010 B3 の 4 分類（atrium.partial_credit_eval）の仕様：出力からの取り出し・UNKNOWN の字句・送り直し・部分点の得点．"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atrium import partial_credit_eval as pc
from atrium.config import AtriumConfig
from atrium.judge import JudgeItem
from atrium.paths import DatasetPaths


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("Same meaning.\nAnswer: perfect", "perfect"),
        ("Minor slip.\nAnswer: acceptable", "acceptable"),
        ("Reason.\n**Answer**: **Missing**", "missing"),
        ("Reason.\nAnswer: INCORRECT.", "incorrect"),
        ('Reason.\nAnswer: "acceptable"', "acceptable"),
        ("first\nAnswer: perfect\nrevised\nAnswer: incorrect", "incorrect"),
        ("Reason.\nAnswer: not acceptable", None),
        ("Reason.\nAnswer: partially correct", None),
        ("The answer is acceptable but no final line", None),
    ],
)
def test_extract_label_reads_the_last_answer_line(output: str, expected: str | None) -> None:
    assert pc.extract_label(output) == expected


def test_parse_crag4_is_true_only_when_a_label_is_extracted() -> None:
    assert pc.parse_crag4("Answer: missing") is True
    assert pc.parse_crag4("Answer: maybe") is None


def test_truthfulness_h_score_gives_half_point_to_acceptable_and_skips_unjudged() -> None:
    labels = ["perfect", "acceptable", "missing", "incorrect", None]
    # (1 + 0.5 + 0 − 1) ÷ 4
    assert pc.truthfulness_h_score(labels) == pytest.approx(0.125)


def test_prompt_formats_with_the_four_judge_fields() -> None:
    text = pc.CRAG4_PROMPT.format(email="E", question="Q", gold="G", answer="A")
    assert "Student Answer: A" in text
    assert "Correct Answer: G" in text


def test_crag4_judge_skips_unknown_resends_unparsed_once_and_dedups(
    cfg: AtriumConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [
        {"qid": "q0", "final_answer": "UNKNOWN. nothing found"},
        {"qid": "q1", "final_answer": "Bob"},
        {"qid": "q2", "final_answer": "Ann"},
        {"qid": "q3", "final_answer": ""},
    ]
    run = tmp_path / "run"
    run.mkdir()
    (run / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    monkeypatch.setattr(
        pc, "read_gold", lambda paths: {q: {"path": "p", "gold_answer": "g"} for q in ("q1", "q2")}
    )
    monkeypatch.setattr(pc, "email_lookup", lambda cfg, paths: {"p": "mail"})
    monkeypatch.setattr(pc, "question_texts", lambda paths: {"q1": "Q1?", "q2": "Q2?"})
    calls: list[str] = []

    async def fake_judge_items(
        items: list[JudgeItem], *args: object, **kwargs: object
    ) -> dict[str, tuple[bool | None, str]]:
        assert kwargs["prompt_template"] == pc.CRAG4_PROMPT
        calls.extend(i.key for i in items)
        # Bob は acceptable．Ann は 2 回とも取り出せない
        return {
            i.key: (True, "Answer: acceptable") if i.answer == "Bob" else (None, "unclear")
            for i in items
        }

    monkeypatch.setattr(pc, "judge_items", fake_judge_items)
    summary = pc.crag4_judge_run(
        cfg, DatasetPaths(tmp_path / "data"), run, tmp_path / "labels", ["u"], "m"
    )

    # UNKNOWN の字句・空の回答は送らず，取り出せなかった件は 1 回だけ送り直す
    assert sorted(calls) == ["q1", "q2", "q2" + pc.RETRY_SUFFIX]
    records = [
        json.loads(line)
        for line in (tmp_path / "labels" / "run" / pc.CRAG4).read_text("utf-8").splitlines()
    ]
    assert [(r["label"], r["status"]) for r in records] == [
        ("missing", pc.STATUS_LEXICAL),
        ("acceptable", pc.STATUS_MODEL),
        (None, pc.STATUS_UNPARSED),
        ("missing", pc.STATUS_LEXICAL),
    ]
    assert summary["n_unjudged"] == 0
