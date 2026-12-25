"""Iteration 73 手順 D（0-2 (d)）：Iteration 66〜72 の dev のゲートの採点の出どころの洗い出しと，新しい採点での計算し直し（CPU のみ）．

使い方（リポジトリの直下．scripts/judge_provenance/rj73_judge.sh の採点が済んでから）:
    uv run python scripts/judge_provenance/dev_gate_audit.py     # results/judge_provenance/gate_audit.json を書く

各ゲートの両側の項目の出どころ（11 月の gpu4 の写しか，12 月の wafl の採点か）を数え，選択は元のまま固定して正誤だけを
results/rj73_dev_rejudge/ の新しい採点に替えて，ゲートの規則・種を元のまま当てる．ゲートの通過・不通過が元と変われば exit code 2．
統計は既存の実装（atrium.verdict.paired_bootstrap_ci・atrium.analysis.mcnemar_exact・各 Iteration の評価スクリプトの関数）を呼ぶ．
"""

from __future__ import annotations

import dataclasses
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import rerun_variance as rv
from atrium.analysis import mcnemar_exact
from atrium.arrays import F64Array
from atrium.select_eval import read_candidate_judgements
from atrium.verdict import paired_bootstrap_ci

HERE = Path(__file__).resolve().parent
for sub in (HERE, HERE.parent / "p2p_selector_listwise", HERE.parent / "p2p_selector_retrain"):
    sys.path.insert(0, str(sub))
import dev_mix_check as mix  # noqa: E402  A1 の出どころの規則
import lw_eval as lw  # noqa: E402  Iteration 71 の dev の読み込み（lw を含む）
import rt_eval as rt  # noqa: E402  Iteration 70 の dev の読み込み

RESULTS = Path("results")
REJUDGE = RESULTS / "rj73_dev_rejudge"
OUT = RESULTS / "judge_provenance" / "gate_audit.json"
BOOTSTRAP_SAMPLES = 10_000
G66 = {"seed": 66, "min_delta": -0.010}
G70 = {"seed": 70, "min_diff": 0.004}
G71 = {"seed": 71, "min_diff": 0.004}
# G0 の再現（元の g_d.json の正解数）
G0_V2C_OOF, G0_V2_FIXED, G0_V2L_OOF = 2205, 2207, 2208
G0_G66_PAIRED, G0_G66_DELTA = 2946, 0.0471826205023761
SHARE_DEV_POOL = ["h3_pool_r1", "h3_pool_r2", "h3_pool_r3"]


def read_json(path: Path) -> Any:
    """JSON を読む．"""
    return json.loads(path.read_text(encoding="utf-8"))


def with_labels(
    questions: Sequence[ase.QuestionCandidates], labels: Mapping[tuple[str, int], bool | None]
) -> list[ase.QuestionCandidates]:
    """問の候補の正誤だけを labels（(qid, 候補の番号) → 正誤．null は不正解）に替えた複製．"""
    return [
        dataclasses.replace(
            q, correct=tuple(labels.get((q.qid, i)) is True for i in range(len(q.sources)))
        )
        for q in questions
    ]


def paired_gate(y_a: F64Array, y_b: F64Array, seed: int, min_diff: float) -> dict[str, Any]:
    """差 ≥ min_diff かつ 対応ありのブートストラップの下端 > 0（Iteration 70・71 の G-D と同じ規則）．"""
    diff = y_a - y_b
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, seed)
    return {
        "n_correct_a": int(y_a.sum()),
        "n_correct_b": int(y_b.sum()),
        "diff": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "gain": int((diff > 0).sum()),
        "loss": int((diff < 0).sum()),
        "passed": bool(diff.mean() >= min_diff and low > 0),
    }


def correctness(
    questions: Sequence[ase.QuestionCandidates], chosen: Sequence[int | None]
) -> F64Array:
    """選んだ候補の正誤（0 / 1）．"""
    return np.asarray([o.correct for o in ase.outcomes_of(questions, chosen)], dtype=np.float64)


