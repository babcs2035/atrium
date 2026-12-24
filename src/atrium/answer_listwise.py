"""3 候補の回答と各自の根拠のメールを並べ，検証の LLM に正しい候補を選ばせた選好 lw を求める（Iteration 71．`atrium listwise-features`）．

入力は `answer.save_candidates: true` の実行（results.jsonl の `owner_answer.candidates`．3 候補の問だけ）．1 問を 3 回問う．
候補の番号の順を巡回で ROTATIONS の (0,1,2)・(1,2,0)・(2,0,1) に並べ，それぞれ記号 A・B・C の位置に置く（各候補が各記号に 1 回ずつ
置かれ，記号・位置の偏りを釣り合わせる）．各候補は上位 5 通（`context_doc_ids`．`prompts.format_context` と同じ並べ方．各メールの本文は
先頭 TRUNCATE_CHARS 文字で切る．題名は切らない）と回答を並べて示す．プロンプトは user の 1 通（system なし）．

各回 r の最初のトークンの `top_logprobs` から，前後の空白を除き大文字小文字を区別せずに a・b・c に当たるトークンの対数確率を記号ごとに
logsumexp し（上位に無い記号は上位の最小の対数確率で代える），3 記号の中で正規化した確率を候補へ戻す．

    lw_i = log((1/R) Σ_r p_i^(r))

（R は得点のある回の数．R = 0 なら欠損）．3 記号のどれも上位に無い回と文脈長の超過の回は得点なし．文字列の解析には頼らない．

出力 `listwise_features.jsonl`（1 行 1 回．質問 ID・回の番号・候補の順・記号ごとの対数確率・上位の最小の対数確率・最初のトークン・
`prompt_eval_count`・`total_duration_s`・`error`）．回答の本文・メールの本文は書かない．`--resume` は，得点のある行と再び試しても
同じ結果の行（文脈長の超過・記号が上位に無い）を飛ばし，その他の失敗を再び試す（同じ (qid, rotation) の後の行が前の行に優先する）．

使い方（wafl500〜509．`scripts/p2p_selector_listwise/lw_post.sh` が転送と熱の運用をする）:
    uv run atrium listwise-features --run-dir results/p2p_rt_dev_p_rrf \\
        --out-dir results/p2p_selector_listwise/dev --data-dir artifacts \\
        --model gemma4-12b-it-qat --url http://127.0.0.1:11500 [--url ...] [--resume] [--limit N]
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from atrium import llm
from atrium.answer_verify import (
    CONTEXT_OVERFLOW,
    OVERFLOW_ERROR,
    PROGRESS_EVERY,
    VERIFY_NUM_PREDICT,
    VERIFY_PARALLEL,
    VERIFY_RETRIES,
    VERIFY_SEED,
    VERIFY_TOP_LOGPROBS,
    logsumexp,
    verify_llm_config,
)
from atrium.config import AtriumConfig, LlmConfig
from atrium.paths import DatasetPaths
from atrium.prompts import format_context
from atrium.store import RetrievedDoc

logger = logging.getLogger(__name__)

LISTWISE_FEATURES = "listwise_features.jsonl"
# 一覧の検証のプロンプト（事前登録で固定．dev を見て変えない．sha256 は試験で固定する）
LISTWISE_PROMPT = """Question: {question}

Below are {n} candidate answers to the question. Each candidate was written from a different person's emails, which are shown with it.

{blocks}

