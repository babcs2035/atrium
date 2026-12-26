"""Iteration 74（p2p.low_confidence_reexplore）：H5 の実機（p_sup・C* 各 3 回）の後処理と判定（オフラインの当てはめ）．

使い方（リポジトリの直下．段階ごとに順に流す．GPU の段の駆動は scripts/p2p_low_conf/lc_h5_post.sh．gpu4 の GPU は使わない．運用ルール 13・14）:
    uv run python scripts/p2p_low_conf/lc_h5.py prep               # G-L・rj74_h5_rejudge/ の実行（6 候補を fused の降順に並べ直した p_sup・C*）
    uv run python scripts/p2p_low_conf/lc_h5.py verify-cstar --part orig|re --url URL...   # C* の回答・答え直しの検証の得点 v
    uv run python scripts/p2p_low_conf/lc_h5.py cre-plan           # C*_re の発動（dev の τ_c）と BM25 の 6〜10 位の一覧
    uv run python scripts/p2p_low_conf/lc_h5.py cre-generate --node-url URL...   # 発動した問の答え直しの生成
    uv run python scripts/p2p_low_conf/lc_h5.py cre-build          # 答え直しの実行のディレクトリ
    uv run python scripts/p2p_low_conf/lc_h5.py g-jc               # G-JC（全ての腕・1 つの段）
    uv run python scripts/p2p_low_conf/lc_h5.py analyze            # 判定（主・副）と併記
出力は results/p2p_low_conf_h5/ と results/rj74_h5_rejudge/ の下だけ．実機の実行（results/h5_*）は書き換えない（symlink で参照する）．
統計は既存の実装：`atrium.rerun_variance`（2 段の bootstrap・分散の分解の区間・非劣性の判定）・`atrium.analysis.mcnemar_exact`．
V2 の確率・選択は `atrium.answer_select_eval`，R-new などの規則は `atrium.low_conf_reexplore`（dev で固定した τ*・τ_c をそのまま使う）．
P-rrf・P_re・P_rand・C*_re は p_sup の実行からのオフラインの当てはめ・再生である（運用ルール 11．実機の経路に 2 往復目は載せていない）．
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import fabrication_eval as fe
from atrium import prompts
from atrium import rerun_variance as rv
from atrium.acl_eval import load_central
from atrium.analysis import mcnemar_exact, read_results
from atrium.answer_select_eval import NOT_WRITTEN, choose_index, load_questions, load_selector
from atrium.answer_verify import (
    VerifyJob,
    build_verify_messages,
    is_final_row,
    read_verify_rows,
    run_jobs,
    verify_llm_config,
)
from atrium.arrays import F64Array
from atrium.hybrid import ranked_indices
from atrium.inbox_context_eval import GenItem, load_inbox_views, read_gen_records, run_generation
from atrium.judge_agreement import EnvRecord, build_arm, estimate_psi0, gate_jc
from atrium.low_conf_reexplore import (
    cstar_prefers_reanswer,
    cstar_trigger_score,
    rand_expectation,
    reexplore_outcomes,
    rnew_choice,
)
from atrium.prompts import format_context

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lc_eval as lc  # noqa: E402  入出力の部品・dev の分析（Iteration 74）

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0010"))
import b1_truthfulness as b1  # noqa: E402  CRAG 式の得点の部品（Iteration 47．E3 の e3_verdict と同じ関数）

OUT = Path("results/p2p_low_conf_h5")
RJ5 = Path("results/rj74_h5_rejudge")
DERIVED = OUT / "derived"
DEV_ANALYSIS = lc.OUT / "dev_analysis.json"
N_RUNS = 3
SPLIT = "holdout5"
# 実機の実行の名前（lc_h5_chain.sh の run_id）
LIVE_PSUP = "results/h5_psup_r{k}"
LIVE_CSTAR = "results/h5_cstar_r{k}"
LABELS = OUT / "labels"
GEN_RECORDS = OUT / "cre_gen_records.jsonl"
CRE_PLAN = OUT / "cre_plan.jsonl"
MAX_FAILURE_RATE = 0.005
N_ORIGINAL = 3
N_CANDIDATES = 6
SEED = lc.SEED
NON_INFERIORITY_DELTA = 0.02
SUPERIOR_ALPHA = 0.05
FIRED_RATE_NOTE_LIMIT = 0.25
# E3 の H3 の P-rrf の待ち時間の基準（P-rrf の実行の row の e2e_s．r1 は複製のため r2・r3）と，E3 の P-rrf − C*
E3_P_RRF_RUNS = tuple(Path(f"results/d0010_e3_h3_p_rrf_r{k}") for k in (2, 3))
E3_REPORTED = {"p_rrf_minus_cstar": -0.0125, "ci95": [-0.0281, 0.0029]}
EXIT_INCOMPLETE = 3


def psup_dir(k: int) -> Path:
    """p_sup の k 回目の，6 候補を fused の降順に並べ直した実行（採点・ce・検証の対象）."""
    return RJ5 / f"rj74h5_psup_r{k}"


def top3_dir(k: int) -> Path:
    """p_sup の k 回目の 1〜3 位の候補だけの実行（P-rrf の入力．ce・検証・正誤は 6 候補の実行から写す）."""
    return RJ5 / f"rj74h5_psup_top3_r{k}"


def cstar_dir(k: int) -> Path:
    """C* の k 回目の実行（実機の results.jsonl への symlink と，今回の採点・検証）."""
    return RJ5 / f"rj74h5_cstar_r{k}"


def cre_dir(k: int) -> Path:
    """C*_re の k 回目の答え直しの実行（発動した問だけ）."""
    return RJ5 / f"rj74h5_cstar_re_r{k}"


def sort_candidates_by_fused(candidates: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """候補を probe の fused の降順（同点は元の順）に並べる．実機の候補の順は受信箱の名前順なので，順位を作り直す．"""
    order = sorted(range(len(candidates)), key=lambda i: -float(candidates[i]["probe_fused"]))
    return [dict(candidates[i]) for i in order]


def filter_index(rows: Sequence[Mapping[str, Any]], limit: int) -> list[Mapping[str, Any]]:
    """行の index が limit 未満のものだけ残す（6 候補の特徴量から 1〜3 位の特徴量を取り出す）."""
    return [r for r in rows if int(r["index"]) < limit]


def link(src: Path, dst: Path) -> None:
    """dst に src への symlink を作る（あれば何もしない．元のファイルは書き換えない）."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.exists() and not dst.exists():
        dst.symlink_to(src.resolve())


