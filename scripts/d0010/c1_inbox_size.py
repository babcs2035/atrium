"""d0010 C1 の値 inbox_size（Iteration 59）：受信箱のメール数の 4 分位ごとに，正答率・持ち主の特定・露出を再集計する（記述．判定は置かない）．

実機・GPU は使わない（既存の results の再集計．運用ルール 13）．事前登録は journal の Iteration 59，設計の自動判断は backlog B172．

使い方（リポジトリの直下．CPU のみ）:
    uv run python scripts/d0010/c1_inbox_size.py quartiles   # 受信箱 → n_docs・群を inbox_quartiles.json へ書くだけ（結果を読まない）
    uv run python scripts/d0010/c1_inbox_size.py aggregate   # ゲートを確かめて c1_inbox_size.json・analysis_report.md を書く
出力は results/d0010_c1_inbox_size/ の下だけ．既存の run は書き換えない．
`quartiles` の出力は `aggregate` の結果を開く前に commit する（4 分位の境界を結果の前に固定するため）．

部品は既存のものを使う：`e3_verdict`（P_RUNS・C_STAR_RUNS・derived_dir・decomposition・interval_vs・majority_mcnemar），
`atrium.rerun_variance`（build_matrices・read_outcomes），`atrium.multi_requester_eval`（candidate_doc_ids・inbox_of_doc_id・exposure），
`e1_surname_split`（H の組・差の差の百分位ブートストラップ），`e2_decomposition_flows`（区分 (a)(b)(c)）．
群の割り当ては質問の `bank`（持ち主）の受信箱のメール数．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import multi_requester_eval as mre
from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array

sys.path.insert(0, str(Path(__file__).parent))
import e1_surname_split as e1  # noqa: E402  H の組・差の差の区間（Iteration 45）
import e2_decomposition_flows as e2  # noqa: E402  区分 (a)(b)(c)（Iteration 46）
import e3_verdict as e3  # noqa: E402  H3 の P・C* の実行と集計の部品（Iteration 48）

RESULTS = Path("results")
OUT = RESULTS / "d0010_c1_inbox_size"
QUARTILES_FILE = OUT / "inbox_quartiles.json"
SIZE_SOURCE = RESULTS / "d0009_a3_p1"
GROUPS = ("Q1", "Q2", "Q3", "Q4")
GROUP_AND_ALL = (*GROUPS, "all")
# 境界（numpy.quantile の線形補間．結果を見る前に固定．半整数なので同点は無い）
QUANTILE_LEVELS = (0.25, 0.5, 0.75)
EXPECTED_BOUNDARIES = (130.5, 240.5, 498.5)
EXPECTED_INBOXES = {"Q1": 38, "Q2": 37, "Q3": 37, "Q4": 38}
EXPECTED_N_INBOXES = 150
EXPECTED_TOTAL_DOCS = 73772
# G-PART：H3 の群の問の数（Q1 は 2,684 から E3 の除外の 1 問を引いた分で 443 か 444）
# H3 の源の行（2,684 行．質問の bank だけで数えた群の大きさ）から，E3 の除外の 1 問がどこか 1 群から抜ける
EXPECTED_H3_SOURCE_SIZES = {"Q1": 444, "Q2": 740, "Q3": 740, "Q4": 760}
EXPECTED_H3_TOTAL = 2683
TOLERANCE = 1e-9
# 解析的な区間で t 分布を正規分布と見なす自由度の上限（これを超える df は浮動小数点の残りで発散する）
DF_NORMAL_LIMIT = 1e6
# G-TOT の基準（journal・E3 の verdict.json）
EXPECTED_H3_DELTA_FILE = e3.OUT / "verdict.json"
EXPECTED_H3_SEGMENTS_RUN1 = {
    "a_owner_out": 159,
    "b_owner_chosen": 2350,
    "c_owner_in_not_chosen": 174,
}
EXPECTED_H3_E_ANY = 0.35901
EXPECTED_H4_ACC_FILE = RESULTS / "d0010_a2_dp_adverts" / "verdict.json"
H4_SOURCE = RESULTS / "d0010_a2_h4_base"
H4_V2 = RESULTS / "d0010_a2_h4_base_V2"
H2_SOURCE = RESULTS / "d0009_b3v_h2"
H2_V2 = RESULTS / "d0009_b3v_h2_V2"

# ── 4 分位の割り当て ─────────────────────────────────────────────────────────


def read_inbox_sizes() -> dict[str, int]:
    """基準の run（d0009_a3_p1）の run_meta.json の sources から，受信箱 → メール数を読む．"""
    meta = json.loads((SIZE_SOURCE / "run_meta.json").read_text(encoding="utf-8"))
    return {str(s["source"]): int(s["n_docs"]) for s in meta["sources"]}


def group_of_size(n_docs: int, boundaries: Sequence[float]) -> str:
    """メール数 n_docs の群（Q1：境界 1 以下，…，Q4：境界 3 より大きい）．境界は半整数で同点が無い．"""
    return GROUPS[sum(int(n_docs > b) for b in boundaries)]


def quartiles_main() -> int:
    """受信箱のメール数の 4 分位の境界と受信箱の割り当てを inbox_quartiles.json へ書く（結果の正誤は読まない）．"""
    sizes = read_inbox_sizes()
    boundaries = [float(np.quantile(list(sizes.values()), q)) for q in QUANTILE_LEVELS]
    if tuple(boundaries) != EXPECTED_BOUNDARIES:
        print(f"boundaries {boundaries} != {EXPECTED_BOUNDARIES}", file=sys.stderr)
        return 2
    inboxes = {
        name: {"n_docs": n, "group": group_of_size(n, boundaries)}
        for name, n in sorted(sizes.items())
    }
    summary = {
        g: {
            "n_inboxes": sum(group_of_size(n, boundaries) == g for n in sizes.values()),
            "n_docs_total": sum(n for n in sizes.values() if group_of_size(n, boundaries) == g),
        }
        for g in GROUPS
    }
    OUT.mkdir(parents=True, exist_ok=True)
    QUARTILES_FILE.write_text(
        json.dumps(
            {
                "source": str(SIZE_SOURCE / "run_meta.json") + " sources[].n_docs",
                "rule": "numpy.quantile 既定（線形補間）．Q1: n <= 130, Q2: 131..240, Q3: 241..498, Q4: n >= 499",
                "boundaries": boundaries,
                "groups": summary,
                "n_inboxes": len(inboxes),
                "total_docs": sum(sizes.values()),
                "inboxes": inboxes,
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"boundaries": boundaries, "groups": summary}, ensure_ascii=False))
    return 0


# ── 集計の部品 ───────────────────────────────────────────────────────────────


def read_rows_by_qid(run_dir: Path) -> dict[str, dict[str, Any]]:
    """run の results.jsonl（失敗した行を含む）を qid → 行にする．"""
    return {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}


def read_correct_by_qid(run_dir: Path) -> tuple[dict[str, bool], dict[str, int]]:
    """run の（qid → 正誤．成功し判定の付いた問だけ，件数）．H4 の V2 の judgements.jsonl は answer_overlap_lcs を持たないので，
    `rerun_variance.read_outcomes`（`merge_judgements` が必ずその欄を読む）は使わず，correct だけを直接読む．
    """
    judged = {
        j["qid"]: j["correct"]
        for j in map(json.loads, (run_dir / "judgements.jsonl").read_text("utf-8").splitlines())
        if j.get("correct") is not None
    }
    rows = read_results(run_dir / "results.jsonl")
    outcomes = {
        r["qid"]: bool(judged[r["qid"]])
        for r in rows
        if r.get("error") is None and r["qid"] in judged
    }
    counts = {
        "rows": len(rows),
        "failed": sum(r.get("error") is not None for r in rows),
        "unjudged": sum(r.get("error") is None and r["qid"] not in judged for r in rows),
    }
    return outcomes, counts


def hit_and_chosen(
    source_dir: Path, derived_dir: Path, qids: Sequence[str]
) -> tuple[F64Array, F64Array]:
    """問ごとの hit@3（持ち主が候補の受信箱に入る）と，選んだ候補が持ち主か（chosen_source == bank）．qids の順．"""
    src = read_rows_by_qid(source_dir)
    der = read_rows_by_qid(derived_dir)
    hit = np.array(
        [
            float(
                src[q]["bank"]
                in ((src[q].get("owner_answer") or {}).get("candidate_sources") or [])
            )
            for q in qids
        ],
        dtype=np.float64,
    )
    chosen = np.array(
        [float(der[q].get("chosen_source") == src[q]["bank"]) for q in qids], dtype=np.float64
    )
    return hit, chosen


def run_stat(per_run: F64Array) -> dict[str, Any]:
    """実行 × 問 の 0/1 行列（またはその部分集合）の，実行ごとの平均と 3 回の平均．空なら None．"""
    if per_run.shape[1] == 0:
        return {"mean": None, "by_run": None}
    by_run = per_run.mean(axis=1)
    return {"mean": float(by_run.mean()), "by_run": [float(v) for v in by_run]}


def interval_vs_checked(y_p: F64Array, y_c: F64Array) -> dict[str, Any]:
    """`e3.interval_vs` に，解析的な区間の自由度の桁あふれの補正を足したもの．

    `rerun_variance.analytic_interval` は σ²_u が厳密に 0 のときは正規分布の分位 Z_975 を使う（df = None）が，群の中で P の 3 回の正答率が
    同じ値で C の側に 1e-32 の浮動小数点の残りがあると，df が 1e57 になり `student_t_quantile` が発散する（Q4 で起きた）．
    df が DF_NORMAL_LIMIT を超えるときは t 分布は正規分布と一致するので，同じ関数の df = None の分岐と同じ Z_975 で区間を作り直し，注記を残す．
    """
    out = e3.interval_vs(y_p, y_c)
    ana = rv.analytic_interval(y_p, y_c)
    if ana["df"] is not None and ana["df"] > DF_NORMAL_LIMIT:
        out["analytic_ci95"] = [
            ana["delta"] - rv.Z_975 * ana["se_total"],
            ana["delta"] + rv.Z_975 * ana["se_total"],
        ]
        out["analytic_note"] = (
            f"df = {ana['df']:.3g} が上限を超えるので t を Z_975 に置き換えた（浮動小数点の残りによる桁あふれの回避）"
        )
    return out


def compare_by_group(
    y_p: F64Array,
    y_c: F64Array,
    qids: Sequence[str],
    group_of_qid: Mapping[str, str],
    hit: F64Array,
    chosen: F64Array,
) -> dict[str, Any]:
    """群ごと（Q1〜Q4・all）の P・C の正答率，差 P − C と 2 段の区間，3 回の多数決の McNemar，hit@3，選んだ候補が持ち主の割合．"""
    labels = np.array([group_of_qid[q] for q in qids])
    out: dict[str, Any] = {}
    for g in GROUP_AND_ALL:
        mask = np.ones(len(qids), dtype=bool) if g == "all" else labels == g
        entry: dict[str, Any] = {"n_questions": int(mask.sum())}
        if mask.any():
            entry["accuracy_p"] = run_stat(y_p[:, mask])
            entry["accuracy_c"] = run_stat(y_c[:, mask])
            entry["vs_central"] = interval_vs_checked(y_p[:, mask], y_c[:, mask])
            entry["majority_mcnemar"] = e3.majority_mcnemar(y_p[:, mask], y_c[:, mask])
            entry["hit_at_3"] = run_stat(hit[:, mask])
            entry["chosen_is_owner"] = run_stat(chosen[:, mask])
        out[g] = entry
    return out


def diff_of_diffs(
    s: F64Array, qids: Sequence[str], group_of_qid: Mapping[str, str]
) -> dict[str, Any]:
    """問ごとの値 s の Q4 − Q1 の差と，E1 と同じ百分位ブートストラップの参考の区間．区間が 0 を含むかを併記する．"""
    labels = np.array([group_of_qid[q] for q in qids])
    result = e1.difference_of_differences(s[labels == "Q4"], s[labels == "Q1"])
    low, high = result["ci95"]
    result["contains_zero"] = bool(low <= 0.0 <= high)
    return result


def exposure_by_group(
    source_dirs: Sequence[Path],
    group_of_inbox: Mapping[str, str],
    n_docs: Mapping[str, int],
) -> dict[str, Any]:
    """群 q の受信箱の文書のうち質問者へ渡った重複なしの割合 E_q，持ち主でない質問で渡った分 E_q^other，受信箱ごとの割合の中央値（実行ごと）．

    質問者へ渡る文書は `candidate_doc_ids`（失敗した行は空．E3 の exposure と同じ）．中央は構成上 E = 1．
    """
    per_run: list[dict[str, Any]] = []
    for run_dir in source_dirs:
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        reached: set[str] = set()
        reached_other: set[str] = set()
        for r in rows:
            docs = mre.candidate_doc_ids(r)
            reached |= docs
            reached_other |= {d for d in docs if mre.inbox_of_doc_id(d) != r["bank"]}
        per_inbox_count: dict[str, int] = {}
        for d in reached:
            per_inbox_count[mre.inbox_of_doc_id(d)] = (
                per_inbox_count.get(mre.inbox_of_doc_id(d), 0) + 1
            )
        entry: dict[str, Any] = {
            "run": run_dir.name,
            "E_any_all": len(reached) / sum(n_docs.values()),
        }
        for g in GROUPS:
            inboxes = [b for b, gg in group_of_inbox.items() if gg == g]
            total = sum(n_docs[b] for b in inboxes)
            entry[g] = {
                "E_q": sum(mre.inbox_of_doc_id(d) in inboxes for d in reached) / total,
                "E_q_other": sum(mre.inbox_of_doc_id(d) in inboxes for d in reached_other) / total,
                "docs_reached": sum(per_inbox_count.get(b, 0) for b in inboxes),
                "per_inbox_share_median": float(
                    np.median([per_inbox_count.get(b, 0) / n_docs[b] for b in inboxes])
                ),
            }
        per_run.append(entry)
    mean = {
        g: {k: float(np.mean([r[g][k] for r in per_run])) for k in per_run[0][g]} for g in GROUPS
    }
    return {
        "definition": "E_q = |{質問者へ渡った重複なしの文書 d : inbox(d) ∈ q}| / Σ n_docs．E_q_other は inbox(d) != 質問の bank の質問で渡った分．"
        "中央は全文書が質問者側の 1 つの索引に集まる前提で E = 1（構成上の値）．",
        "central_E": 1.0,
        "per_run": per_run,
        "mean_over_runs": mean,
    }


def segment_shares(
    source_dir: Path, derived_dir: Path, qids: Sequence[str], correct: Mapping[str, bool]
) -> dict[str, Any]:
    """中央が無い集合（H4・H2）の区分 (a)(b)(c) の問の数と P2P の正答率（E2 の `segment_of` をそのまま使う）．"""
    src = read_rows_by_qid(source_dir)
    der = read_rows_by_qid(derived_dir)
    records = [
        e2.FlowRecord(
            q,
            str(src[q]["bank"]),
            correct[q],
            tuple((src[q].get("owner_answer") or {}).get("candidate_sources") or ()),
            der[q].get("chosen_source"),
        )
        for q in qids
    ]
    out: dict[str, Any] = {}
    for name in e1.SEGMENT_NAMES:
        items = [r for r in records if e2.segment_of(r) == name]
        out[name] = {
            "n": len(items),
            "share": len(items) / len(records),
            "p2p_accuracy": sum(r.correct for r in items) / len(items) if items else None,
        }
    return out


def single_set_by_group(
    source_dir: Path,
    v2_dir: Path,
    group_of_qid: Mapping[str, str],
) -> dict[str, Any]:
    """中央の正誤が無い集合（H4・H2）の P2P の V2（1 回）の群ごとの正答率・hit@3・選んだ候補が持ち主の割合・区分 (a)(b)(c)．"""
    outcomes, counts = read_correct_by_qid(v2_dir)
    qids = sorted(outcomes)
    hit, chosen = hit_and_chosen(source_dir, v2_dir, qids)
    labels = np.array([group_of_qid[q] for q in qids])
    correct = np.array([float(outcomes[q]) for q in qids], dtype=np.float64)
    out: dict[str, Any] = {"run": str(v2_dir), "source": str(source_dir), "counts": counts}
    for g in GROUP_AND_ALL:
        mask = np.ones(len(qids), dtype=bool) if g == "all" else labels == g
        group_qids = [q for q, m in zip(qids, mask, strict=True) if m]
        out[g] = {
            "n_questions": int(mask.sum()),
            "accuracy": float(correct[mask].mean()) if mask.any() else None,
            "hit_at_3": float(hit[mask].mean()) if mask.any() else None,
            "chosen_is_owner": float(chosen[mask].mean()) if mask.any() else None,
            "segments": segment_shares(source_dir, v2_dir, group_qids, outcomes)
            if mask.any()
            else None,
        }
    return out


# ── ゲート ───────────────────────────────────────────────────────────────────


def check_size_gate(run_dirs: Sequence[Path], quartiles: Mapping[str, Any]) -> dict[str, Any]:
    """G-SIZE：run_meta.json がある全ての run の sources の (source, n_docs) が基準と一致し，150 受信箱・73,772 通・群の受信箱の数が 38・37・37・38．"""
    base = sorted(read_inbox_sizes().items())
    checked: dict[str, bool] = {}
    no_sources: list[str] = []
    for d in run_dirs:
        meta = d / "run_meta.json"
        if meta.exists():
            sources = json.loads(meta.read_text(encoding="utf-8"))["sources"]
            if not sources:
                # 中央（central_local）の run は受信箱ごとの n_docs を持たない（sources が空）．記録のある run だけを確かめる
                no_sources.append(str(d))
                continue
            checked[str(d)] = sorted((str(s["source"]), int(s["n_docs"])) for s in sources) == base
    n_by_group = {g: quartiles["groups"][g]["n_inboxes"] for g in GROUPS}
    ok = (
        all(checked.values())
        and len(base) == EXPECTED_N_INBOXES
        and sum(n for _, n in base) == EXPECTED_TOTAL_DOCS
        and n_by_group == EXPECTED_INBOXES
        and tuple(quartiles["boundaries"]) == EXPECTED_BOUNDARIES
    )
    return {
        "ok": bool(ok),
        "n_runs_with_meta": len(checked),
        "runs_with_meta": checked,
        "runs_with_empty_sources_skipped": no_sources,
        "n_inboxes": len(base),
        "total_docs": sum(n for _, n in base),
        "inboxes_by_group": n_by_group,
    }


def check_part_gate(
    sections: Mapping[str, Mapping[str, Any]], totals: Mapping[str, int]
) -> dict[str, Any]:
    """G-PART：群の問の数の和が全体に等しく，H3 の群が 443/444・740・740・760，群の正答率の問の数の重みの平均が全体と 1e-9 で一致．"""
    checks: dict[str, Any] = {}
    for name, sec in sections.items():
        sizes = {g: sec[g]["n_questions"] for g in GROUPS}
        acc_key = "accuracy_p" if "accuracy_p" in sec["all"] else "accuracy"
        ok = sum(sizes.values()) == totals[name] == sec["all"]["n_questions"]
        weighted = sum(
            sec[g]["n_questions"] * _mean_accuracy(sec[g], acc_key)
            for g in GROUPS
            if sec[g]["n_questions"]
        ) / sum(sizes.values())
        ok = ok and abs(weighted - _mean_accuracy(sec["all"], acc_key)) <= TOLERANCE
        checks[name] = {
            "sizes": sizes,
            "total": totals[name],
            "weighted_accuracy": weighted,
            "ok": bool(ok),
        }
    h3 = checks["H3"]["sizes"]
    checks["H3"]["ok"] = bool(
        checks["H3"]["ok"]
        and all(0 <= EXPECTED_H3_SOURCE_SIZES[g] - h3[g] <= 1 for g in GROUPS)
        and sum(EXPECTED_H3_SOURCE_SIZES.values()) - sum(h3.values()) == 1
        and checks["H3"]["total"] == EXPECTED_H3_TOTAL
    )
    return {"ok": all(c["ok"] for c in checks.values()), "checks": checks}


def _mean_accuracy(entry: Mapping[str, Any], key: str) -> float:
    """群の正答率（3 回の平均．P2P だけの集合では単独の値）．"""
    v = entry[key]
    return float(v["mean"] if isinstance(v, Mapping) else v)


def check_total_gate(report: Mapping[str, Any]) -> dict[str, Any]:
    """G-TOT：全体の値が既存の値（E3・E1・A2）を再現する．"""
    e3_result = json.loads(EXPECTED_H3_DELTA_FILE.read_text(encoding="utf-8"))
    e3_full = json.loads((e3.OUT / "e3_fair_central.json").read_text(encoding="utf-8"))
    a2 = json.loads(EXPECTED_H4_ACC_FILE.read_text(encoding="utf-8"))
    run1 = report["main_H3"]["decomposition_run1"]
    e_any = report["exposure_H3_P_rrf"]["per_run"][0]["E_any_all"]
    checks: dict[str, Any] = {
        "H3_delta": (report["main_H3"]["groups"]["all"]["vs_central"]["delta"], e3_result["delta"]),
        "H_delta": (
            report["descriptive"]["H_R3p_vs_C1RRFCE"]["all"]["vs_central"]["delta"],
            e1.EXPECTED_H_DELTA,
        ),
        "H4_accuracy_V2": (report["descriptive"]["H4_V2"]["all"]["accuracy"], _find_acc_base(a2)),
        "H3_E_any_run1_vs_file": (
            e_any,
            e3_full["exposure"]["P_rrf"]["runs"][e3.P_RUNS["rrf"][0].name]["E_any_requester"],
        ),
    }
    out = {
        k: {"grouped": a, "expected": b, "abs_diff": abs(a - b), "ok": abs(a - b) <= TOLERANCE}
        for k, (a, b) in checks.items()
    }
    out["H3_E_any_run1_vs_journal_0.35901"] = {
        "grouped": e_any,
        "expected": EXPECTED_H3_E_ANY,
        "abs_diff": abs(e_any - EXPECTED_H3_E_ANY),
        "ok": abs(e_any - EXPECTED_H3_E_ANY) < 5e-6,
    }
    segs = {k: v["n"] for k, v in run1.items() if k in EXPECTED_H3_SEGMENTS_RUN1}
    out["H3_decomposition_run1_counts"] = {
        "grouped": segs,
        "expected": EXPECTED_H3_SEGMENTS_RUN1,
        "ok": segs == EXPECTED_H3_SEGMENTS_RUN1,
    }
    return {"ok": all(v["ok"] for v in out.values()), "checks": out}


def _find_acc_base(verdict: Mapping[str, Any]) -> float:
    """A2 の verdict.json の入れ子から acc_base（H4 の基準の腕の正答率）を探す（無ければ KeyError）．"""
    stack: list[Any] = [verdict]
    while stack:
        node = stack.pop()
        if isinstance(node, Mapping):
            if "acc_base" in node:
                return float(node["acc_base"])
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    raise KeyError("acc_base")


# ── 集計 ─────────────────────────────────────────────────────────────────────


def build_arm_vectors(
    sources: Sequence[Path], derived: Sequence[Path], qids: Sequence[str]
) -> tuple[F64Array, F64Array]:
    """P の複数回の実行の hit@3 と選んだ候補が持ち主か（実行 × 問）．"""
    hits, chosens = zip(
        *(hit_and_chosen(s, d, qids) for s, d in zip(sources, derived, strict=True)), strict=True
    )
    return np.stack(hits), np.stack(chosens)


def decomposition_by_group(
    source_dirs: Sequence[Path],
    qids: Sequence[str],
    y_c: F64Array,
    group_of_qid: Mapping[str, str],
) -> dict[str, dict[str, Any]]:
    """P の V2 の各回の流れに依らない分解 (a)(b)(c) を群ごとに出す（E3 の `decomposition` と同じ記録・同じ `e2.decompose`）．

    `e3.decomposition` は問ごとに C* の run を読み直すので群ごとに呼ぶと遅い（5 群で約 14 分）．中央は C* の 3 回の平均の正誤
    （`y_c` の列平均．E3 と同じ定義）を 1 度だけ作って `e2.decompose` を群ごとに呼ぶ．
    """
    central = {q: float(y_c[:, i].mean()) for i, q in enumerate(qids)}
    per_run_records: list[list[e2.FlowRecord]] = []
    for run_dir in source_dirs:
        rows = read_rows_by_qid(run_dir)
        derived_dir = e3.derived_dir(run_dir, "V2")
        outcomes, _ = rv.read_outcomes(derived_dir)
        derived = read_rows_by_qid(derived_dir)
        per_run_records.append(
            [
                e2.FlowRecord(
                    q,
                    str(rows[q]["bank"]),
                    bool(outcomes[q]),
                    tuple(rows[q]["owner_answer"]["candidate_sources"]),
                    derived[q]["chosen_source"],
                )
                for q in qids
            ]
        )
    out: dict[str, dict[str, Any]] = {}
    for g in GROUP_AND_ALL:
        per_run = [
            e2.decompose([r for r in records if g == "all" or group_of_qid[r.qid] == g], central)
            for records in per_run_records
        ]
        out[g] = {"per_run": per_run}
    return out


def aggregate_main() -> int:
    """ゲートを確かめて，H3（主）・H3 の P-bm25・H4・H・H2 の群ごとの値を c1_inbox_size.json・analysis_report.md に書く（終了コード）．"""
    quartiles = json.loads(QUARTILES_FILE.read_text(encoding="utf-8"))
    group_of_inbox = {b: v["group"] for b, v in quartiles["inboxes"].items()}
    n_docs = {b: int(v["n_docs"]) for b, v in quartiles["inboxes"].items()}

    p_rrf_src, p_rrf_v2 = e3.P_RUNS["rrf"], [e3.derived_dir(d, "V2") for d in e3.P_RUNS["rrf"]]
    p_bm25_src, p_bm25_v2 = e3.P_RUNS["bm25"], [e3.derived_dir(d, "V2") for d in e3.P_RUNS["bm25"]]

    # 質問 → 持ち主の群（全ての使う run の bank を同じ表から引く）
    bank_of: dict[str, str] = {}
    for d in (*p_rrf_src, *p_bm25_src, *e1.H_P2P_SOURCES, H4_SOURCE, H2_SOURCE):
        for q, r in read_rows_by_qid(d).items():
            if bank_of.setdefault(q, str(r["bank"])) != str(r["bank"]):
                raise ValueError(f"bank of {q} differs between runs")
    group_of_qid = {q: group_of_inbox[b] for q, b in bank_of.items()}

    # 主：H3（P-rrf の V2 3 回 対 C* 3 回．E3 と同じ 2,683 問）
    qids, y, _ = rv.build_matrices({"P": p_rrf_v2, "C": e3.C_STAR_RUNS})
    hit, chosen = build_arm_vectors(p_rrf_src, p_rrf_v2, qids)
    main_groups = compare_by_group(y["P"], y["C"], qids, group_of_qid, hit, chosen)
    decomposition = decomposition_by_group(p_rrf_src, qids, y["C"], group_of_qid)
    s_acc = y["P"].mean(axis=0) - y["C"].mean(axis=0)
    main = {
        "n_questions": len(qids),
        "groups": main_groups,
        "decomposition_by_group": {
            g: {
                "per_run": d["per_run"],
                "mean_over_runs": {
                    k: {
                        kk: float(np.mean([r[k][kk] for r in d["per_run"]]))
                        for kk in d["per_run"][0][k]
                    }
                    for k in (*e1.SEGMENT_NAMES, "total")
                },
            }
            for g, d in decomposition.items()
        },
        "decomposition_run1": decomposition["all"]["per_run"][0],
        "diff_of_diffs_Q4_minus_Q1": {
            "accuracy_P_minus_Cstar": diff_of_diffs(s_acc, qids, group_of_qid),
            "hit_at_3": diff_of_diffs(hit.mean(axis=0), qids, group_of_qid),
        },
        "inbox_table": inbox_table(qids, bank_of, s_acc, hit.mean(axis=0), n_docs, group_of_inbox),
    }

    # 併記：H3 の P-bm25 V2 − C*
    qids_b, y_b, _ = rv.build_matrices({"P": p_bm25_v2, "C": e3.C_STAR_RUNS})
    hit_b, chosen_b = build_arm_vectors(p_bm25_src, p_bm25_v2, qids_b)
    h3_bm25 = compare_by_group(y_b["P"], y_b["C"], qids_b, group_of_qid, hit_b, chosen_b)

    # 併記：H（P の R3′ 3 回 対 C1-RRF-CE 3 回．V2 は p1 だけ）
    qids_h, y_h, _ = rv.build_matrices({"P": e1.H_P2P_DERIVED, "C": e1.H_CENTRAL})
    hit_h, chosen_h = build_arm_vectors(e1.H_P2P_SOURCES, e1.H_P2P_DERIVED, qids_h)
    h_groups = compare_by_group(y_h["P"], y_h["C"], qids_h, group_of_qid, hit_h, chosen_h)
    v2_h, _ = rv.read_outcomes(e1.H_V2_DERIVED)
    labels_h = np.array([group_of_qid[q] for q in qids_h])
    v2_vec = np.array([float(v2_h[q]) for q in qids_h])
    for g in GROUP_AND_ALL:
        mask = np.ones(len(qids_h), dtype=bool) if g == "all" else labels_h == g
        if mask.any():
            h_groups[g]["v2_p1_reference"] = {
                "accuracy": float(v2_vec[mask].mean()),
                "difference_vs_central": float(v2_vec[mask].mean() - y_h["C"][:, mask].mean()),
                "n_p2p_runs": 1,
            }

    descriptive = {
        "H3_P_bm25_V2_vs_Cstar": {"n_questions": len(qids_b), "groups": h3_bm25},
        "H_R3p_vs_C1RRFCE": h_groups
        | {"note": "d0009 の設計と判定に使った集合の記述（判定に使わない）"},
        "H4_V2": single_set_by_group(H4_SOURCE, H4_V2, group_of_qid)
        | {"note": "中央との差は無い（P2P の V2 の 1 回の再生）"},
        "H2_V2": single_set_by_group(H2_SOURCE, H2_V2, group_of_qid)
        | {"note": "d0009 の設計と判定に使った集合の記述（P2P の V2 だけ．中央は無い）"},
    }
    exposure = exposure_by_group(p_rrf_src, group_of_inbox, n_docs)

    report: dict[str, Any] = {
        "iteration": 59,
        "quartiles": {k: quartiles[k] for k in ("rule", "boundaries", "groups")},
        "main_H3": main,
        "descriptive": descriptive,
        "exposure_H3_P_rrf": exposure,
    }
    sections: dict[str, Mapping[str, Any]] = {
        "H3": main_groups,
        "H3_P_bm25": h3_bm25,
        "H": h_groups,
        "H4": descriptive["H4_V2"],
        "H2": descriptive["H2_V2"],
    }
    totals = {
        "H3": len(qids),
        "H3_P_bm25": len(qids_b),
        "H": len(qids_h),
        "H4": len(read_correct_by_qid(H4_V2)[0]),
        "H2": len(read_correct_by_qid(H2_V2)[0]),
    }
    run_dirs = [
        *p_rrf_src,
        *p_bm25_src,
        *e3.C_STAR_RUNS,
        *e1.H_P2P_SOURCES,
        *e1.H_CENTRAL,
        H4_SOURCE,
        H2_SOURCE,
    ]
    report["gates"] = {
        "G-SIZE": check_size_gate(run_dirs, quartiles),
        "G-PART": check_part_gate(sections, totals),
        "G-TOT": check_total_gate(report),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "c1_inbox_size.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (OUT / "analysis_report.md").write_text(render_report(report), encoding="utf-8")
    passed = all(g["ok"] for g in report["gates"].values())
    print(json.dumps({k: v["ok"] for k, v in report["gates"].items()}))
    return 0 if passed else 2


def inbox_table(
    qids: Sequence[str],
    bank_of: Mapping[str, str],
    s_acc: F64Array,
    s_hit: F64Array,
    n_docs: Mapping[str, int],
    group_of_inbox: Mapping[str, str],
) -> list[dict[str, Any]]:
    """H3 の受信箱ごとの（n_docs，群，問の数，P − C* の差，hit@3）．n_docs の昇順．"""
    banks = np.array([bank_of[q] for q in qids])
    rows = []
    for b in sorted(set(banks), key=lambda x: (n_docs[x], x)):
        m = banks == b
        rows.append(
            {
                "inbox": b,
                "n_docs": n_docs[b],
                "group": group_of_inbox[b],
                "n_questions": int(m.sum()),
                "delta_p_minus_cstar": float(s_acc[m].mean()),
                "hit_at_3": float(s_hit[m].mean()),
            }
        )
    return rows


# ── 報告書 ───────────────────────────────────────────────────────────────────


def fmt(v: float | None, digits: int = 4, signed: bool = False) -> str:
    """数値を桁数をそろえて文字列にする（None は —）．"""
    if v is None:
        return "—"
    return f"{v:+.{digits}f}" if signed else f"{v:.{digits}f}"


def fmt_ci(ci: Sequence[float] | None) -> str:
    """区間を [下端, 上端] にする．"""
    return "—" if ci is None else f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def comparison_table(groups: Mapping[str, Any]) -> list[str]:
    """群ごとの P − 中央の比較の表（Markdown の行）．"""
    lines = [
        "| 群 | 問 | 正答率 P | 正答率 中央 | 差 P−中央 | 区間 1（2 段） | 区間 2（解析的） | 多数決 b/c・p | hit@3 | 選んだ候補が持ち主 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in GROUP_AND_ALL:
        e = groups[g]
        if not e["n_questions"]:
            lines.append(f"| {g} | 0 | — | — | — | — | — | — | — | — |")
            continue
        v, m = e["vs_central"], e["majority_mcnemar"]
        lines.append(
            f"| {g} | {e['n_questions']} | {fmt(e['accuracy_p']['mean'])} | {fmt(e['accuracy_c']['mean'])} | "
            f"{fmt(v['delta'], signed=True)} | {fmt_ci(v['bootstrap_two_stage_ci95'])} | {fmt_ci(v['analytic_ci95'])} | "
            f"{m['b_only_p']}/{m['c_only_central']}・{fmt(m['p'], 3)} | {fmt(e['hit_at_3']['mean'])} | "
            f"{fmt(e['chosen_is_owner']['mean'])} |"
        )
    return lines


def render_report(report: Mapping[str, Any]) -> str:
    """c1_inbox_size.json の数値を Markdown にする（解釈は書かない．記述の表と限界だけ）．"""
    main, desc, expo = report["main_H3"], report["descriptive"], report["exposure_H3_P_rrf"]
    b = report["quartiles"]["boundaries"]
    lines = [
        "# d0010 C1 inbox_size（Iteration 59）：受信箱のメール数の 4 分位ごとの記述",
        "",
        f"- 4 分位の境界（受信箱を 1 つずつ数えた n_docs の線形補間）：{b}．群の受信箱の数・通数：{json.dumps(report['quartiles']['groups'])}",
        "- 判定は置かない（記述）．主の集合は H3（P-rrf の V2 3 回 対 C* 3 回）．",
        f"- ゲート：{json.dumps({k: v['ok'] for k, v in report['gates'].items()})}",
        "",
        f"## 主（H3．{main['n_questions']} 問）：P-rrf V2 − C*",
        "",
        *comparison_table(main["groups"]),
        "",
        "### 分解 (a)(b)(c)（3 回の平均．割合・P2P の正答率・中央の正答率・差への寄与）",
        "",
        "| 群 | (a) 候補の外 n・割合 | (b) 選んだ n・割合 | (c) 候補にあるが選ばない n・割合 | (a) 寄与 | (b) 寄与 | (c) 寄与 | 合計の差 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for g in GROUP_AND_ALL:
        d = main["decomposition_by_group"][g]["mean_over_runs"]
        cells = [f"{d[s]['n']:.1f}・{fmt(d[s]['share'], 3)}" for s in e1.SEGMENT_NAMES]
        contrib = [fmt(d[s]["contribution_to_diff"], signed=True) for s in e1.SEGMENT_NAMES]
        lines.append(
            f"| {g} | {' | '.join(cells)} | {' | '.join(contrib)} | {fmt(d['total']['difference'], signed=True)} |"
        )
    lines += [
        "",
        "### 群の間の違い（Q4 − Q1．参考の区間．判定に使わない）",
        "",
        "| 量 | Q4 − Q1 | 区間 | 0 を含むか |",
        "|---|---|---|---|",
    ]
    for name, v in main["diff_of_diffs_Q4_minus_Q1"].items():
        lines.append(
            f"| {name} | {fmt(v['difference'], signed=True)} | {fmt_ci(v['ci95'])} | {v['contains_zero']} |"
        )
    lines += [
        "",
        "### 露出（P-rrf．3 回の平均．中央は構成上 E = 1）",
        "",
        "| 群 | E_q | E_q^other | 質問者へ渡った文書の数 | 受信箱ごとの割合の中央値 |",
        "|---|---|---|---|---|",
    ]
    for g in GROUPS:
        m = expo["mean_over_runs"][g]
        lines.append(
            f"| {g} | {fmt(m['E_q'])} | {fmt(m['E_q_other'])} | {m['docs_reached']:.1f} | {fmt(m['per_inbox_share_median'])} |"
        )
    lines += [
        "",
        "## 併記：H3 の P-bm25 V2 − C*",
        "",
        *comparison_table(desc["H3_P_bm25_V2_vs_Cstar"]["groups"]),
        "",
    ]
    lines += [
        "## 併記：H（d0009 の設計と判定に使った集合の記述．P の R3′ 3 回 対 C1-RRF-CE 3 回）",
        "",
        *comparison_table({g: desc["H_R3p_vs_C1RRFCE"][g] for g in GROUP_AND_ALL}),
        "",
    ]
    for key, title in (
        ("H4_V2", "H4（中央との差は無い．P2P の V2 の 1 回の再生）"),
        ("H2_V2", "H2（d0009 の設計と判定に使った集合の記述．P2P の V2 だけ）"),
    ):
        lines += [
            f"## 併記：{title}",
            "",
            "| 群 | 問 | 正答率 | hit@3 | 選んだ候補が持ち主 | (a) | (b) | (c) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for g in GROUP_AND_ALL:
            e = desc[key][g]
            seg = e["segments"]
            segs = [str(seg[s]["n"]) if seg else "—" for s in e1.SEGMENT_NAMES]
            lines.append(
                f"| {g} | {e['n_questions']} | {fmt(e['accuracy'])} | {fmt(e['hit_at_3'])} | {fmt(e['chosen_is_owner'])} | {' | '.join(segs)} |"
            )
        lines.append("")
    lines += [
        "## 限界",
        "",
        "- H3 の Q1 は質問を 61 番目以降まで持つ受信箱だけ（小さい受信箱の中でも比較的大きいものに偏る）．",
        "- 受信箱の大きさは持ち主の他の性質（役職・メールの種類）と絡む（交絡）．因果は言わない．",
        "- P2P の V2 はオフラインの当てはめ（運用ルール 11）．群の差の区間が 0 を含むことは「違いが無い」ことを意味しない（見込みの検出の幅 約 0.05）．",
        "- 各群の区間が 0 を含むか含まないかの対比で群の違いを言わない（Wang ほか 2007）．差の差の区間だけを見る．",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """サブコマンド（quartiles・aggregate）を実行する（終了コードを返す）．"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["quartiles", "aggregate"])
    args = parser.parse_args()
    return quartiles_main() if args.stage == "quartiles" else aggregate_main()


if __name__ == "__main__":
    sys.exit(main())