def audit_gate66() -> dict[str, Any]:
    """Iteration 66：まとめた（12 月の wafl）− V2oof（11 月の gpu4 の候補の判定）の対応あり．"""
    old_pool = rv.read_outcomes(RESULTS / "p2p_context_pooling" / "dev_pool")[0]
    old_v2 = {
        j["qid"]: bool(j["correct"])
        for j in map(
            json.loads,
            (RESULTS / "d0010_b2_dev_V2oof" / "judgements.jsonl").read_text("utf-8").splitlines(),
        )
    }
    new_pool = rv.read_outcomes(REJUDGE / "rj73_dev_pool")[0]
    new_v2 = {
        j["qid"]: bool(j["correct"])
        for j in map(
            json.loads,
            (REJUDGE / "rj73_dev_v2oof" / "judgements.jsonl").read_text("utf-8").splitlines(),
        )
    }

    def delta(pool: Mapping[str, bool], v2: Mapping[str, bool]) -> dict[str, Any]:
        qids = sorted(set(pool) & set(v2))
        a = np.asarray([float(pool[q]) for q in qids], dtype=np.float64)
        b = np.asarray([float(v2[q]) for q in qids], dtype=np.float64)
        diff = a - b
        low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, G66["seed"])
        n_b, n_c = int(((a == 1) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
        return {
            "n_questions_paired": len(qids),
            "acc_pooled": float(a.mean()),
            "acc_V2oof": float(b.mean()),
            "delta_D": float(diff.mean()),
            "bootstrap_ci95": [low, high],
            "mcnemar": {"b_only_pooled": n_b, "c_only_V2": n_c, "p": mcnemar_exact(n_b, n_c)},
            "passed": bool(diff.mean() >= G66["min_delta"]),
        }

    original = delta(old_pool, old_v2)
    # V2oof の最終回答の判定が d0009_b3s_dev の候補の判定と同じ（11 月の gpu4）ことの確認
    b3s = read_candidate_judgements(RESULTS / "d0009_b3s_dev" / "candidate_judgements.jsonl")
    b3s_answers = mix.answer_by_key(RESULTS / "d0009_b3s_dev")
    v2oof_answers = {
        r["qid"]: str(r.get("final_answer", ""))
        for r in mix.read_results(RESULTS / "d0010_b2_dev_V2oof" / "results.jsonl")
    }
    matched = 0
    for qid, ans in v2oof_answers.items():
        idx = next(
            (i for i in range(20) if b3s_answers.get(f"{qid}#{i}", ("", None))[1] == ans), None
        )
        if idx is not None and (b3s.get((qid, idx)) is True) == old_v2.get(qid, False):
            matched += 1
    shared_prog = {
        j["prompt_sha256"] for n in SHARE_DEV_POOL for j in mix.read_progress(n).values()
    }
    pool_rows = mix.read_progress("dev_pool")
    new = delta(new_pool, new_v2)
    return {
        "gate": "Iteration 66 G-D：まとめた − V2oof ≥ -0.010",
        "provenance": {
            "pooled_arm": "12 月の wafl（dev_pool の進捗．share は h3_pool_r* だけ）",
            "pooled_rows_copied_from_h3_pool": sum(
                r["prompt_sha256"] in shared_prog for r in pool_rows.values()
            ),
            "v2oof_arm": "11 月の gpu4（d0009_b3s_dev の候補の判定）",
            "v2oof_final_answers_matching_b3s_candidate_judgement": matched,
            "v2oof_n": len(v2oof_answers),
            "questions_with_different_provenance": len(set(old_pool) & set(old_v2)),
            "questions_with_different_provenance_and_different_outcome": original["mcnemar"][
                "b_only_pooled"
            ]
            + original["mcnemar"]["c_only_V2"],
        },
        "g0_reproduced": bool(
            original["n_questions_paired"] == G0_G66_PAIRED
            and abs(original["delta_D"] - G0_G66_DELTA) < 1e-9
        ),
        "original": original,
        "recomputed_with_new_judgements": new,
        "v2oof_accuracy_shift": new["acc_V2oof"] - original["acc_V2oof"],
        "pooled_accuracy_shift": new["acc_pooled"] - original["acc_pooled"],
        "original_passed": bool(original["passed"]),
        "new_passed": bool(new["passed"]),
        "changed": bool(original["passed"] != new["passed"]),
    }


def audit_selector_gates() -> dict[str, Any]:
    """Iteration 70・71：選択（V2 固定・V2c oof・V2L oof）を元のまま固定し，正誤を新しい候補の判定へ替える．"""
    dev_lw = lw.dev_questions(with_lw=True)
    progress = mix.read_progress("p2p_rt_dev_p_rrf")
    _, resolved, copied_keys = mix.stage_a1(progress)
    old_labels = {(q.qid, i): c for q in dev_lw for i, c in enumerate(q.correct)}
    new_labels = {
        k: v
        for k, v in read_candidate_judgements(
            REJUDGE / "rj73_dev_p_rrf" / "candidate_judgements.jsonl"
        ).items()
    }
    dev_new = with_labels(dev_lw, new_labels)
    # 選択（元の正誤で学習した交差検証の外側・固定の V2）
    fixed_v2 = ase.choose_for("V2", dev_lw, rt.ce.load_v2_selector())
    oof_v2c = ase.cross_validated_choices("V2", dev_lw)
    oof_v2l = ase.cross_validated_choices("V2L", dev_lw)

    def provenance(
        chosen_a: Sequence[int | None], chosen_b: Sequence[int | None]
    ) -> dict[str, Any]:
        """選択が違う問について，両側の候補の出どころ（11 月の写しか）と正誤（元・新）の違いを数える．"""
        n_changed = n_prov_diff = n_old_diff = n_new_diff = n_prov_and_old = 0
        for q, a, b in zip(dev_lw, chosen_a, chosen_b, strict=True):
            if a == b or a is None or b is None:
                continue
            n_changed += 1
            copy_a = resolved.get((q.qid, a)) in copied_keys
            copy_b = resolved.get((q.qid, b)) in copied_keys
            prov = copy_a != copy_b
            old = old_labels[(q.qid, a)] != old_labels[(q.qid, b)]
            new = (new_labels.get((q.qid, a)) is True) != (new_labels.get((q.qid, b)) is True)
            n_prov_diff += prov
            n_old_diff += old
            n_new_diff += new
            n_prov_and_old += prov and old
        return {
            "n_questions_with_different_choice": n_changed,
            "n_with_different_provenance": n_prov_diff,
            "n_with_different_outcome_original": n_old_diff,
            "n_with_different_provenance_and_outcome": n_prov_and_old,
            "n_with_different_outcome_new": n_new_diff,
        }

    y70_old = (correctness(dev_lw, oof_v2c), correctness(dev_lw, fixed_v2))
    y70_new = (correctness(dev_new, oof_v2c), correctness(dev_new, fixed_v2))
    y71_old = (correctness(dev_lw, oof_v2l), correctness(dev_lw, oof_v2c))
    y71_new = (correctness(dev_new, oof_v2l), correctness(dev_new, oof_v2c))
    g70_old = paired_gate(*y70_old, G70["seed"], G70["min_diff"])
    g70_new = paired_gate(*y70_new, G70["seed"], G70["min_diff"])
    g71_old = paired_gate(*y71_old, G71["seed"], G71["min_diff"])
    g71_new = paired_gate(*y71_new, G71["seed"], G71["min_diff"])
    # 副（判定に使わない）：新しい採点のラベルで V2c・V2L を学び直す
    refit_v2c = ase.cross_validated_choices("V2", dev_new)
    refit_v2l = ase.cross_validated_choices("V2L", dev_new)
    fixed_refit = ase.choose_for("V2", dev_new, rt.ce.load_v2_selector())
    g70_refit = paired_gate(
        correctness(dev_new, refit_v2c),
        correctness(dev_new, fixed_refit),
        G70["seed"],
        G70["min_diff"],
    )
    g71_refit = paired_gate(
        correctness(dev_new, refit_v2l),
        correctness(dev_new, refit_v2c),
        G71["seed"],
        G71["min_diff"],
    )
    return {
        "iteration_70": {
            "gate": "V2c oof − 固定の V2 ≥ +0.004 かつ 下端 > 0（種 70）",
            "provenance": provenance(oof_v2c, fixed_v2),
            "g0_reproduced": bool(
                g70_old["n_correct_a"] == G0_V2C_OOF and g70_old["n_correct_b"] == G0_V2_FIXED
            ),
            "original": g70_old,
            "recomputed_with_new_judgements": g70_new,
            "descriptive_refit_with_new_labels": g70_refit,
            "original_passed": g70_old["passed"],
            "new_passed": g70_new["passed"],
            "changed": bool(g70_old["passed"] != g70_new["passed"]),
        },
        "iteration_71": {
            "gate": "V2L oof − V2c oof ≥ +0.004 かつ 下端 > 0（種 71）",
            "provenance": provenance(oof_v2l, oof_v2c),
            "g0_reproduced": bool(
                g71_old["n_correct_a"] == G0_V2L_OOF and g71_old["n_correct_b"] == G0_V2C_OOF
            ),
            "original": g71_old,
            "recomputed_with_new_judgements": g71_new,
            "descriptive_refit_with_new_labels": g71_refit,
            "original_passed": g71_old["passed"],
            "new_passed": g71_new["passed"],
            "changed": bool(g71_old["passed"] != g71_new["passed"]),
        },
    }


def main() -> int:
    """全ゲートを洗い出して gate_audit.json を書く．通過・不通過が 1 つでも変われば exit code 2．"""
    selector = audit_selector_gates()
    g66 = audit_gate66()
    doc: dict[str, Any] = {
        "iteration_66": g66,
        **selector,
        "iteration_67": {"applicable": False, "note": "書き換えの hit@3．採点を使わない"},
        "iteration_68": {"applicable": False, "note": "CV-hit@3．採点を使わない"},
        "iteration_69": {
            "applicable": "record_only",
            "note": "CLg − V2（古い dev．d0009_b3s_dev の候補の判定）．両側とも 11 月の gpu4 の採点なので出どころの混在は無い．候補の採点は作り直さない",
        },
        "iteration_72": {"applicable": False, "note": "CV-hit@3．採点を使わない"},
    }
    changed = [k for k in ("iteration_66", "iteration_70", "iteration_71") if doc[k]["changed"]]
    doc["any_gate_changed"] = bool(changed)
    doc["changed_gates"] = changed
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 2 if changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