# ── 段階：prep（G-L） ───────────────────────────────────────────────────────


def stage_prep() -> int:
    """G-L（失敗の割合・候補の数・実行の間の上位 3 の一致）を出し，rj74_h5_rejudge/ の実行を作る（CPU）."""
    per_run: dict[str, Any] = {}
    top3_sets: list[dict[str, frozenset[str]]] = []
    top6_sets: list[dict[str, frozenset[str]]] = []
    for k in range(1, N_RUNS + 1):
        live = Path(LIVE_PSUP.format(k=k))
        live_c = Path(LIVE_CSTAR.format(k=k))
        rows = read_results(live / "results.jsonl")
        sorted_rows: list[dict[str, Any]] = []
        n_cands: dict[int, int] = {}
        t3: dict[str, frozenset[str]] = {}
        t6: dict[str, frozenset[str]] = {}
        for r in rows:
            row = json.loads(json.dumps(r))
            if r.get("error") is None:
                cands = sort_candidates_by_fused(
                    (r.get("owner_answer") or {}).get("candidates") or []
                )
                row["owner_answer"]["candidates"] = cands
                n_cands[len(cands)] = n_cands.get(len(cands), 0) + 1
                t3[r["qid"]] = frozenset(str(c["source"]) for c in cands[:N_ORIGINAL])
                t6[r["qid"]] = frozenset(str(c["source"]) for c in cands)
            sorted_rows.append(row)
        lc.write_jsonl(psup_dir(k) / "results.jsonl", sorted_rows)
        link(live / "run_meta.json", psup_dir(k) / "run_meta.json")
        link(live_c / "results.jsonl", cstar_dir(k) / "results.jsonl")
        link(live_c / "run_meta.json", cstar_dir(k) / "run_meta.json")
        c_rows = read_results(live_c / "results.jsonl")
        top3_sets.append(t3)
        top6_sets.append(t6)
        n_failed = sum(r.get("error") is not None for r in rows)
        n_c_failed = sum(r.get("error") is not None for r in c_rows)
        per_run[f"p_sup_r{k}"] = {
            "n_rows": len(rows),
            "n_failed": n_failed,
            "failure_rate": n_failed / len(rows),
            "n_candidates_histogram": {str(c): n for c, n in sorted(n_cands.items())},
            "n_questions_with_6_candidates": n_cands.get(N_CANDIDATES, 0),
        }
        per_run[f"cstar_r{k}"] = {
            "n_rows": len(c_rows),
            "n_failed": n_c_failed,
            "failure_rate": n_c_failed / len(c_rows),
        }
    common = sorted(set(top3_sets[0]).intersection(*top3_sets[1:]))
    out: dict[str, Any] = {
        "per_run": per_run,
        "failure_rate_max": max(v["failure_rate"] for v in per_run.values()),
        "failure_ok": all(v["failure_rate"] <= MAX_FAILURE_RATE for v in per_run.values()),
        "top3_sources_identical_across_runs": float(
            np.mean([all(s[q] == top3_sets[0][q] for s in top3_sets) for q in common])
        ),
        "top6_sources_identical_across_runs": float(
            np.mean([all(s[q] == top6_sets[0][q] for s in top6_sets) for q in common])
        ),
        "n_questions_common": len(common),
        "note": "holdout5 には保存した fused の順位が無いので，1〜3 位の受信箱が fused の上位 3 と一致するかは実行の間の一致で代える（probe は決定的）．"
        "4 位以下の probe した受信箱の数は結果の行に残らないので，候補が 6 でない問の数を記録する．",
    }
    lc.write_json(OUT / "g_l.json", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


def stage_top3() -> None:
    """6 候補の実行から，ce・検証・正誤が揃った後に 1〜3 位の候補だけの実行（top3）を作る."""
    for k in range(1, N_RUNS + 1):
        top: list[dict[str, Any]] = []
        for r in read_results(psup_dir(k) / "results.jsonl"):
            row = json.loads(json.dumps(r))
            if r.get("error") is None:
                row["owner_answer"]["candidates"] = row["owner_answer"]["candidates"][:N_ORIGINAL]
            top.append(row)
        lc.write_jsonl(top3_dir(k) / "results.jsonl", top)
        link(psup_dir(k) / "run_meta.json", top3_dir(k) / "run_meta.json")
        for name in ("ce_features.jsonl", "candidate_judgements.jsonl", "verify_features.jsonl"):
            lc.write_jsonl(
                top3_dir(k) / name, filter_index(lc.read_jsonl(psup_dir(k) / name), N_ORIGINAL)
            )


# ── 段階：verify-cstar ──────────────────────────────────────────────────────


def question_text_h5() -> dict[str, str]:
    """H5 の質問 ID → 質問文."""
    _, _, qset = lc.cs_eval.load_split(SPLIT)
    return dict(zip(qset.qids, qset.texts, strict=True))


def stage_verify_cstar(urls: Sequence[str], part: str) -> int:
    """C* の回答（part=orig．top_doc_ids の 5 通）か答え直し（part=re．6〜10 位）に検証を当てる．未了が残れば終了コード 3."""
    cfg, paths, _ = lc.cs_eval.load_split(SPLIT)
    views = load_inbox_views(cfg, paths)
    text = question_text_h5()
    plan = {p["key"]: p for p in lc.read_jsonl(CRE_PLAN)}
    pending = 0
    for k in range(1, N_RUNS + 1):
        run = cstar_dir(k) if part == "orig" else cre_dir(k)
        rows = [r for r in read_results(run / "results.jsonl") if r.get("error") is None]
        out_path = run / "verify_features.jsonl"
        done = {key for key, v in read_verify_rows(out_path).items() if is_final_row(v)}
        jobs = []
        for r in rows:
            if (r["qid"], 0) in done:
                continue
            ids = r["top_doc_ids"] if part == "orig" else plan[f"{k}|{r['qid']}"]["ids_6_10"]
            docs = [lc.retrieved_doc(views, d) for d in ids]
            answer = str(r.get("final_answer") or "")
            jobs.append(
                VerifyJob(
                    r["qid"],
                    0,
                    "central",
                    build_verify_messages(format_context(docs), text[r["qid"]], answer),
                    not answer.strip(),
                )
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        failed = asyncio.run(
            run_jobs(jobs, urls, lc.VERIFY_MODEL, verify_llm_config(cfg.llm), out_path)
        )
        final = read_verify_rows(out_path)
        pending += sum(
            not is_final_row(final.get((r["qid"], 0), {"error": "missing"})) for r in rows
        )
        print(json.dumps({"run": run.name, "n_todo": len(jobs), "n_failed_now": failed}))
    return EXIT_INCOMPLETE if pending else 0


# ── 段階：cre-plan・cre-generate・cre-build ──────────────────────────────────


def dev_tau_c() -> float:
    """dev で決めた C*_re の発動の閾値 τ_c（S1．dev_analysis.json．H5 では変えない）."""
    extras = json.loads(DEV_ANALYSIS.read_text("utf-8"))["extras_not_for_decision"]
    assert extras["cstar_form_star"] == "S1"
    return float(extras["cstar_forms"]["S1"]["tau_c"])


def stage_cre_plan() -> int:
    """C* の各回の回答の検証の得点が τ_c 未満の問（S1）に，BM25 の 6〜10 位の 5 通の一覧を作る（CPU）."""
    cfg, paths, qset = lc.cs_eval.load_split(SPLIT)
    central = load_central(cfg, paths)
    text = dict(zip(qset.qids, qset.texts, strict=True))
    tau_c = dev_tau_c()
    plan: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"tau_c": tau_c}
    for k in range(1, N_RUNS + 1):
        rows = [r for r in read_results(cstar_dir(k) / "results.jsonl") if r.get("error") is None]
        v = read_verify_rows(cstar_dir(k) / "verify_features.jsonl")
        fired = 0
        for r in rows:
            nw = bool(NOT_WRITTEN.search(str(r.get("final_answer") or "")))
            if cstar_trigger_score(v.get((r["qid"], 0), {}).get("v"), nw, "S1") >= tau_c:
                continue
            fired += 1
            top = [
                central.doc_ids[int(i)]
                for i in ranked_indices(central.scores(text[r["qid"]]), lc.CSTAR_DEPTH)
            ]
            if top[: lc.CSTAR_K] != list(r.get("top_doc_ids") or []):
                raise SystemExit(f"{r['qid']}: BM25 top 5 differs from the saved top_doc_ids")
            plan.append(
                {
                    "key": f"{k}|{r['qid']}",
                    "run": k,
                    "qid": r["qid"],
                    "ids_6_10": top[lc.CSTAR_K :],
                }
            )
        summary[f"r{k}"] = {"n": len(rows), "n_fired": fired, "fired_rate": fired / len(rows)}
    lc.write_jsonl(CRE_PLAN, plan)
    lc.write_json(OUT / "cre_plan.json", summary)
    print(json.dumps(summary, indent=1))
    return 0


def stage_cre_generate(urls: Sequence[str]) -> int:
    """発動した問の答え直し（BM25 の 6〜10 位の 5 通）を node の /v1/generate で生成する．未生成が残れば終了コード 3."""
    cfg, paths, _ = lc.cs_eval.load_split(SPLIT)
    views = load_inbox_views(cfg, paths)
    text = question_text_h5()
    items = [
        GenItem(
            f"cre{p['run']}",
            p["qid"],
            0,
            text[p["qid"]],
            [lc.doc_out(views, d) for d in p["ids_6_10"]],
        )
        for p in lc.read_jsonl(CRE_PLAN)
    ]
    summary = run_generation(items, urls, GEN_RECORDS)
    lc.write_json(OUT / "cre_generate_summary.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return EXIT_INCOMPLETE if summary["n_missing"] else 0


def stage_cre_build() -> int:
    """答え直しの実行のディレクトリ rj74h5_cstar_re_r{k}（発動した問だけ）を作る."""
    records = read_gen_records(GEN_RECORDS)
    n_failed = 0
    for k in range(1, N_RUNS + 1):
        saved = {r["qid"]: r for r in read_results(cstar_dir(k) / "results.jsonl")}
        out_rows: list[dict[str, Any]] = []
        for p in (p for p in lc.read_jsonl(CRE_PLAN) if p["run"] == k):
            rec = records.get(f"cre{k}|{p['qid']}|0")
            s = saved[p["qid"]]
            base = {
                "qid": p["qid"],
                "bank": s["bank"],
                "gold": s["gold"],
                "routing": "central_local",
                "answer_mode": "snippet_return_reanswer",
                "error": None,
                "top_doc_ids": p["ids_6_10"],
                "docs_sent_to_generator": len(p["ids_6_10"]),
            }
            if rec is None or rec["error"] is not None:
                n_failed += 1
                out_rows.append(
                    {**base, "generation_failed": True, "answer": "", "final_answer": ""}
                )
                continue
            out_rows.append(
                {
                    **base,
                    "generation_failed": False,
                    "answer": rec["answer"],
                    "final_answer": prompts.extract_free_answer(rec["answer"]),
                    "prompt_tokens": rec["prompt_tokens"],
                    "avg_logprob": rec.get("avg_logprob"),
                }
            )
        lc.write_jsonl(cre_dir(k) / "results.jsonl", out_rows)
        link(cstar_dir(k) / "run_meta.json", cre_dir(k) / "run_meta.json")
    print(json.dumps({"n_generation_failed": n_failed}))
    return 0


# ── 段階：g-jc ──────────────────────────────────────────────────────────────


def arm_names() -> list[str]:
    """H5 の採点の段で採点する全ての腕（p_sup の 6 候補・C*・答え直しの各 3 回）."""
    return [d.name for k in range(1, N_RUNS + 1) for d in (psup_dir(k), cstar_dir(k), cre_dir(k))]


def stage_g_jc() -> int:
    """G-JC（運用ルール 25）：H5 の採点の全ての腕の組を judge_agreement.json に書く．通らなければ終了コード 2."""
    start = lc.jae.parse_env_start(RJ5 / "env_start.txt")
    end = lc.jae.parse_env_start(RJ5 / "env_end.txt")
    env = EnvRecord(
        "lc_h5_post.sh judge（rj74_h5．wafl500〜509）", start.ollama_version, start.model_digest
    )
    arms = [build_arm(n, lc.jae.progress(n), [], env) for n in arm_names()]
    psi0 = estimate_psi0(arms)
    gate = gate_jc(arms, psi0["psi0"])
    out = {
        "psi0": psi0,
        "env_start": env.__dict__,
        "env_end": {"ollama_version": end.ollama_version, "model_digest": end.model_digest},
        "env_same_start_end": bool(
            start.ollama_version == end.ollama_version and start.model_digest == end.model_digest
        ),
        "arms_gate": gate,
    }
    lc.write_json(RJ5 / "judge_agreement.json", out)
    print(json.dumps({"passed": gate["passed"], "pairs": gate["pairs"]}, indent=1))
    return 0 if gate["passed"] else 2


# ── 段階：analyze ───────────────────────────────────────────────────────────


def write_derived(
    name: str,
    qids: Sequence[str],
    banks: Mapping[str, str],
    ok: Mapping[str, bool],
    answers: Mapping[str, str],
) -> Path:
    """腕の最終回答・正誤を rerun_variance・棄権の判定が読む形（results.jsonl・judgements.jsonl）で書く．ok に無い問は失敗した行にする."""
    rows: list[dict[str, Any]] = []
    judgements: list[dict[str, Any]] = []
    for q in qids:
        if q in ok:
            rows.append(
                {"qid": q, "bank": banks[q], "error": None, "final_answer": answers.get(q, "")}
            )
            # merge_judgements が読む欄．派生の回答には LCS 比を計算しない（正誤の集計だけに使う）
            judgements.append({"qid": q, "correct": bool(ok[q]), "answer_overlap_lcs": None})
        else:
            rows.append({"qid": q, "bank": banks[q], "error": "not available", "final_answer": ""})
    d = DERIVED / name
    lc.write_jsonl(d / "results.jsonl", rows)
    lc.write_jsonl(d / "judgements.jsonl", judgements)
    return d


def majority_mcnemar(y_a: F64Array, y_b: F64Array) -> dict[str, Any]:
    """3 回の多数決の正誤（3 回中 2 回以上）の McNemar の正確検定（b = a だけ正解，c = b だけ正解）."""
    maj_a, maj_b = y_a.sum(axis=0) >= 2, y_b.sum(axis=0) >= 2
    b, c = int((maj_a & ~maj_b).sum()), int((~maj_a & maj_b).sum())
    return {
        "b_only_first": b,
        "c_only_second": c,
        "p": mcnemar_exact(b, c),
        "acc_first": float(maj_a.mean()),
        "acc_second": float(maj_b.mean()),
    }


def interval_arrays(y_a: F64Array, y_b: F64Array, clusters: Sequence[str]) -> dict[str, Any]:
    """3 回 × 問 の 2 配列の差の 2 段の bootstrap（問のまま・受信箱で束ねた）と解析的な区間（10,000 回・種 74）."""
    boot = rv.two_stage_bootstrap(y_a, y_b, lc.BOOTSTRAP_SAMPLES, SEED)
    clustered = rv.two_stage_bootstrap(y_a, y_b, lc.BOOTSTRAP_SAMPLES, SEED, list(clusters))
    return {
        "delta": float(y_a.mean(axis=0).mean() - y_b.mean(axis=0).mean()),
        "bootstrap_two_stage_ci95": list(boot),
        "inbox_clustered_ci95": list(clustered),
        "analytic_ci95": rv.analytic_interval(y_a, y_b)["ci95"],
    }


def main_decision(low: float, high: float) -> str:
    """主の判定（事前登録 12.）：下端 > 0 で採用，上端 ≤ 0 で棄却，他は決まらない."""
    if low > 0:
        return "adopt"
    return "reject" if high <= 0 else "undecided"


def e2e_summary(runs: Sequence[Path]) -> dict[str, float]:
    """実行の row の e2e_s の中央値・p95・平均（成功した行）."""
    x = [
        float(r["timings"]["e2e_s"])
        for d in runs
        for r in read_results(d / "results.jsonl")
        if r.get("error") is None and r.get("timings")
    ]
    return {
        "median": float(np.median(x)),
        "p95": float(np.percentile(x, 95)),
        "mean": float(np.mean(x)),
        "n": len(x),
    }


def docs_of(cands: Sequence[Mapping[str, Any]]) -> set[str]:
    """候補の文脈の文書 ID の和集合."""
    return {d for c in cands for d in c["context_doc_ids"]}


def analyze_run(
    k: int, tau_star: float, tau_c: float
) -> tuple[dict[str, Any], dict[str, Path], dict[str, float], dict[str, str]]:
    """k 回目の p_sup・C* から P-rrf・P_re・P_rand・C*_re を作り，併記の値・派生の実行・P_rand の期待値・質問 → 受信箱を返す."""
    selector = load_selector(lc.SELECTOR)[1]
    assert selector is not None
    q3 = load_questions(
        top3_dir(k),
        need_answer_features=False,
        verify_features=top3_dir(k) / "verify_features.jsonl",
    )
    q6 = load_questions(
        psup_dir(k),
        need_answer_features=False,
        verify_features=psup_dir(k) / "verify_features.jsonl",
    )
    n = len(q3)
    qids = [q.qid for q in q3]
    banks = {q.qid: q.bank for q in q3}
    rows6 = {r["qid"]: r for r in read_results(psup_dir(k) / "results.jsonl")}
    has = np.array([bool(q3[i].sources) and len(q6[i].sources) >= N_ORIGINAL for i in range(n)])
    p3 = [selector.probabilities(q) if q.sources else [] for q in q3]
    p6 = [selector.probabilities(q) if q.sources else [] for q in q6]
    choice3 = [choose_index(p) if p else 0 for p in p3]
    p_hat = np.array([max(p) if p else 1.0 for p in p3], dtype=np.float64)
    a_orig = np.array(
        [float(q.correct[c]) if p else 0.0 for q, c, p in zip(q3, choice3, p3, strict=True)]
    )
    new_idx = [rnew_choice(p6[i], N_ORIGINAL, choice3[i]) if p6[i] else 0 for i in range(n)]
    a_new = np.array([float(q6[i].correct[new_idx[i]]) if p6[i] else 0.0 for i in range(n)])
    fired = (p_hat < tau_star).astype(np.float64) * np.array(
        [len(q.sources) > N_ORIGINAL for q in q6]
    )
    p_re = reexplore_outcomes(a_orig, a_new, fired)
    r_hat = float(fired[has].mean())
    p_rand = rand_expectation(a_orig, a_new, r_hat)
    # C*・C*_re（dev の τ_c・S1）
    c_rows = {r["qid"]: r for r in read_results(cstar_dir(k) / "results.jsonl")}
    banks.update({q: str(r["bank"]) for q, r in c_rows.items()})
    c_ok = lc.correct_map(cstar_dir(k))
    re_rows = {r["qid"]: r for r in read_results(cre_dir(k) / "results.jsonl")}
    re_ok = lc.correct_map(cre_dir(k))
    v_c = read_verify_rows(cstar_dir(k) / "verify_features.jsonl")
    v_re = read_verify_rows(cre_dir(k) / "verify_features.jsonl")
    ok_c: dict[str, bool] = {}
    ok_cre: dict[str, bool] = {}
    ans_c: dict[str, str] = {}
    ans_cre: dict[str, str] = {}
    n_c_fired = n_c_switched = 0
    for q, r in c_rows.items():
        if r.get("error") is not None:
            continue
        ok_c[q] = c_ok.get(q, False)
        nw = bool(NOT_WRITTEN.search(str(r.get("final_answer") or "")))
        v_orig = v_c.get((q, 0), {}).get("v")
        is_fired = cstar_trigger_score(v_orig, nw, "S1") < tau_c
        use = False
        if is_fired and q in re_rows and not re_rows[q].get("generation_failed"):
            nw_re = bool(NOT_WRITTEN.search(str(re_rows[q].get("final_answer") or "")))
            use = cstar_prefers_reanswer(v_orig, v_re.get((q, 0), {}).get("v"), nw, nw_re)
        n_c_fired += int(is_fired)
        n_c_switched += int(use)
        ok_cre[q] = re_ok.get(q, False) if use else ok_c[q]
        ans_c[q] = str(r.get("final_answer") or "")
        ans_cre[q] = str(re_rows[q].get("final_answer") or "") if use else ans_c[q]
    # 分解・露出・待ち時間の部品
    f = fired > 0
    switched = f & np.array([ni >= N_ORIGINAL for ni in new_idx])
    owner_new = np.array(
        [bool(switched[i]) and q6[i].sources[new_idx[i]] == q6[i].bank for i in range(n)]
    )
    docs: dict[str, set[str]] = {"P_rrf": set(), "P_re": set(), "C_star": set(), "C_star_re": set()}
    per_q_docs_re: list[int] = []
    node_max_4_6: list[float] = []
    for i, q in enumerate(qids):
        if not has[i]:
            continue
        cands = rows6[q]["owner_answer"]["candidates"]
        d3 = docs_of(cands[:N_ORIGINAL])
        d_re = d3 | docs_of(cands[N_ORIGINAL:]) if f[i] else d3
        docs["P_rrf"] |= d3
        docs["P_re"] |= d_re
        per_q_docs_re.append(len(d_re))
        if f[i]:
            by_source = {str(na["source"]): na for na in rows6[q].get("node_answers") or []}
            times = [
                float(by_source[str(c["source"])]["duration_s"])
                for c in cands[N_ORIGINAL:]
                if str(c["source"]) in by_source
            ]
            node_max_4_6.append(max(times) if times else 0.0)
    for r in c_rows.values():
        if r.get("error") is None:
            docs["C_star"] |= set(r.get("top_doc_ids") or [])
            docs["C_star_re"] |= set(r.get("top_doc_ids") or [])
    for r in re_rows.values():
        docs["C_star_re"] |= set(r.get("top_doc_ids") or [])
    meta = json.loads((Path(LIVE_PSUP.format(k=k)) / "run_meta.json").read_text("utf-8"))
    total_docs = int(sum(s["n_docs"] for s in meta["sources"]))
    verify_s = [
        float(x["total_duration_s"])
        for x in read_verify_rows(psup_dir(k) / "verify_features.jsonl").values()
        if x.get("total_duration_s")
    ]
    info: dict[str, Any] = {
        "run": k,
        "n_questions": int(has.sum()),
        "acc_P_rrf": float(a_orig[has].mean()),
        "acc_P_re": float(p_re[has].mean()),
        "acc_P_rand": float(p_rand[has].mean()),
        "acc_C_star": float(np.mean(list(ok_c.values()))),
        "acc_C_star_re": float(np.mean(list(ok_cre.values()))),
        "fired_rate_P": r_hat,
        "fired_rate_P_exceeds_0.25": bool(r_hat > FIRED_RATE_NOTE_LIMIT),
        "n_fired_P": int(f[has].sum()),
        "n_switched_P": int(switched.sum()),
        "gain_wrong_to_right": int((switched & (a_orig == 0) & (a_new == 1)).sum()),
        "loss_right_to_wrong": int((switched & (a_orig == 1) & (a_new == 0)).sum()),
        "both_right": int((switched & (a_orig == 1) & (a_new == 1)).sum()),
        "both_wrong": int((switched & (a_orig == 0) & (a_new == 0)).sum()),
        "gain_with_owner_new_candidate": int(
            (switched & (a_orig == 0) & (a_new == 1) & owner_new).sum()
        ),
        "n_fired_C": n_c_fired,
        "fired_rate_C": n_c_fired / len(ok_c),
        "n_switched_C_to_reanswer": n_c_switched,
        "exposure_E_any": {
            "total_docs": total_docs,
            **{a: len(d) / total_docs for a, d in docs.items()},
        },
        "docs_per_question_P_re_mean": float(np.mean(per_q_docs_re)),
        "docs_per_question_P_rrf": N_ORIGINAL * 5,
        "extra_latency_P_re_counterfactual_s_per_fired": {
            "node_max_4_6_mean": float(np.mean(node_max_4_6)) if node_max_4_6 else None,
            "verify_call_median": float(np.median(verify_s)) if verify_s else None,
        },
    }
    chosen = {
        "P_rrf": [choice3[i] for i in range(n)],
        "P_re": [new_idx[i] if f[i] else choice3[i] for i in range(n)],
    }
    answers = {
        a: {
            q: str(rows6[q]["owner_answer"]["candidates"][chosen[a][i]]["answer"])
            for i, q in enumerate(qids)
            if has[i]
        }
        for a in chosen
    }
    ok_p = {"P_rrf": a_orig, "P_re": p_re}
    dirs = {
        a: write_derived(
            f"{a}_r{k}",
            qids,
            banks,
            {q: bool(ok_p[a][i]) for i, q in enumerate(qids) if has[i]},
            answers[a],
        )
        for a in chosen
    }
    dirs["C_star"] = cstar_dir(k)
    dirs["C_star_re"] = write_derived(f"C_star_re_r{k}", sorted(c_rows), banks, ok_cre, ans_cre)
    rand = {q: float(p_rand[i]) for i, q in enumerate(qids) if has[i]}
    return info, dirs, rand, banks


def score_section(dirs: Mapping[str, Sequence[Path]], qids: Sequence[str]) -> dict[str, Any]:
    """CRAG 式の得点（λ = 1．E3 の score_section と同じ関数）：全ての腕の 3 分類・得点と，主・副の差の 2 段の bootstrap（記述）．

    棄権の判定は最終回答に当てた labels/（lc_h5_post.sh abstain）．判定不能は不正解として数える（unjudged_as_incorrect）．
    """
    tables = {
        a: [b1.unjudged_as_incorrect(fe.build_central_table(d, LABELS, qids)) for d in runs]
        for a, runs in dirs.items()
    }
    y = {a: np.stack([b1.score_stat(t, 1.0).num for t in ts]) for a, ts in tables.items()}

    def diff(a: str, b: str) -> dict[str, Any]:
        """腕 a − 腕 b の得点の差と 2 段の bootstrap の区間."""
        low, high = rv.two_stage_bootstrap(y[a], y[b], lc.BOOTSTRAP_SAMPLES, SEED)
        return {"diff": float(y[a].mean() - y[b].mean()), "bootstrap_two_stage_ci95": [low, high]}

    return {
        "lambda": 1.0,
        "composition": {
            a: b1.mean_composition([b1.composition(t) for t in ts]) for a, ts in tables.items()
        },
        "score_diff": {
            "P_re_minus_P_rrf": diff("P_re", "P_rrf"),
            "P_re_minus_C_star_re": diff("P_re", "C_star_re"),
            "C_star_re_minus_C_star": diff("C_star_re", "C_star"),
            "P_rrf_minus_C_star": diff("P_rrf", "C_star"),
        },
    }


def stage_analyze() -> int:
    """判定（主・副）と併記を計算して analysis.json を書く．G-JC・G-L の通過は別のファイル（評価者が読む）."""
    dev = json.loads(DEV_ANALYSIS.read_text("utf-8"))
    tau_star, tau_c = float(dev["tau_star"]), dev_tau_c()
    stage_top3()
    per_run: list[dict[str, Any]] = []
    dirs: dict[str, list[Path]] = {"P_rrf": [], "P_re": [], "C_star": [], "C_star_re": []}
    rand_by_run: list[dict[str, float]] = []
    inbox_of_qid: dict[str, str] = {}
    for k in range(1, N_RUNS + 1):
        info, d, rand, banks = analyze_run(k, tau_star, tau_c)
        per_run.append(info)
        rand_by_run.append(rand)
        inbox_of_qid.update(banks)
        for name, path in d.items():
            dirs[name].append(path)
    main = rv.evaluate({"P": dirs["P_re"], "C": dirs["P_rrf"]}, inbox_of_qid, seed=SEED)
    qids_all, y, _ = rv.build_matrices(dirs)
    clusters = [inbox_of_qid[q] for q in qids_all]
    y_rand = np.array([[rand_by_run[k][q] for q in qids_all] for k in range(N_RUNS)])
    boot, ana = main["bootstrap_two_stage"]["ci95"], main["analytic"]["ci95"]
    cre = rv.evaluate({"P": dirs["P_re"], "C": dirs["C_star_re"]}, inbox_of_qid, seed=SEED)
    cre_boot, cre_ana = cre["bootstrap_two_stage"]["ci95"], cre["analytic"]["ci95"]
    maj = majority_mcnemar(y["P_re"], y["C_star_re"])
    result: dict[str, Any] = {
        "tau_star": tau_star,
        "tau_c": tau_c,
        "main_P_re_minus_P_rrf": {
            "n_questions": main["n_questions"],
            "delta": main["delta"],
            "bootstrap_two_stage_ci95": boot,
            "analytic_ci95": ana,
            "inbox_clustered_ci95": main["also_inbox_clustered_bootstrap"]["ci95"],
            "decision_by_bootstrap_two_stage": main_decision(*boot),
            "decision_by_analytic": main_decision(*ana),
            "accuracy_by_run": main["accuracy_by_run"],
            "full_evaluate": main,
        },
        "secondary": {
            "P_re_minus_C_star_re": {
                "n_questions": cre["n_questions"],
                "delta": cre["delta"],
                "bootstrap_two_stage_ci95": cre_boot,
                "analytic_ci95": cre_ana,
                "non_inferiority": rv.decide_non_inferiority(
                    cre_boot[0], cre_ana[0], NON_INFERIORITY_DELTA
                ),
                "superior": bool(cre_boot[0] > 0 and cre_ana[0] > 0 and maj["p"] < SUPERIOR_ALPHA),
                "majority_mcnemar": maj,
            },
            "P_re_minus_P_rand": interval_arrays(y["P_re"], y_rand, clusters),
            "C_star_re_minus_C_star": interval_arrays(y["C_star_re"], y["C_star"], clusters),
            "P_rrf_minus_C_star": {
                **interval_arrays(y["P_rrf"], y["C_star"], clusters),
                "E3_reference": E3_REPORTED,
            },
        },
        "per_run": per_run,
        "accuracy_all_arms_common_questions": {a: [float(v) for v in y[a].mean(axis=1)] for a in y},
        "n_questions_all_arms": len(qids_all),
        "latency": {
            "E3_H3_P_rrf_e2e_s": e2e_summary(E3_P_RRF_RUNS),
            "H5_p_sup_live_e2e_s_6_candidates": e2e_summary(
                [Path(LIVE_PSUP.format(k=k)) for k in range(1, N_RUNS + 1)]
            ),
            "H5_C_star_live_e2e_s": e2e_summary(
                [Path(LIVE_CSTAR.format(k=k)) for k in range(1, N_RUNS + 1)]
            ),
            "note": "反実仮想の見積もり．P_re の 2 往復目 ＝ 4〜6 位の node の時間の最大 ＋ 検証 1 回．上位集合の実行は 6 生成を同時に流すので 1〜3 位の待ち時間は m = 3 より長く出うる．",
        },
        "requests_per_question": {
            "probe": 24,
            "P_rrf_owner_answer": N_ORIGINAL,
            "P_re_owner_answer_mean": N_ORIGINAL
            * (1 + float(np.mean([p["fired_rate_P"] for p in per_run]))),
            "P_rrf_verify_calls": N_ORIGINAL,
            "P_re_verify_calls_mean": N_ORIGINAL
            * (1 + float(np.mean([p["fired_rate_P"] for p in per_run]))),
            "C_star": 1,
            "C_star_re_mean_generation_plus_verify": 2
            + 2 * float(np.mean([p["fired_rate_C"] for p in per_run])),
            "note": "P_re・C*_re の要求数は反実仮想の計算（オフラインの再生）．C* は生成 1 ＋ 検証 1，発動した問は答え直し 1 ＋ 検証 1 を足す．",
        },
        "offline_replay_parts": ["P_rrf", "P_re", "P_rand", "C_star_re"],
    }
    if all((LABELS / d.name).exists() for runs in dirs.values() for d in runs):
        result["truthfulness_score"] = score_section(dirs, qids_all)
    lc.write_json(OUT / "analysis.json", result)
    short = {k: result[k] for k in ("main_P_re_minus_P_rrf", "secondary")}
    short["main_P_re_minus_P_rrf"] = {
        k: v for k, v in short["main_P_re_minus_P_rrf"].items() if k != "full_evaluate"
    }
    print(json.dumps({**short, "per_run": per_run}, indent=1, ensure_ascii=False, default=str))
    return 0


def main() -> int:
    """サブコマンドの振り分け."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("prep", "cre-plan", "cre-build", "g-jc", "analyze"):
        sub.add_parser(name)
    v = sub.add_parser("verify-cstar")
    v.add_argument("--part", choices=("orig", "re"), required=True)
    v.add_argument("--url", action="append", required=True)
    g = sub.add_parser("cre-generate")
    g.add_argument("--node-url", action="append", required=True)
    args = parser.parse_args()
    if args.cmd == "prep":
        return stage_prep()
    if args.cmd == "verify-cstar":
        return stage_verify_cstar(args.url, args.part)
    if args.cmd == "cre-plan":
        return stage_cre_plan()
    if args.cmd == "cre-generate":
        return stage_cre_generate(args.node_url)
    if args.cmd == "cre-build":
        return stage_cre_build()
    if args.cmd == "g-jc":
        return stage_g_jc()
    return stage_analyze()


if __name__ == "__main__":
    sys.exit(main())
