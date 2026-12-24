"""Iteration 69（p2p.answer_selector_choice_model）：最終回答の選択器を条件付きロジット等へ替える試みのオフラインの評価（CPU のみ）．

使い方（リポジトリの直下．運用ルール 8・14．GPU は使わない）:
    uv run python scripts/p2p_choice_selector/choice_eval.py g0           # G0（dev の V2 の再現・H3 の V2 の選択の一致）
    uv run python scripts/p2p_choice_selector/choice_eval.py dev-select   # G-X（4 つの形の dev の記述）・F*・answer_choice_selector.json
    uv run python scripts/p2p_choice_selector/choice_eval.py gate-dev     # G-D（g_d.json）
    # ここで G-D の結果を commit してから（事前登録）
    uv run python scripts/p2p_choice_selector/choice_eval.py h3-offline   # 主・Δ_F・記述の腕・CRAG 式の得点（G-D を通ったときだけ）
    uv run python scripts/p2p_choice_selector/choice_eval.py iia          # IIA の記述（G-D の commit の後）
    uv run python scripts/p2p_choice_selector/choice_eval.py verdict      # verdict.json・analysis_report.md
出力は results/p2p_answer_choice_model/ の下だけ．`answer_verifier_selector.json`・既存の run・E3 の派生の実行は書き換えない．
選択の形は `atrium.answer_select_eval`（fit_choice_selector），統計は既存の実装（`atrium.verdict.paired_bootstrap_ci`・
`atrium.rerun_variance` の 2 段のブートストラップ・`scripts/d0010/e3_verdict.py` の多数決の McNemar と判定の規則・`sd_live_verdict.py` の分解・露出）を使う．
CRAG 式の得点は，候補ごとの棄権の判定（labels の candidate_abstain．不正解の全候補に付いている）から引くので，GPU の追加の判定は要らない．
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import fabrication_eval as fe
from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array
from atrium.data_enronqa import read_gold
from atrium.paths import dataset_paths
from atrium.select_eval import QuestionOutcome, read_candidate_judgements, segment_table
from atrium.verdict import paired_bootstrap_ci

_SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_SCRIPTS / "d0010"))
sys.path.insert(0, str(_SCRIPTS / "d0009"))
sys.path.insert(0, str(_SCRIPTS / "p2p_size_debias"))
import b1_truthfulness as b1  # noqa: E402  CRAG 式の得点の部品
import e3_verdict as e3  # noqa: E402  E3 の P-rrf・C* の実行の一覧・多数決の McNemar・判定の規則
import sd_live_verdict as sd  # noqa: E402  P_sd の実行・分解・露出・hit@3


def load_b2_verdict() -> ModuleType:
    """dev の質問・v2_oof を持つ d0010/b2_verdict.py を読み込む（d0009 にも同名のファイルがあるので path で指定する）．"""
    path = _SCRIPTS / "d0010" / "b2_verdict.py"
    spec = importlib.util.spec_from_file_location("b2_verdict_d0010", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["b2_verdict_d0010"] = module
    spec.loader.exec_module(module)
    return module


b2 = load_b2_verdict()

RESULTS = Path("results")
OUT = RESULTS / "p2p_answer_choice_model"
DERIVED = OUT / "derived"
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
CHOICE_SELECTOR = OUT / "answer_choice_selector.json"
SEED = 69
BOOTSTRAP_SAMPLES = 10_000
DEV_V2_CORRECT_EXPECTED = 2153
DEV_N_EXPECTED = 2948
# G-D：F* − V2 の点推定の下限と，形の選び方（最大との差がこれ以内なら下の優先順位）
GATE_MIN_DIFF = 0.004
FORM_TIE_TOLERANCE = 0.002
FORM_PRIORITY = ("CLg", "PWg", "CLq")
DEV_FORMS = ("V2", *ase.CHOICE_FORMS)
# IIA の記述：共に残った候補の数
IIA_COMMON_CANDIDATES = 2


def write_json(path: Path, doc: Mapping[str, Any]) -> None:
    """JSON を書く（親の dir は作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    """JSON を読む．"""
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def load_run_questions(run_dir: Path) -> list[ase.QuestionCandidates]:
    """H3 の実行の全問の候補の特徴量（検証の得点 v を含む．b3ic_verdict.dir_questions と同じ）．"""
    return ase.load_questions(
        run_dir, need_answer_features=False, verify_features=run_dir / "verify_features.jsonl"
    )


