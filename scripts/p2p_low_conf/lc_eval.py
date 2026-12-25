"""Iteration 74（p2p.low_confidence_reexplore）：V2 の確率が低い問だけ probe の 4〜6 位の受信箱の回答を足して選び直す段の dev のオフラインの評価．

使い方（リポジトリの直下．段階ごとに順に流す．駆動は scripts/p2p_low_conf/lc_chain.sh．gpu4 の GPU は使わない．運用ルール 13・14）:
    uv run python scripts/p2p_low_conf/lc_eval.py plan                    # 4〜6 位の候補・C* の BM25 の 6〜10 位・G0 の標本の一覧（CPU）
    uv run python scripts/p2p_low_conf/lc_eval.py generate --part g0|main --node-url URL...   # node の /v1/generate で生成
    uv run python scripts/p2p_low_conf/lc_eval.py g0                      # G0（再構成の確かめ）
    uv run python scripts/p2p_low_conf/lc_eval.py build                   # 新しい候補・C* の答え直しの実行のディレクトリ（rj74_dev_*）
    uv run python scripts/p2p_low_conf/lc_eval.py verify-cstar --url URL...   # C* の回答・答え直しの検証の得点 v（gemma4）
    uv run python scripts/p2p_low_conf/lc_eval.py analyze                 # G-R・G-K・G-D と併記（採点・検証の後）
出力は results/p2p_low_conf/ と results/rj74_dev_rejudge/ の下だけ．既存の results は書き換えない（元の実行は symlink で参照する）．
統計は既存の実装：`atrium.verdict.paired_bootstrap_ci`・`atrium.rerun_variance.two_stage_bootstrap`・`atrium.analysis.mcnemar_exact`．
V2 の確率・選択は `atrium.answer_select_eval`（LinearSelector・load_questions），R-new などの規則・発動・交差検証は `atrium.low_conf_reexplore`．
これは `answer.aggregate` の実機の経路には載せていないオフラインの再生である（運用ルール 11）．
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

from atrium import prompts
from atrium.acl_eval import load_central
from atrium.analysis import read_results
from atrium.answer_select_eval import (
    FEATURE_NAMES,
    NOT_WRITTEN,
    LinearSelector,
    QuestionCandidates,
    choose_index,
    load_questions,
    load_selector,
)
from atrium.answer_verify import (
    VerifyJob,
    build_verify_messages,
    is_final_row,
    read_verify_rows,
    run_jobs,
    verify_llm_config,
)
from atrium.arrays import F64Array
from atrium.dp_advert_replay import candidate_features, generated_candidate
from atrium.hybrid import ranked_indices
from atrium.inbox_context_eval import (
    GenItem,
    InboxView,
    load_inbox_views,
    read_ce_cache,
    read_gen_records,
    retrieve,
    run_generation,
)
from atrium.judge_agreement import EnvRecord, build_arm, estimate_psi0, gate_jc
from atrium.low_conf_reexplore import (
    RATE_GRID,
    cross_validated_reexplore,
    cstar_prefers_reanswer,
    cstar_trigger_score,
    pick_rate_and_tau,
    question_folds,
    rand_expectation,
    reexplore_outcomes,
    rjoint_choice,
    rnew_choice,
    rsep_choice,
    trigger_threshold,
)
from atrium.prompts import format_context
from atrium.protocol import DocOut
from atrium.rerun_variance import two_stage_bootstrap
from atrium.store import RetrievedDoc
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "p2p_ce_shortlist"))
import cs_eval  # noqa: E402  dev の質問・fused の上位の受信箱・ce の cache（Iteration 72）

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "judge_provenance"))
import judge_agreement_eval as jae  # noqa: E402  env_start.txt の読み取り・進捗の場所（Iteration 73）

OUT = Path("results/p2p_low_conf")
PLAN = OUT / "plan"
RJ = Path("results/rj74_dev_rejudge")
SIX = OUT / "dev_six"
NEW_CANDS = PLAN / "new_cands.jsonl"
CSTAR_PLAN = PLAN / "cstar_plan.jsonl"
G0_SAMPLE = PLAN / "g0_sample.json"
GEN_RECORDS = PLAN / "gen_records.jsonl"
ORIG_RUN = Path("results/p2p_rt_dev_p_rrf")
CSTAR_RUN = Path("results/d0010_e3_dev_rb")
SELECTOR = Path("results/d0009_b3_verify/answer_verifier_selector.json")
RJ73 = Path("results/rj73_dev_rejudge")
VERIFY_MODEL = "gemma4-12b-it-qat"
# 足す候補は probe の fused の 4〜6 位（k = 3 に固定）．C* の答え直しは BM25 の 6〜10 位の 5 通
FIRST_NEW_RANK = 4
N_NEW = 3
CSTAR_K = 5
CSTAR_DEPTH = 10
SEED = 74
G0_SAMPLE_SIZE = 300
G0_MIN_TOKEN_MATCH = 0.99
BOOTSTRAP_SAMPLES = 10_000
# G-D：CV の P_re − P-rrf の下限（2,948 問で 9 問）
G_D_MIN_DELTA = 0.003
# G-R で再現する指示の数値（H3 の r2．下位 10%）と許容
G_R_EXPECTED = {"p2p": 0.347, "cstar": 0.623, "contribution": -0.0276, "tol": 0.005}
G_R_EXPECTED_REST = {"p2p": 0.848, "cstar": 0.831, "contribution": 0.0149}
G_R_EXPECTED_OWNER_OUT = {"total": 159, "bottom10": 74, "bottom20": 110, "tol": 3}
BOTTOM_SHARES = (0.05, 0.10, 0.15, 0.20)
EXIT_INCOMPLETE = 3


# ── 入出力の部品 ─────────────────────────────────────────────────────────────


def write_json(path: Path, obj: Any) -> None:
    """JSON を整形して書く（親ディレクトリも作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """jsonl を読む（無ければ空）．"""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """jsonl を書く（親ディレクトリも作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


def doc_inbox(doc_id: str) -> str:
    """文書 ID（`<受信箱>/<フォルダ>/<番号>.`）の受信箱の名前．"""
    return doc_id.split("/", 1)[0]


def doc_out(views: Mapping[str, InboxView], doc_id: str) -> DocOut:
    """生成の要求に載せる文書（題・本文．score は使われない）．"""
    view = views[doc_inbox(doc_id)]
    row = view.row_of[doc_id]
    return DocOut(doc_id=doc_id, title=view.titles[row], content=view.contents[row], score=0.0)


def retrieved_doc(views: Mapping[str, InboxView], doc_id: str) -> RetrievedDoc:
    """検証の文脈に載せる文書（題・本文）．"""
    view = views[doc_inbox(doc_id)]
    row = view.row_of[doc_id]
    return RetrievedDoc(doc_id, view.titles[row], view.contents[row], 0.0)


# ── 段階：plan ──────────────────────────────────────────────────────────────


def stage_plan() -> int:
    """4〜6 位の候補（文脈・top_score・bm25_max・rrf_max）・C* の BM25 の上位 10 通・G0 の標本を作る（CPU）．"""
    cfg, paths, qset = cs_eval.load_split("dev")
    inp = cs_eval.load_inputs("dev")
    if [str(q) for q in qset.qids] != inp["qids"]:
        raise SystemExit("query order differs from the stored offline inputs")
    views = load_inbox_views(cfg, paths)
    k = cfg.data.require_enronqa().k_context
    depth = cfg.retrieval.fusion_depth
    cands: list[dict[str, Any]] = []
    for qi, qid in enumerate(inp["qids"]):
        for rank in range(FIRST_NEW_RANK, FIRST_NEW_RANK + N_NEW):
            g = int(inp["order"][qi, rank - 1])
            name = inp["names"][g]
            r = retrieve(views[name], qset.emb[qi], qset.texts[qi], depth)
            cands.append(
                {
                    "uid": len(cands),
                    "qid": qid,
                    "source": name,
                    "rank": rank,
                    "probe_fused": float(inp["fused"][qi, g]),
                    **candidate_features(views[name], r, k, depth),
                }
            )
    write_jsonl(NEW_CANDS, cands)
    central = load_central(cfg, paths)
    saved = {r["qid"]: r for r in read_results(CSTAR_RUN / "results.jsonl")}
    cstar: list[dict[str, Any]] = []
    for qi, qid in enumerate(inp["qids"]):
        top = [
            central.doc_ids[int(i)]
            for i in ranked_indices(central.scores(qset.texts[qi]), CSTAR_DEPTH)
        ]
        cstar.append(
            {
                "qid": qid,
                "top5": top[:CSTAR_K],
                "ids_6_10": top[CSTAR_K:],
                "saved_top5": list(saved[qid].get("top_doc_ids") or []),
            }
        )
    write_jsonl(CSTAR_PLAN, cstar)
    rng = np.random.default_rng(SEED)
    orig_rows = [r for r in read_results(ORIG_RUN / "results.jsonl") if r.get("error") is None]
    pairs = [(r["qid"], i) for r in orig_rows for i in range(len(r["owner_answer"]["candidates"]))]
    pick = rng.choice(len(pairs), size=G0_SAMPLE_SIZE, replace=False)
    c_pick = rng.choice(len(inp["qids"]), size=G0_SAMPLE_SIZE, replace=False)
    write_json(
        G0_SAMPLE,
        {
            "orig_candidates": [list(pairs[int(i)]) for i in sorted(pick)],
            "cstar_qids": [inp["qids"][int(i)] for i in sorted(c_pick)],
        },
    )
    summary = {
        "n_questions": len(inp["qids"]),
        "n_new_candidates": len(cands),
        "n_cstar_plan": len(cstar),
        "k_context": k,
        "fusion_depth": depth,
    }
    write_json(PLAN / "plan.json", summary)
    print(json.dumps(summary, indent=1))
    return 0


# ── 段階：generate ───────────────────────────────────────────────────────────


def question_text_of() -> dict[str, str]:
    """dev の質問 ID → 質問文．"""
    _, _, qset = cs_eval.load_split("dev")
    return dict(zip(qset.qids, qset.texts, strict=True))


def g0_items(views: Mapping[str, InboxView], text: Mapping[str, str]) -> list[GenItem]:
    """G0 (iii)(iv) の標本の生成の入力：元の候補（保存した文脈）と C* の元の回答（BM25 の上位 5 通）．"""
    sample = json.loads(G0_SAMPLE.read_text("utf-8"))
    rows = {r["qid"]: r for r in read_results(ORIG_RUN / "results.jsonl")}
    items: list[GenItem] = []
    for qid, index in sample["orig_candidates"]:
        cand = rows[qid]["owner_answer"]["candidates"][index]
        docs = [doc_out(views, d) for d in cand["context_doc_ids"]]
        items.append(GenItem("g0p", qid, int(index), text[qid], docs))
    plan = {p["qid"]: p for p in read_jsonl(CSTAR_PLAN)}
    for qid in sample["cstar_qids"]:
        items.append(
            GenItem("g0c", qid, 0, text[qid], [doc_out(views, d) for d in plan[qid]["top5"]])
        )
    return items


def main_items(views: Mapping[str, InboxView], text: Mapping[str, str]) -> list[GenItem]:
    """本番の生成の入力：4〜6 位の候補（key は new|qid|uid）と C* の答え直し（key は cre|qid|0）．"""
    items = [
        GenItem(
            "new",
            c["qid"],
            int(c["uid"]),
            text[c["qid"]],
            [doc_out(views, d) for d in c["context_doc_ids"]],
        )
        for c in read_jsonl(NEW_CANDS)
    ]
    items += [
        GenItem("cre", p["qid"], 0, text[p["qid"]], [doc_out(views, d) for d in p["ids_6_10"]])
        for p in read_jsonl(CSTAR_PLAN)
    ]
    return items


def stage_generate(urls: Sequence[str], part: str) -> int:
    """未生成の入力を node の /v1/generate へ送る（gen_records.jsonl．済んだ件は飛ばす）．未生成が残れば終了コード 3．"""
    cfg, paths, _ = cs_eval.load_split("dev")
    views = load_inbox_views(cfg, paths)
    text = question_text_of()
    items = g0_items(views, text) if part == "g0" else main_items(views, text)
    summary = run_generation(items, urls, GEN_RECORDS)
    write_json(PLAN / f"generate_{part}_summary.json", summary)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return EXIT_INCOMPLETE if summary["n_missing"] else 0


# ── 段階：g0 ────────────────────────────────────────────────────────────────


def stage_g0() -> int:
    """G0：(i) fused の上位 3 が実機の選択と一致 (ii) 4〜6 位の文脈が ce の cache の文書と一致 (iii)(iv) 生成し直した prompt_tokens の一致 ≥ 99%．"""
    inp = cs_eval.load_inputs("dev")
    rows = {r["qid"]: r for r in read_results(ORIG_RUN / "results.jsonl") if r.get("error") is None}
    n_sel = n_sel_same = 0
    fused_diff: list[float] = []
    for qi, qid in enumerate(inp["qids"]):
        row = rows.get(qid)
        if row is None:
            continue
        mine = [int(g) for g in inp["order"][qi, :3]]
        n_sel += 1
        n_sel_same += {inp["names"][g] for g in mine} == set(row["selected_sources"])
        scores = row["probe_selected_scores"]
        for g in mine:
            fused_diff.append(
                abs(float(inp["fused"][qi, g]) - float(scores[inp["names"][g]]["fused"]))
            )
    cache = read_ce_cache(cs_eval.CE_CACHE["dev"])
    new_cands = read_jsonl(NEW_CANDS)
    n_ctx_same = sum(
        (c["qid"], c["source"]) in cache
        and cache[(c["qid"], c["source"])][0] == c["context_doc_ids"]
        for c in new_cands
    )
    records = read_gen_records(GEN_RECORDS)
    sample = json.loads(G0_SAMPLE.read_text("utf-8"))
    n_p = tok_p = ans_p = 0
    for qid, index in sample["orig_candidates"]:
        rec = records.get(f"g0p|{qid}|{index}")
        if rec is None or rec["error"] is not None:
            continue
        row = rows[qid]
        cand = row["owner_answer"]["candidates"][index]
        node = next(n for n in row["node_answers"] if n["source"] == cand["source"])
        n_p += 1
        tok_p += int(rec["prompt_tokens"]) == int(node["prompt_tokens"])
        ans_p += prompts.extract_free_answer(rec["answer"]) == cand["answer"]
    cstar_rows = {r["qid"]: r for r in read_results(CSTAR_RUN / "results.jsonl")}
    n_c = tok_c = ans_c = 0
    for qid in sample["cstar_qids"]:
        rec = records.get(f"g0c|{qid}|0")
        if rec is None or rec["error"] is not None:
            continue
        n_c += 1
        tok_c += int(rec["prompt_tokens"]) == int(cstar_rows[qid]["prompt_tokens"])
        ans_c += prompts.extract_free_answer(rec["answer"]) == cstar_rows[qid]["final_answer"]
    plan = read_jsonl(CSTAR_PLAN)
    n_top5_same = sum(p["top5"] == p["saved_top5"] for p in plan)
    out: dict[str, Any] = {
        "i_top3_selection": {"n": n_sel, "n_same": n_sel_same, "passed": n_sel == n_sel_same},
        "i_probe_fused_abs_diff_max": max(fused_diff),
        "ii_new_context_vs_ce_cache": {
            "n": len(new_cands),
            "n_same": int(n_ctx_same),
            "passed": int(n_ctx_same) == len(new_cands),
        },
        "iii_orig_candidates_regenerated": {
            "n": n_p,
            "n_prompt_tokens_equal": tok_p,
            "token_match_rate": tok_p / max(n_p, 1),
            "n_answer_identical": ans_p,
            "passed": n_p == G0_SAMPLE_SIZE and tok_p / max(n_p, 1) >= G0_MIN_TOKEN_MATCH,
        },
        "iv_cstar_regenerated": {
            "n": n_c,
            "n_prompt_tokens_equal": tok_c,
            "token_match_rate": tok_c / max(n_c, 1),
            "n_answer_identical": ans_c,
            "passed": n_c == G0_SAMPLE_SIZE and tok_c / max(n_c, 1) >= G0_MIN_TOKEN_MATCH,
        },
        "cstar_bm25_top5_vs_saved_top_doc_ids": {"n": len(plan), "n_same": n_top5_same},
    }
    out["g0_passed"] = bool(
        out["i_top3_selection"]["passed"]
        and out["ii_new_context_vs_ce_cache"]["passed"]
        and out["iii_orig_candidates_regenerated"]["passed"]
        and out["iv_cstar_regenerated"]["passed"]
    )
    write_json(OUT / "g0.json", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


# ── 段階：build ─────────────────────────────────────────────────────────────


def link_original(src: Path, dst: Path, names: Sequence[str]) -> None:
    """元の実行のファイルを dst に symlink で参照する（あるものだけ．元は書き換えない）．"""
    dst.mkdir(parents=True, exist_ok=True)
    for name in names:
        link = dst / name
        if (src / name).exists() and not link.exists():
            link.symlink_to((src / name).resolve())


def stage_build() -> int:
    """採点・検証の入力の実行のディレクトリを作る：rj74_dev_{orig,cstar}（symlink）・rj74_dev_new・rj74_dev_cstar_re．"""
    link_original(
        ORIG_RUN,
        RJ / "rj74_dev_orig",
        ("results.jsonl", "run_meta.json", "ce_features.jsonl", "verify_features.jsonl"),
    )
    link_original(CSTAR_RUN, RJ / "rj74_dev_cstar", ("results.jsonl", "run_meta.json"))
    records = read_gen_records(GEN_RECORDS)
    cache = read_ce_cache(cs_eval.CE_CACHE["dev"])
    gold = {r["qid"]: r for r in read_results(ORIG_RUN / "results.jsonl")}
    by_qid: dict[str, list[dict[str, Any]]] = {}
    ce_rows: list[dict[str, Any]] = []
    n_failed = 0
    for c in read_jsonl(NEW_CANDS):
        cand = generated_candidate(c, records.get(f"new|{c['qid']}|{c['uid']}"))
        cand["probe_fused"] = c["probe_fused"]
        cand["rank"] = c["rank"]
        n_failed += int(cand["generation_failed"])
        by_qid.setdefault(c["qid"], []).append(cand)
        ids, scores = cache[(c["qid"], c["source"])]
        if ids != c["context_doc_ids"]:
            raise SystemExit(
                f"{c['qid']}/{c['source']}: cached ce documents differ from the context"
            )
        ce_rows.append(
            {
                "qid": c["qid"],
                "index": len(by_qid[c["qid"]]) - 1,
                "source": c["source"],
                "ce_max": max(scores),
                "ce_top1": scores[0],
            }
        )
    new_rows = [
        {
            "qid": qid,
            "bank": gold[qid]["bank"],
            "gold": gold[qid]["gold"],
            "routing": "bm25_probe",
            "answer_mode": "owner_answer",
            "error": None,
            "owner_answer": {"candidates": cands},
        }
        for qid, cands in by_qid.items()
    ]
    new_dir = RJ / "rj74_dev_new"
    write_jsonl(new_dir / "results.jsonl", new_rows)
    write_jsonl(new_dir / "ce_features.jsonl", ce_rows)
    cstar_rows = {r["qid"]: r for r in read_results(CSTAR_RUN / "results.jsonl")}
    re_rows: list[dict[str, Any]] = []
    n_re_failed = 0
    for p in read_jsonl(CSTAR_PLAN):
        saved = cstar_rows[p["qid"]]
        rec = records.get(f"cre|{p['qid']}|0")
        failed = rec is None or rec["error"] is not None
        n_re_failed += int(failed)
        base = {
            "qid": p["qid"],
            "bank": saved["bank"],
            "gold": saved["gold"],
            "routing": "central_local",
            "answer_mode": "snippet_return_reanswer",
            "error": None,
            "top_doc_ids": p["ids_6_10"],
            "docs_sent_to_generator": len(p["ids_6_10"]),
        }
        if failed:
            re_rows.append({**base, "generation_failed": True, "answer": "", "final_answer": ""})
        else:
            assert rec is not None
            re_rows.append(
                {
                    **base,
                    "generation_failed": False,
                    "answer": rec["answer"],
                    "final_answer": prompts.extract_free_answer(rec["answer"]),
                    "prompt_tokens": rec["prompt_tokens"],
                    "avg_logprob": rec.get("avg_logprob"),
                }
            )
    write_jsonl(RJ / "rj74_dev_cstar_re" / "results.jsonl", re_rows)
    summary = {
        "n_new_candidates": len(ce_rows),
        "n_new_generation_failed": n_failed,
        "new_failed_rate": n_failed / len(ce_rows),
        "n_cstar_re": len(re_rows),
        "n_cstar_re_failed": n_re_failed,
        "cstar_re_failed_rate": n_re_failed / len(re_rows),
    }
    write_json(OUT / "build.json", summary)
    print(json.dumps(summary, indent=1))
    return 0


# ── 段階：verify-cstar ──────────────────────────────────────────────────────


def stage_verify_cstar(urls: Sequence[str]) -> int:
    """C* の元の回答（BM25 の上位 5 通）と答え直し（6〜10 位）に検証（V2 の v と同じプロンプト）を当てる．未了が残れば終了コード 3．"""
    cfg, paths, _ = cs_eval.load_split("dev")
    views = load_inbox_views(cfg, paths)
    text = question_text_of()
    plan = {p["qid"]: p for p in read_jsonl(CSTAR_PLAN)}
    pending = 0
    for name, ids_key in (("rj74_dev_cstar", "top5"), ("rj74_dev_cstar_re", "ids_6_10")):
        rows = [r for r in read_results(RJ / name / "results.jsonl") if r.get("error") is None]
        out_path = RJ / name / "verify_features.jsonl"
        done = {k for k, v in read_verify_rows(out_path).items() if is_final_row(v)}
        jobs = []
        for r in rows:
            if (r["qid"], 0) in done:
                continue
            docs = [retrieved_doc(views, d) for d in plan[r["qid"]][ids_key]]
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
            run_jobs(jobs, urls, VERIFY_MODEL, verify_llm_config(cfg.llm), out_path)
        )
        final = read_verify_rows(out_path)
        pending += sum(
            not is_final_row(final.get((r["qid"], 0), {"error": "missing"})) for r in rows
        )
        print(json.dumps({"run": name, "n_todo": len(jobs), "n_failed_now": failed}))
    return EXIT_INCOMPLETE if pending else 0


# ── 段階：analyze（採点・検証の後．CPU） ─────────────────────────────────────


def correct_map(run_dir: Path) -> dict[str, bool]:
    """実行の judgements.jsonl → 質問 ID → 正誤（判定できなかった問は不正解）．"""
    return {j["qid"]: j["correct"] is True for j in read_jsonl(run_dir / "judgements.jsonl")}


def assemble_six() -> None:
    """元の 3 候補（番号 0〜2）と新しい候補（番号 3〜5）を 1 つの実行にまとめる（V2 の標準化・agree をまとめた集合で行うため）．"""
    orig = {r["qid"]: r for r in read_results(ORIG_RUN / "results.jsonl")}
    new = {r["qid"]: r for r in read_results(RJ / "rj74_dev_new" / "results.jsonl")}
    rows: list[dict[str, Any]] = []
    for qid, o in orig.items():
        if o.get("error") is not None:
            rows.append(o)
            continue
        merged = json.loads(json.dumps(o))
        merged["owner_answer"]["candidates"] = (
            o["owner_answer"]["candidates"] + new[qid]["owner_answer"]["candidates"]
        )
        rows.append(merged)
    write_jsonl(SIX / "results.jsonl", rows)
    for name in ("ce_features.jsonl", "candidate_judgements.jsonl", "verify_features.jsonl"):
        merged_rows: list[dict[str, Any]] = []
        sources = (
            (RJ / "rj74_dev_orig" / name, 0),
            (RJ / "rj74_dev_new" / name, 3),
        )
        for path, shift in sources:
            for j in read_jsonl(path):
                merged_rows.append({**j, "index": int(j["index"]) + shift})
        write_jsonl(SIX / name, merged_rows)


def v2_probabilities(
    selector: LinearSelector, questions: Sequence[QuestionCandidates]
) -> list[list[float]]:
    """問ごとの候補の確率（候補の無い問は空）．"""
    return [selector.probabilities(q) if q.sources else [] for q in questions]


def accuracy(x: F64Array) -> float:
    """正答率（0/1 の平均）．"""
    return float(np.mean(x))


def bootstrap_pair(a: F64Array, b: F64Array, owners: Sequence[str]) -> dict[str, Any]:
    """a − b の差・問の単位（対応あり）と受信箱で束ねた 2 つの 95% 区間（10,000 回・種 74）．"""
    diff = a - b
    q_lo, q_hi = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    c_lo, c_hi = two_stage_bootstrap(a[None, :], b[None, :], BOOTSTRAP_SAMPLES, SEED, list(owners))
    return {
        "diff": float(diff.mean()),
        "question_ci95": [q_lo, q_hi],
        "inbox_clustered_ci95": [c_lo, c_hi],
        "n_a_only": int(((a == 1) & (b == 0)).sum()),
        "n_b_only": int(((a == 0) & (b == 1)).sum()),
    }


def bottom_table(
    p_hat: F64Array,
    a_p2p: F64Array,
    a_cstar: F64Array,
    owner_in_3: np.ndarray[Any, np.dtype[np.bool_]],
    ceiling: np.ndarray[Any, np.dtype[np.bool_]],
    owner_rank: np.ndarray[Any, np.dtype[np.int64]] | None = None,
) -> dict[str, Any]:
    """V2 の確率 p̂ の昇順の下位 5・10・15・20% の P2P・C*・全体の差への寄与・残り・持ち主が 3 候補に入らない問（指示の設計 (1) の集計）．"""
    n = len(p_hat)
    order = np.argsort(p_hat, kind="stable")
    table: dict[str, Any] = {}
    for share in BOTTOM_SHARES:
        k = int(round(share * n))
        low, rest = order[:k], order[k:]
        w = len(low) / n
        row: dict[str, Any] = {
            "n": len(low),
            "tau": float(p_hat[low].max()),
            "p2p": accuracy(a_p2p[low]),
            "cstar": accuracy(a_cstar[low]),
            "contribution": w * (accuracy(a_p2p[low]) - accuracy(a_cstar[low])),
            "rest_p2p": accuracy(a_p2p[rest]),
            "rest_cstar": accuracy(a_cstar[rest]),
            "rest_contribution": (1 - w) * (accuracy(a_p2p[rest]) - accuracy(a_cstar[rest])),
            "n_owner_not_in_3": int((~owner_in_3[low]).sum()),
            "ceiling_any_of_3_correct": float(np.mean(ceiling[low])),
        }
        if owner_rank is not None:
            ranks = owner_rank[low]
            row["owner_fused_rank_1_3_4_6_7_8_9plus"] = [
                int(((ranks >= 1) & (ranks <= 3)).sum()),
                int(((ranks >= 4) & (ranks <= 6)).sum()),
                int(((ranks >= 7) & (ranks <= 8)).sum()),
                int(((ranks == 0) | (ranks >= 9)).sum()),
            ]
        table[str(share)] = row
    return table


def dev_owner_ranks(qids: Sequence[str]) -> np.ndarray[Any, np.dtype[np.int64]]:
    """dev の問ごとの持ち主の fused の順位（1 始まり．上位 8 受信箱の外は 0）．"""
    inp = cs_eval.load_inputs("dev")
    row_of = {q: i for i, q in enumerate(inp["qids"])}
    out = np.zeros(len(qids), dtype=np.int64)
    for k, qid in enumerate(qids):
        i = row_of[qid]
        hit = np.flatnonzero(inp["order"][i] == inp["gold"][i])
        out[k] = int(hit[0]) + 1 if hit.size else 0
    return out


def stage_g_r() -> int:
    """G-R（記述）：H3 の r2 で指示の数値（下位 10%）を再現し，同じ表を元の採点と rj73_h3_rejudge の採点で出す．H3 は記述にだけ使う．"""
    _, selector = load_selector(SELECTOR)
    assert selector is not None
    out: dict[str, Any] = {}
    sets = {
        "original_judging": (
            Path("results/d0010_e3_h3_p_rrf_r2"),
            Path("results/d0010_e3_h3_cstar_r2"),
        ),
        "rj73_h3_rejudge": (
            Path("results/rj73_h3_rejudge/rj73h3_p_rrf_r2"),
            Path("results/rj73_h3_rejudge/rj73h3_cstar_r2"),
        ),
    }
    for name, (p_dir, c_dir) in sets.items():
        qs = load_questions(
            p_dir, need_answer_features=False, verify_features=p_dir / "verify_features.jsonl"
        )
        c_ok = correct_map(c_dir)
        probs = v2_probabilities(selector, qs)
        keep = [i for i, q in enumerate(qs) if q.sources and q.qid in c_ok]
        p_hat = np.array([max(probs[i]) for i in keep])
        a_p = np.array([float(qs[i].correct[choose_index(probs[i])]) for i in keep])
        a_c = np.array([float(c_ok[qs[i].qid]) for i in keep])
        owner_in = np.array([qs[i].bank in qs[i].sources for i in keep])
        ceiling = np.array([any(qs[i].correct) for i in keep])
        table = bottom_table(p_hat, a_p, a_c, owner_in, ceiling)
        out[name] = {
            "n_questions": len(keep),
            "acc_p2p": accuracy(a_p),
            "acc_cstar": accuracy(a_c),
            "n_owner_not_in_3": int((~owner_in).sum()),
            "table": table,
        }
    ref = out["original_judging"]["table"]["0.1"]
    e, er, eo = G_R_EXPECTED, G_R_EXPECTED_REST, G_R_EXPECTED_OWNER_OUT
    checks = {
        "p2p": abs(ref["p2p"] - e["p2p"]) <= e["tol"],
        "cstar": abs(ref["cstar"] - e["cstar"]) <= e["tol"],
        "contribution": abs(ref["contribution"] - e["contribution"]) <= e["tol"],
        "rest_p2p": abs(ref["rest_p2p"] - er["p2p"]) <= e["tol"],
        "rest_cstar": abs(ref["rest_cstar"] - er["cstar"]) <= e["tol"],
        "rest_contribution": abs(ref["rest_contribution"] - er["contribution"]) <= e["tol"],
        "owner_not_in_3_total": abs(out["original_judging"]["n_owner_not_in_3"] - eo["total"])
        <= eo["tol"],
        "owner_not_in_3_bottom10": abs(ref["n_owner_not_in_3"] - eo["bottom10"]) <= eo["tol"],
        "owner_not_in_3_bottom20": abs(
            out["original_judging"]["table"]["0.2"]["n_owner_not_in_3"] - eo["bottom20"]
        )
        <= eo["tol"],
    }
    out["expected_from_directive"] = {"bottom10": e, "rest": er, "owner_not_in_3": eo}
    out["checks"] = checks
    out["reproduced"] = all(checks.values())
    write_json(OUT / "g_r_h3.json", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


def stage_g_jc() -> int:
    """G-JC（運用ルール 25）：rj74 の 4 つの腕の全ての組・rj73_dev_p_rrf 対 rj74_dev_orig（記述）を judge_agreement.json に書く．通らなければ終了コード 2．"""
    stage = "lc_chain.sh judge（rj74．wafl500〜509）"
    start = jae.parse_env_start(RJ / "env_start.txt")
    end = jae.parse_env_start(RJ / "env_end.txt")
    env = EnvRecord(stage, start.ollama_version, start.model_digest)
    names = ["rj74_dev_orig", "rj74_dev_new", "rj74_dev_cstar", "rj74_dev_cstar_re"]
    arms = [build_arm(n, jae.progress(n), [], env) for n in names]
    psi0 = estimate_psi0(arms)
    gate = gate_jc(arms, psi0["psi0"])
    rj73_env = jae.parse_env_start(RJ73 / "env_start.txt")
    rj73_arm = build_arm("rj73_dev_p_rrf", jae.progress("rj73_dev_p_rrf"), [], rj73_env)
    descriptive = gate_jc([rj73_arm, arms[0]], psi0["psi0"])
    out = {
        "psi0": psi0,
        "env_start": env.__dict__,
        "env_end": {"ollama_version": end.ollama_version, "model_digest": end.model_digest},
        "env_same_start_end": bool(
            start.ollama_version == end.ollama_version and start.model_digest == end.model_digest
        ),
        "rj74_arms_gate": gate,
        "descriptive_rj73_dev_p_rrf_vs_rj74_dev_orig": descriptive,
    }
    write_json(RJ / "judge_agreement.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "rj74_arms_gate"}, indent=1))
    print(json.dumps({"rj74_arms_passed": gate["passed"], "pairs": gate["pairs"]}, indent=1))
    return 0 if gate["passed"] else 2


def stage_analyze() -> int:
    """G-R（dev の表）・G-K・τ* の選択・G-D・C*_re・P_rand・併記．G-D を通らなければ verdict.json（棄却）も書く．"""
    assemble_six()
    _, selector = load_selector(SELECTOR)
    assert selector is not None
    orig_dir = RJ / "rj74_dev_orig"
    q3 = load_questions(
        orig_dir, need_answer_features=False, verify_features=orig_dir / "verify_features.jsonl"
    )
    q6 = load_questions(
        SIX, need_answer_features=False, verify_features=SIX / "verify_features.jsonl"
    )
    q_new = load_questions(
        RJ / "rj74_dev_new",
        need_answer_features=False,
        verify_features=RJ / "rj74_dev_new" / "verify_features.jsonl",
    )
    n = len(q3)
    banks = [q.bank for q in q3]
    p3 = v2_probabilities(selector, q3)
    p6 = v2_probabilities(selector, q6)
    pn = v2_probabilities(selector, q_new)
    choice3 = [choose_index(p) if p else 0 for p in p3]
    p_hat = np.array([max(p) if p else 1.0 for p in p3], dtype=np.float64)
    has = np.array([bool(p) for p in p3])
    a_orig = np.array(
        [float(q.correct[c]) if p else 0.0 for q, c, p in zip(q3, choice3, p3, strict=True)]
    )
    new_idx = [rnew_choice(p6[i], 3, choice3[i]) if p6[i] else 0 for i in range(n)]
    a_new = np.array([float(q6[i].correct[new_idx[i]]) if p6[i] else 0.0 for i in range(n)])
    switched = np.array([new_idx[i] >= 3 for i in range(n)])
    joint_idx = [rjoint_choice(p6[i]) if p6[i] else 0 for i in range(n)]
    a_joint = np.array([float(q6[i].correct[joint_idx[i]]) if p6[i] else 0.0 for i in range(n)])
    sep_idx = [rsep_choice(pn[i], float(p_hat[i]), 3, choice3[i]) if p6[i] else 0 for i in range(n)]
    a_sep = np.array([float(q6[i].correct[sep_idx[i]]) if p6[i] else 0.0 for i in range(n)])
    owner_in_orig = np.array([q.bank in q.sources for q in q3])
    # ── 発動率の格子・τ*・CV ──
    taus = {r: trigger_threshold(p_hat, r) for r in RATE_GRID}
    grid: dict[str, Any] = {}
    for r in RATE_GRID:
        fired = (p_hat < taus[r]).astype(np.float64)
        grid[str(r)] = {
            "tau": taus[r],
            "n_fired": int(fired.sum()),
            "acc_p_re": accuracy(reexplore_outcomes(a_orig, a_new, fired)),
            "acc_r_joint_fired": accuracy(reexplore_outcomes(a_orig, a_joint, fired)),
            "acc_r_sep_fired": accuracy(reexplore_outcomes(a_orig, a_sep, fired)),
        }
    everything = np.arange(n)
    r_star, tau_star, acc_by_rate = pick_rate_and_tau(p_hat, a_orig, a_new, everything)
    folds = question_folds(banks)
    cv_outcome, cv_fired, cv_folds = cross_validated_reexplore(p_hat, a_orig, a_new, folds)
    gate = bootstrap_pair(cv_outcome, a_orig, banks)
    g_d_passed = bool(
        gate["diff"] >= G_D_MIN_DELTA
        and gate["question_ci95"][0] > 0
        and gate["inbox_clustered_ci95"][0] > 0
    )
    fired_star = (p_hat < tau_star).astype(np.float64)
    r_hat = float(fired_star.mean())
    p_re = reexplore_outcomes(a_orig, a_new, fired_star)
    p_rand = rand_expectation(a_orig, a_new, r_hat)
    # ── C*・C*_re ──
    c_orig_ok = correct_map(RJ / "rj74_dev_cstar")
    c_re_ok = correct_map(RJ / "rj74_dev_cstar_re")
    qids = [q.qid for q in q3]
    a_c = np.array([float(c_orig_ok.get(q, False)) for q in qids])
    v_c = read_verify_rows(RJ / "rj74_dev_cstar" / "verify_features.jsonl")
    v_re = read_verify_rows(RJ / "rj74_dev_cstar_re" / "verify_features.jsonl")
    c_rows = {r["qid"]: r for r in read_results(RJ / "rj74_dev_cstar" / "results.jsonl")}
    re_rows = {r["qid"]: r for r in read_results(RJ / "rj74_dev_cstar_re" / "results.jsonl")}
    c_nw = [bool(NOT_WRITTEN.search(str(c_rows[q].get("final_answer") or ""))) for q in qids]
    re_nw = [bool(NOT_WRITTEN.search(str(re_rows[q].get("final_answer") or ""))) for q in qids]
    v_orig = [v_c.get((q, 0), {}).get("v") for q in qids]
    v_new = [v_re.get((q, 0), {}).get("v") for q in qids]
    re_failed = [bool(re_rows[q].get("generation_failed")) for q in qids]
    use_re = np.array(
        [
            (not re_failed[i]) and cstar_prefers_reanswer(v_orig[i], v_new[i], c_nw[i], re_nw[i])
            for i in range(n)
        ]
    )
    a_c_re_all = np.array(
        [float(c_re_ok.get(qids[i], False)) if use_re[i] else a_c[i] for i in range(n)]
    )
    cstar_forms: dict[str, Any] = {}
    for form in ("S1", "S2"):
        score = np.array([cstar_trigger_score(v_orig[i], c_nw[i], form) for i in range(n)])
        tau_c = trigger_threshold(score, r_star)
        fired_c = (score < tau_c).astype(np.float64)
        out_c = reexplore_outcomes(a_c, a_c_re_all, fired_c)
        cstar_forms[form] = {
            "tau_c": tau_c,
            "n_fired": int(fired_c.sum()),
            "acc_c_re": accuracy(out_c),
            "n_switched_to_reanswer": int(((fired_c > 0) & use_re).sum()),
            "_outcome": out_c,
        }
    form_star = (
        "S1" if cstar_forms["S1"]["acc_c_re"] + 0.002 >= cstar_forms["S2"]["acc_c_re"] else "S2"
    )
    c_re = cstar_forms[form_star]["_outcome"]
    for f in cstar_forms.values():
        del f["_outcome"]
    # ── G-R（dev の表）・G-K・分解 ──
    owner_rank = dev_owner_ranks(qids)
    table = bottom_table(
        p_hat, a_orig, a_c, owner_in_orig, np.array([any(q.correct) for q in q3]), owner_rank
    )
    g_k = {
        "p_hat_3_quantiles": {str(x): float(np.quantile(p_hat, x)) for x in (0.05, 0.1, 0.2, 0.5)},
        "p_hat_6_quantiles": {
            str(x): float(np.quantile([max(p) for p in p6 if p], x)) for x in (0.05, 0.1, 0.2, 0.5)
        },
        "pooled_best_is_new": float(np.mean(switched)),
        "pooled_best_is_other_original": float(
            np.mean([joint_idx[i] < 3 and joint_idx[i] != choice3[i] for i in range(n)])
        ),
        "acc_if_all_fired": {
            "r_new": accuracy(a_new),
            "r_joint": accuracy(a_joint),
            "r_sep": accuracy(a_sep),
            "orig": accuracy(a_orig),
        },
    }
    fired_mask = fired_star > 0
    sw = fired_mask & switched
    owner_new = np.array(
        [bool(switched[i]) and q6[i].sources[new_idx[i]] == q6[i].bank for i in range(n)]
    )
    decomposition = {
        "n_fired": int(fired_mask.sum()),
        "n_switched": int(sw.sum()),
        "gain_wrong_to_right": int((sw & (a_orig == 0) & (a_new == 1)).sum()),
        "loss_right_to_wrong": int((sw & (a_orig == 1) & (a_new == 0)).sum()),
        "both_right": int((sw & (a_orig == 1) & (a_new == 1)).sum()),
        "both_wrong": int((sw & (a_orig == 0) & (a_new == 0)).sum()),
        "gain_with_owner_new_candidate": int((sw & (a_orig == 0) & (a_new == 1) & owner_new).sum()),
        "fired_owner_not_in_3": int((fired_mask & ~owner_in_orig).sum()),
    }
    result: dict[str, Any] = {
        "n_questions": n,
        "n_without_candidates": int((~has).sum()),
        "acc_p_rrf": accuracy(a_orig),
        "acc_cstar": accuracy(a_c),
        "g_r_dev_table": table,
        "g_k": g_k,
        "grid": grid,
        "dev_acc_by_rate": {str(k): v for k, v in acc_by_rate.items()},
        "r_star": r_star,
        "tau_star": tau_star,
        "fired_rate_star": r_hat,
        "cv": {
            "folds": cv_folds,
            "fired_rate": float(cv_fired.mean()),
            "acc": accuracy(cv_outcome),
        },
        "g_d": {**gate, "min_delta": G_D_MIN_DELTA, "passed": g_d_passed},
        "extras_not_for_decision": {
            "p_re_dev_star_minus_p_rrf": bootstrap_pair(p_re, a_orig, banks),
            "p_re_minus_p_rand": float(p_re.mean() - p_rand.mean()),
            "acc_p_re_dev_star": accuracy(p_re),
            "acc_p_rand": accuracy(p_rand),
            "cstar_forms": cstar_forms,
            "cstar_form_star": form_star,
            "acc_c_re": accuracy(c_re),
            "c_re_minus_c": float(c_re.mean() - a_c.mean()),
            "p_re_minus_c_re": float(p_re.mean() - c_re.mean()),
            "decomposition_at_r_star": decomposition,
            "requests_increment_per_question": 3 * r_hat,
            "docs_exposed_increment_per_fired_question_max": 15,
            "feature_names": list(FEATURE_NAMES),
        },
        "decision": "proceed_to_H5" if g_d_passed else "rejected_dev",
    }
    write_json(OUT / "dev_analysis.json", result)
    write_json(OUT / "g_d.json", result["g_d"] | {"r_star": r_star, "tau_star": tau_star})
    if not g_d_passed:
        write_json(
            OUT / "verdict.json",
            {
                "hypothesis": "p2p.low_confidence_reexplore（Iteration 74．dev のゲート）",
                "verdict": "rejected_dev",
                "reason": f"G-D 不通過（CV の P_re − P-rrf = {gate['diff']:+.4f}）．H5 は作らず実機も流さない．",
                "g_d": result["g_d"],
            },
        )
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドの振り分け．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("g0")
    sub.add_parser("build")
    sub.add_parser("analyze")
    sub.add_parser("g-r")
    sub.add_parser("g-jc")
    g = sub.add_parser("generate")
    g.add_argument("--part", choices=("g0", "main"), required=True)
    g.add_argument("--node-url", action="append", required=True)
    v = sub.add_parser("verify-cstar")
    v.add_argument("--url", action="append", required=True)
    args = parser.parse_args()
    if args.cmd == "plan":
        return stage_plan()
    if args.cmd == "generate":
        return stage_generate(args.node_url, args.part)
    if args.cmd == "g0":
        return stage_g0()
    if args.cmd == "build":
        return stage_build()
    if args.cmd == "verify-cstar":
        return stage_verify_cstar(args.url)
    if args.cmd == "g-r":
        return stage_g_r()
    if args.cmd == "g-jc":
        return stage_g_jc()
    return stage_analyze()


if __name__ == "__main__":
    raise SystemExit(main())
