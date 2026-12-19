"""d0009 B3_inbox_context_live（Iteration 43）：H3 の主構成の実機の 2 腕（rrf・bm25）の G-CTX・G-S・G3，H-ICL（V2 の正答率の差）・守り・併記の集計と判定．

使い方（リポジトリの直下．両腕の実機・`b3icl_post.sh` の ce・judge・verify の後．GPU は使わない）:
    uv run python scripts/d0009/b3icl_verdict.py gctx <run_dir> <rrf|bm25> [--split holdout3|dev]   # G-CTX だけ（smoke の dev でも使う）
    uv run python scripts/d0009/b3icl_verdict.py derive      # 両腕の V2・R3′ が選んだ最終回答の派生の実行（results/d0009_b3icl_h3_{rrf,bm25}_{V2,R3p}）
    # （wafl500〜509 の判定モデルで）bash scripts/d0009/b3icl_post.sh abstain
    uv run python scripts/d0009/b3icl_verdict.py report      # results/d0009_b3_inbox_context_live/{inbox_context_live.json,verdict.json,analysis_report.md}
    # 集計の誤りを直して計算し直すとき（verdict_original は書き換えず verdict_revised に書く．B3IC_PLAN_DIR は b3icl_post.sh と同じ値にする）
    B3IC_PLAN_DIR=results/d0009_b3icl_plan uv run python scripts/d0009/b3icl_verdict.py report --revised-reason "<理由>"
判定の関数・統計は `b3ic_verdict.py`（Iteration 41・42）と `atrium.answer_select_eval`・`atrium.verdict`・`atrium.fabrication_eval` の既存の実装を使い回す．
b3ic_verdict.py の腕の名前（base・new）は，base = rrf・new = bm25 に読み替える（Δ = acc(bm25) − acc(rrf)）．
- 主（H-ICL）：両腕とも失敗の無い問の V2 の正答率の差・対応ありの bootstrap 95% 区間（10,000 回・種 43）・McNemar の b : c と正確検定の p．
  下端 > 0 なら「改善」，上端 < 0 なら「悪化」，それ以外は「決まらない」．分散の分解の区間（σ²_u,P を両側に 1 倍．区間の作り方 2）を併記する．
- 守り：作り話の割合の増分（bm25 − rrf）≤ +0.005．
- ゲート：G-T（`mise run check`．この script の外）・G-Q（`b3icl_questions.py`）・G-CTX・G-S・G3．
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import inbox_context_eval as ice
from atrium import multi_requester_eval as mre
from atrium.analysis import read_results
from atrium.config import load_config
from atrium.data_enronqa import read_gold
from atrium.fabrication_eval import COLUMNS, build_central_table
from atrium.judge import question_texts
from atrium.paths import dataset_paths
from atrium.select_eval import QuestionOutcome
from atrium.verdict import (
    BOOTSTRAP_SAMPLES,
    paired_bootstrap_ci,
    write_verdict,
)

ARM_PREFIX = os.environ.get("B3ICL_PREFIX", "results/d0009_b3icl_h3_")
OUT = Path(os.environ.get("B3ICL_OUT", "results/d0009_b3_inbox_context_live"))
BOOTSTRAP_SEED = 43


def _load_b3ic_verdict() -> ModuleType:
    """b3ic_verdict.py をこの script 専用の別のモジュールとして読み込む（腕の名前などを差し替えても，他から読む b3ic_verdict を変えないため）．"""
    path = Path(__file__).resolve().parent / "b3ic_verdict.py"
    spec = importlib.util.spec_from_file_location("b3ic_verdict_h3", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass の型の解決のために sys.modules へ登録する
    sys.modules["b3ic_verdict_h3"] = module
    spec.loader.exec_module(module)
    return module


B = _load_b3ic_verdict()
# base = rrf 腕，new = bm25 腕（b3ic_verdict の関数をそのまま使うための読み替え）
ARM_OF = {"base": "rrf", "new": "bm25"}
ARMS = ("rrf", "bm25")
CTX_MIN_AGREEMENT = 0.98
CTX_TOP_SCORE_TOL = 1e-4
SAME_CANDIDATES_MIN = 0.99
FUSED_TIE_TOL = 1e-4
FAILURE_MAX_SHARE = 0.01
N_CANDIDATES = 3
# 設計に使った集合の Δ（V2．Iteration 42 の Q と，その H だけ．比の記述用）
DELTA_Q = 0.0337
DELTA_H = 0.0241
HOURS_SAMPLE_S = 15
TEMP_THROTTLE_C = 83
# 熱の記録の列（thermal.csv．b3icl_monitor.sh）
THERMAL_COLUMNS = ("ts", "host", "temp_c", "util_pct", "mem_mib", "sw_thermal", "hw_slowdown")


def _arm_dir(arm: str) -> Path:
    """腕（base・new は rrf・bm25 に読み替える）の実機の実行のディレクトリ．"""
    return Path(f"{ARM_PREFIX}{ARM_OF.get(arm, arm)}")


def _derived_dir(arm: str, rule: str) -> Path:
    """腕の，規則 rule が選んだ最終回答の派生の実行の置き場所．"""
    return Path(f"{ARM_PREFIX}{ARM_OF.get(arm, arm)}_{rule}")


# b3ic_verdict の判定の関数は，これらのモジュールの値を呼び出しの時に読む（環境変数は使わずに差し替える）
B.arm_dir = _arm_dir
B.derived_dir = _derived_dir
B.OUT = OUT
B.BOOTSTRAP_SEED = BOOTSTRAP_SEED


# ── G-CTX（オフラインの文脈との一致） ─────────────────────────────────────────


def question_inputs(split: str) -> tuple[dict[str, str], dict[str, Any]]:
    """質問 ID → 質問文と，質問 ID → クエリ埋め込み（分割の質問のファイルと queries/ から）．"""
    cfg = load_config()
    paths = dataset_paths(Path("artifacts"), "enronqa")
    encoder = cfg.data.require_enronqa().encoder
    if split == "dev":
        ids_path, emb_path = paths.query_ids, paths.query_embeddings(encoder)
    else:
        ids_path, emb_path = (
            paths.split_query_ids(split),
            paths.split_query_embeddings(split, encoder),
        )
    ids: list[str] = json.loads(ids_path.read_text(encoding="utf-8"))
    matrix = np.load(emb_path, mmap_mode="r")
    row_of = {q: i for i, q in enumerate(ids)}
    texts = question_texts(paths)
    embeddings = {q: np.asarray(matrix[row_of[q]], dtype=np.float32) for q in texts if q in row_of}
    return texts, embeddings


def context_gate(
    run_dir: Path,
    arm: str,
    split: str,
    views: Mapping[str, ice.InboxView] | None = None,
) -> dict[str, Any]:
    """G-CTX：実機の全候補の context_doc_ids（順を含む）が，同じ受信箱・質問のオフラインの計算（rrf 腕は rrf_context，bm25 腕は bm25_context）と一致する割合と，
    bm25 腕の top_score が先頭の文書の内積と |差| ≤ 1e-4 であること．"""
    cfg = load_config()
    paths = dataset_paths(Path("artifacts"), "enronqa")
    k = cfg.data.require_enronqa().k_context
    views = views if views is not None else ice.load_inbox_views(cfg, paths)
    texts, embeddings = question_inputs(split)
    pick = ice.rrf_context if arm == "rrf" else ice.bm25_context
    n = same = same_set = 0
    top_diffs: list[float] = []
    mismatched: list[str] = []
    for row in read_results(run_dir / "results.jsonl"):
        if row.get("error") is not None:
            continue
        for index, c in enumerate((row.get("owner_answer") or {}).get("candidates") or []):
            view = views[str(c["source"])]
            r = ice.retrieve(
                view, embeddings[row["qid"]], texts[row["qid"]], cfg.retrieval.fusion_depth
            )
            mine = [view.paths[i] for i in pick(r, k)]
            saved = list(c["context_doc_ids"])
            n += 1
            same += mine == saved
            same_set += set(mine) == set(saved)
            if c.get("top_score") is not None and saved:
                top_diffs.append(abs(float(r.dense[view.row_of[saved[0]]]) - float(c["top_score"])))
            if mine != saved and len(mismatched) < 20:
                mismatched.append(f"{row['qid']}#{index}")
    agreement = same / n if n else 0.0
    top_ok = bool(top_diffs) and max(top_diffs) <= CTX_TOP_SCORE_TOL
    return {
        "arm": arm,
        "split": split,
        "n_candidates": n,
        "n_identical_order": same,
        "n_identical_set": same_set,
        "agreement": agreement,
        "threshold": CTX_MIN_AGREEMENT,
        "top_score_abs_diff_max": max(top_diffs) if top_diffs else None,
        "top_score_tolerance": CTX_TOP_SCORE_TOL,
        "passed": agreement >= CTX_MIN_AGREEMENT - 1e-12 and (arm == "rrf" or top_ok),
        "mismatched_examples": mismatched,
    }


# ── G-S・G3 ──────────────────────────────────────────────────────────────────


def candidate_sources(row: Mapping[str, Any]) -> set[str]:
    """1 問の候補の受信箱の集合．"""
    return {str(c["source"]) for c in (row.get("owner_answer") or {}).get("candidates") or []}


def is_failed(row: Mapping[str, Any]) -> bool:
    """失敗の問：error があるか，候補が N_CANDIDATES 個揃わない．"""
    return row.get("error") is not None or len(candidate_sources(row)) != N_CANDIDATES


def same_candidate_gate(
    rows: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> dict[str, Any]:
    """G-S：両腕の候補の受信箱の集合が一致する問の割合（融合得点の差 ≤ 1e-4 の同点は一致とみなす）．両腕に行がある問が分母．"""
    qids = sorted(set(rows["rrf"]) & set(rows["bm25"]))
    n_same = n_tie = 0
    differing: list[str] = []
    for qid in qids:
        a, b = rows["rrf"][qid], rows["bm25"][qid]
        if candidate_sources(a) == candidate_sources(b):
            n_same += 1
            continue
        fused_a = sorted(float(v["fused"]) for v in (a.get("probe_selected_scores") or {}).values())
        fused_b = sorted(float(v["fused"]) for v in (b.get("probe_selected_scores") or {}).values())
        if (
            fused_a
            and len(fused_a) == len(fused_b)
            and all(abs(x - y) <= FUSED_TIE_TOL for x, y in zip(fused_a, fused_b, strict=True))
        ):
            n_tie += 1
        elif len(differing) < 20:
            differing.append(qid)
    share = (n_same + n_tie) / len(qids)
    return {
        "n_questions": len(qids),
        "n_identical_sets": n_same,
        "n_tie_equivalent": n_tie,
        "share": share,
        "threshold": SAME_CANDIDATES_MIN,
        "passed": share >= SAME_CANDIDATES_MIN - 1e-12,
        "differing_examples": differing,
    }


def failure_gate(
    rows: Mapping[str, Mapping[str, Mapping[str, Any]]], n_expected: int
) -> dict[str, Any]:
    """G3：流し直しの後の各腕の失敗の問（error か候補が 3 つ揃わない問．結果に無い問も失敗）≤ 1%．"""
    per_arm: dict[str, Any] = {}
    for arm in ARMS:
        failed = [q for q, r in rows[arm].items() if is_failed(r)]
        n_failed = n_expected - (len(rows[arm]) - len(failed))
        per_arm[arm] = {
            "n_rows": len(rows[arm]),
            "n_failed": n_failed,
            "share": n_failed / n_expected,
            "n_error": sum(r.get("error") is not None for r in rows[arm].values()),
        }
    return {
        "n_expected": n_expected,
        "per_arm": per_arm,
        "threshold": FAILURE_MAX_SHARE,
        "passed": all(v["share"] <= FAILURE_MAX_SHARE + 1e-12 for v in per_arm.values()),
    }


# ── 併記 ──────────────────────────────────────────────────────────────────────


def crag_scores(common_qids: Sequence[str]) -> dict[str, Any]:
    """信頼性の得点（CRAG 式：正解 +1・わからない 0・誤答 −1 の平均）．V2 の最終回答の 3 分類（判定モデルの正誤と abstain-judge）から，
    判定できた問を分母に腕ごと・対応ありの差（bootstrap．種 43）を出す．unparsed（棄権の判定が読めない）は 0 点と −1 点の両方を記録する．"""
    labels = OUT / "labels"
    col = {name: i for i, name in enumerate(COLUMNS)}
    tables = {
        arm: build_central_table(_derived_dir(arm, "V2"), labels, common_qids) for arm in ARMS
    }
    valid = {arm: t[:, col["unjudged"]] == 0 for arm, t in tables.items()}
    both = valid["rrf"] & valid["bm25"]
    out: dict[str, Any] = {"n_common_valid": int(both.sum()), "per_arm": {}}
    vectors: dict[str, Any] = {}
    for arm, t in tables.items():
        score = t[:, col["correct"]] - t[:, col["fabricated"]]
        strict = score - t[:, col["unparsed"]]
        vectors[arm] = (score, strict)
        v = valid[arm]
        out["per_arm"][arm] = {
            "n_valid": int(v.sum()),
            "crag": float(score[v].mean()),
            "crag_unparsed_as_wrong": float(strict[v].mean()),
            "correct": float(t[v, col["correct"]].mean()),
            "dont_know": float((t[v, col["dk_lexical"]] + t[v, col["dk_model"]]).mean()),
            "fabricated": float(t[v, col["fabricated"]].mean()),
            "unparsed": float(t[v, col["unparsed"]].mean()),
        }
    for name, i in (("crag", 0), ("crag_unparsed_as_wrong", 1)):
        diff = (vectors["bm25"][i] - vectors["rrf"][i])[both]
        low, high = paired_bootstrap_ci(
            diff.astype(np.float64), BOOTSTRAP_SAMPLES, B.BOOTSTRAP_SEED
        )
        out[f"{name}_delta_bm25_minus_rrf"] = {
            "delta": float(diff.mean()),
            "bootstrap_ci95": [low, high],
        }
    return out


def delegated_and_requester_exposure() -> dict[str, Any]:
    """外に出る重複なしの文書の割合（腕ごと）：質問者へ渡る E_any（`multi_requester_eval.exposure`）と，委託先の GPU の PC へ渡る文書
    （候補が委託した問の，その候補の文脈．受信箱の持ち主から別のホストへ出る）．分母は全 73,772 通．"""
    total = mre.total_docs_of(B.TOTAL_DOCS_RUN)
    out: dict[str, Any] = {"total_docs": total}
    for arm in ARMS:
        rows = [r for r in read_results(_arm_dir(arm) / "results.jsonl") if r.get("error") is None]
        e = mre.exposure(rows, {r["qid"]: "requester" for r in rows}, {}, total)
        delegated: set[str] = set()
        per_question = []
        for r in rows:
            by_source = {
                str(c["source"]): list(c["context_doc_ids"])
                for c in (r.get("owner_answer") or {}).get("candidates") or []
            }
            docs = {
                d
                for na in r.get("node_answers") or []
                if na.get("delegated_to") is not None
                for d in by_source.get(str(na["source"]), [])
            }
            delegated |= docs
            per_question.append(len(mre.candidate_doc_ids(r)))
        out[arm] = {
            "E_any_requester": e["E_any"],
            "docs_to_requester_per_question_median": float(np.median(per_question)),
            "docs_to_delegates_unique": len(delegated),
            "share_to_delegates": len(delegated) / total,
        }
    return out


def inbox_recall(
    rows_by_arm: Mapping[str, Mapping[str, Mapping[str, Any]]], split: str
) -> dict[str, Any]:
    """持ち主の受信箱の中の Recall@5：実機で渡した文脈（腕ごと）と，オフラインの RRF・bm25（持ち主が候補に入った問．両腕の候補が揃う問）．"""
    cfg = load_config()
    paths = dataset_paths(Path("artifacts"), "enronqa")
    k = cfg.data.require_enronqa().k_context
    gold = read_gold(paths)
    views = ice.load_inbox_views(cfg, paths)
    texts, embeddings = question_inputs(split)
    live = {arm: [0, 0] for arm in ARMS}
    offline = {"rrf": 0, "bm25": 0}
    n_offline = 0
    seen: set[str] = set()
    for arm in ARMS:
        for qid, row in rows_by_arm[arm].items():
            if row.get("error") is not None:
                continue
            for c in (row.get("owner_answer") or {}).get("candidates") or []:
                if str(c["source"]) != row["bank"]:
                    continue
                live[arm][0] += gold[qid]["path"] in c["context_doc_ids"]
                live[arm][1] += 1
                if arm == "rrf" and qid not in seen:
                    seen.add(qid)
                    view = views[row["bank"]]
                    r = ice.retrieve(view, embeddings[qid], texts[qid], cfg.retrieval.fusion_depth)
                    for rule, pick in (("rrf", ice.rrf_context), ("bm25", ice.bm25_context)):
                        offline[rule] += gold[qid]["path"] in [view.paths[i] for i in pick(r, k)]
                    n_offline += 1
    return {
        "live": {
            a: {"n_owner_candidates": n, "recall": h / n if n else None}
            for a, (h, n) in live.items()
        },
        "offline_rrf_arm_owner_questions": {
            "n": n_offline,
            "recall_rrf": offline["rrf"] / n_offline,
            "recall_bm25": offline["bm25"] / n_offline,
        },
    }


def timing_summary(rows_by_arm: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """1 問の所要時間（timings.e2e_s）と，ノードの retrieve_s の分布（腕ごと．成功した問）．"""

    def dist(values: Sequence[float]) -> dict[str, float]:
        a = np.asarray(values, dtype=np.float64)
        return {f"p{p}": float(np.percentile(a, p)) for p in (50, 90, 99)} | {
            "mean": float(a.mean())
        }

    out: dict[str, Any] = {}
    for arm in ARMS:
        ok = [r for r in rows_by_arm[arm].values() if r.get("error") is None]
        retrieve = [
            float(na["retrieve_s"])
            for r in ok
            for na in r.get("node_answers") or []
            if na.get("retrieve_s") is not None
        ]
        out[arm] = {
            "e2e_s": dist([float(r["timings"]["e2e_s"]) for r in ok]),
            "node_retrieve_s": dist(retrieve),
        }
    return out


def thermal_summary(arm: str) -> dict[str, Any]:
    """腕の熱の記録（thermal.csv．15 秒おきの標本）：各台の最高温度・SW Thermal Slowdown が Active だった標本の数・83 度以上の標本の数と，開始前の待ちの記録．"""
    run_dir = _arm_dir(arm)
    out: dict[str, Any] = {}
    for name in ("cool_wait.txt", "gpu_wait_result.txt"):
        path = run_dir / name
        out[name] = path.read_text(encoding="utf-8").strip() if path.exists() else None
    csv = run_dir / "thermal.csv"
    if not csv.exists():
        return out | {"hosts": None}
    hosts: dict[str, dict[str, Any]] = {}
    for line in csv.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) != len(THERMAL_COLUMNS) or not parts[2].isdigit():
            continue
        h = hosts.setdefault(
            parts[1], {"max_temp_c": 0, "n_samples": 0, "n_sw_active": 0, "n_ge_83c": 0}
        )
        temp = int(parts[2])
        h["max_temp_c"] = max(h["max_temp_c"], temp)
        h["n_samples"] += 1
        h["n_sw_active"] += parts[5] == "Active"
        h["n_ge_83c"] += temp >= TEMP_THROTTLE_C
    return out | {"sample_interval_s": HOURS_SAMPLE_S, "hosts": hosts}


# ── 集計 ──────────────────────────────────────────────────────────────────────


def align_new_to_base(
    outcomes: Mapping[str, Mapping[str, Sequence[QuestionOutcome]]],
) -> dict[str, dict[str, list[QuestionOutcome]]]:
    """new 腕の結果を，規則ごとに base 腕の V2 の qid の順へ並べ替える（両腕の問の集合が違えば ValueError）．

    両腕の results.jsonl の問の順は一致するとは限らない（中断の後の再開は失敗行の流し直しを末尾に足す）．
    b3ic_verdict の対応ありの集計（paired_accuracy など）は位置で組にするので，集計の前に揃える．
    """
    qids = [o.qid for o in outcomes["base"]["V2"]]
    aligned = {
        arm: {rule: list(seq) for rule, seq in by_rule.items()} for arm, by_rule in outcomes.items()
    }
    for rule, seq in outcomes["new"].items():
        by_qid = {o.qid: o for o in seq}
        if set(by_qid) != set(qids) or len(by_qid) != len(seq):
            raise ValueError(f"{rule}: the two arms have different question sets")
        aligned["new"][rule] = [by_qid[q] for q in qids]
    return aligned


def failure_sensitivity(
    outcomes: Mapping[str, Mapping[str, Sequence[Any]]],
) -> dict[str, Any]:
    """失敗を不正解として数えた全問の V2 の Δ（感度）．"""
    new, base = B.correct_of(outcomes["new"]["V2"]), B.correct_of(outcomes["base"]["V2"])
    return {"n": len(new), "V2": B.paired_accuracy(new, base)}


def build_report() -> dict[str, Any]:
    """集計の全体（inbox_context_live.json）と判定（verdict_original）を作る．"""
    cfg = load_config()
    paths = dataset_paths(Path("artifacts"), "enronqa")
    n_expected = len([q for q in question_texts(paths) if q.startswith("enronqa/holdout3/")])
    rows_by_arm = {
        arm: {r["qid"]: r for r in read_results(_arm_dir(arm) / "results.jsonl")} for arm in ARMS
    }
    views = ice.load_inbox_views(cfg, paths)
    gates = {
        "G-Q": json.loads(Path("results/d0009_b3icl_h3_questions.json").read_text("utf-8"))[
            "G_Q_passed"
        ],
        "G-CTX": {arm: context_gate(_arm_dir(arm), arm, "holdout3", views) for arm in ARMS},
        "G-S": same_candidate_gate(rows_by_arm),
        "G3": failure_gate(rows_by_arm, n_expected),
    }
    passed = {
        "G-Q": gates["G-Q"] is True,
        "G-CTX": all(g["passed"] for g in gates["G-CTX"].values()),
        "G-S": gates["G-S"]["passed"],
        "G3": gates["G3"]["passed"],
    }
    # G-T（mise run check）は commit の前に確かめ済みで，この script の外のゲート
    gate_summary = {
        "passed_by_gate": passed,
        "all_passed": all(passed.values()),
        "G-T": "checked before the runs",
    }
    outcomes = align_new_to_base({arm: B.arm_outcomes(arm) for arm in ("base", "new")})
    qids = [o.qid for o in outcomes["base"]["V2"]]
    failed = {
        q
        for q in qids
        if any(q not in rows_by_arm[a] or is_failed(rows_by_arm[a][q]) for a in ARMS)
    }
    keep = [i for i, q in enumerate(qids) if q not in failed]
    common_qids = [qids[i] for i in keep]
    primary: dict[str, Any] = {}
    for rule in B.RULES:
        new = [outcomes["new"][rule][i].correct for i in keep]
        base = [outcomes["base"][rule][i].correct for i in keep]
        primary[rule] = {
            **B.paired_accuracy(new, base),
            "analytic_ci95_sigma2_u_p_both_sides": ase.paired_report(new, base)["analytic_ci95"],
        }
    h_icl = B.decide_h_ic(primary["V2"]["bootstrap_ci95"])
    fabrication = B.fabrication_report()
    guard_ok = fabrication["increase_within_limit"]
    overall = B.decide_overall(h_icl, guard_ok, gate_summary["all_passed"])
    delta = primary["V2"]["delta"]
    report: dict[str, Any] = {
        "gates": gates,
        "gate_summary": gate_summary,
        "n_questions_expected": n_expected,
        "n_common_success": len(common_qids),
        "n_excluded_failed": len(failed),
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "paired": True},
        "accuracy_common_success": primary,
        "sensitivity_failures_as_incorrect": failure_sensitivity(outcomes),
        "fabrication": fabrication,
        "crag": crag_scores(common_qids),
        "exposure": delegated_and_requester_exposure(),
        **B.segments_and_ceilings(outcomes),
        "completeness": B.completeness(),
        "inbox_recall": inbox_recall(rows_by_arm, "holdout3"),
        "timings": timing_summary(rows_by_arm),
        "thermal": {arm: thermal_summary(arm) for arm in ARMS},
        "design_set_deltas": {
            "Q_V2": DELTA_Q,
            "H_V2": DELTA_H,
            "ratio_to_Q": delta / DELTA_Q,
            "ratio_to_H": delta / DELTA_H,
        },
        "verdict_original": {
            "hypothesis": "H-ICL（候補の受信箱の中の文脈 5 通を RRF から BM25 の上位 5 通に替えると，H3 の V2 の最終回答の正答率が上がる）",
            "h_icl": h_icl,
            "delta_v2_h3": delta,
            "ci95": primary["V2"]["bootstrap_ci95"],
            "guard_fabrication_increase": fabrication["increase_new_minus_base"],
            "guard_within_limit": guard_ok,
            "gates_all_passed": gate_summary["all_passed"],
            "verdict": overall,
        },
    }
    return report


def render_report(report: Mapping[str, Any]) -> str:
    """analysis_report.md の本文（集計値だけ．回答の本文は含めない）．"""
    revised = report.get("verdict_revised")
    v = revised or report["verdict_original"]
    fab = report["fabrication"]
    crag = report["crag"]
    lines = [
        "# d0009 B3_inbox_context_live（Iteration 43）：H3 の実機で受信箱の中の文脈 5 通を RRF → bm25 にしたときの正答率",
        "",
        f"判定：**{v['verdict']}**（H-ICL：{v['h_icl']}，守り：{'満たす' if v['guard_within_limit'] else '満たさない'}，"
        f"ゲート：{'全て通過' if v['gates_all_passed'] else '不通過あり'}）．",
        "",
    ]
    if revised:
        o = report["verdict_original"]
        lines += [
            f"計算し直し（verdict_revised）：{revised['revision_reason']}",
            f"最初の計算（verdict_original）：{o['verdict']}，Δ {o['delta_v2_h3']:+.4f}，"
            f"95% 区間 [{o['ci95'][0]:+.4f}, {o['ci95'][1]:+.4f}]．",
            "",
        ]
    lines += [
        "## ゲート",
        "",
        *(
            f"- {k}：{'通過' if p else '不通過'}"
            for k, p in report["gate_summary"]["passed_by_gate"].items()
        ),
        "",
        f"## 主（H-ICL）：V2 の最終回答の正答率（両腕とも失敗の無い {report['n_common_success']} 問．除いた問 {report['n_excluded_failed']}）",
        "",
        f"| 規則 | n | acc(rrf) | acc(bm25) | Δ | bootstrap 95%（10,000・種 {report['bootstrap']['seed']}） | 分散の分解の 95% | b : c | McNemar p |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for rule, r in report["accuracy_common_success"].items():
        lo, hi = r["bootstrap_ci95"]
        alo, ahi = r["analytic_ci95_sigma2_u_p_both_sides"]
        lines.append(
            f"| {rule} | {r['n']} | {r['acc_base']:.4f} | {r['acc_new']:.4f} | {r['delta']:+.4f} | [{lo:+.4f}, {hi:+.4f}] | "
            f"[{alo:+.4f}, {ahi:+.4f}] | {r['b_only_new']} : {r['c_only_base']} | {r['mcnemar_p']:.4g} |"
        )
    lo, hi = fab["bootstrap_ci95"]
    cr, cs = crag["crag_delta_bm25_minus_rrf"], crag["crag_unparsed_as_wrong_delta_bm25_minus_rrf"]
    lines += [
        "",
        "## 守り：作り話の割合",
        "",
        f"bm25 − rrf の増分 {fab['increase_new_minus_base']:+.4f}（95% 区間 [{lo:+.4f}, {hi:+.4f}]．上限 +{fab['limit']}）→ "
        f"{'満たす' if fab['increase_within_limit'] else '満たさない'}",
        "",
        "## 併記",
        "",
        f"- 信頼性の得点（CRAG 式．正解 +1・わからない 0・誤答 −1）：rrf {crag['per_arm']['rrf']['crag']:+.4f}，bm25 {crag['per_arm']['bm25']['crag']:+.4f}，"
        f"差 {cr['delta']:+.4f}（95% 区間 [{cr['bootstrap_ci95'][0]:+.4f}, {cr['bootstrap_ci95'][1]:+.4f}]）．判定できない棄権を誤答に数えると差 {cs['delta']:+.4f}",
        f"- 外に出る文書（全体に対する割合）：{json.dumps(report['exposure'], ensure_ascii=False)}",
        f"- 持ち主の受信箱の中の Recall@5：{json.dumps(report['inbox_recall'], ensure_ascii=False)}",
        f"- 失敗を不正解として数えた全問の V2 の Δ：{report['sensitivity_failures_as_incorrect']['V2']['delta']:+.4f}"
        f"（n = {report['sensitivity_failures_as_incorrect']['n']}）",
        f"- 設計に使った集合の Δ との比：{json.dumps(report['design_set_deltas'])}",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """段階（gctx・derive・report）を実行する．"""
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="stage", required=True)
    g = sub.add_parser("gctx")
    g.add_argument("run_dir")
    g.add_argument("arm", choices=ARMS)
    g.add_argument("--split", choices=["holdout3", "dev"], default="holdout3")
    sub.add_parser("derive")
    r = sub.add_parser("report")
    # 集計の誤りを直して計算し直したとき（判定の規則と閾値は変えない）．verdict_original は書き換えず，
    # 計算し直した判定を理由付きで verdict_revised に書く
    r.add_argument("--revised-reason")
    args = parser.parse_args()
    if args.stage == "gctx":
        print(json.dumps(context_gate(Path(args.run_dir), args.arm, args.split), indent=1))
        return
    if args.stage == "derive":
        print(json.dumps(B.derive()))
        return
    report = build_report()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.revised_reason:
        previous = json.loads((OUT / "verdict.json").read_text("utf-8"))["verdict_original"]
        report["verdict_revised"] = report.pop("verdict_original") | {
            "revision_reason": args.revised_reason
        }
        report["verdict_original"] = previous
        verdict = write_verdict(OUT, previous, report["verdict_revised"])
    else:
        verdict = write_verdict(OUT, report["verdict_original"])
    (OUT / "inbox_context_live.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "analysis_report.md").write_text(render_report(report), encoding="utf-8")
    print(json.dumps(verdict, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
