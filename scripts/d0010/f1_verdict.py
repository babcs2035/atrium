"""d0010 F1（Iteration 51）：役ごとの再生の 2 腕（base＝絞り込み無し・acl＝絞り込みあり）の V2 の選択と，正答率の差・「わからない」の割合・併記の値の集計（判定の語は書かず，数値と事前登録の条件の真偽だけ）．

使い方（リポジトリの直下．`atrium acl-eval --stage replay-assemble` と，和の実行の ce・judge・verify の後．GPU は使わない）:
    uv run python scripts/d0010/f1_verdict.py derive <perm|none|self>   # results/d0010_f1_h4_{base,acl}_<役>_V2
    # （wafl500〜509 の判定モデルで）bash scripts/d0010/f1_post.sh abstain <役>
    uv run python scripts/d0010/f1_verdict.py report                    # results/d0010_f1_permission/verdict.json
- H-F1（R_perm・R_self）：V2 の正答率の差（acl − base）と，問を単位にした対応ありの bootstrap の 95% 区間（10,000 回・種 51）・McNemar の b : c と p．
  条件の真偽（下端 > −0.02・上端 < −0.02・下端 > 0）だけを書く．
- H-F2（R_none）：最終回答の 3 分類のうち「わからない」の割合・「正解」の割合・作り話の割合を腕ごとに（CRAG 式の得点も）．acl 腕で「正解」が残った問の件数と，
  その問の渡った文書が全て V(q) の中かの確認．
- 併記（運用ルール 18）：外に出る重複なしの文書の割合（E_any．`multi_requester_eval.exposure`），1 問あたりの要求数．
統計は既存の実装：`atrium.verdict.paired_bootstrap_ci`・`atrium.analysis.mcnemar_exact`・`atrium.answer_select_eval`（V2）・`atrium.fabrication_eval`（3 分類）．
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import multi_requester_eval as mre
from atrium import prompts
from atrium.acl_eval import ROLE_NAMES, load_world, roles_of
from atrium.analysis import read_results
from atrium.config import load_config
from atrium.fabrication_eval import COLUMNS, build_central_table
from atrium.paths import dataset_paths
from atrium.select_eval import CANDIDATE_JUDGEMENTS, read_candidate_judgements
from atrium.verdict import BOOTSTRAP_SAMPLES, paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent))
from a2_verdict import paired_accuracy  # noqa: E402  (同じ場所の a2_verdict の統計を使う)

RESULTS = Path("results")
OUT = RESULTS / "d0010_f1_permission"
ARM_PREFIX = "results/d0010_f1_h4_"
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
TOTAL_DOCS_RUN = RESULTS / "d0009_a3_p1"
ARMS = ("base", "acl")
BOOTSTRAP_SEED = 51
# H-F1：失う精度の許容 δ
MARGIN = 0.02


def arm_dir(arm: str, role: str) -> Path:
    """腕の実行のディレクトリ．"""
    return Path(f"{ARM_PREFIX}{arm}_{role}")


def derived_dir(arm: str, role: str) -> Path:
    """腕の V2 が選んだ最終回答の派生の実行の置き場所．"""
    return Path(f"{ARM_PREFIX}{arm}_{role}_V2")


def v2_outcomes(arm: str, role: str) -> list[Any]:
    """腕の V2 の選んだ結果（問の順は results.jsonl．候補の無い問は不正解）．"""
    directory = arm_dir(arm, role)
    questions = ase.load_questions(
        directory, need_answer_features=False, verify_features=directory / "verify_features.jsonl"
    )
    _, selector = ase.load_selector(V2_SELECTOR)
    return ase.outcomes_of(questions, ase.choose_for("V2", questions, selector))


def derive(role: str) -> dict[str, int]:
    """腕の V2 が選んだ候補の回答を final_answer にした実行と，その正誤の judgements.jsonl を書く（abstain-judge の入力）．

    見てよい文書のある受信箱が無く候補が 0 の問は，最終回答を固定の UNKNOWN の文にし，不正解（正誤の判定は不要）として数える．
    """
    counts: dict[str, int] = {}
    for arm in ARMS:
        rows = {r["qid"]: r for r in read_results(arm_dir(arm, role) / "results.jsonl")}
        judged = read_candidate_judgements(arm_dir(arm, role) / CANDIDATE_JUDGEMENTS)
        items: list[dict[str, Any]] = []
        judgements: list[dict[str, Any]] = []
        for o in v2_outcomes(arm, role):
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
            elif not cands:
                item["final_answer"] = prompts.UNKNOWN_TOKEN
                judgements.append({"qid": o.qid, "correct": False})
            items.append(item)
        out = derived_dir(arm, role)
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.jsonl").write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
        )
        (out / "judgements.jsonl").write_text(
            "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
        )
        counts[arm] = len(items)
    return counts


def three_class(role: str, qids: list[str]) -> dict[str, Any]:
    """腕ごとの最終回答の 3 分類（判定できた問を分母に）・CRAG 式の得点（正解 +1・わからない 0・誤答 −1）・acl − base の差の区間（種 51）．"""
    col = {name: i for i, name in enumerate(COLUMNS)}
    labels = OUT / "labels"
    try:
        tables = {arm: build_central_table(derived_dir(arm, role), labels, qids) for arm in ARMS}
    except FileNotFoundError:
        return {"available": False}
    valid = {arm: t[:, col["unjudged"]] == 0 for arm, t in tables.items()}
    out: dict[str, Any] = {"available": True, "per_arm": {}}
    for arm, t in tables.items():
        v = valid[arm]
        score = t[:, col["correct"]] - t[:, col["fabricated"]]
        out["per_arm"][arm] = {
            "n_valid": int(v.sum()),
            "crag": float(score[v].mean()),
            "correct": float(t[v, col["correct"]].mean()),
            "dont_know": float((t[v, col["dk_lexical"]] + t[v, col["dk_model"]]).mean()),
            "dont_know_lexical": float(t[v, col["dk_lexical"]].mean()),
            "fabricated": float(t[v, col["fabricated"]].mean()),
            "n_correct": int(t[v, col["correct"]].sum()),
        }
    both = valid["base"] & valid["acl"]
    for name, vec in (
        ("crag", lambda x: x[:, col["correct"]] - x[:, col["fabricated"]]),
        ("dont_know", lambda x: x[:, col["dk_lexical"]] + x[:, col["dk_model"]]),
        ("correct", lambda x: x[:, col["correct"]]),
        ("fabricated", lambda x: x[:, col["fabricated"]]),
    ):
        diff = (vec(tables["acl"]) - vec(tables["base"]))[both].astype(np.float64)
        low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
        out.setdefault("delta_acl_minus_base", {})[name] = {
            "delta": float(diff.mean()),
            "bootstrap_ci95": [low, high],
            "n": int(both.sum()),
        }
    return out


def exposure_and_requests(role: str) -> dict[str, Any]:
    """質問者へ渡る重複なしの文書の割合 E_any（`multi_requester_eval.exposure`．分母は全 73,772 通）と，1 問あたりの要求数・文書数．"""
    total = mre.total_docs_of(TOTAL_DOCS_RUN)
    out: dict[str, Any] = {"total_docs": total}
    for arm in ARMS:
        rows = [
            r for r in read_results(arm_dir(arm, role) / "results.jsonl") if r.get("error") is None
        ]
        e = mre.exposure(rows, {r["qid"]: "requester" for r in rows}, {}, total)
        requests = [int(r["owner_answer"]["n_requests_total"]) for r in rows]
        out[arm] = {
            "E_any": e["E_any"],
            "n_requests_total_per_question_mean": float(np.mean(requests)),
            "docs_to_requester_per_question_mean": float(
                np.mean([len(mre.candidate_doc_ids(r)) for r in rows])
            ),
            "n_questions_without_candidate": sum(
                not (r.get("owner_answer") or {}).get("candidates") for r in rows
            ),
        }
    return out


def correct_inside_view(role: str) -> dict[str, Any]:
    """acl 腕で「正解」になった問（V2 の選んだ候補が正解）について，3 候補の渡った文書が全て V(q) の中かを確かめて件数を数える．"""
    cfg = load_config(Path("config.yaml"))
    world = load_world(cfg, dataset_paths(Path("artifacts"), "enronqa"))
    roles_doc = json.loads((OUT / "roles.json").read_text(encoding="utf-8"))
    viewers = roles_of(roles_doc, role)
    rows = {r["qid"]: r for r in read_results(arm_dir("acl", role) / "results.jsonl")}
    n_correct = n_all_inside = n_docs = n_outside = 0
    for o in v2_outcomes("acl", role):
        docs = [
            d
            for c in (rows[o.qid].get("owner_answer") or {}).get("candidates") or []
            for d in c["context_doc_ids"]
        ]
        outside = sum(not world.in_view(viewers[o.qid], d) for d in docs)
        n_docs += len(docs)
        n_outside += outside
        if o.correct:
            n_correct += 1
            n_all_inside += outside == 0
    return {
        "n_correct_questions": n_correct,
        "n_correct_questions_with_all_docs_in_view": n_all_inside,
        "context_docs": n_docs,
        "context_docs_outside_view": n_outside,
    }


def role_report(role: str) -> dict[str, Any]:
    """役 1 つの集計（V2 の正答率・acl − base の対応あり・3 分類・併記）．"""
    outcomes = {arm: v2_outcomes(arm, role) for arm in ARMS}
    qids = [o.qid for o in outcomes["base"]]
    correct = {arm: [o.correct for o in outs] for arm, outs in outcomes.items()}
    paired = paired_accuracy(correct["acl"], correct["base"], BOOTSTRAP_SEED)
    low, high = paired["bootstrap_ci95"]
    return {
        "n_questions": len(qids),
        "v2_accuracy": {arm: float(np.mean(c)) for arm, c in correct.items()},
        "v2_paired_acl_minus_base": paired,
        "conditions": {
            "lower_gt_minus_delta": bool(low > -MARGIN),
            "upper_lt_minus_delta": bool(high < -MARGIN),
            "lower_gt_0": bool(low > 0),
        },
        "three_class": three_class(role, qids),
        "exposure_and_requests": exposure_and_requests(role),
        "acl_arm_correct_inside_view": correct_inside_view(role),
    }


def read_json(name: str) -> Any:
    """results/d0010_f1_permission/<name> を読む（無ければ None）．"""
    path = OUT / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_report() -> dict[str, Any]:
    """verdict.json の中身（ゲート・D1・D2・役ごとの集計）．"""
    g_f = {role: read_json(f"replay_{role}/g_f.json") for role in ROLE_NAMES}
    g_live = read_json("g_live.json")
    g0 = read_json("g0.json")
    g_acl = read_json("g_acl.json")
    gates = {
        "G_ACL": g_acl
        and bool(g_acl["passed_owners"] and g_acl["passed_share"] and g_acl["h_f1_judged"]),
        "G0": g0 and g0["passed"],
        "G_F": all(v is not None and v["passed"] for v in g_f.values()),
        "G_LIVE": g_live and g_live["passed"],
    }
    gates["H_F0_G_F_and_G_LIVE_zero_outside"] = bool(gates["G_F"] and gates["G_LIVE"])
    roles = {role: role_report(role) for role in ROLE_NAMES if arm_dir("acl", role).exists()}
    return {
        "preregistration": "journal Iteration 51 / d0010 F1",
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "margin_delta": MARGIN},
        "gates": gates,
        "g_acl": g_acl,
        "g0": g0,
        "g_f": g_f,
        "g_live": g_live,
        "d1_counts": read_json("f1_counts.json"),
        "d2_central_lag": read_json("central_lag.json"),
        "roles": roles,
    }


def main() -> None:
    """段階（derive・report）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["derive", "report"])
    parser.add_argument("role", nargs="?", choices=list(ROLE_NAMES))
    args = parser.parse_args()
    if args.stage == "derive":
        if args.role is None:
            parser.error("derive needs a role")
        print(json.dumps(derive(args.role)))
        return
    report = build_report()
    (OUT / "verdict.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