def selector_from_json(doc: Mapping[str, Any]) -> ase.LinearSelector:
    """`LinearSelector.to_json` の出力から選択器を作る（form・mean・std があれば全体の標準化・条件付きロジット）．"""
    return ase.LinearSelector(
        str(doc["rule"]),
        tuple(doc["features"]),
        tuple(float(c) for c in doc["coef"]),
        float(doc["intercept"]),
        str(doc.get("form", "")),
        tuple(doc["mean"]) if "mean" in doc else None,
        tuple(doc["std"]) if "std" in doc else None,
    )


def load_v2_selector() -> ase.LinearSelector:
    """固定した V2 の重み（answer_verifier_selector.json）．"""
    _, selector = ase.load_selector(V2_SELECTOR)
    assert selector is not None
    return selector


def load_choice_selector() -> ase.LinearSelector:
    """dev で選んだ F* の固定した重み（answer_choice_selector.json）．"""
    doc = read_json(CHOICE_SELECTOR)
    return selector_from_json(doc["weights"][doc["chosen"]])


def segment_c_count(outcomes: Sequence[QuestionOutcome]) -> int:
    """(c)：持ち主が候補にいるのに別の受信箱の候補を選んだ問の数．"""
    return sum(o.owner_in and not o.chosen_owner for o in outcomes)


# ── G0 ────────────────────────────────────────────────────────────────────────


