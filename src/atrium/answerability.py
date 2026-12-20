"""質問者へ渡る文脈（上位 5 通）に答えが書かれているかを，回答を見せずに検証の LLM に問う得点 a を求める（d0010 B2 Iteration 52．`atrium answerability-features`）．

入力は次のどちらかの実行（results.jsonl）．
- `answer.save_candidates: true` の P2P の実行：候補 i（受信箱）ごとの文脈（`owner_answer.candidates[i].context_doc_ids`）．
- 中央の実行（候補を持たない）：1 問 1 候補として，`top_doc_ids`（生成へ渡る 5 通．この順）を文脈とする（index = 0・source = `central`）．
質問と文脈だけを `ANSWERABILITY_PROMPT`（user の 1 通．system なし）で問い，最初の 1 トークンの `top_logprobs` から

    a = ℓ_Y − ℓ_N

を求める（`answer_verify.verification_score` をそのまま使う．呼び出しの設定も `verify-features` と同じ：温度 0・種 12・1 トークン・文脈長 16384・上位 20 件）．
同じ（質問，文脈）は 1 回だけ呼び，結果を同じ文脈の全ての候補の行に書く．問の得点は A(q) = 得点のある候補の a の最大（`question_scores`）で，
A(q) < τ なら棄権する（`abstain_mask`．得点が無い問は棄権しない）．

出力 `answerability_features.jsonl`（1 行 1 候補．qid・index・source・a・l_yes・l_no・first_token・first_token_other・prompt_eval_count・
total_duration_s・error）．回答もメールの本文も書かない．`--resume` は得点のある行と再び試しても同じ結果の行を飛ばす．

使い方（wafl500〜509 の Ollama に gemma4-12b-it-qat を載せ，SSH の転送を開いた後．`--url` は複数指定でき，呼び出しを順に振り分ける）:
    uv run atrium answerability-features --run-dir results/d0010_a2_h4_base \\
        --out-dir results/d0010_b2_scores/d0010_a2_h4_base --data-dir artifacts \\
        --model gemma4-12b-it-qat --url http://127.0.0.1:11500 [--resume] [--limit N]
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx

from atrium.answer_verify import (
    PROGRESS_EVERY,
    VERIFY_PARALLEL,
    VerifyJob,
    is_final_row,
    read_verify_rows,
    verify_job,
    verify_llm_config,
)
from atrium.config import AtriumConfig, LlmConfig
from atrium.paths import DatasetPaths
from atrium.prompts import format_context
from atrium.store import RetrievedDoc

logger = logging.getLogger(__name__)

ANSWERABILITY_FEATURES = "answerability_features.jsonl"
# 中央の実行（候補を持たない）の 1 問 1 候補の source
CENTRAL_SOURCE = "central"
# 答えの有無のプロンプト（事前登録で固定．dev を見て変えない．sha256 は試験で固定する）
ANSWERABILITY_PROMPT = """Emails:
{context}

Question: {question}

