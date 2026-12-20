"""d0010 A2（Iteration 50）：H4 の再生の 3 腕（base・sel・half）の V2 の選択と，正答率の差・併記の値の集計（判定の語は書かず，数値と事前登録の条件の真偽だけ）．

使い方（リポジトリの直下．`atrium dp-advert-eval --stage replay-assemble` と，和の実行の ce・judge・verify の後．GPU は使わない）:
    uv run python scripts/d0010/a2_verdict.py derive   # 各腕の V2 が選んだ最終回答の派生の実行（results/d0010_a2_h4_{base,sel,half}_V2）
    # （wafl500〜509 の判定モデルで）uv run atrium abstain-judge --run-dir results/d0010_a2_h4_{base,sel,half}_V2 --out-dir results/d0010_a2_dp_adverts/labels --resume
    uv run python scripts/d0010/a2_verdict.py report   # results/d0010_a2_dp_adverts/a2_replay.json
- 主の数値：S_half − base の V2 の正答率の差と，問を単位にした対応ありの bootstrap の 95% 区間（10,000 回・種 50）・McNemar の b : c と正確検定の p．
- H-A2 の条件：(i) S_sel − base の区間の下端 > −0.02，(ii) 種 50 の実現値の attribution top-1 の低下 ≥ 0.05（`a2_selection.json`）．
- 併記：CRAG 式の得点（正解 +1・わからない 0・誤答 −1），作り話の割合，質問者へ渡る重複なしの文書の割合（E_any），要求数．
統計は既存の実装：`atrium.verdict.paired_bootstrap_ci`・`atrium.analysis.mcnemar_exact`・`atrium.answer_select_eval`（V2）・`atrium.fabrication_eval`（3 分類）．
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import multi_requester_eval as mre
from atrium.analysis import mcnemar_exact, read_results
from atrium.fabrication_eval import COLUMNS, build_central_table
from atrium.select_eval import CANDIDATE_JUDGEMENTS, read_candidate_judgements
from atrium.verdict import BOOTSTRAP_SAMPLES, paired_bootstrap_ci

RESULTS = Path("results")
ARM_PREFIX = "results/d0010_a2_h4_"
OUT = RESULTS / "d0010_a2_dp_adverts"
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
TOTAL_DOCS_RUN = RESULTS / "d0009_a3_p1"
LABELS = ("base", "sel", "half")
BOOTSTRAP_SEED = 50
# H-A2：非劣性の許容 δ・防御として意味のある top-1 の低下
NON_INFERIORITY_MARGIN = 0.02
MIN_TOP1_DROP = 0.05
FLUSH_NOTE = "DP guarantee covers the public information only (term statistics and centroids), not documents sent to the requester or delegates, probe query terms, or answers"


def arm_dir(label: str) -> Path:
    """腕の実行のディレクトリ．"""
    return Path(f"{ARM_PREFIX}{label}")


def derived_dir(label: str) -> Path:
    """腕の V2 が選んだ最終回答の派生の実行の置き場所．"""
    return Path(f"{ARM_PREFIX}{label}_V2")


def present_labels() -> list[str]:
    """実行のディレクトリがある腕（S_sel が無ければ sel は無い）．"""
    return [label for label in LABELS if (arm_dir(label) / "results.jsonl").exists()]


def v2_outcomes(label: str) -> list[Any]:
    """腕の V2 の選んだ結果（問の順は results.jsonl）．"""
    directory = arm_dir(label)
    questions = ase.load_questions(
        directory, need_answer_features=False, verify_features=directory / "verify_features.jsonl"
    )
    _, selector = ase.load_selector(V2_SELECTOR)
    return ase.outcomes_of(questions, ase.choose_for("V2", questions, selector))


def derive() -> dict[str, int]:
    """各腕の V2 が選んだ候補の回答を final_answer にした実行と，その正誤の judgements.jsonl を書く（abstain-judge の入力）．"""
    counts: dict[str, int] = {}
    for label in present_labels():
        rows = {r["qid"]: r for r in read_results(arm_dir(label) / "results.jsonl")}
        judged = read_candidate_judgements(arm_dir(label) / CANDIDATE_JUDGEMENTS)
        items: list[dict[str, Any]] = []
        judgements: list[dict[str, Any]] = []
        for o in v2_outcomes(label):
            row = rows[o.qid]
            cands = (row.get("owner_answer") or {}).get("candidates") or []
            item: dict[str, Any] = {
                "qid": o.qid,
                "bank": row["bank"],
                "error": row.get("error"),
                "select_rule": "V2",
                "chosen_index": o.chosen_index,
                "chosen_source": None,
                "final_answer": "",
            }
            if o.chosen_index is not None:
                item["chosen_source"] = str(cands[o.chosen_index]["source"])
                item["final_answer"] = str(cands[o.chosen_index]["answer"])
                judgements.append({"qid": o.qid, "correct": judged.get((o.qid, o.chosen_index))})
            items.append(item)
        out = derived_dir(label)
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.jsonl").write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
        )
        (out / "judgements.jsonl").write_text(
            "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
        )
        counts[label] = len(items)
    return counts


def paired_accuracy(
    new: list[bool], base: list[bool], seed: int = BOOTSTRAP_SEED
) -> dict[str, Any]:
    """new − base の正答率の差・対応ありの bootstrap の 95% 区間（種 seed．既定 50）・McNemar（b = new だけ正解，c = base だけ正解）．"""
    y_new, y_base = np.asarray(new, dtype=np.float64), np.asarray(base, dtype=np.float64)
    diff = y_new - y_base
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, seed)
    b = int(((y_new == 1) & (y_base == 0)).sum())
    c = int(((y_new == 0) & (y_base == 1)).sum())
    return {
        "n": len(diff),
        "acc_arm": float(y_new.mean()),
        "acc_base": float(y_base.mean()),
        "delta": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": seed, "paired": True},
        "b_only_arm": b,
        "c_only_base": c,
        "mcnemar_p": mcnemar_exact(b, c),
    }


def tables_of(qids: list[str]) -> dict[str, Any]:
    """腕ごとの V2 の最終回答の 3 分類の one-hot（abstain-judge の後）．"""
    labels = OUT / "labels"
    return {
        label: build_central_table(derived_dir(label), labels, qids) for label in present_labels()
    }


def fabrication_and_crag(qids: list[str]) -> dict[str, Any]:
    """作り話の割合・CRAG 式の得点（判定できた問を分母に，腕ごと・base との対応ありの差）．"""
    col = {name: i for i, name in enumerate(COLUMNS)}
    try:
        tables = tables_of(qids)
    except FileNotFoundError:
        return {"available": False}
    valid = {label: t[:, col["unjudged"]] == 0 for label, t in tables.items()}
    out: dict[str, Any] = {"available": True, "per_arm": {}}
    for label, t in tables.items():
        v = valid[label]
        score = t[:, col["correct"]] - t[:, col["fabricated"]]
        out["per_arm"][label] = {
            "n_valid": int(v.sum()),
            "crag": float(score[v].mean()),
            "correct": float(t[v, col["correct"]].mean()),
            "dont_know": float((t[v, col["dk_lexical"]] + t[v, col["dk_model"]]).mean()),
            "fabricated": float(t[v, col["fabricated"]].mean()),
            "fabricated_share_of_all": float(t[:, col["fabricated"]].sum() / t.shape[0]),
        }
    for label, t in tables.items():
        if label == "base":
            continue
        both = valid["base"] & valid[label]
        for name, vec in (
            ("crag", lambda x: x[:, col["correct"]] - x[:, col["fabricated"]]),
            ("fabricated", lambda x: x[:, col["fabricated"]]),
        ):
            diff = (vec(t) - vec(tables["base"]))[both].astype(np.float64)
            low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
            out.setdefault("delta_vs_base", {}).setdefault(label, {})[name] = {
                "delta": float(diff.mean()),
                "bootstrap_ci95": [low, high],
                "n": int(both.sum()),
            }
    return out


def exposure_and_requests() -> dict[str, Any]:
    """質問者へ渡る重複なしの文書の割合 E_any（`multi_requester_eval.exposure`．分母は全 73,772 通）と，1 問あたりの要求数・文書数．"""
    total = mre.total_docs_of(TOTAL_DOCS_RUN)
    out: dict[str, Any] = {"total_docs": total}
    for label in present_labels():
        rows = [r for r in read_results(arm_dir(label) / "results.jsonl") if r.get("error") is None]
        e = mre.exposure(rows, {r["qid"]: "requester" for r in rows}, {}, total)
        out[label] = {
            "E_any": e["E_any"],
            "n_requests_total_per_question": sorted(
                {int(r["owner_answer"]["n_requests_total"]) for r in rows}
            ),
            "docs_to_requester_per_question_mean": float(
                np.mean([len(mre.candidate_doc_ids(r)) for r in rows])
            ),
        }
    return out


def build_report() -> dict[str, Any]:
    """a2_replay.json の中身（ゲート・正答率・併記）．"""
    selection = json.loads((OUT / "a2_selection.json").read_text(encoding="utf-8"))
    curve = json.loads((OUT / "a2_curve.json").read_text(encoding="utf-8"))
    outcomes = {label: v2_outcomes(label) for label in present_labels()}
    qids = [o.qid for o in outcomes["base"]]
    correct = {label: [o.correct for o in outs] for label, outs in outcomes.items()}
    accuracy = {
        label: paired_accuracy(correct[label], correct["base"])
        for label in outcomes
        if label != "base"
    }
    base_top1 = selection["settings"]["base"]["attribution_top1"]
    top1 = {}
    for label in ("sel", "half"):
        setting = selection["settings"].get(label)
        if setting is not None:
            top1[label] = {
                "defense": setting["defense"],
                "attribution_top1": setting["attribution_top1"],
                "drop_vs_base_realized": base_top1 - setting["attribution_top1"],
                "attribution_auc": setting["attribution_auc"],
            }
    h_a2: dict[str, Any] = {"S_sel": selection["S_sel"] and selection["S_sel"]["name"]}
    if "sel" in accuracy:
        h_a2["condition_i_lower_bound_gt_minus_delta"] = bool(
            accuracy["sel"]["bootstrap_ci95"][0] > -NON_INFERIORITY_MARGIN
        )
        h_a2["condition_ii_top1_drop_ge_0.05"] = bool(
            top1["sel"]["drop_vs_base_realized"] >= MIN_TOP1_DROP
        )
    return {
        "preregistration": "journal Iteration 50 / d0010 A2",
        "guarantee_scope": FLUSH_NOTE,
        "gates": {
            "G0": curve["G0"]["passed"],
            "G_DP": curve["G_DP"]["passed"],
            "G_H4": selection["G_H4"],
            "G_REP_selection": selection["G_REP_selection"],
        },
        "n_questions": len(qids),
        "v2_accuracy": {label: float(np.mean(c)) for label, c in correct.items()},
        "v2_paired_vs_base": accuracy,
        "top1_realized": top1,
        "h_a2_conditions": h_a2,
        "fabrication_and_crag": fabrication_and_crag(qids),
        "exposure_and_requests": exposure_and_requests(),
    }


def main() -> None:
    """段階（derive・report）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["derive", "report"])
    args = parser.parse_args()
    if args.stage == "derive":
        print(json.dumps(derive()))
        return
    report = build_report()
    (OUT / "a2_replay.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