def cmd_g0(_args: argparse.Namespace) -> int:
    """G0：dev の v2_oof の正答が 2,153/2,948 を再現し，固定の V2 の重みが H3 の P-rrf の 3 回の既存の派生の選択と全問一致する．"""
    dev = b2.dev_questions()
    chosen, _ = b2.v2_oof(dev)
    outcomes = ase.outcomes_of(dev, chosen)
    correct = sum(o.correct for o in outcomes)
    same_as_cv = chosen == ase.cross_validated_choices("V2", dev)
    selector = load_v2_selector()
    runs: dict[str, Any] = {}
    for run_dir in e3.P_RUNS["rrf"]:
        questions = load_run_questions(run_dir)
        mine = ase.choose_for("V2", questions, selector)
        existing = {
            r["qid"]: r["chosen_index"]
            for r in read_results(e3.derived_dir(run_dir, "V2") / "results.jsonl")
        }
        mismatched = [q.qid for q, m in zip(questions, mine, strict=True) if existing[q.qid] != m]
        runs[run_dir.name] = {
            "n": len(questions),
            "n_mismatched": len(mismatched),
            "mismatched_qids": mismatched,
        }
    result = {
        "dev_n": len(dev),
        "dev_v2_oof_correct": correct,
        "dev_expected": [DEV_V2_CORRECT_EXPECTED, DEV_N_EXPECTED],
        "v2_oof_equals_cross_validated_choices": same_as_cv,
        "h3_runs_vs_existing_V2_derived": runs,
    }
    result["passed"] = bool(
        correct == DEV_V2_CORRECT_EXPECTED
        and len(dev) == DEV_N_EXPECTED
        and same_as_cv
        and all(r["n_mismatched"] == 0 for r in runs.values())
    )
    write_json(OUT / "g0.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── dev ───────────────────────────────────────────────────────────────────────


def choose_form(accuracy: Mapping[str, float]) -> dict[str, Any]:
    """F* の選び方：3 つの形で最大の正答率との差が 0.002 以内なら CLg ＞ PWg ＞ CLq の順（V2 は基準で候補ではない）．"""
    best = max(accuracy[f] for f in ase.CHOICE_FORMS)
    near = [f for f in FORM_PRIORITY if accuracy[f] >= best - FORM_TIE_TOLERANCE]
    return {"chosen": near[0], "best_dev_accuracy": best, "within_tolerance": near}


def cmd_dev_select(_args: argparse.Namespace) -> int:
    """G-X：4 つの形の dev の 5 分割の外側の正答率・替わった問・(c)・各分割の最良の形，F* と全 dev の係数．"""
    from sklearn.model_selection import GroupKFold

    dev = b2.dev_questions()
    choices = {f: ase.cross_validated_choices(f, dev) for f in DEV_FORMS}
    outcomes = {f: ase.outcomes_of(dev, choices[f]) for f in DEV_FORMS}
    correct = {f: np.asarray([o.correct for o in outcomes[f]], dtype=np.float64) for f in DEV_FORMS}
    accuracy = {f: float(correct[f].mean()) for f in DEV_FORMS}
    base = correct["V2"]
    per_form: dict[str, Any] = {}
    for f in DEV_FORMS:
        changed = [a != b for a, b in zip(choices[f], choices["V2"], strict=True)]
        per_form[f] = {
            "n_correct": int(correct[f].sum()),
            "accuracy": accuracy[f],
            "diff_vs_V2": accuracy[f] - accuracy["V2"],
            "n_chosen_changed_vs_V2": int(sum(changed)),
            "gain_vs_V2": int(((correct[f] == 1) & (base == 0)).sum()),
            "loss_vs_V2": int(((correct[f] == 0) & (base == 1)).sum()),
            "segment_c": segment_c_count(outcomes[f]),
            "segments": segment_table(outcomes[f]),
        }
    folds = []
    groups = [q.bank for q in dev]
    for k, (_, test) in enumerate(
        GroupKFold(n_splits=ase.CV_FOLDS).split(np.arange(len(dev)), groups=groups)
    ):
        fold_acc = {f: float(correct[f][test].mean()) for f in DEV_FORMS}
        folds.append(
            {
                "fold": k,
                "n": len(test),
                "accuracy": fold_acc,
                "best_form": max(ase.CHOICE_FORMS, key=lambda f: fold_acc[f]),
            }
        )
    selection = choose_form({f: accuracy[f] for f in DEV_FORMS})
    star = selection["chosen"]
    fitted = {f: ase.fit_selector(f, dev) for f in ase.CHOICE_FORMS}
    selector_doc: dict[str, Any] = {
        "chosen": star,
        "trained_on": f"dev ({len(dev)} questions; {b2.DEV_RUN}; verify {b2.DEV_VERIFY})",
        "model": f"conditional logit / logistic regression, C={ase.LR_C} (L2), features=V2_FEATURES",
        "not_written_pattern": ase.NOT_WRITTEN_PATTERN,
        "weights": {f: fitted[f].to_json() for f in ase.CHOICE_FORMS},
    }
    payload = json.dumps(selector_doc["weights"][star], sort_keys=True).encode()
    selector_doc["chosen_sha256"] = hashlib.sha256(payload).hexdigest()
    result = {
        "n_dev": len(dev),
        "forms": per_form,
        "folds": folds,
        "selection": selection,
        "F_star": star,
        "F_star_full_dev_coef": dict(zip(ase.V2_FEATURES, fitted[star].coef, strict=True)),
        "cross_validation": f"GroupKFold({ase.CV_FOLDS}) by the gold inbox",
    }
    write_json(CHOICE_SELECTOR, selector_doc)
    write_json(OUT / "dev_selection.json", result)
    (OUT / "offline").mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        OUT / "offline" / "dev_correct.npz",
        forms=np.asarray(DEV_FORMS),
        correct=np.stack([correct[f] for f in DEV_FORMS]),
    )
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


def cmd_gate_dev(_args: argparse.Namespace) -> int:
    """G-D：F* − V2 ≥ ＋0.004（点推定）かつ 問の対応ありのブートストラップ（10,000 回・種 69）の 95% 区間の下端 > 0."""
    sel = read_json(OUT / "dev_selection.json")
    stored = np.load(OUT / "offline" / "dev_correct.npz")
    forms = [str(f) for f in stored["forms"]]
    star = sel["F_star"]
    diff = stored["correct"][forms.index(star)] - stored["correct"][forms.index("V2")]
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    g_d = {
        "F_star": star,
        "dev_accuracy_F_star": float(stored["correct"][forms.index(star)].mean()),
        "dev_accuracy_V2": float(stored["correct"][forms.index("V2")].mean()),
        "diff": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "min_diff": GATE_MIN_DIFF,
        "gain": int((diff > 0).sum()),
        "loss": int((diff < 0).sum()),
        "n": len(diff),
    }
    g_d["passed"] = bool(g_d["diff"] >= GATE_MIN_DIFF and low > 0)
    write_json(OUT / "g_d.json", g_d)
    print(json.dumps(g_d, indent=1, ensure_ascii=False))
    return 0