Question: {question}
Which candidate answer correctly answers the question and is supported by its own emails? Answer with the letter only ({letters})."""
CANDIDATE_BLOCK = "Candidate {letter}\nEmails:\n{context}\nAnswer: {answer}"
# 候補の数（dev・H3 の全問が 3 候補）と記号
N_CANDIDATES = 3
LETTERS = ("A", "B", "C")
LETTERS_TEXT = "A, B, or C"
# 巡回の順：回 r の記号 A・B・C の位置に置く候補の番号
ROTATIONS: tuple[tuple[int, ...], ...] = ((0, 1, 2), (1, 2, 0), (2, 0, 1))
# 各メールの本文を切る長さ（3 候補の入力を文脈長 16,384 に収めるため．事前登録．試運転で超過が 1% を超えたときだけ 1,000 へ 1 回下げる）
TRUNCATE_CHARS = 2000
# 記号が最初のトークンの上位に無い（同じ入力なら同じ結果なので送り直さない）
NO_LETTER_ERROR = "no_letter_in_top"


def prompt_sha256() -> str:
    """一覧の検証のプロンプトの雛形の sha256（文面が変わっていないことを試験で固定する）．"""
    return hashlib.sha256(LISTWISE_PROMPT.encode("utf-8")).hexdigest()


def truncated_context(docs: Sequence[RetrievedDoc], max_chars: int) -> str:
    """`format_context` と同じ並べ方で，各メールの本文だけを先頭 max_chars 文字で切る（題名は切らない）．"""
    return format_context(
        [RetrievedDoc(d.doc_id, d.title, d.content[:max_chars], d.score) for d in docs]
    )


def build_listwise_messages(
    question: str,
    contexts: Sequence[str],
    answers: Sequence[str],
    order: Sequence[int],
) -> list[dict[str, str]]:
    """order の順（位置 k に候補 order[k]）で記号 A・B・C を付けて並べた，一覧の検証のプロンプトの user の 1 通（system なし）．"""
    blocks = "\n\n".join(
        CANDIDATE_BLOCK.format(letter=LETTERS[k], context=contexts[i], answer=answers[i])
        for k, i in enumerate(order)
    )
    content = LISTWISE_PROMPT.format(
        question=question, n=len(order), blocks=blocks, letters=LETTERS_TEXT
    )
    return [{"role": "user", "content": content}]


@dataclass(frozen=True)
class LetterScore:
    """最初のトークンの top_logprobs から求めた記号ごとの対数確率．上位に無い記号は None．3 記号とも無ければ no_letter."""

    logprobs: dict[str, float | None]
    floor: float | None
    first_token: str | None

    @property
    def no_letter(self) -> bool:
        """3 記号のどれも上位に無い．"""
        return all(v is None for v in self.logprobs.values())


def letter_scores(top: Sequence[tuple[str, float]]) -> LetterScore:
    """（トークン，対数確率）の上位の列から記号 A・B・C の対数確率（同じ記号に当たるトークンの logsumexp）を求める．"""
    if not top:
        return LetterScore({k: None for k in LETTERS}, None, None)
    found: dict[str, float | None] = {}
    for letter in LETTERS:
        matched = [lp for tok, lp in top if tok.strip().lower() == letter.lower()]
        found[letter] = logsumexp(matched) if matched else None
    return LetterScore(found, min(lp for _, lp in top), max(top, key=lambda t: t[1])[0])


def position_probabilities(row: Mapping[str, Any]) -> list[float]:
    """1 回の行から，位置 A・B・C の 3 記号の中で正規化した確率（上位に無い記号は上位の最小の対数確率で代える）．"""
    floor = float(row["floor"])
    logs = [
        floor if row["logprobs"][letter] is None else float(row["logprobs"][letter])
        for letter in LETTERS
    ]
    total = logsumexp(logs)
    return [math.exp(v - total) for v in logs]


def listwise_scores(rows: Sequence[Mapping[str, Any]]) -> dict[int, float]:
    """1 問の回の行から候補の番号 → lw = log(得点のある回の平均の確率)．得点のある回が無ければ空（欠損）．"""
    scored = [r for r in rows if r.get("error") is None]
    if not scored:
        return {}
    totals: dict[int, float] = {}
    for row in scored:
        for pos, p in enumerate(position_probabilities(row)):
            index = int(row["order"][pos])
            totals[index] = totals.get(index, 0.0) + p
    return {i: math.log(t / len(scored)) for i, t in totals.items()}


def is_final_row(row: Mapping[str, Any]) -> bool:
    """得点のある行か，再び試しても同じ結果の行（文脈長の超過・記号が上位に無い）．--resume で飛ばす．"""
    return row.get("error") in (None, OVERFLOW_ERROR, NO_LETTER_ERROR)


def read_listwise_rows(path: Path) -> dict[tuple[str, int], dict[str, Any]]:
    """listwise_features.jsonl → (質問 ID，回の番号) → 行（同じ回は後の行が優先）．無ければ空．"""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {(j["qid"], int(j["rotation"])): j for j in map(json.loads, f) if j}


def read_listwise_scores(path: Path) -> dict[tuple[str, int], float | None]:
    """（質問 ID，候補の番号）→ lw（得点の無い候補は None．選択器の特徴量の読み込み用）．"""
    by_qid: dict[str, list[dict[str, Any]]] = {}
    for (qid, _), row in read_listwise_rows(path).items():
        by_qid.setdefault(qid, []).append(row)
    out: dict[tuple[str, int], float | None] = {}
    for qid, rows in by_qid.items():
        scores = listwise_scores(rows)
        for i in range(N_CANDIDATES):
            out[(qid, i)] = scores.get(i)
    return out


@dataclass(frozen=True)
class ListwiseJob:
    """問 1 つの 1 回（巡回の 1 つの順）．"""

    qid: str
    rotation: int
    order: tuple[int, ...]
    messages: list[dict[str, str]]


def build_jobs(
    rows: Sequence[Mapping[str, Any]],
    question_of: Mapping[str, str],
    docs_of: Mapping[str, RetrievedDoc],
    max_chars: int = TRUNCATE_CHARS,
) -> list[ListwiseJob]:
    """実行の 3 候補の全問について，巡回の 3 回の入力を作る（失敗した問・3 候補でない問は飛ばす）．"""
    jobs = []
    for row in rows:
        cands = (row.get("owner_answer") or {}).get("candidates") or []
        if row.get("error") is not None or len(cands) != N_CANDIDATES:
            if row.get("error") is None:
                logger.warning("%s: %d candidates (skipped)", row["qid"], len(cands))
            continue
        contexts = [
            truncated_context([docs_of[d] for d in c.get("context_doc_ids") or []], max_chars)
            for c in cands
        ]
        answers = [str(c.get("answer") or "") for c in cands]
        for r, order in enumerate(ROTATIONS):
            jobs.append(
                ListwiseJob(
                    row["qid"],
                    r,
                    order,
                    build_listwise_messages(question_of[row["qid"]], contexts, answers, order),
                )
            )
    return jobs


async def listwise_job(
    client: httpx.AsyncClient, url: str, model: str, llm_cfg: LlmConfig, job: ListwiseJob
) -> dict[str, Any]:
    """1 回を問い，listwise_features.jsonl の 1 行を返す（失敗しても例外にせず error に残す）．"""
    base: dict[str, Any] = {"qid": job.qid, "rotation": job.rotation, "order": list(job.order)}
    error = "unknown"
    for _ in range(1 + VERIFY_RETRIES):
        try:
            result = await llm.chat(
                client,
                url,
                model,
                job.messages,
                llm_cfg,
                top_logprobs=VERIFY_TOP_LOGPROBS,
                seed=VERIFY_SEED,
            )
        except httpx.HTTPStatusError as e:
            if CONTEXT_OVERFLOW in e.response.text:
                return {**base, "error": OVERFLOW_ERROR}
            error = f"http_{e.response.status_code}"
        except httpx.HTTPError as e:
            error = type(e).__name__
        else:
            score = letter_scores(result.first_top_logprobs)
            return {
                **base,
                "logprobs": score.logprobs,
                "floor": score.floor,
                "first_token": score.first_token,
                "prompt_eval_count": result.prompt_tokens,
                "total_duration_s": result.total_s,
                "error": NO_LETTER_ERROR if score.no_letter else None,
            }
    return {**base, "error": error}


async def run_jobs(
    jobs: Sequence[ListwiseJob],
    urls: Sequence[str],
    model: str,
    llm_cfg: LlmConfig,
    out_path: Path,
) -> int:
    """URL ごとに VERIFY_PARALLEL 並列で問い（回は番号の順に URL へ振り分ける），1 件ずつ out_path へ追記する．失敗（得点なし）の件数を返す．"""
    semaphores = {url: asyncio.Semaphore(VERIFY_PARALLEL) for url in urls}
    failed = done = 0
    async with httpx.AsyncClient() as client:
        with out_path.open("a", encoding="utf-8") as f:

            async def one(i: int, job: ListwiseJob) -> None:
                nonlocal failed, done
                url = urls[i % len(urls)]
                async with semaphores[url]:
                    row = await listwise_job(client, url, model, llm_cfg, job)
                f.write(json.dumps(row) + "\n")
                f.flush()
                failed += row["error"] is not None
                done += 1
                if done % PROGRESS_EVERY == 0:
                    logger.info("asked %d / %d (no score so far: %d)", done, len(jobs), failed)

            await asyncio.gather(*(one(i, j) for i, j in enumerate(jobs)))
    return failed


def listwise_run(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    run_dir: Path,
    out_dir: Path,
    model: str,
    urls: Sequence[str],
    resume: bool,
    limit: int | None = None,
    max_chars: int = TRUNCATE_CHARS,
) -> dict[str, Any]:
    """run_dir の 3 候補の全問（limit なら先頭の limit 問）に一覧の検証を流し out_dir/listwise_features.jsonl に書く．要約を返す．"""
    from atrium.analysis import read_results
    from atrium.data_enronqa import read_inbox
    from atrium.judge import question_texts

    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    if limit is not None:
        rows = rows[:limit]
    inboxes = sorted(
        {
            str(c["source"])
            for r in rows
            for c in (r.get("owner_answer") or {}).get("candidates") or []
        }
    )
    docs_of = {
        d["id"]: RetrievedDoc(d["id"], d["title"], d["content"], 0.0)
        for inbox in inboxes
        for d in read_inbox(paths, inbox)
    }
    jobs = build_jobs(rows, question_texts(paths), docs_of, max_chars)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / LISTWISE_FEATURES
    if not resume and out_path.exists():
        raise SystemExit(f"{out_path} exists; pass --resume to continue (nothing is overwritten)")
    done = (
        {k for k, v in read_listwise_rows(out_path).items() if is_final_row(v)} if resume else set()
    )
    todo = [j for j in jobs if (j.qid, j.rotation) not in done]
    logger.info(
        "%s: %d calls, %d already done, %d to ask", run_dir, len(jobs), len(done), len(todo)
    )
    failed = asyncio.run(run_jobs(todo, urls, model, verify_llm_config(cfg.llm), out_path))
    final = read_listwise_rows(out_path)
    return {
        "run": run_dir.name,
        "n_questions": len({j.qid for j in jobs}),
        "n_calls": len(jobs),
        "n_asked_now": len(todo),
        "n_failed_now": failed,
        # 再び試す対象（得点なしで終わりでない行）．lw_post.sh の終わりの判定に使う
        "n_failed": sum(
            not is_final_row(final.get((j.qid, j.rotation), {"error": "missing"})) for j in jobs
        ),
        "n_no_score": sum(
            final.get((j.qid, j.rotation), {"error": "missing"}).get("error") is not None
            for j in jobs
        ),
        "max_chars": max_chars,
        "num_predict": VERIFY_NUM_PREDICT,
        "prompt_sha256": prompt_sha256(),
    }
