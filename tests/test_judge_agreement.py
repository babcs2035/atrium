"""採点の一致のゲート G-JC（atrium.judge_agreement）の仕様．"""

from __future__ import annotations

import json
from pathlib import Path

from atrium.judge_agreement import (
    MIN_PAIRS,
    Arm,
    EnvRecord,
    build_arm,
    check_pair,
    estimate_psi0,
    gate_jc,
    provenance_summary,
)

ENV = EnvRecord("stage-1", "0.12.0", "sha256:abc")


def write_progress(path: Path, rows: list[tuple[str, str, bool | None]]) -> Path:
    """key・prompt_sha256・correct の行で進捗のファイルを書く．"""
    path.write_text(
        "".join(
            json.dumps({"key": k, "prompt_sha256": s, "correct": c, "output": ""}) + "\n"
            for k, s, c in rows
        ),
        encoding="utf-8",
    )
    return path


def make_arm(tmp_path: Path, name: str, shas: dict[str, bool | None], env: EnvRecord = ENV) -> Arm:
    """share なしの腕（全行が新規）．"""
    return build_arm(
        name,
        write_progress(tmp_path / f"{name}.jsonl", [(s, s, c) for s, c in shas.items()]),
        [],
        env,
    )


def test_rows_found_in_the_share_progress_are_copies(tmp_path: Path) -> None:
    shared = write_progress(tmp_path / "old.jsonl", [("q1", "h1", True), ("q2", "h2", False)])
    mine = write_progress(tmp_path / "new.jsonl", [("a", "h1", True), ("b", "h9", False)])
    arm = build_arm("new", mine, [shared], ENV)
    assert arm.copied_keys == {"a"}
    assert arm.copy_sources == {"a": "old.jsonl"}
    assert arm.new_by_sha() == {"h9": False}
    summary = provenance_summary(arm)
    assert (summary["n_rows"], summary["n_copied"], summary["n_new"]) == (2, 1, 1)


def test_unparsed_verdict_counts_as_incorrect(tmp_path: Path) -> None:
    arm = make_arm(tmp_path, "a", {"h1": None, "h2": True})
    assert arm.new_by_sha() == {"h1": False, "h2": True}


def test_copied_pairs_are_excluded_from_agreement(tmp_path: Path) -> None:
    """写しどうしは自明に一致するので C に入らない．"""
    old = write_progress(
        tmp_path / "old.jsonl", [(f"k{i}", f"h{i}", True) for i in range(MIN_PAIRS)]
    )
    a = build_arm(
        "a",
        write_progress(tmp_path / "a.jsonl", [(f"k{i}", f"h{i}", True) for i in range(MIN_PAIRS)]),
        [old],
        ENV,
    )
    b = build_arm(
        "b",
        write_progress(tmp_path / "b.jsonl", [(f"k{i}", f"h{i}", True) for i in range(MIN_PAIRS)]),
        [old],
        ENV,
    )
    result = check_pair(a, b, psi0=0.0)
    assert result["n_pairs"] == 0
    assert result["criterion"] == "same_stage_and_environment"


def test_large_pair_set_with_no_disagreement_passes(tmp_path: Path) -> None:
    shas = {f"h{i}": i % 3 != 0 for i in range(MIN_PAIRS)}
    result = check_pair(make_arm(tmp_path, "a", shas), make_arm(tmp_path, "b", shas), psi0=0.0)
    assert (result["criterion"], result["psi"], result["passed"]) == ("agreement", 0.0, True)


def test_one_sided_disagreement_fails_the_direction_check(tmp_path: Path) -> None:
    """混在（片方の環境が厳しい）を想定：b が 10% だけ正解を落とすと向きの偏りで落ちる．"""
    a = {f"h{i}": True for i in range(MIN_PAIRS)}
    b = {s: (i % 10 != 0) for i, s in enumerate(a)}
    result = check_pair(make_arm(tmp_path, "a", a), make_arm(tmp_path, "b", b), psi0=0.0)
    assert result["b_only_first_correct"] == MIN_PAIRS // 10
    assert result["c_only_second_correct"] == 0
    assert result["passed"] is False


def test_symmetric_small_disagreement_passes(tmp_path: Path) -> None:
    a = {f"h{i}": True for i in range(MIN_PAIRS)}
    b = dict(a)
    b["h0"] = False
    a["h1"] = False
    b["h1"] = True
    result = check_pair(make_arm(tmp_path, "a", a), make_arm(tmp_path, "b", b), psi0=0.0)
    assert (result["psi"] <= 0.03, result["passed"]) == (True, True)


def test_psi_max_grows_with_measured_psi0(tmp_path: Path) -> None:
    a = {f"h{i}": True for i in range(MIN_PAIRS)}
    b = dict(a)
    for i in range(0, 12, 2):
        b[f"h{i}"] = False
        a[f"h{i + 1}"] = False
        b[f"h{i + 1}"] = True
    arm_a, arm_b = make_arm(tmp_path, "a", a), make_arm(tmp_path, "b", b)
    assert check_pair(arm_a, arm_b, psi0=0.0)["passed"] is False  # ψ = 0.04 > 0.03
    assert check_pair(arm_a, arm_b, psi0=0.03)["passed"] is True  # ψ_max = 0.06


def test_small_pair_set_requires_same_recorded_environment(tmp_path: Path) -> None:
    shas = {f"h{i}": True for i in range(5)}
    other_env = EnvRecord("stage-2", "0.12.0", "sha256:abc")
    same = check_pair(make_arm(tmp_path, "a", shas), make_arm(tmp_path, "b", shas), 0.0)
    different = check_pair(
        make_arm(tmp_path, "c", shas), make_arm(tmp_path, "d", shas, other_env), 0.0
    )
    unrecorded = check_pair(
        make_arm(tmp_path, "e", shas, EnvRecord("s")),
        make_arm(tmp_path, "f", shas, EnvRecord("s")),
        0.0,
    )
    assert (same["passed"], different["passed"], unrecorded["passed"]) == (True, False, False)


def test_gate_passes_only_when_every_pair_passes(tmp_path: Path) -> None:
    shas = {f"h{i}": True for i in range(MIN_PAIRS)}
    bad = {s: (i % 10 != 0) for i, s in enumerate(shas)}
    arms = [
        make_arm(tmp_path, "a", shas),
        make_arm(tmp_path, "b", shas),
        make_arm(tmp_path, "c", bad),
    ]
    assert gate_jc(arms[:2], 0.0)["passed"] is True
    assert gate_jc(arms, 0.0)["passed"] is False


def test_psi0_pools_pairs_over_all_arms(tmp_path: Path) -> None:
    a = {f"h{i}": True for i in range(100)}
    b = dict(a)
    b["h0"] = False
    estimate = estimate_psi0([make_arm(tmp_path, "a", a), make_arm(tmp_path, "b", b)])
    assert (estimate["n_pairs"], estimate["n_disagreements"], estimate["psi0"]) == (100, 1, 0.01)