# ── H3 のオフライン ─────────────────────────────────────────────────────────────


def f_derived_dir(run_dir: Path) -> Path:
    """F* の派生の実行の置き場所．"""
    return DERIVED / f"{run_dir.name}_F"


def write_derived(
    run_dir: Path,
    questions: Sequence[ase.QuestionCandidates],
    chosen: Sequence[int | None],
    out: Path,
) -> None:
    """選んだ候補の回答を final_answer にした実行と正誤（run_dir の candidate_judgements）の判定を書く（e3_verdict.derive と同じ形）．"""
    rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
    judged = read_candidate_judgements(run_dir / "candidate_judgements.jsonl")
    items: list[dict[str, Any]] = []
    judgements: list[dict[str, Any]] = []
    for q, index in zip(questions, chosen, strict=True):
        row = rows[q.qid]
        cands = (row.get("owner_answer") or {}).get("candidates") or []
        item: dict[str, Any] = {
            "qid": q.qid,
            "bank": row["bank"],
            "error": row.get("error"),
            "select_rule": "F",
            "chosen_index": index,
            "chosen_source": None,
            "final_answer": "",
        }
        if index is not None:
            item["chosen_source"] = str(cands[index]["source"])
            item["final_answer"] = str(cands[index]["answer"])
            judgements.append(
                {
                    "qid": q.qid,
                    "correct": judged.get((q.qid, index)),
                    "answer_overlap_lcs": None,
                }
            )
        items.append(item)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.jsonl").write_text(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
    )
    (out / "judgements.jsonl").write_text(
        "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
    )


def interval(y_a: F64Array, y_b: F64Array, clusters: Sequence[str]) -> dict[str, Any]:
    """y_a − y_b（実行 × 問）の差・2 段のブートストラップ（種 69）・受信箱で束ねた 2 段の区間（記述）．"""
    low, high = rv.two_stage_bootstrap(y_a, y_b, BOOTSTRAP_SAMPLES, SEED)
    c_low, c_high = rv.two_stage_bootstrap(y_a, y_b, BOOTSTRAP_SAMPLES, SEED, list(clusters))
    return {
        "a": float(y_a.mean()),
        "b": float(y_b.mean()),
        "diff": float(y_a.mean() - y_b.mean()),
        "bootstrap_two_stage_ci95": [low, high],
        "inbox_clustered_two_stage_ci95": [c_low, c_high],
        "by_run_a": [float(v) for v in y_a.mean(axis=1)],
        "by_run_b": [float(v) for v in y_b.mean(axis=1)],
    }


def derive_f(runs: Sequence[Path], selector: ase.LinearSelector) -> dict[str, Any]:
    """runs に F* を当てはめ，派生の実行を書き，V2（固定の重み）の選択との違いを数える．"""
    v2 = load_v2_selector()
    summary: dict[str, Any] = {}
    for run_dir in runs:
        questions = load_run_questions(run_dir)
        chosen_f = ase.choose_for("F", questions, selector)
        chosen_v2 = ase.choose_for("V2", questions, v2)
        write_derived(run_dir, questions, chosen_f, f_derived_dir(run_dir))
        out_f = ase.outcomes_of(questions, chosen_f)
        out_v2 = ase.outcomes_of(questions, chosen_v2)
        summary[run_dir.name] = {
            "n": len(questions),
            "n_chosen_changed": sum(a != b for a, b in zip(chosen_f, chosen_v2, strict=True)),
            "gain": sum(a.correct and not b.correct for a, b in zip(out_f, out_v2, strict=True)),
            "loss": sum(b.correct and not a.correct for a, b in zip(out_f, out_v2, strict=True)),
            "segment_c_F": segment_c_count(out_f),
            "segment_c_V2": segment_c_count(out_v2),
        }
    return summary


