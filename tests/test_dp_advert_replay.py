"""d0010 A2 の再生（`atrium.dp_advert_replay`）の仕様：候補の和の欄・腕の行・腕の候補の番号への特徴量の写し．合成データだけを使う．"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from atrium.dp_advert_replay import (
    CANDIDATE_JUDGEMENTS,
    arm_row,
    assemble_arm_features,
    build_runs,
    generated_candidate,
)
from atrium.select_eval import CE_FEATURES


def _cand(uid: int, qid: str, source: str, arms: list[str]) -> dict[str, Any]:
    return {
        "uid": uid,
        "qid": qid,
        "source": source,
        "arms": arms,
        "context_doc_ids": [f"{source}/{i}." for i in range(2)],
        "top_score": 0.5 + uid / 100,
        "bm25_max": 10.0,
        "rrf_max": 0.03,
    }


def _record(
    uid: int, qid: str, answer: str = "Answer: yes", error: str | None = None
) -> dict[str, Any]:
    return {
        "key": f"cand|{qid}|{uid}",
        "error": error,
        "answer": answer,
        "avg_logprob": -0.1,
        "n_logprob_tokens": 3,
    }


def test_a_failed_generation_becomes_an_empty_answer_flagged_as_failed() -> None:
    cand = _cand(0, "q1", "a", ["base"])
    failed = generated_candidate(cand, _record(0, "q1", error="HTTPError"))
    assert failed["answer"] == "" and failed["generation_failed"] is True
    missing = generated_candidate(cand, None)
    assert missing["generation_failed"] is True
    ok = generated_candidate(cand, _record(0, "q1", "yes"))
    assert ok["generation_failed"] is False and ok["answer"] == "yes"
    assert ok["context_doc_ids"] == ["a/0.", "a/1."]


def test_arm_row_carries_the_arm_specific_probe_scores_and_the_shared_candidate_fields() -> None:
    built = {
        "a": generated_candidate(_cand(0, "q1", "a", ["base"]), _record(0, "q1", "x")),
        "b": generated_candidate(_cand(1, "q1", "b", ["base"]), _record(1, "q1", "y")),
    }
    probe = {
        "a": {"dense": 0.1, "bm25": 2.0, "fused": 1.0},
        "b": {"dense": 0.2, "bm25": 3.0, "fused": 2.0},
    }
    row = arm_row("q1", {"bank": "a", "gold": "g"}, ["a", "b"], probe, built)
    cands = row["owner_answer"]["candidates"]
    assert [c["source"] for c in cands] == ["a", "b"]
    assert [c["probe_fused"] for c in cands] == [1.0, 2.0]
    # 先頭の内積が最大の候補（b）が仮の最終回答
    assert row["final_answer"] == "y" and row["owner_answer"]["chosen_index"] == 1
    assert row["owner_answer"]["n_requests_total"] == 27


def test_build_runs_writes_the_union_dir_and_one_dir_per_arm_with_their_own_selection(
    tmp_path: Path,
) -> None:
    cands = [
        _cand(0, "q1", "a", ["base", "half"]),
        _cand(1, "q1", "b", ["base"]),
        _cand(2, "q1", "c", ["half"]),
    ]
    records = {f"cand|q1|{c['uid']}": _record(c["uid"], "q1", f"ans{c['uid']}") for c in cands}
    scores = {s: {"dense": 0.0, "bm25": 0.0, "fused": float(i)} for i, s in enumerate("abc")}
    doc = {
        "selections": {
            "base": {"holdout4": {"q1": ["a", "b"]}},
            "half": {"holdout4": {"q1": ["a", "c"]}},
        },
        "probe_scores": {
            "base": {"holdout4": {"q1": {s: scores[s] for s in "ab"}}},
            "half": {"holdout4": {"q1": {s: scores[s] for s in "ac"}}},
        },
    }
    prefix = str(tmp_path / "run_")
    summary = build_runs(
        doc, cands, records, {"q1": {"bank": "a", "gold": "g"}}, "holdout4", prefix
    )
    union = [
        json.loads(line)
        for line in (tmp_path / "run_cands" / "results.jsonl").read_text().splitlines()
    ]
    assert [c["source"] for c in union[0]["owner_answer"]["candidates"]] == ["a", "b", "c"]
    half = [
        json.loads(line)
        for line in (tmp_path / "run_half" / "results.jsonl").read_text().splitlines()
    ]
    assert [c["source"] for c in half[0]["owner_answer"]["candidates"]] == ["a", "c"]
    assert summary["n_generation_failed_candidates"] == 0
    assert not (tmp_path / "run_sel").exists()


def test_assemble_maps_union_features_onto_each_arms_candidate_numbers(tmp_path: Path) -> None:
    union_rows = [
        {
            "qid": "q1",
            "owner_answer": {"candidates": [{"source": "a"}, {"source": "b"}, {"source": "c"}]},
        }
    ]
    arm_rows = [{"qid": "q1", "owner_answer": {"candidates": [{"source": "a"}, {"source": "c"}]}}]
    union_dir, arm_dir = tmp_path / "union", tmp_path / "arm"
    union_dir.mkdir()
    arm_dir.mkdir()
    (union_dir / CE_FEATURES).write_text(
        "".join(json.dumps({"qid": "q1", "index": i, "ce_max": float(i)}) + "\n" for i in range(3))
    )
    counts = assemble_arm_features(union_dir, arm_dir, union_rows, arm_rows)
    out = [json.loads(line) for line in (arm_dir / CE_FEATURES).read_text().splitlines()]
    # 腕の 0 番目は和の a（0），1 番目は和の c（2）
    assert [(o["index"], o["ce_max"]) for o in out] == [(0, 0.0), (1, 2.0)]
    # 和に無いファイルは空として書く（下流が欠損として扱う）
    assert (arm_dir / CANDIDATE_JUDGEMENTS).read_text() == ""
    assert counts[CE_FEATURES] == 2
