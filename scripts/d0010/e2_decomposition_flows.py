"""d0010 E2（Iteration 46）：流れに依らない定義の分解 (a)(b)(c) を，P2P の 7 構成（P4-1・A4・A5・A6・F-7・R3′（H）・V2（Q））で再集計する．

実機・GPU は使わない（既存の results の再集計．運用ルール 13）．判定は置かない（記述）．事前登録は journal の Iteration 46．

使い方（リポジトリの直下．CPU のみ）:
    uv run python scripts/d0010/e2_decomposition_flows.py
定義（問 q，持ち主 o＝行の bank，参照した受信箱の集合 S，根拠の受信箱 g）：
    (a) o ∉ S（失敗した問は S＝空で (a)・不正解），(b) o ∈ S かつ g ＝ o，(c) o ∈ S かつ g ≠ o．
    owner_answer の構成は S＝候補の受信箱・g＝採った候補の受信箱．
    断片返却（P4-1）は S＝selected_sources・g＝top_doc_ids[0] の受信箱（merge=score なので top_doc_ids は得点の降順）．
ゲート G-A6・G-REP・G-ACC・G-SUM・G-QID・G-FR のどれかが不通過なら，集計の出力は書かず gate_failure.json だけを書いて止まる．
出力：results/d0010_e2_decomposition_flows/{e2_decomposition.json, analysis_report.md}．
統計量は既存の実装を使う：`atrium.verdict.paired_bootstrap_ci`（10,000 回・種 12．寄与の区間は
「区分の指示変数 × 質問ごとの差」の平均の区間として同じ関数に渡す．同じ種なので区分の間で復元抽出の質問が揃う）・
`atrium.rerun_variance.build_matrices`・`atrium.select_eval`・`atrium.answer_select_eval`．
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np

from atrium import answer_select_eval as ase
from atrium.analysis import merge_judgements, read_results
from atrium.arrays import F64Array
from atrium.select_eval import (
    CANDIDATE_JUDGEMENTS,
    CE_FEATURES,
    apply_rule,
    read_candidate_judgements,
    read_ce_features,
    row_candidates,
)
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).parent))
import e1_surname_split as e1  # noqa: E402  Iteration 45 の部品（r3p_outcomes・q_arm_outcomes・segments_vs_central）を再利用する

RESULTS = Path("results")
OUT_DIR = RESULTS / "d0010_e2_decomposition_flows"
SEGMENT_NAMES = e1.SEGMENT_NAMES
SEGMENT_LABELS = {
    "a_owner_out": "(a) 持ち主が S に入らない",
    "b_owner_chosen": "(b) 入り根拠が持ち主",
    "c_owner_in_not_chosen": "(c) 入ったが根拠が別",
}
# ゲートの許容誤差
TOLERANCE_REPRO = 1e-9
TOLERANCE_SUM = 1e-12
# 事前登録の既存の値
EXPECTED_ACCURACY = {
    "P4-1": 0.6554421769,
    "A4": 0.7153061224,
    "A5": 0.7493197279,
    "A6": 0.7738095238,
    "F-7": 0.7714285714,
}
EXPECTED_A6_SEGMENTS = {
    "a_owner_out": (201, -0.022108843537414963),
    "b_owner_chosen": (2545, 0.013945578231292577),
    "c_owner_in_not_chosen": (194, -0.015646258503401362),
}
TOP_DOCS = 5  # 質問者へ渡る文書の数（P4-1 の top_doc_ids）
N_SOURCES = 150  # 受信箱の数
R_THRESHOLD = 0.5  # 「(a)+(c) が差の大部分」の目安（事前登録）
# 実行
A6_REPORT = RESULTS / "p0007_a6_live" / "a6_report_vs_c1_rrf_ce.json"
A5_REPORT = RESULTS / "p0007_a5_live" / "a5_report_vs_c1rrf_ce.json"
F7_REPORT = RESULTS / "p0007_f7_live" / "f7_report_vs_c1_rrf_ce.json"
F7_REPORT_SCRIPT = RESULTS / "p0007_f7_live" / "f7_report.py"
E1_GROUPS = RESULTS / "d0010_e1_surname_split" / "e1_groups.json"
P41_DIR = RESULTS / "p0006_p4_hybrid_probe_b1"
A4_DIR = RESULTS / "p0007_a4_p2p_bm25"
A5_DIR = RESULTS / "p0007_a5_test"
A6_DIR = RESULTS / "p0007_a6_test"
F7_DIR = RESULTS / "p0007_f7_test"
CENTRAL_DIR = e1.TEST_CENTRAL

# ── 流れに依らない定義 ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class FlowRecord:
    """1 問の，流れに依らない分解の入力（S は参照した受信箱，basis は根拠の受信箱．失敗した問は S が空・basis が None）．"""

    qid: str
    owner: str
    correct: bool
    sources: tuple[str, ...]
    basis: str | None


def segment_of(rec: FlowRecord) -> str:
    """流れに依らない定義の区分（(a) o ∉ S・(b) o ∈ S かつ g = o・(c) o ∈ S かつ g ≠ o）．"""
    if rec.owner not in rec.sources:
        return "a_owner_out"
    return "b_owner_chosen" if rec.basis == rec.owner else "c_owner_in_not_chosen"


def decompose(records: Sequence[FlowRecord], central: Mapping[str, float]) -> dict[str, Any]:
    """区分 (a)(b)(c) の問の数・割合・P2P と中央の正答率・差への寄与（割合 × 正答率の差．`a6_report.segments` と同じ式）と全体の差・比 R．

    central は質問 ID → 中央の正誤（複数回の平均でもよい）．records の質問は全て central にあること（無ければ KeyError）．
    """
    n = len(records)
    out: dict[str, Any] = {}
    for name in SEGMENT_NAMES:
        items = [r for r in records if segment_of(r) == name]
        p2p = sum(r.correct for r in items) / len(items) if items else 0.0
        cen = sum(central[r.qid] for r in items) / len(items) if items else 0.0
        share = len(items) / n if n else 0.0
        out[name] = {
            "n": len(items),
            "share": share,
            "p2p_accuracy": p2p,
            "central_accuracy": cen,
            "contribution_to_diff": share * (p2p - cen),
        }
    acc_p = sum(r.correct for r in records) / n
    acc_c = sum(central[r.qid] for r in records) / n
    out["total"] = {
        "n": n,
        "p2p_accuracy": acc_p,
        "central_accuracy": acc_c,
        "difference": acc_p - acc_c,
    }
    out["sum_of_contributions"] = sum(out[s]["contribution_to_diff"] for s in SEGMENT_NAMES)
    out["ratio_R"] = ratio_r(out)
    return out


def ratio_r(dec: Mapping[str, Any]) -> float | None:
    """比 R ＝ ((a) の寄与 + (c) の寄与) / 全体の差．全体の差が 0 以上なら None（出さない）．"""
    diff = float(dec["total"]["difference"])
    if diff >= 0:
        return None
    part = (
        dec["a_owner_out"]["contribution_to_diff"]
        + dec["c_owner_in_not_chosen"]["contribution_to_diff"]
    )
    return float(part / diff)


def share_table(records: Sequence[FlowRecord]) -> dict[str, Any]:
    """区分ごとの問の数・割合・正答率（中央の無い集合．Q の全 5,669 問）．`select_eval.segment_table` と同じ形．"""
    n = len(records)
    out: dict[str, Any] = {}
    for name in SEGMENT_NAMES:
        items = [r for r in records if segment_of(r) == name]
        k = sum(r.correct for r in items)
        out[name] = {
            "n": len(items),
            "correct": k,
            "accuracy": k / len(items) if items else 0.0,
            "share": len(items) / n if n else 0.0,
        }
    return out


def source_size_distribution(records: Sequence[FlowRecord]) -> dict[str, int]:
    """S の大きさ（受信箱の数）ごとの問の数．"""
    return {str(k): v for k, v in sorted(Counter(len(r.sources) for r in records).items())}


def contribution_intervals(
    records: Sequence[FlowRecord], central: Mapping[str, float]
) -> dict[str, Any]:
    """寄与・全体の差の，問だけの対応ありブートストラップの 95% 区間（問を復元抽出し，区分の所属も一緒に引き直す）．"""
    diff = np.array([float(r.correct) - central[r.qid] for r in records], dtype=np.float64)
    seg = np.array([segment_of(r) for r in records])
    out: dict[str, Any] = {}
    for name in SEGMENT_NAMES:
        low, high = paired_bootstrap_ci(np.where(seg == name, diff, 0.0))
        out[name] = [low, high]
    mask_ac = (seg == "a_owner_out") | (seg == "c_owner_in_not_chosen")
    out["a_plus_c"] = list(paired_bootstrap_ci(np.where(mask_ac, diff, 0.0)))
    out["total_difference"] = list(paired_bootstrap_ci(diff))
    return out


# ── 構成ごとの記録の作り方 ────────────────────────────────────────────────────


def read_judged_rows(run_dir: Path) -> list[dict[str, Any]]:
    """results.jsonl（同じ qid は最後の行）に judgements.jsonl の判定を合わせる．"""
    return merge_judgements(read_results(run_dir / "results.jsonl"), run_dir / "judgements.jsonl")


def central_correct(run_dir: Path) -> dict[str, float]:
    """比べる相手の実行の質問 ID → 正誤（判定の無い問は不正解．`a6_report.comparator_correct` と同じ）．"""
    return {r["qid"]: float(bool(r.get("correct", False))) for r in read_judged_rows(run_dir)}


def owner_answer_records(run_dir: Path) -> list[FlowRecord]:
    """owner_answer の実行（A4・F-7．実機の選択）：S＝candidate_sources，g＝chosen_source．失敗した問は S が空で不正解．"""
    out = []
    for r in read_judged_rows(run_dir):
        oa = r.get("owner_answer") or {}
        sources = tuple(oa.get("candidate_sources") or [])
        failed = r.get("error") is not None or not sources
        out.append(
            FlowRecord(
                qid=r["qid"],
                owner=str(r["bank"]),
                correct=bool(r.get("correct", False)) and not failed,
                sources=() if failed else sources,
                basis=None if failed else oa.get("chosen_source"),
            )
        )
    return out


def rule_records(run_dir: Path, rule: str, ignore_unknown: bool) -> list[FlowRecord]:
    """save_candidates の実行に規則を当てはめた構成（A5＝R3・A6 と H＝R3′）：S＝候補の受信箱，g＝採った候補の受信箱．

    正誤・採った候補の番号は `apply_rule`（`e1.r3p_outcomes` と同じ当てはめ）から，S・o は結果の行から取る．
    """
    rows = read_results(run_dir / "results.jsonl")
    ce_path = run_dir / CE_FEATURES
    outcomes = apply_rule(
        rows,
        read_candidate_judgements(run_dir / CANDIDATE_JUDGEMENTS),
        rule,
        read_ce_features(ce_path) if ce_path.exists() else None,
        ignore_unknown=ignore_unknown,
    )
    by_qid = {r["qid"]: r for r in rows}
    out = []
    for o in outcomes:
        row = by_qid[o.qid]
        sources = tuple(c.source for c in row_candidates(row)) if row.get("error") is None else ()
        basis = None if o.chosen_index is None else sources[o.chosen_index]
        out.append(FlowRecord(o.qid, str(row["bank"]), o.correct, sources, basis))
    return out


def q_arm_records(arm_dir: Path) -> list[FlowRecord]:
    """Q の腕（V2）：S＝候補の受信箱，g＝V2 が採った候補の受信箱．正誤・採った番号は `e1.q_arm_outcomes`．"""
    questions = {
        q.qid: q
        for q in ase.load_questions(
            arm_dir, need_answer_features=False, verify_features=arm_dir / e1.VERIFY_FEATURES
        )
    }
    out = []
    for o in e1.q_arm_outcomes(arm_dir):
        q = questions[o.qid]
        basis = None if o.chosen_index is None else q.sources[o.chosen_index]
        out.append(FlowRecord(o.qid, q.bank, o.correct, q.sources, basis))
    return out


def inbox_of(doc_id: str) -> str:
    """文書 ID `<受信箱>/<フォルダ>/<番号>.` の受信箱（最初の `/` の前）．"""
    return doc_id.split("/", 1)[0]


def snippet_records(run_dir: Path, reference: bool) -> list[FlowRecord]:
    """断片返却（P4-1）．主：S＝selected_sources・g＝top_doc_ids[0] の受信箱．
    参考（reference）：S′＝contributing_sources・g′＝上位 5 通で最も多くの文書を出した受信箱（同数なら top_doc_ids で先に出る方）．
    """
    out = []
    for r in read_judged_rows(run_dir):
        failed = r.get("error") is not None
        correct = bool(r.get("correct", False)) and not failed
        if failed:
            out.append(FlowRecord(r["qid"], str(r["bank"]), False, (), None))
            continue
        top = [inbox_of(d) for d in r["top_doc_ids"]]
        if reference:
            counts = Counter(top)
            basis = max(dict.fromkeys(top), key=lambda s: counts[s])
            sources = tuple(r["contributing_sources"])
        else:
            basis = top[0]
            sources = tuple(r["selected_sources"])
        out.append(FlowRecord(r["qid"], str(r["bank"]), correct, sources, basis))
    return out


def load_f7_outcomes() -> Callable[[Path], dict[str, dict[str, Any]]]:
    """`results/p0007_f7_live/f7_report.py` の `f7_outcomes`（既存の owner_in・chosen_owner の数え方．G-REP の補助の照合用）．"""
    spec = importlib.util.spec_from_file_location("f7_report", F7_REPORT_SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {F7_REPORT_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(Callable[[Path], dict[str, dict[str, Any]]], module.f7_outcomes)


# ── ゲートの部品 ─────────────────────────────────────────────────────────────


def duplicate_check(run_dir: Path) -> dict[str, Any]:
    """G-QID：results.jsonl の行数・qid の種類・qid ごとの成功の行の数の最大・成功の行があるのに最後の行が失敗の qid の数．"""
    rows_by_qid: dict[str, list[dict[str, Any]]] = {}
    with (run_dir / "results.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                rows_by_qid.setdefault(row["qid"], []).append(row)
    success_counts = {q: sum(r.get("error") is None for r in rs) for q, rs in rows_by_qid.items()}
    last_failed_but_success_exists = sum(
        rs[-1].get("error") is not None and success_counts[q] >= 1 for q, rs in rows_by_qid.items()
    )
    return {
        "n_rows": sum(len(rs) for rs in rows_by_qid.values()),
        "n_qids": len(rows_by_qid),
        "max_success_rows_per_qid": max(success_counts.values()),
        "n_qids_all_rows_failed": sum(c == 0 for c in success_counts.values()),
        "n_last_row_failed_but_success_exists": last_failed_but_success_exists,
    }


def flow_rows_check(run_dir: Path, inbox_names: set[str]) -> dict[str, Any]:
    """G-FR：P4-1 の成功の行の top_doc_ids が 5 件・その受信箱が selected_sources に入る・受信箱の集合が contributing_sources と一致・名前が受信箱の名前に入る．"""
    bad: dict[str, list[str]] = {
        "top_docs_not_5": [],
        "inbox_not_in_selected": [],
        "inboxes_ne_contributing": [],
        "unknown_inbox_name": [],
    }
    n_ok = 0
    for r in read_results(run_dir / "results.jsonl"):
        if r.get("error") is not None:
            continue
        n_ok += 1
        inboxes = [inbox_of(d) for d in r["top_doc_ids"]]
        if len(r["top_doc_ids"]) != TOP_DOCS:
            bad["top_docs_not_5"].append(r["qid"])
        if not set(inboxes) <= set(r["selected_sources"]):
            bad["inbox_not_in_selected"].append(r["qid"])
        if set(inboxes) != set(r["contributing_sources"]):
            bad["inboxes_ne_contributing"].append(r["qid"])
        if not set(inboxes) | set(r["selected_sources"]) <= inbox_names:
            bad["unknown_inbox_name"].append(r["qid"])
    return {
        "n_success_rows": n_ok,
        "violations": {k: {"n": len(v), "example_qids": v[:5]} for k, v in bad.items()},
        "passed": not any(bad.values()),
    }


def close(a: float, b: float, tol: float) -> bool:
    """a と b が tol 以内か．"""
    return abs(a - b) <= tol


def compare_segments(
    mine: Mapping[str, Any], existing: Mapping[str, Any], keys: Mapping[str, str]
) -> list[str]:
    """区分ごとに，自分の値と既存の値（keys：自分のキー → 既存のキー）が 1e-9 以内で一致しないものの一覧．"""
    problems = []
    for seg in SEGMENT_NAMES:
        for mine_key, theirs_key in keys.items():
            if not close(
                float(mine[seg][mine_key]), float(existing[seg][theirs_key]), TOLERANCE_REPRO
            ):
                problems.append(
                    f"{seg}.{mine_key}: {mine[seg][mine_key]} vs {existing[seg][theirs_key]}"
                )
    return problems


# ── 集計 ─────────────────────────────────────────────────────────────────────


def test_constructions(
    central: Mapping[str, float],
) -> tuple[dict[str, Any], dict[str, list[FlowRecord]]]:
    """test の 5 構成（P4-1・A4・A5・A6・F-7）の分解（中央は C1-RRF-CE）．"""
    records = {
        "P4-1": snippet_records(P41_DIR, reference=False),
        "A4": owner_answer_records(A4_DIR),
        "A5": rule_records(A5_DIR, "R3", ignore_unknown=False),
        "A6": rule_records(A6_DIR, "R3", ignore_unknown=True),
        "F-7": owner_answer_records(F7_DIR),
    }
    out: dict[str, Any] = {}
    for name, recs in records.items():
        entry = decompose(recs, central)
        entry["intervals_95"] = contribution_intervals(recs, central)
        entry["source_size_distribution"] = source_size_distribution(recs)
        entry["n_questions"] = len(recs)
        out[name] = entry
    ref = snippet_records(P41_DIR, reference=True)
    out["P4-1_reference"] = decompose(ref, central)
    out["P4-1_reference"]["intervals_95"] = contribution_intervals(ref, central)
    out["P4-1_reference"]["source_size_distribution"] = source_size_distribution(ref)
    out["P4-1_reference"]["n_questions"] = len(ref)
    return out, records


def h_construction() -> tuple[dict[str, Any], list[str], F64Array]:
    """H：R3′ の 3 回（2,860 問．`build_matrices`）の分解．中央は 3 回の平均の正誤．実行ごとの値・平均・幅を出す．"""
    from atrium.rerun_variance import build_matrices

    qids, y, info = build_matrices({"P": e1.H_P2P_DERIVED, "C": e1.H_CENTRAL})
    index = {q: i for i, q in enumerate(qids)}
    central_mean = {q: float(y["C"][:, i].mean()) for q, i in index.items()}
    per_run: list[dict[str, Any]] = []
    all_records: list[FlowRecord] = []
    for source in e1.H_P2P_SOURCES:
        recs = [r for r in rule_records(source, "R3", ignore_unknown=True) if r.qid in index]
        all_records.extend(recs)
        per_run.append(decompose(recs, central_mean))
    mean: dict[str, Any] = {
        name: {k: float(np.mean([r[name][k] for r in per_run])) for k in per_run[0][name]}
        for name in (*SEGMENT_NAMES, "total")
    }
    mean["ratio_R"] = ratio_r(mean)
    mean["contribution_range_over_runs"] = {
        name: [
            min(r[name]["contribution_to_diff"] for r in per_run),
            max(r[name]["contribution_to_diff"] for r in per_run),
        ]
        for name in SEGMENT_NAMES
    }
    mean["ratio_R_by_run"] = [r["ratio_R"] for r in per_run]
    mean["difference_by_run"] = [r["total"]["difference"] for r in per_run]
    mean["accuracy_p2p_by_run"] = [r["total"]["p2p_accuracy"] for r in per_run]
    return (
        {
            "runs": [str(d) for d in e1.H_P2P_DERIVED],
            "n_questions": len(qids),
            "build_info": info,
            "mean_over_runs": mean,
            "by_run": per_run,
            "source_size_distribution": source_size_distribution(all_records),
        },
        qids,
        y["C"],
    )


def q_constructions(h_qids: Sequence[str], h_central: F64Array) -> dict[str, Any]:
    """Q：V2 の 4 腕．区分の割合・正答率は全 5,669 問，中央との寄与は Q ∩ H（2,860 問．中央は H の 3 回の平均）．"""
    h_index = {q: i for i, q in enumerate(h_qids)}
    central_mean = {q: float(h_central[:, i].mean()) for q, i in h_index.items()}
    arms: dict[str, Any] = {}
    for name, (arm_dir, reference_dir) in e1.Q_ARMS.items():
        recs = q_arm_records(arm_dir)
        overlap = [r for r in recs if r.qid in h_index]
        reference = json.loads((reference_dir / "inbox_context.json").read_text(encoding="utf-8"))
        arms[name] = {
            "run": str(arm_dir),
            "n_questions": len(recs),
            "accuracy_v2": sum(r.correct for r in recs) / len(recs),
            "accuracy_v2_expected": reference["accuracy"]["V2"]["Q"][e1.Q_ARM_ACCURACY_KEY[name]],
            "segments_all": share_table(recs),
            "overlap_h": decompose(overlap, central_mean),
            "n_overlap_h": len(overlap),
            "source_size_distribution": source_size_distribution(recs),
        }
    return arms


def evaluate_gates(
    test: Mapping[str, Any],
    test_records: Mapping[str, Sequence[FlowRecord]],
    h: Mapping[str, Any],
    q_arms: Mapping[str, Any],
    qid_checks: Mapping[str, Any],
    frcheck: Mapping[str, Any],
) -> dict[str, Any]:
    """G-A6・G-REP・G-ACC・G-SUM・G-QID・G-FR を確かめる（各ゲートは通過の真偽と不一致の一覧）．"""
    e1_groups = json.loads(E1_GROUPS.read_text(encoding="utf-8"))
    contrib_keys = {
        "n": "n",
        "share": "share",
        "p2p_accuracy": "p2p_accuracy",
        "contribution_to_diff": "contribution_to_diff",
    }
    gates: dict[str, Any] = {}

    # G-A6：既存の JSON と事前登録の定数
    a6_json = json.loads(A6_REPORT.read_text(encoding="utf-8"))["segments_rule"]
    problems = compare_segments(
        test["A6"], a6_json, {**contrib_keys, "central_accuracy": "comparator_accuracy"}
    )
    for seg, (n, contribution) in EXPECTED_A6_SEGMENTS.items():
        if test["A6"][seg]["n"] != n:
            problems.append(f"{seg}.n constant: {test['A6'][seg]['n']} vs {n}")
        if not close(test["A6"][seg]["contribution_to_diff"], contribution, TOLERANCE_REPRO):
            problems.append(f"{seg}.contribution constant")
    gates["G-A6"] = {"passed": not problems, "problems": problems}

    # G-REP：A5・F-7（既存の JSON），H（e1_groups の H.groups.all.segments），Q の 4 腕（e1_groups の Q）
    rep: dict[str, list[str]] = {}
    a5_json = json.loads(A5_REPORT.read_text(encoding="utf-8"))["segments_rule"]
    rep["A5"] = compare_segments(
        test["A5"], a5_json, {**contrib_keys, "central_accuracy": "comparator_accuracy"}
    )
    f7_json = json.loads(F7_REPORT.read_text(encoding="utf-8"))["segments_m4"]
    rep["F-7"] = compare_segments(
        test["F-7"], f7_json, {**contrib_keys, "central_accuracy": "comparator_accuracy"}
    )
    f7_old = load_f7_outcomes()(F7_DIR)
    f7_mismatch = sum(
        (f7_old[r.qid]["owner_in"], f7_old[r.qid]["chosen_owner"])
        != (r.owner in r.sources, r.basis == r.owner and r.owner in r.sources)
        for r in test_records["F-7"]
    )
    if f7_mismatch:
        rep["F-7"].append(f"f7_outcomes mismatch in {f7_mismatch} questions")
    rep["H"] = compare_segments(
        h["mean_over_runs"],
        e1_groups["H"]["groups"]["all"]["segments"],
        {**contrib_keys, "central_accuracy": "central_accuracy"},
    )
    for name, arm in q_arms.items():
        arm_json = e1_groups["Q"]["arms"][name]["groups"]["all"]
        rep[f"Q/{name}"] = compare_segments(
            arm["segments_all"],
            arm_json["segments"],
            {"n": "n", "share": "share", "accuracy": "accuracy"},
        )
        rep[f"Q/{name}"] += compare_segments(
            arm["overlap_h"],
            arm_json["overlap_h"]["segments"],
            {**contrib_keys, "central_accuracy": "central_accuracy"},
        )
    gates["G-REP"] = {"passed": not any(rep.values()), "problems": rep}

    # G-ACC：全体の P2P の正答率
    variance = json.loads(e1.RERUN_VARIANCE.read_text(encoding="utf-8"))["accuracy_by_run"]["P"]
    acc_problems = [
        f"{name}: {test[name]['total']['p2p_accuracy']} vs {expected}"
        for name, expected in EXPECTED_ACCURACY.items()
        if not close(test[name]["total"]["p2p_accuracy"], expected, TOLERANCE_REPRO)
    ]
    acc_problems += [
        f"H run {i + 1}: {got} vs {want}"
        for i, (got, want) in enumerate(
            zip(h["mean_over_runs"]["accuracy_p2p_by_run"], variance, strict=True)
        )
        if not close(got, want, TOLERANCE_REPRO)
    ]
    acc_problems += [
        f"Q/{name}: {arm['accuracy_v2']} vs {arm['accuracy_v2_expected']}"
        for name, arm in q_arms.items()
        if not close(arm["accuracy_v2"], arm["accuracy_v2_expected"], TOLERANCE_REPRO)
    ]
    gates["G-ACC"] = {"passed": not acc_problems, "problems": acc_problems}

    # G-SUM：3 区分の寄与の和が全体の差に一致
    sums = {name: test[name] for name in (*test_records, "P4-1_reference")}
    sums.update({f"H/run{i + 1}": r for i, r in enumerate(h["by_run"])})
    sums.update({f"Q/{name}": arm["overlap_h"] for name, arm in q_arms.items()})
    sum_gaps = {
        name: abs(dec["sum_of_contributions"] - dec["total"]["difference"])
        for name, dec in sums.items()
    }
    gates["G-SUM"] = {
        "passed": all(g <= TOLERANCE_SUM for g in sum_gaps.values()),
        "max_abs_gap": max(sum_gaps.values()),
        "gaps": sum_gaps,
    }

    # G-QID：qid での組・重複の行
    qid_problems = [
        f"{name}: max_success_rows_per_qid={c['max_success_rows_per_qid']}, "
        f"last_failed_but_success_exists={c['n_last_row_failed_but_success_exists']}"
        for name, c in qid_checks["duplicates"].items()
        if c["max_success_rows_per_qid"] >= 2 or c["n_last_row_failed_but_success_exists"] > 0
    ]
    qid_problems += [
        f"pairing {name}: {c}"
        for name, c in qid_checks["pairs"].items()
        if c["n_p2p_not_in_central"]
    ]
    gates["G-QID"] = {"passed": not qid_problems, "problems": qid_problems}

    gates["G-FR"] = {"passed": frcheck["passed"], "detail": frcheck}
    return gates


# ── 出力 ─────────────────────────────────────────────────────────────────────


def fmt(x: float | None, digits: int = 4) -> str:
    """符号付きの小数（None は —）．"""
    return "—" if x is None else f"{x:+.{digits}f}"


def r_cell(dec: Mapping[str, Any]) -> str:
    """比 R の表のセル．全体の差が 0 以上なら R を出さず寄与の符号を書く．"""
    r = dec["ratio_R"]
    if r is not None:
        return f"{r:.3f}（{'≥' if r >= R_THRESHOLD else '<'} {R_THRESHOLD}）"
    signs = "・".join(
        f"{label}:{'+' if dec[name]['contribution_to_diff'] >= 0 else '−'}"
        for label, name in (
            ("a", "a_owner_out"),
            ("b", "b_owner_chosen"),
            ("c", "c_owner_in_not_chosen"),
        )
    )
    return f"出さない（全体の差が 0 以上．寄与の符号 {signs}）"


def segment_table_md(dec: Mapping[str, Any], intervals: Mapping[str, Any] | None) -> list[str]:
    """区分ごとの表（n・割合・P2P・相手・寄与と区間）．"""
    lines = [
        "| 区分 | n | 割合 | P2P 正答率 | 中央の正答率 | 寄与 | 95% 区間 |",
        "|---|---|---|---|---|---|---|",
    ]
    for name in SEGMENT_NAMES:
        s = dec[name]
        ci = "—" if intervals is None else f"[{intervals[name][0]:+.4f}, {intervals[name][1]:+.4f}]"
        lines.append(
            f"| {SEGMENT_LABELS[name]} | {s['n']:.0f} | {s['share']:.4f} | {s['p2p_accuracy']:.4f} "
            f"| {s['central_accuracy']:.4f} | {fmt(s['contribution_to_diff'])} | {ci} |"
        )
    t = dec["total"]
    ci = (
        "—"
        if intervals is None
        else f"[{intervals['total_difference'][0]:+.4f}, {intervals['total_difference'][1]:+.4f}]"
    )
    lines.append(
        f"| 全体 | {t['n']:.0f} | 1.0000 | {t['p2p_accuracy']:.4f} | {t['central_accuracy']:.4f} | {fmt(t['difference'])} | {ci} |"
    )
    return lines


def build_report(result: Mapping[str, Any]) -> str:
    """analysis_report.md の本文（先頭に構成の間の表）．"""
    test, h, q = result["test"], result["H"], result["Q"]
    rows: list[tuple[str, str, Mapping[str, Any], str]] = [
        ("P4-1（断片返却・p0006 の古い流れ）", "2", test["P4-1"], "test"),
        ("A4（abstain の実機の選択）", "3", test["A4"], "test"),
        ("A5（R3）", "3", test["A5"], "test"),
        ("A6（R3′）", "3", test["A6"], "test"),
        ("F-7（m = 4・cross_encoder）", "4", test["F-7"], "test"),
        ("R3′（H．3 回の平均）", "3", h["mean_over_runs"], "H"),
    ]
    rows += [(f"V2（Q {name}．Q ∩ H）", "3", arm["overlap_h"], "Q") for name, arm in q.items()]
    lines = [
        "# d0010 E2：流れに依らない分解を P2P の各構成で出す（Iteration 46）",
        "",
        "記述であり，非劣性・優越の判定は無い．全て既存の results の再集計（実機・GPU なし）．",
        "寄与＝割合 ×（P2P の正答率 − 中央の正答率）．中央は test・Q ∩ H では C1-RRF-CE と H の C1 の 3 回の平均．R ＝ ((a)+(c) の寄与) / 全体の差．",
        "",
        "## 構成の間の表",
        "",
        "| 構成 | S の大きさ | (a) 寄与 | (b) 寄与 | (c) 寄与 | 全体の差 | R |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, size, dec, _ in rows:
        lines.append(
            f"| {label} | {size} | {fmt(dec['a_owner_out']['contribution_to_diff'])} "
            f"| {fmt(dec['b_owner_chosen']['contribution_to_diff'])} "
            f"| {fmt(dec['c_owner_in_not_chosen']['contribution_to_diff'])} "
            f"| {fmt(dec['total']['difference'])} | {r_cell(dec)} |"
        )
    lines += ["", "## ゲート", ""]
    lines += [f"- {k}: {'通過' if v['passed'] else '不通過'}" for k, v in result["gates"].items()]
    lines += [
        "",
        "## 限界",
        "",
        "- 断片返却（P4-1）の根拠 g は「`top_doc_ids[0]` の受信箱」，つまり検索の順位による代わりの量（proxy）である．"
        "merge=score なので `top_doc_ids` は得点の降順で，先頭が得点最大の文書だが，生成が実際にどの文書に依ったかを示す帰属（ContextCite 式）ではない．"
        "断片返却の生成器は 2 受信箱の文書を同時に読むので，(b)・(c) の区別は owner_answer（1 受信箱の文脈だけで 1 つの回答を作る）より粗い．",
        "- S の大きさが構成で違う（P4-1 は 2，A4〜A6・H・Q は 3，F-7 は 4）．(a) の意味は「S に入らない」であり，候補 m 個に入らないと揃っていない．",
        "- P4-1 は p0006 の古い流れ（RRF なし）の実行で，A4 以降（bm25_probe・owner_answer）とは検索・統合の構成が違う．",
        "- H は実行ごとの区分の幅（3 回）と，同じ設定の流し直しの揺れ（P 0.0010・C 0.0059）を併記する．区間は引かない．Q は中央との寄与を Q ∩ H の 2,860 問だけで出し，区間は引かない．",
        "",
        "## test の構成（P2P 対 C1-RRF-CE．全 2,940 問．区間は問だけの対応ありブートストラップ 10,000 回・種 12）",
    ]
    for name in ("P4-1", "A4", "A5", "A6", "F-7"):
        dec = test[name]
        ac = dec["intervals_95"]["a_plus_c"]
        lines += [
            "",
            f"### {name}",
            "",
            f"S の大きさの分布（大きさ: 問の数）：{dec['source_size_distribution']}",
            "",
            *segment_table_md(dec, dec["intervals_95"]),
            "",
            f"(a)+(c) の寄与 {fmt(dec['a_owner_out']['contribution_to_diff'] + dec['c_owner_in_not_chosen']['contribution_to_diff'])}"
            f" [{ac[0]:+.4f}, {ac[1]:+.4f}]．R：{r_cell(dec)}",
        ]
    ref = test["P4-1_reference"]
    lines += [
        "",
        "### P4-1 の参考の定義（S′＝contributing_sources・g′＝上位 5 通で最も多くの文書を出した受信箱）",
        "",
        f"S′ の大きさの分布：{ref['source_size_distribution']}",
        "",
        *segment_table_md(ref, ref["intervals_95"]),
        "",
        f"R：{r_cell(ref)}",
        "",
        "## H（R3′ の 3 回．2,860 問．中央は C1 の 3 回の平均）",
        "",
        f"S の大きさの分布（3 回の合計）：{h['source_size_distribution']}",
        "",
        *segment_table_md(h["mean_over_runs"], None),
        "",
        "実行ごとの寄与の幅（最小, 最大）：",
    ]
    for name in SEGMENT_NAMES:
        lo, hi = h["mean_over_runs"]["contribution_range_over_runs"][name]
        lines.append(f"- {SEGMENT_LABELS[name]}：[{lo:+.4f}, {hi:+.4f}]")
    lines.append(
        f"- 全体の差（実行ごと）：{[round(d, 4) for d in h['mean_over_runs']['difference_by_run']]}，R（実行ごと）：{h['mean_over_runs']['ratio_R_by_run']}"
    )
    lines += ["", "## Q（V2 の 4 腕）"]
    for name, arm in q.items():
        lines += [
            "",
            f"### {name}",
            "",
            f"S の大きさの分布：{arm['source_size_distribution']}．V2 の正答率（全 {arm['n_questions']} 問）：{arm['accuracy_v2']:.4f}",
            "",
            "全問の区分："
            + "，".join(
                f"{SEGMENT_LABELS[s]} n={arm['segments_all'][s]['n']}（{arm['segments_all'][s]['share']:.4f}・正答率 {arm['segments_all'][s]['accuracy']:.4f}）"
                for s in SEGMENT_NAMES
            ),
            "",
            f"Q ∩ H（{arm['n_overlap_h']} 問）の中央との差：",
            "",
            *segment_table_md(arm["overlap_h"], None),
            "",
            f"R：{r_cell(arm['overlap_h'])}",
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """集計してゲートを確かめ，通過すれば出力を書く．不通過なら gate_failure.json だけを書いて非 0 で終わる．"""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    central = central_correct(CENTRAL_DIR)
    test, test_records = test_constructions(central)
    h, h_qids, h_central = h_construction()
    q_arms = q_constructions(h_qids, h_central)

    run_dirs = {
        "P4-1": P41_DIR,
        "A4": A4_DIR,
        "A5": A5_DIR,
        "A6": A6_DIR,
        "F-7": F7_DIR,
        "central": CENTRAL_DIR,
        **{f"H_P/{d.name}": d for d in e1.H_P2P_SOURCES},
        **{f"H_C/{d.name}": d for d in e1.H_CENTRAL},
        **{f"Q/{name}": arm_dir for name, (arm_dir, _) in e1.Q_ARMS.items()},
    }
    pair_checks = {
        name: {
            "n_p2p": len(recs),
            "n_central": len(central),
            "n_paired": sum(r.qid in central for r in recs),
            "n_p2p_not_in_central": sum(r.qid not in central for r in recs),
        }
        for name, recs in test_records.items()
    }
    pair_checks["H"] = {"n_paired": h["n_questions"], "n_p2p_not_in_central": 0}
    pair_checks.update(
        {
            f"Q/{name}": {"n_paired_overlap_h": arm["n_overlap_h"], "n_p2p_not_in_central": 0}
            for name, arm in q_arms.items()
        }
    )
    qid_checks = {
        "duplicates": {name: duplicate_check(d) for name, d in run_dirs.items()},
        "pairs": pair_checks,
    }
    meta = json.loads((P41_DIR / "run_meta.json").read_text(encoding="utf-8"))
    inbox_names = {s["source"] for s in meta["sources"]}
    frcheck = flow_rows_check(P41_DIR, inbox_names)
    frcheck["n_inbox_names"] = len(inbox_names)
    if len(inbox_names) != N_SOURCES:
        frcheck["passed"] = False

    gates = evaluate_gates(test, test_records, h, q_arms, qid_checks, frcheck)
    result: dict[str, Any] = {
        "iteration": 46,
        "gates": gates,
        "qid_checks": qid_checks,
        "test": test,
        "H": h,
        "Q": q_arms,
        "interval": "問だけの対応ありブートストラップ（`atrium.verdict.paired_bootstrap_ci`．10,000 回・種 12）．test のみ．",
    }
    if not all(g["passed"] for g in gates.values()):
        (OUT_DIR / "gate_failure.json").write_text(
            json.dumps(gates, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps({k: v["passed"] for k, v in gates.items()}))
        raise SystemExit("gate failed: see gate_failure.json")
    (OUT_DIR / "e2_decomposition.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "analysis_report.md").write_text(build_report(result), encoding="utf-8")
    print(json.dumps({k: v["passed"] for k, v in gates.items()}))


if __name__ == "__main__":
    main()