def crag_scores(qids: Sequence[str], f_derived: Sequence[Path]) -> dict[str, Any]:
    """CRAG 式の得点（λ = 1）：P-rrf の F*・V2 と C*（3 回）．候補ごとの棄権の判定（既存）から引く．F* − V2・F* − C* は 2 段のブートストラップ（種 69）．"""
    runs = e3.P_RUNS["rrf"]

    def table(run_dir: Path, derived: Path) -> F64Array:
        """1 実行の 3 分類の表（判定不能は不正解の扱い）．"""
        return b1.unjudged_as_incorrect(b1.v2_table(run_dir, derived, e3.LABELS, qids))

    f_t = [table(d, der) for d, der in zip(runs, f_derived, strict=True)]
    v2_t = [table(d, e3.derived_dir(d, "V2")) for d in runs]
    c_t = [
        b1.unjudged_as_incorrect(fe.build_central_table(d, e3.LABELS, qids)) for d in e3.C_STAR_RUNS
    ]

    def per_question(tables: Sequence[F64Array]) -> F64Array:
        """実行 × 問 の得点（λ = 1）．"""
        return np.stack([b1.score_stat(t, 1.0).num for t in tables])

    y_f, y_v2, y_c = per_question(f_t), per_question(v2_t), per_question(c_t)
    out: dict[str, Any] = {
        "lambda": 1.0,
        "P_F": b1.mean_composition([b1.composition(t) for t in f_t]),
        "P_V2": b1.mean_composition([b1.composition(t) for t in v2_t]),
        "C_star": b1.mean_composition([b1.composition(t) for t in c_t]),
    }
    for name, other in (("F_minus_V2", y_v2), ("F_minus_C_star", y_c)):
        low, high = rv.two_stage_bootstrap(y_f, other, BOOTSTRAP_SAMPLES, SEED)
        out[name] = {
            "diff": float(y_f.mean() - other.mean()),
            "bootstrap_two_stage_ci95": [low, high],
        }
    return out