Do the emails above contain the information needed to answer the question? Answer with Yes or No only."""


def build_answerability_messages(context: str, question: str) -> list[dict[str, str]]:
    """答えの有無のプロンプトの user の 1 通（system なし．回答は入れない）．"""
    return [
        {
            "role": "user",
            "content": ANSWERABILITY_PROMPT.format(context=context, question=question),
        }
    ]


def prompt_sha256() -> str:
    """答えの有無のプロンプトの雛形の sha256（文面が変わっていないことを試験で固定する）．"""
    return hashlib.sha256(ANSWERABILITY_PROMPT.encode("utf-8")).hexdigest()


def context_doc_ids_of(row: Mapping[str, Any]) -> list[tuple[int, str, list[str]]]:
    """1 問の（候補の番号，source，文脈の文書 ID の列）．P2P は候補ごと，中央は top_doc_ids を 1 候補として読む．"""
    cands = (row.get("owner_answer") or {}).get("candidates") or []
    if cands:
        return [
            (i, str(c["source"]), list(c.get("context_doc_ids") or [])) for i, c in enumerate(cands)
        ]
    if row.get("top_doc_ids"):
        return [(0, CENTRAL_SOURCE, list(row["top_doc_ids"]))]
    return []


def inbox_of_doc_id(doc_id: str) -> str:
    """文書 ID（`<受信箱>/<フォルダ>/<番号>.`）の受信箱の名前．"""
    return doc_id.split("/", 1)[0]


def build_jobs(
    rows: Sequence[Mapping[str, Any]],
    question_of: Mapping[str, str],
    docs_of: Mapping[str, RetrievedDoc],
) -> list[VerifyJob]:
    """実行の全候補の答えの有無の入力を作る（失敗した問は飛ばす）．文脈は文書 ID の順に format_context で整形する．"""
    jobs = []
    for row in rows:
        if row.get("error") is not None:
            continue
        for index, source, ids in context_doc_ids_of(row):
            context = format_context([docs_of[d] for d in ids])
            messages = build_answerability_messages(context, question_of[row["qid"]])
            jobs.append(VerifyJob(row["qid"], index, source, messages, False))
    return jobs


def to_answerability_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """`verify_job` の行を答えの有無の行へ（v → a．回答の空欄 answer_empty は意味が無いので書かない）．"""
    out = {k: v for k, v in row.items() if k not in ("v", "answer_empty")}
    out["a"] = row.get("v")
    return out


def question_scores(rows: Mapping[tuple[str, int], Mapping[str, Any]]) -> dict[str, float | None]:
    """問ごとの A(q) = 得点のある候補の a の最大（候補に得点が 1 つも無い問は None）．"""
    best: dict[str, float | None] = {}
    for (qid, _), row in rows.items():
        a = row.get("a")
        current = best.get(qid)
        if a is None or not math.isfinite(float(a)):
            best.setdefault(qid, None)
        elif current is None or float(a) > current:
            best[qid] = float(a)
    return best


def abstain_mask(scores: Sequence[float | None], tau: float) -> list[bool]:
    """A(q) < τ の問を棄権にする（得点の無い問は棄権しない．τ = −∞ は誰も棄権しない）．"""
    return [a is not None and a < tau for a in scores]


async def run_answerability_jobs(
    jobs: Sequence[VerifyJob],
    urls: Sequence[str],
    model: str,
    llm_cfg: LlmConfig,
    out_path: Path,
) -> tuple[int, int]:
    """URL ごとに VERIFY_PARALLEL 並列で問い，結果を同じ文脈の全候補の行として 1 件ずつ out_path へ追記する．（呼び出した数，得点なしの行の数）を返す．"""
    groups: dict[tuple[str, str], list[VerifyJob]] = {}
    for job in jobs:
        groups.setdefault((job.qid, job.messages[0]["content"]), []).append(job)
    semaphores = {url: asyncio.Semaphore(VERIFY_PARALLEL) for url in urls}
    no_score = done = 0
    async with httpx.AsyncClient() as client:
        with out_path.open("a", encoding="utf-8") as f:

            async def one(i: int, members: list[VerifyJob]) -> None:
                nonlocal no_score, done
                url = urls[i % len(urls)]
                async with semaphores[url]:
                    result = await verify_job(client, url, model, llm_cfg, members[0])
                for job in members:
                    row = to_answerability_row({**result, "index": job.index, "source": job.source})
                    f.write(json.dumps(row) + "\n")
                    no_score += not is_final_row(row) or row["a"] is None
                f.flush()
                done += 1
                if done % PROGRESS_EVERY == 0:
                    logger.info(
                        "asked %d / %d (rows without score: %d)", done, len(groups), no_score
                    )

            await asyncio.gather(*(one(i, m) for i, m in enumerate(groups.values())))
    return len(groups), no_score


def answerability_run(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    run_dir: Path,
    out_dir: Path,
    model: str,
    urls: Sequence[str],
    resume: bool,
    limit: int | None = None,
) -> dict[str, Any]:
    """run_dir の全候補（limit なら先頭の limit 問）の答えの有無の得点を out_dir/answerability_features.jsonl に書く．要約を返す．"""
    from atrium.analysis import read_results
    from atrium.data_enronqa import read_inbox
    from atrium.judge import question_texts

    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    if limit is not None:
        rows = rows[:limit]
    inboxes = sorted(
        {inbox_of_doc_id(d) for r in rows for _, _, ids in context_doc_ids_of(r) for d in ids}
    )
    docs_of = {
        d["id"]: RetrievedDoc(d["id"], d["title"], d["content"], 0.0)
        for inbox in inboxes
        for d in read_inbox(paths, inbox)
    }
    jobs = build_jobs(rows, question_texts(paths), docs_of)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / ANSWERABILITY_FEATURES
    if not resume and out_path.exists():
        raise SystemExit(f"{out_path} exists; pass --resume to continue (nothing is overwritten)")
    done = (
        {k for k, v in read_verify_rows(out_path).items() if is_final_row(v)} if resume else set()
    )
    todo = [j for j in jobs if (j.qid, j.index) not in done]
    logger.info(
        "%s: %d candidates, %d already scored, %d to score",
        run_dir,
        len(jobs),
        len(done),
        len(todo),
    )
    n_calls, no_score_now = asyncio.run(
        run_answerability_jobs(todo, urls, model, verify_llm_config(cfg.llm), out_path)
    )
    final = read_verify_rows(out_path)
    return {
        "run": run_dir.name,
        "n_candidates": len(jobs),
        "n_scored_now": len(todo),
        "n_llm_calls_now": n_calls,
        "n_no_score": sum(final.get((j.qid, j.index), {}).get("a") is None for j in jobs),
        "n_no_score_now": no_score_now,
        "prompt_sha256": prompt_sha256(),
    }
