"""Iteration 68（p2p.probe_size_debias）：H3 の実機の P_sd（3 回）の V2 の当てはめと，事前登録の採否・研究の量・併記の集計．

使い方（リポジトリの直下．`scripts/p2p_size_debias/sd_post.sh`〔ce・判定・検証・棄権の判定〕の後．CPU のみ）:
    uv run python scripts/p2p_size_debias/sd_live_verdict.py derive   # P_sd の 3 回の V2 の派生の実行（derived/<run>_V2/）
    uv run python scripts/p2p_size_debias/sd_live_verdict.py report   # live_verdict.json・verdict.json の更新・analysis_report.md
出力は results/p2p_probe_size_debias/ の下だけ．既存の run の judgements・E3 の派生の実行は書き換えない．
比べる相手は E3 の P-rrf の 3 回（r1 は d0009_b3icl_h3_rrf〔判定は rejudge/ の e3rj_p_rrf_r1〕）の V2 と C* の 3 回（運用ルール 17．対応する改良が無い）．
判定は 2 段のブートストラップの区間だけで行う（Iteration 68 の事前登録 10．P_sd の 3 回は入力がほぼ同一で，解析的な区間は退化しうる）．
統計・部品は既存の実装（`atrium.rerun_variance`・`scripts/d0010/e3_verdict.py`・`e2_decomposition_flows.py`・`b1_truthfulness.py`・
`scripts/d0009/a4_exposure_total.py`・`scripts/d0009/b3ic_verdict.py` の V2 の選択）を使う．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import fabrication_eval as fe
from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array
from atrium.data_enronqa import read_gold
from atrium.multi_requester_eval import total_docs_of
from atrium.paths import dataset_paths
from atrium.select_eval import read_candidate_judgements

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0010"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
import a4_exposure_total as a4  # noqa: E402  質問者・GPU の PC の受け手ごとの文書（d0009 A4）
import b1_truthfulness as b1  # noqa: E402  CRAG 式の得点の部品（d0010 B1）
import e2_decomposition_flows as e2  # noqa: E402  流れに依らない分解（d0010 E2）
import e3_verdict as e3  # noqa: E402  E3 の P-rrf・C* の実行の一覧・派生・多数決の McNemar

RESULTS = Path("results")
OUT = RESULTS / "p2p_probe_size_debias"
DERIVED = OUT / "derived"
LABELS = OUT / "labels"
OFFLINE = OUT / "offline"
SD_RUNS = [RESULTS / f"p2p_sd_h3_p_r{i}" for i in (1, 2, 3)]
# hit@3 の相手は E3 の P-rrf の元の実行（r1 は d0009_b3icl_h3_rrf．rejudge/ の別名と同じ results.jsonl）
P_RRF_RAW = [
    RESULTS / "d0009_b3icl_h3_rrf",
    RESULTS / "d0010_e3_h3_p_rrf_r2",
    RESULTS / "d0010_e3_h3_p_rrf_r3",
]
BOOTSTRAP_SAMPLES = 10_000
SEED = 68
NON_INFERIORITY_MARGIN = 0.02
ADOPT_V2_LOW = -0.01
SUPERIOR_ALPHA = 0.05
QUARTILE_BOUNDS = (130.5, 240.5, 498.5)  # Iteration 59 の 4 分位の境界（受信箱の通数）
SIZE_VALUES_PER_DEVICE = 5  # 1 台 5 受信箱．probe の 1 応答に足す通数の数


def sd_derived_dir(run_dir: Path) -> Path:
    """P_sd の実行 run_dir の V2 の派生の実行の置き場所．"""
    return DERIVED / f"{run_dir.name}_V2"


def derive() -> dict[str, int]:
    """P_sd の 3 回に V2（学習し直さない）を当てはめ，選んだ候補の回答と正誤（今回の採点）の派生の実行を書く（e3_verdict.derive と同じ形）．"""
    b = e3.load_b3ic_verdict()
    counts: dict[str, int] = {}
    for run_dir in SD_RUNS:
        outcomes = b.dir_outcomes(run_dir)["V2"]
        rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
        judged = read_candidate_judgements(run_dir / "candidate_judgements.jsonl")
        items: list[dict[str, Any]] = []
        judgements: list[dict[str, Any]] = []
        for o in outcomes:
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
                judgements.append(
                    {
                        "qid": o.qid,
                        "correct": judged.get((o.qid, o.chosen_index)),
                        "answer_overlap_lcs": None,
                    }
                )
            items.append(item)
        out = sd_derived_dir(run_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.jsonl").write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
        )
        (out / "judgements.jsonl").write_text(
            "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
        )
        counts[run_dir.name] = len(items)
    return counts


def interval(y_a: F64Array, y_b: F64Array, clusters: Sequence[str]) -> dict[str, Any]:
    """y_a − y_b（実行 × 問）の差・2 段のブートストラップ（種 68）・受信箱で束ねた 2 段の区間（記述）．"""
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


def hit_matrix(runs: Sequence[Path], qids: Sequence[str]) -> F64Array:
    """実行 × 問 の hit@3（持ち主の受信箱が selected_sources に入るか．error の行は 0）．"""
    out = []
    for run_dir in runs:
        rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
        out.append(
            [
                float(
                    rows[q].get("error") is None and rows[q]["bank"] in rows[q]["selected_sources"]
                )
                for q in qids
            ]
        )
    return np.asarray(out, dtype=np.float64)


def live_hit3(inbox_of: Mapping[str, str]) -> dict[str, Any]:
    """主 (i)：実機の H3 の hit@3 の P_sd − P-rrf（各 3 回）．オフラインの選択との一致も併記する．"""
    qids = sorted({r["qid"] for r in read_results(SD_RUNS[0] / "results.jsonl")})
    y_sd, y_rrf = hit_matrix(SD_RUNS, qids), hit_matrix(P_RRF_RAW, qids)
    errors = {
        d.name: sum(r.get("error") is not None for r in read_results(d / "results.jsonl"))
        for d in [*SD_RUNS, *P_RRF_RAW]
    }
    return {
        "n_questions": len(qids),
        **interval(y_sd, y_rrf, [inbox_of[q] for q in qids]),
        "gain_majority": int(((y_sd.sum(0) >= 2) & ~(y_rrf.sum(0) >= 2)).sum()),
        "loss_majority": int((~(y_sd.sum(0) >= 2) & (y_rrf.sum(0) >= 2)).sum()),
        "error_rows": errors,
    }


def decide_research(boot: Sequence[float], majority: Mapping[str, Any]) -> dict[str, Any]:
    """E3 の判定の規則を 2 段の区間だけに当てる（非劣性：下端 > −0.02，優越：下端 > 0 かつ McNemar p < 0.05，劣性：上端 < 0）．"""
    return {
        "non_inferior": bool(boot[0] > -NON_INFERIORITY_MARGIN),
        "superior": bool(boot[0] > 0 and majority["p"] < SUPERIOR_ALPHA),
        "inferior": bool(boot[1] < 0),
        "margin": NON_INFERIORITY_MARGIN,
    }


def quartile_of_inbox(n_docs_of: Mapping[str, int], inbox: str) -> str:
    """受信箱の通数の 4 分位（Q1〜Q4．Iteration 59 の境界）．"""
    return (
        f"Q{int(np.searchsorted(np.asarray(QUARTILE_BOUNDS), n_docs_of[inbox], side='left')) + 1}"
    )


def decomposition(
    runs: Sequence[Path], derived: Sequence[Path], qids: Sequence[str], n_docs_of: Mapping[str, int]
) -> dict[str, Any]:
    """V2 の 3 回の流れに依らない分解 (a)(b)(c)（E2 の定義．中央は C* の 3 回の平均）と，持ち主の大きさの 4 分位ごとの (a)．"""
    central = {
        q: float(np.mean([e3.outcome_vector(c, [q])[0] for c in e3.C_STAR_RUNS])) for q in qids
    }
    per_run = []
    per_quartile: dict[str, list[dict[str, Any]]] = {}
    for run_dir, der in zip(runs, derived, strict=True):
        rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
        outcomes, _ = rv.read_outcomes(der)
        chosen = {r["qid"]: r["chosen_source"] for r in read_results(der / "results.jsonl")}
        records = [
            e2.FlowRecord(
                q,
                str(rows[q]["bank"]),
                bool(outcomes[q]),
                tuple(rows[q]["owner_answer"]["candidate_sources"]),
                chosen[q],
            )
            for q in qids
        ]
        dec = e2.decompose(records, central)
        per_run.append(dec)
        for quart in ("Q1", "Q2", "Q3", "Q4"):
            sub = [r for r in records if quartile_of_inbox(n_docs_of, r.owner) == quart]
            # 4 分位ごとの (a) の寄与は全体の問の数を分母にした値（全体の差への寄与）に直す
            d = e2.decompose(sub, central)["a_owner_out"]
            per_quartile.setdefault(quart, []).append(
                {
                    "n_questions": len(sub),
                    "a_n": d["n"],
                    "a_share_within": d["share"],
                    "a_contribution_to_total": d["n"]
                    / len(records)
                    * (d["p2p_accuracy"] - d["central_accuracy"]),
                }
            )
    return {
        "mean_total_difference": float(np.mean([d["total"]["difference"] for d in per_run])),
        "mean_contribution": {
            s: float(np.mean([d[s]["contribution_to_diff"] for d in per_run]))
            for s in e2.SEGMENT_NAMES
        },
        "mean_n": {s: float(np.mean([d[s]["n"] for d in per_run])) for s in e2.SEGMENT_NAMES},
        "a_by_owner_quartile": {
            q: {
                "n_questions": v[0]["n_questions"],
                "a_n_mean": float(np.mean([x["a_n"] for x in v])),
                "a_share_within_mean": float(np.mean([x["a_share_within"] for x in v])),
                "a_contribution_to_total_mean": float(
                    np.mean([x["a_contribution_to_total"] for x in v])
                ),
            }
            for q, v in per_quartile.items()
        },
        "per_run": per_run,
    }


def exposure(runs: Sequence[Path]) -> dict[str, Any]:
    """露出（運用ルール 18．d0009 A4 の数え方）：質問者の E_any・GPU の PC を受け手に含めた E_any_total・E_pair_total．"""
    total = total_docs_of(RESULTS / "d0009_a3_p1")
    out: dict[str, Any] = {}
    for run_dir in runs:
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        acc: dict[str, set[str]] = {}
        for r in rows:
            for recipient, docs in a4.recipient_docs_of_row(r).items():
                acc.setdefault(recipient, set()).update(docs)
        requester = acc.get(a4.REQUESTER, set())
        out[run_dir.name] = {
            "E_any_requester": len(requester) / total,
            "E_any_total": len(set().union(*acc.values())) / total,
            "E_pair_total": sum(len(s) for s in acc.values()) / total,
            "n_gpu_recipients": len(acc) - (1 if requester else 0),
        }
    return {"total_docs": total, "runs": out}


def probe_cost() -> dict[str, Any]:
    """probe の応答の増分（1 問あたりの byte）と，質問者が知る受信箱の通数の数（H3 の全問で probe に答えた受信箱の和）．"""

    def mean_probe_bytes(run_dir: Path) -> float:
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        return float(np.mean([r["probe_bytes"] for r in rows]))

    sd = [mean_probe_bytes(d) for d in SD_RUNS]
    rrf = [mean_probe_bytes(d) for d in P_RRF_RAW if d.name != "d0009_b3icl_h3_rrf"]
    inputs = np.load(OFFLINE / "holdout3_inputs.npz")
    names = json.loads((OFFLINE / "inbox_names.json").read_text(encoding="utf-8"))
    answered = inputs["mask"].any(axis=0)
    return {
        "probe_bytes_per_question_P_sd": sd,
        "probe_bytes_per_question_P_rrf_r2_r3": rrf,
        "probe_bytes_increase_per_question": float(np.mean(sd) - np.mean(rrf)),
        "size_values_per_probe_response": SIZE_VALUES_PER_DEVICE,
        "size_values_per_question": int(inputs["mask"].sum(axis=1).mean()),
        "inboxes_whose_size_the_requester_learns_h3": int(answered.sum()),
        "inboxes_total": len(names),
    }


def crag(qids: Sequence[str], sd_derived: Sequence[Path]) -> dict[str, Any] | None:
    """CRAG 式の得点（λ = 1）：P_sd V2・P-rrf V2・C* と差（2 段の bootstrap．記述）．棄権の判定が無ければ None．"""
    if not all((LABELS / d.name / fe.CANDIDATE_ABSTAIN).exists() for d in SD_RUNS):
        return None
    sd_t = [
        b1.unjudged_as_incorrect(b1.v2_table(d, der, LABELS, qids))
        for d, der in zip(SD_RUNS, sd_derived, strict=True)
    ]
    v2_t = [
        b1.unjudged_as_incorrect(b1.v2_table(d, e3.derived_dir(d, "V2"), e3.LABELS, qids))
        for d in e3.P_RUNS["rrf"]
    ]
    c_t = [
        b1.unjudged_as_incorrect(fe.build_central_table(d, e3.LABELS, qids)) for d in e3.C_STAR_RUNS
    ]

    def per_question(tables: Sequence[F64Array]) -> F64Array:
        """実行 × 問 の得点（λ = 1）．"""
        return np.stack([b1.score_stat(t, 1.0).num for t in tables])

    y_sd, y_v2, y_c = per_question(sd_t), per_question(v2_t), per_question(c_t)
    out: dict[str, Any] = {
        "lambda": 1.0,
        "P_sd_V2": b1.mean_composition([b1.composition(t) for t in sd_t]),
        "P_rrf_V2": b1.mean_composition([b1.composition(t) for t in v2_t]),
        "C_star": b1.mean_composition([b1.composition(t) for t in c_t]),
    }
    for name, other in (("P_sd_minus_P_rrf_V2", y_v2), ("P_sd_minus_C_star", y_c)):
        low, high = rv.two_stage_bootstrap(y_sd, other, BOOTSTRAP_SAMPLES, SEED)
        out[name] = {
            "diff": float(y_sd.mean() - other.mean()),
            "bootstrap_two_stage_ci95": [low, high],
        }
    return out


def report() -> None:
    """主 (i)(ii)・研究の量 Δ_sd・DiD・McNemar・分解・露出・CRAG 式の得点・採否を書く．"""
    gold = read_gold(dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of = {q: g["inbox"] for q, g in gold.items()}
    meta = json.loads((SD_RUNS[0] / "run_meta.json").read_text(encoding="utf-8"))
    n_docs_of = {s["source"]: int(s["n_docs"]) for s in meta["sources"]}
    sd_derived = [sd_derived_dir(d) for d in SD_RUNS]
    rrf_derived = [e3.derived_dir(d, "V2") for d in e3.P_RUNS["rrf"]]

    hit = live_hit3(inbox_of)
    qids, y, info = rv.build_matrices({"SD": sd_derived, "RRF": rrf_derived, "C": e3.C_STAR_RUNS})
    clusters = [inbox_of[q] for q in qids]
    acc_v2 = interval(y["SD"], y["RRF"], clusters)
    delta_sd = interval(y["SD"], y["C"], clusters)
    delta_q = interval(y["RRF"], y["C"], clusters)
    maj_sd_c = e3.majority_mcnemar(y["SD"], y["C"])
    maj_sd_rrf = e3.majority_mcnemar(y["SD"], y["RRF"])
    research = decide_research(delta_sd["bootstrap_two_stage_ci95"], maj_sd_c)
    analytic = rv.analytic_interval(y["SD"], y["C"])

    hit_ci = hit["bootstrap_two_stage_ci95"]
    v2_ci = acc_v2["bootstrap_two_stage_ci95"]
    if hit_ci[0] > 0 and v2_ci[0] > ADOPT_V2_LOW:
        decision, label = "adopted", "採用"
    elif hit_ci[1] <= 0 or v2_ci[1] < 0:
        decision, label = "rejected", "棄却"
    else:
        decision, label = "undecided", "決まらない（記述）"

    scores = crag(qids, sd_derived)
    result: dict[str, Any] = {
        "decision": decision,
        "label": label,
        "rule": "採用＝(i) hit@3 の下端 > 0 かつ (ii) V2 の差の下端 > −0.01．棄却＝(i) の上端 ≤ 0 または (ii) の上端 < 0（2 段のブートストラップ．種 68）",
        "main_i_live_hit3_P_sd_minus_P_rrf": hit,
        "main_ii_V2_P_sd_minus_P_rrf": {**acc_v2, "majority_mcnemar_sd_vs_rrf": maj_sd_rrf},
        "research_delta_sd_P_sd_V2_minus_C_star": {
            **delta_sd,
            "decision_rule_E3_two_stage_only": research,
            "majority_mcnemar": maj_sd_c,
            "analytic_ci95_descriptive": analytic["ci95"],
        },
        "delta_q_P_rrf_V2_minus_C_star_same_questions": delta_q,
        "did_delta_sd_minus_delta_q": {
            "note": "C* が共通なので Δ_sd − Δ_Q は P_sd V2 − P-rrf V2 と同じ量（同じ再標本の区間も同じ）",
            "diff": acc_v2["diff"],
            "bootstrap_two_stage_ci95": v2_ci,
        },
        "n_questions_accuracy": len(qids),
        "matrices_info": info,
        "decomposition_P_sd_V2": decomposition(SD_RUNS, sd_derived, qids, n_docs_of),
        "decomposition_P_rrf_V2": decomposition(
            [Path(d) for d in e3.P_RUNS["rrf"]], rrf_derived, qids, n_docs_of
        ),
        "exposure": {"P_sd": exposure(SD_RUNS), "P_rrf": exposure(P_RRF_RAW)},
        "probe_cost": probe_cost(),
        "crag_score": scores,
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "note": "採用でも config.yaml の既定と主構成は変えない（主構成へ入れるか，通数を新しく渡すことを許すかは人間の判断）",
    }
    (OUT / "live_verdict.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    verdict_path = OUT / "verdict.json"
    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    verdict.update(
        {
            "decision": decision,
            "label": label,
            "live": {
                "hit3_diff": hit["diff"],
                "hit3_ci95": hit_ci,
                "v2_diff": acc_v2["diff"],
                "v2_ci95": v2_ci,
                "delta_sd": delta_sd["diff"],
                "delta_sd_ci95": delta_sd["bootstrap_two_stage_ci95"],
                "delta_sd_decision": research,
            },
        }
    )
    verdict_path.write_text(json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "analysis_report.md").write_text(build_report(result), encoding="utf-8")
    print(json.dumps(verdict["live"] | {"decision": decision}, indent=1, ensure_ascii=False))


def build_report(result: Mapping[str, Any]) -> str:
    """主の数値を Markdown にする（解釈は書かない．解釈は journal の Iteration 68 実行済み）．"""
    hit = result["main_i_live_hit3_P_sd_minus_P_rrf"]
    v2 = result["main_ii_V2_P_sd_minus_P_rrf"]
    dsd = result["research_delta_sd_P_sd_V2_minus_C_star"]
    lines = [
        "# Iteration 68（p2p.probe_size_debias）：H3 の実機の P_sd の判定",
        "",
        f"- 判定：{result['label']}（{result['rule']}）",
        f"- (i) 実機の hit@3 P_sd − P-rrf：{hit['diff']:.4f} {[round(v, 4) for v in hit['bootstrap_two_stage_ci95']]}"
        f"（P_sd {hit['a']:.4f}・P-rrf {hit['b']:.4f}）",
        f"- (ii) V2 の正答率 P_sd − P-rrf：{v2['diff']:.4f} {[round(v, 4) for v in v2['bootstrap_two_stage_ci95']]}"
        f"（P_sd {v2['a']:.4f}・P-rrf {v2['b']:.4f}）",
        f"- Δ_sd ＝ P_sd V2 − C*：{dsd['diff']:.4f} {[round(v, 4) for v in dsd['bootstrap_two_stage_ci95']]}"
        f"．{json.dumps(dsd['decision_rule_E3_two_stage_only'], ensure_ascii=False)}",
        "",
        "## 全ての数値",
        "",
        f"```\n{json.dumps(result, indent=1, ensure_ascii=False)}\n```",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """段階（derive・report）を実行する．"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["derive", "report"])
    args = parser.parse_args()
    if args.stage == "derive":
        print(json.dumps(derive()))
    else:
        report()


if __name__ == "__main__":
    main()