def cmd_h3_offline(_args: argparse.Namespace) -> int:
    """主（F* − V2 の 2 段の区間・McNemar・分解）・Δ_F・DiD・記述の腕・E_any・CRAG 式の得点．G-D を通っていなければ計算しない．"""
    g_d = read_json(OUT / "g_d.json")
    if not g_d["passed"]:
        raise SystemExit("G-D not passed: H3 must not be computed")
    selector = load_choice_selector()
    gold = read_gold(dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of = {q: g["inbox"] for q, g in gold.items()}
    meta = read_json(sd.SD_RUNS[0] / "run_meta.json")
    n_docs_of = {s["source"]: int(s["n_docs"]) for s in meta["sources"]}
    rrf = e3.P_RUNS["rrf"]
    swaps = {"P_rrf": derive_f(rrf, selector), "P_sd": derive_f(sd.SD_RUNS, selector)}
    f_der = [f_derived_dir(d) for d in rrf]
    v2_der = [e3.derived_dir(d, "V2") for d in rrf]
    qids, y, info = rv.build_matrices({"F": f_der, "V2": v2_der, "C": e3.C_STAR_RUNS})
    clusters = [inbox_of[q] for q in qids]
    main = interval(y["F"], y["V2"], clusters)
    maj_v2 = e3.majority_mcnemar(y["F"], y["V2"])
    delta_f = interval(y["F"], y["C"], clusters)
    delta_q = interval(y["V2"], y["C"], clusters)
    maj_c = e3.majority_mcnemar(y["F"], y["C"])
    e3_main = rv.evaluate({"P": f_der, "C": e3.C_STAR_RUNS}, inbox_of, seed=SEED)
    # 記述の腕：P_sd の 3 回に F* を当てた P_sd F* − P-rrf F*（hit@3 の差に対する比）
    sd_f = [f_derived_dir(d) for d in sd.SD_RUNS]
    hit = sd.live_hit3(inbox_of)
    arm_qids, arm_y, _ = rv.build_matrices({"SD_F": sd_f, "RRF_F": f_der})
    arm = interval(arm_y["SD_F"], arm_y["RRF_F"], [inbox_of[q] for q in arm_qids])
    arm["hit3_diff_live"] = hit["diff"]
    arm["ratio_to_hit3_diff"] = arm["diff"] / hit["diff"]
    lower, upper = main["bootstrap_two_stage_ci95"]
    if lower > 0:
        decision, label = "adopted", "採用"
    elif upper <= 0:
        decision, label = "rejected", "棄却"
    else:
        decision, label = "undecided", "決まらない（記述）"
    result = {
        "F_star": g_d["F_star"],
        "decision": decision,
        "label": label,
        "n_questions": len(qids),
        "matrices_info": info,
        "main_F_minus_V2": {**main, "majority_mcnemar_F_vs_V2": maj_v2},
        "swaps_vs_V2": swaps,
        "decomposition_P_rrf_F": sd.decomposition(rrf, f_der, qids, n_docs_of),
        "decomposition_P_rrf_V2": sd.decomposition(rrf, v2_der, qids, n_docs_of),
        "research_delta_F_minus_C_star": {
            **delta_f,
            "majority_mcnemar": maj_c,
            "decision_rule_E3": e3.decide(e3_main, maj_c),
            "E3_main": {
                "bootstrap_two_stage_ci95": e3_main["bootstrap_two_stage"]["ci95"],
                "analytic_ci95": e3_main["analytic"]["ci95"],
            },
        },
        "delta_Q_V2_minus_C_star_same_questions": delta_q,
        "did_delta_F_minus_delta_Q": {
            "note": "C* が共通なので Δ_F − Δ_Q は F* − V2 と同じ量",
            "diff": main["diff"],
            "bootstrap_two_stage_ci95": main["bootstrap_two_stage_ci95"],
        },
        "descriptive_arm_P_sd_F_minus_P_rrf_F": arm,
        "exposure_P_rrf": sd.exposure(sd.P_RRF_RAW),
        "crag_score": crag_scores(qids, f_der),
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
    }
    write_json(OUT / "h3_offline.json", result)
    print(json.dumps({k: result[k] for k in ("decision", "main_F_minus_V2")}, indent=1))
    return 0


# ── IIA の記述 ────────────────────────────────────────────────────────────────


def preference(probabilities: Sequence[float], i: int, j: int) -> int:
    """候補 i と j の確率の大小（i が大きければ +1，j が大きければ −1，差 ≤ TIE_TOLERANCE は 0）．"""
    d = probabilities[i] - probabilities[j]
    if abs(d) <= ase.TIE_TOLERANCE:
        return 0
    return 1 if d > 0 else -1


def iia_of(
    selector: ase.LinearSelector,
    pairs: Sequence[tuple[ase.QuestionCandidates, ase.QuestionCandidates]],
    correct_a: Mapping[str, bool],
    correct_b: Mapping[str, bool],
) -> dict[str, Any]:
    """共に残った 2 候補の間の選好が 2 つの実行の間で入れ替わった問の数と，選んだ回答の正誤の変化（b が a より正しい＝得）．

    a・b は同じ選択器の選択（正誤は渡された辞書から）．選好は各実行の 3 候補の組での確率の大小．
    """
    n_swapped = n_tied = n_both_strict = gain = loss = 0
    swapped_qids: list[str] = []
    for qa, qb in pairs:
        common = sorted(set(qa.sources) & set(qb.sources))
        i_a, j_a = (qa.sources.index(s) for s in common)
        i_b, j_b = (qb.sources.index(s) for s in common)
        pa = preference(selector.probabilities(qa), i_a, j_a)
        pb = preference(selector.probabilities(qb), i_b, j_b)
        if pa == 0 or pb == 0:
            n_tied += 1
            continue
        n_both_strict += 1
        if pa != pb:
            n_swapped += 1
            swapped_qids.append(qa.qid)
            gain += correct_b[qa.qid] and not correct_a[qa.qid]
            loss += correct_a[qa.qid] and not correct_b[qa.qid]
    return {
        "n_pairs_two_common": len(pairs),
        "n_tied_preference": n_tied,
        "n_strict_preference": n_both_strict,
        "n_swapped": n_swapped,
        "swapped_share_of_pairs": n_swapped / len(pairs) if pairs else 0.0,
        "gain_P_sd_over_P_rrf": int(gain),
        "loss_P_sd_vs_P_rrf": int(loss),
    }


def cmd_iia(_args: argparse.Namespace) -> int:
    """P-rrf r1 と P_sd r1 の，持ち主の有無が同じで他の候補だけが替わった問のうち共に残った 2 候補の選好の入れ替わり（V2・F*）．"""
    run_a, run_b = e3.P_RUNS["rrf"][0], sd.SD_RUNS[0]
    qs_a = {q.qid: q for q in load_run_questions(run_a)}
    qs_b = {q.qid: q for q in load_run_questions(run_b)}
    same_owner_diff_set = []
    for qid, qa in qs_a.items():
        qb = qs_b.get(qid)
        if qb is None or not qa.sources or not qb.sources:
            continue
        if (qa.bank in qa.sources) == (qb.bank in qb.sources) and set(qa.sources) != set(
            qb.sources
        ):
            same_owner_diff_set.append((qa, qb))
    pairs = [
        (qa, qb)
        for qa, qb in same_owner_diff_set
        if len(set(qa.sources) & set(qb.sources)) == IIA_COMMON_CANDIDATES
    ]
    selectors = {"V2": load_v2_selector(), "F_star": load_choice_selector()}
    result: dict[str, Any] = {
        "run_a": run_a.name,
        "run_b": run_b.name,
        "n_same_owner_status_other_candidates_differ": len(same_owner_diff_set),
        "n_with_two_common_candidates": len(pairs),
    }
    for name, selector in selectors.items():
        correct: dict[str, dict[str, bool]] = {}
        for tag, qs in (("a", qs_a), ("b", qs_b)):
            questions = list(qs.values())
            chosen = ase.choose_for("x", questions, selector)
            outcomes = ase.outcomes_of(questions, chosen)
            correct[tag] = {o.qid: o.correct for o in outcomes}
        result[name] = iia_of(selector, pairs, correct["a"], correct["b"])
    write_json(OUT / "iia.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── 判定 ──────────────────────────────────────────────────────────────────────


def cmd_verdict(_args: argparse.Namespace) -> int:
    """verdict.json と analysis_report.md：G-D を通らなければ棄却（dev）．通れば H3 の区間で採用・棄却・決まらない．"""
    g_d = read_json(OUT / "g_d.json")
    h3_path = OUT / "h3_offline.json"
    h3 = read_json(h3_path) if h3_path.exists() else None
    if not g_d["passed"]:
        decision, label = "rejected_dev", "棄却（dev）"
    elif h3 is None:
        decision, label = "pending_h3", "H3 のオフラインが未実行"
    else:
        decision, label = h3["decision"], h3["label"]
    verdict = {
        "hypothesis": "H-CL3（F* − V2 の H3 のオフライン）",
        "decision": decision,
        "label": label,
        "g_d": g_d,
        "h3": None
        if h3 is None
        else {
            "diff": h3["main_F_minus_V2"]["diff"],
            "bootstrap_two_stage_ci95": h3["main_F_minus_V2"]["bootstrap_two_stage_ci95"],
            "delta_F": h3["research_delta_F_minus_C_star"]["diff"],
            "delta_F_decision": h3["research_delta_F_minus_C_star"]["decision_rule_E3"],
        },
        "note": "採用でも config.yaml・実機の経路・answer_verifier_selector.json は変えない（主構成の選択器を替えるかは人間の判断）",
    }
    write_json(OUT / "verdict.json", verdict)
    docs = {
        n: read_json(OUT / f"{n}.json")
        for n in ("g0", "dev_selection", "g_d", "iia", "h3_offline")
        if (OUT / f"{n}.json").exists()
    }
    lines = [
        "# Iteration 69（p2p.answer_selector_choice_model）：回答の選択器の形の評価",
        "",
        f"- 判定：{label}",
        "",
        "## 全ての数値",
        "",
        f"```\n{json.dumps({'verdict': verdict, **docs}, indent=1, ensure_ascii=False)}\n```",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドを振り分ける．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    commands: dict[str, Callable[[argparse.Namespace], int]] = {
        "g0": cmd_g0,
        "dev-select": cmd_dev_select,
        "gate-dev": cmd_gate_dev,
        "h3-offline": cmd_h3_offline,
        "iia": cmd_iia,
        "verdict": cmd_verdict,
    }
    for name, fn in commands.items():
        sub.add_parser(name).set_defaults(fn=fn)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
