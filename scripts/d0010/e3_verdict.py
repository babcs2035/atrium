"""d0010 E3（Iteration 48）：H3 の P2P（V2）と，dev で選んだ中央 C* の差の判定・併記・分解の集計．

使い方（リポジトリの直下．実機・採点・検証の後．GPU は使わない）:
    uv run python scripts/d0010/e3_verdict.py derive   # P の 6 回の V2・R3′ の派生の実行（rejudge/ の今回の採点で正誤を付ける）
    # （wafl500〜509 の判定モデルで）bash scripts/d0010/e3_post.sh abstain   # 派生と中央の最終回答の棄権の判定（labels/）
    uv run python scripts/d0010/e3_verdict.py report   # verdict.json・e3_fair_central.json・analysis_report.md
出力は results/d0010_e3_fair_central/ の下だけ．既存の run の judgements・`verdict_original` は書き換えない．
統計は既存の実装を使う：`atrium.rerun_variance.evaluate`（2 段の bootstrap・分散の分解の区間・非劣性の判定の関数）・`atrium.verdict.paired_bootstrap_ci`・
`atrium.analysis.mcnemar_exact`・`atrium.fabrication_eval`（3 分類）・`b1_truthfulness.py`（CRAG 式の得点）・`e2_decomposition_flows.py`（分解 (a)(b)(c)）．
判定の規則（journal の Iteration 48）：非劣性は 2 つの区間の下端 > −0.02 の両方，優越は両方の下端 > 0 かつ 3 回の多数決の McNemar の正確検定 p < 0.05，
劣後は両方の上端 < 0．
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

from atrium import fabrication_eval as fe
from atrium import multi_requester_eval as mre
from atrium import rerun_variance as rv
from atrium.analysis import mcnemar_exact, read_results
from atrium.arrays import F64Array
from atrium.data_enronqa import read_gold
from atrium.paths import dataset_paths
from atrium.select_eval import read_candidate_judgements
from atrium.verdict import NON_INFERIORITY_MARGIN, paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).parent))
import b1_truthfulness as b1  # noqa: E402  CRAG 式の得点の部品（Iteration 47）
import e2_decomposition_flows as e2  # noqa: E402  流れに依らない分解（Iteration 46）

RESULTS = Path("results")
OUT = RESULTS / "d0010_e3_fair_central"
DERIVED = OUT / "derived"
REJUDGE = OUT / "rejudge"
LABELS = OUT / "labels"
GATES = OUT / "gates"
DEV_SELECTION = OUT / "dev_selection.json"
# P の r1 は既存の実行を rejudge/ に複製して今回の採点で採点し直したもの（chain の e3_post.sh judge-h3）
P_RUNS: dict[str, list[Path]] = {
    "rrf": [
        REJUDGE / "e3rj_p_rrf_r1",
        RESULTS / "d0010_e3_h3_p_rrf_r2",
        RESULTS / "d0010_e3_h3_p_rrf_r3",
    ],
    "bm25": [
        REJUDGE / "e3rj_p_bm25_r1",
        RESULTS / "d0010_e3_h3_p_bm25_r2",
        RESULTS / "d0010_e3_h3_p_bm25_r3",
    ],
}
C_STAR_RUNS = [RESULTS / f"d0010_e3_h3_cstar_r{i}" for i in (1, 2, 3)]
C1_RRF_CE_REF = RESULTS / "d0010_e3_h3_c1rrfce_r1"
ORACLE = RESULTS / "d0010_e3_h3_oracle_r1"
RULES = ("V2", "R3p")
SUPERIOR_ALPHA = 0.05
# 過去の差（journal の Iteration 22・43・46．P2P − 中央．test は A6 の R3′ − 中央，H は R3′ − C1-RRF-CE の 3 回平均）
PAST_DIFFERENCES = {"test": -0.0235, "H": -0.0098}


def load_b3ic_verdict() -> ModuleType:
    """V2・R3′ の選択の関数を持つ b3ic_verdict.py を別のモジュールとして読み込む（b3icl_verdict.py と同じ方法）．"""
    path = Path(__file__).resolve().parent.parent / "d0009" / "b3ic_verdict.py"
    spec = importlib.util.spec_from_file_location("b3ic_verdict_e3", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["b3ic_verdict_e3"] = module
    spec.loader.exec_module(module)
    return module


def derived_dir(run_dir: Path, rule: str) -> Path:
    """P の実行 run_dir の，規則 rule が選んだ最終回答の派生の実行の置き場所．"""
    return DERIVED / f"{run_dir.name}_{rule}"


def derive() -> dict[str, int]:
    """P の 6 回の V2・R3′ の選択を当てはめ，選んだ候補の回答を final_answer にした実行と正誤の judgements.jsonl を書く．

    選択は判定を使わない（V2 は ce・検証の特徴量，R3′ は候補の UNKNOWN と ce）．正誤は今回の採点（run_dir の candidate_judgements.jsonl）．
    """
    b = load_b3ic_verdict()
    counts: dict[str, int] = {}
    for arm_runs in P_RUNS.values():
        for run_dir in arm_runs:
            outcomes = b.dir_outcomes(run_dir)
            rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
            judged = read_candidate_judgements(run_dir / "candidate_judgements.jsonl")
            for rule in RULES:
                items: list[dict[str, Any]] = []
                judgements: list[dict[str, Any]] = []
                for o in outcomes[rule]:
                    row = rows[o.qid]
                    cands = (row.get("owner_answer") or {}).get("candidates") or []
                    item: dict[str, Any] = {
                        "qid": o.qid,
                        "bank": row["bank"],
                        "error": row.get("error"),
                        "select_rule": rule,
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
                                # merge_judgements が必ず読む欄．派生の回答には LCS 比を計算しない（正誤の集計だけに使う）
                                "answer_overlap_lcs": None,
                            }
                        )
                    items.append(item)
                out = derived_dir(run_dir, rule)
                out.mkdir(parents=True, exist_ok=True)
                (out / "results.jsonl").write_text(
                    "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items),
                    encoding="utf-8",
                )
                (out / "judgements.jsonl").write_text(
                    "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
                )
                counts[f"{run_dir.name}_{rule}"] = len(items)
    return counts


def majority_mcnemar(y_p: F64Array, y_c: F64Array) -> dict[str, Any]:
    """問ごとの 3 回の多数決の正誤（3 回中 2 回以上正解）の McNemar の正確検定（b = P だけ正解，c = 中央だけ正解）．"""
    maj_p, maj_c = y_p.sum(axis=0) >= 2, y_c.sum(axis=0) >= 2
    b, c = int((maj_p & ~maj_c).sum()), int((~maj_p & maj_c).sum())
    return {
        "b_only_p": b,
        "c_only_central": c,
        "p": mcnemar_exact(b, c),
        "acc_p": float(maj_p.mean()),
        "acc_c": float(maj_c.mean()),
    }


def decide(result: Mapping[str, Any], majority: Mapping[str, Any]) -> dict[str, Any]:
    """事前登録の規則で非劣性・優越・劣後を判定する（区間は rerun_variance.evaluate の 2 つ）．"""
    boot = result["bootstrap_two_stage"]["ci95"]
    ana = result["analytic"]["ci95"]
    non_inf = rv.decide_non_inferiority(boot[0], ana[0], NON_INFERIORITY_MARGIN)
    superior = boot[0] > 0 and ana[0] > 0 and majority["p"] < SUPERIOR_ALPHA
    inferior = boot[1] < 0 and ana[1] < 0
    return {
        "non_inferiority": non_inf,
        "superior": bool(superior),
        "inferior_descriptive": bool(inferior),
        "margin": NON_INFERIORITY_MARGIN,
    }


def interval_vs(y_p: F64Array, y_c: F64Array) -> dict[str, Any]:
    """P（複数回）と中央（複数回）の差の 2 段の bootstrap と解析的な区間（記述用．判定には使わない）．"""
    boot = rv.two_stage_bootstrap(y_p, y_c)
    ana = rv.analytic_interval(y_p, y_c)
    return {
        "delta": float(y_p.mean(axis=0).mean() - y_c.mean(axis=0).mean()),
        "bootstrap_two_stage_ci95": list(boot),
        "analytic_ci95": ana["ci95"],
    }


def outcome_vector(run_dir: Path, qids: Sequence[str]) -> F64Array:
    """実行の qid の順の正誤（判定の無い問は 0．qids は全ての腕で成功し判定の付いた問）．"""
    outcomes, _ = rv.read_outcomes(run_dir)
    return np.array([float(outcomes[q]) for q in qids], dtype=np.float64)


def single_run_vs(y_a: F64Array, y_b: F64Array) -> dict[str, Any]:
    """1 回ずつ（または平均）の差と問だけの対応ありの bootstrap の区間（記述）．"""
    diff = y_a - y_b
    low, high = paired_bootstrap_ci(diff)
    return {"delta": float(diff.mean()), "ci95_question_only": [low, high]}


def central_gain(y_c: F64Array, ref: F64Array) -> dict[str, Any]:
    """C*（3 回の平均）− 参考の C1-RRF-CE（1 回）．"""
    return single_run_vs(y_c.mean(axis=0), ref)


def decomposition(
    run_dirs: Sequence[Path], central_runs: Sequence[Path], qids: Sequence[str]
) -> dict[str, Any]:
    """P の V2 の 3 回の流れに依らない分解 (a)(b)(c)（E2 の定義）．比べる中央は C* の 3 回の平均の正誤．"""
    central = {q: float(np.mean([outcome_vector(c, [q])[0] for c in central_runs])) for q in qids}
    wanted = set(qids)
    per_run = []
    for run_dir in run_dirs:
        rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
        outcomes, _ = rv.read_outcomes(derived_dir(run_dir, "V2"))
        records = []
        for q in qids:
            row = rows[q]
            sources = tuple(row["owner_answer"]["candidate_sources"])
            derived = {
                r["qid"]: r for r in read_results(derived_dir(run_dir, "V2") / "results.jsonl")
            }[q]
            records.append(
                e2.FlowRecord(
                    q, str(row["bank"]), bool(outcomes[q]), sources, derived["chosen_source"]
                )
            )
        assert {r.qid for r in records} == wanted
        per_run.append(e2.decompose(records, central))
    mean_total = float(np.mean([d["total"]["difference"] for d in per_run]))
    return {"per_run": per_run, "mean_total_difference": mean_total}


def exposure(arm_runs: Sequence[Path]) -> dict[str, Any]:
    """P の外に出る重複なしの文書（E_any．質問者へ渡る分）と，委託先の GPU の PC へ渡る文書の割合（b3icl_verdict と同じ定義）．"""
    total = mre.total_docs_of(RESULTS / "d0009_a3_p1")
    out: dict[str, Any] = {"total_docs": total, "runs": {}}
    for run_dir in arm_runs:
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        e = mre.exposure(rows, {r["qid"]: "requester" for r in rows}, {}, total)
        delegated: set[str] = set()
        for r in rows:
            by_source = {
                str(c["source"]): list(c["context_doc_ids"])
                for c in (r.get("owner_answer") or {}).get("candidates") or []
            }
            delegated |= {
                d
                for na in r.get("node_answers") or []
                if na.get("delegated_to") is not None
                for d in by_source.get(str(na["source"]), [])
            }
        out["runs"][run_dir.name] = {
            "E_any_requester": e["E_any"],
            "docs_to_delegates_unique": len(delegated),
            "share_to_delegates": len(delegated) / total,
        }
    return out


def central_exposure(run_dir: Path) -> dict[str, Any]:
    """中央の外に出る文書：全文書が質問者に集まる前提（E_any = 1）と，1 問あたり生成の台へ送る文書の数（記述）．"""
    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    sent = [int(r["docs_sent_to_generator"]) for r in rows if r.get("docs_sent_to_generator")]
    return {
        "E_any_collected_at_requester": 1.0,
        "docs_sent_to_generator_per_question_median": float(np.median(sent)) if sent else None,
        "unique_docs_in_contexts": len({d for r in rows for d in r.get("top_doc_ids", [])}),
    }


def score_section(qids: Sequence[str]) -> dict[str, Any]:
    """CRAG 式の得点（λ = 1）：P の V2（3 回）と C*（3 回）の 3 分類・得点と P − C* の差（2 段の bootstrap．記述）．"""
    p_tables = [
        b1.unjudged_as_incorrect(b1.v2_table(d, derived_dir(d, "V2"), LABELS, qids))
        for d in P_RUNS["rrf"]
    ]
    c_tables = [
        b1.unjudged_as_incorrect(fe.build_central_table(d, LABELS, qids)) for d in C_STAR_RUNS
    ]

    def per_question(tables: Sequence[F64Array], lam: float) -> F64Array:
        """実行 × 問 の得点（分母 1 の問だけ）．"""
        return np.stack([b1.score_stat(t, lam).num for t in tables])

    y_p, y_c = per_question(p_tables, 1.0), per_question(c_tables, 1.0)
    low, high = rv.two_stage_bootstrap(y_p, y_c)
    return {
        "lambda": 1.0,
        "P_V2": b1.mean_composition([b1.composition(t) for t in p_tables]),
        "C_star": b1.mean_composition([b1.composition(t) for t in c_tables]),
        "score_diff_P_minus_C": {
            "diff": float(y_p.mean() - y_c.mean()),
            "bootstrap_two_stage_ci95": [low, high],
        },
    }


def asymmetric_unjudged(arm_runs: Sequence[Path], central_runs: Sequence[Path]) -> dict[str, Any]:
    """正誤の判定不能の非対称（B147 (g)）：派生の選んだ候補の null の数と，中央の最終回答の null の数．"""
    out: dict[str, Any] = {"p_chosen_candidate_null": {}, "central_final_null": {}}
    for run_dir in arm_runs:
        rows = [
            json.loads(line)
            for line in (derived_dir(run_dir, "V2") / "judgements.jsonl")
            .read_text("utf-8")
            .splitlines()
        ]
        out["p_chosen_candidate_null"][run_dir.name] = sum(r["correct"] is None for r in rows)
    for run_dir in central_runs:
        rows = [
            json.loads(line)
            for line in (run_dir / "judgements.jsonl").read_text("utf-8").splitlines()
        ]
        out["central_final_null"][run_dir.name] = sum(r["correct"] is None for r in rows)
    return out


def read_gate_files() -> dict[str, Any]:
    """gates/*.json（e3_gates.py の出力）を名前ごとに読む．"""
    return {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(GATES.glob("*.json"))}


def fmt(x: float | None, digits: int = 4) -> str:
    """数値を桁数をそろえて文字列にする（None は —）．"""
    return "—" if x is None else f"{x:.{digits}f}"


def report() -> None:
    """判定・併記・分解を計算して verdict.json・e3_fair_central.json・analysis_report.md を書く．"""
    selection = json.loads(DEV_SELECTION.read_text("utf-8"))
    gold = read_gold(dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of_qid = {q: g["inbox"] for q, g in gold.items()}
    p_v2 = {arm: [derived_dir(d, "V2") for d in dirs] for arm, dirs in P_RUNS.items()}
    p_r3p = [derived_dir(d, "R3p") for d in P_RUNS["rrf"]]

    # 主（H-E3）：P-rrf の V2（3 回）対 C*（3 回）
    main = rv.evaluate({"P": p_v2["rrf"], "C": C_STAR_RUNS}, inbox_of_qid)
    qids, y, _ = rv.build_matrices({"P": p_v2["rrf"], "C": C_STAR_RUNS})
    majority = majority_mcnemar(y["P"], y["C"])
    decision = decide(main, majority)

    # 記述：P-bm25 の V2・P-rrf の R3′（C* に対して）．同じ問の集合（全ての判定の腕で成功し判定の付いた問）で比べる
    all_arms = {
        "P_rrf_V2": p_v2["rrf"],
        "P_bm25_V2": p_v2["bm25"],
        "P_rrf_R3p": p_r3p,
        "C_star": C_STAR_RUNS,
    }
    qids_all, y_all, info_all = rv.build_matrices(all_arms)
    descriptive: dict[str, Any] = {
        "n_questions_all_arms": len(qids_all),
        "P_bm25_V2_vs_C_star": interval_vs(y_all["P_bm25_V2"], y_all["C_star"]),
        "P_rrf_R3p_vs_C_star": interval_vs(y_all["P_rrf_R3p"], y_all["C_star"]),
        "P_rrf_V2_vs_C_star_same_questions": interval_vs(y_all["P_rrf_V2"], y_all["C_star"]),
    }
    if C1_RRF_CE_REF.exists():
        ref = outcome_vector(C1_RRF_CE_REF, qids_all)
        descriptive["C_star_minus_C1_RRF_CE"] = central_gain(y_all["C_star"], ref)
        descriptive["P_rrf_V2_minus_C1_RRF_CE_one_run"] = single_run_vs(
            y_all["P_rrf_V2"].mean(axis=0), ref
        )
    # oracle は holdout3 の質問が labels.json に無く，持ち主の受信箱が選ばれないまま回答が空だった（判定 n=0）．無効な実行は使わない
    oracle_judged = ORACLE / "judgements.jsonl"
    if oracle_judged.exists() and oracle_judged.stat().st_size > 0:
        oracle = outcome_vector(ORACLE, qids_all)
        descriptive["oracle_accuracy"] = float(oracle.mean())
    else:
        descriptive["oracle_accuracy"] = None
        descriptive["oracle_invalid_reason"] = "labels.json に holdout3 の qid が無く，回答が空（n=0）"
    accuracy_runs = {name: [float(v) for v in y_all[name].mean(axis=1)] for name in y_all}
    result: dict[str, Any] = {
        "chosen_central_rule": selection["chosen"],
        "dev_selection": selection,
        "main_H_E3": main,
        "majority_mcnemar": majority,
        "decision": decision,
        "n_questions_main": len(qids),
        "descriptive": descriptive,
        "accuracy_by_run_all_arms": accuracy_runs,
        "past_differences": PAST_DIFFERENCES,
        "same_config_mcnemar": main["same_config_pairs"],
        "decomposition_P_rrf_V2": decomposition(P_RUNS["rrf"], C_STAR_RUNS, qids),
        "exposure": {
            "P_rrf": exposure(P_RUNS["rrf"]),
            "P_bm25": exposure(P_RUNS["bm25"]),
            "central_C_star": central_exposure(C_STAR_RUNS[0]),
        },
        "unjudged_asymmetry": asymmetric_unjudged(P_RUNS["rrf"], C_STAR_RUNS),
        "gates": read_gate_files(),
    }
    if LABELS.exists():
        result["truthfulness_score"] = score_section(qids)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e3_fair_central.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "verdict.json").write_text(
        json.dumps(
            {
                "hypothesis": "H-E3",
                "delta": main["delta"],
                "bootstrap_ci95": main["bootstrap_two_stage"]["ci95"],
                "analytic_ci95": main["analytic"]["ci95"],
                "decision": decision,
                "majority_mcnemar": majority,
                "central_rule": selection["chosen"],
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (OUT / "analysis_report.md").write_text(build_report(result), encoding="utf-8")
    print(json.dumps(json.loads((OUT / "verdict.json").read_text("utf-8")), indent=1))


def build_report(result: Mapping[str, Any]) -> str:
    """主の数値・併記・過去の差との並べ方を Markdown にする（解釈は書かない）．"""
    main = result["main_H_E3"]
    lines = [
        "# d0010 E3（Iteration 48）：同じ改良を入れた中央との差（H3）",
        "",
        f"- C* = {result['chosen_central_rule']}（dev の選択．`dev_selection.json`）",
        f"- 問の数（P-rrf V2・C* の全ての実行で成功し判定の付いた問）：{result['n_questions_main']}",
        f"- Δ = 平均 acc(P-rrf の V2) − 平均 acc(C*)：{fmt(main['delta'])}",
        f"- 区間 1（2 段の bootstrap）：{[round(v, 4) for v in main['bootstrap_two_stage']['ci95']]}",
        f"- 区間 2（分散の分解）：{[round(v, 4) for v in main['analytic']['ci95']]}",
        f"- 判定（δ = 0.02）：{json.dumps(result['decision'], ensure_ascii=False)}",
        f"- 3 回の多数決の McNemar：{json.dumps(result['majority_mcnemar'])}",
        "",
        "## 実行ごとの正答率",
        "",
        f"```\n{json.dumps(result['accuracy_by_run_all_arms'], indent=1)}\n```",
        "",
        "## 併記",
        "",
        f"```\n{json.dumps(result['descriptive'], indent=1, ensure_ascii=False)}\n```",
        "",
        f"- 過去の差：{json.dumps(result['past_differences'])}",
        "",
        "## 分解（P-rrf の V2．E2 の定義）",
        "",
        f"```\n{json.dumps(result['decomposition_P_rrf_V2'], indent=1)}\n```",
        "",
        "## 露出・得点・判定不能の非対称・ゲート",
        "",
        f"```\n{json.dumps({k: result.get(k) for k in ('exposure', 'truthfulness_score', 'unjudged_asymmetry', 'gates')}, indent=1, ensure_ascii=False)}\n```",
        "",
        "## dev の 4 規則",
        "",
        f"```\n{json.dumps(result['dev_selection'], indent=1, ensure_ascii=False)}\n```",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """段階（derive・report）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["derive", "report"])
    args = parser.parse_args()
    if args.stage == "derive":
        print(json.dumps(derive()))
    else:
        report()


if __name__ == "__main__":
    main()
