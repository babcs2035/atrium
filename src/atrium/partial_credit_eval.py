"""d0010 B3：最終回答を CRAG の 4 分類（perfect・acceptable・missing・incorrect）に判定モデルで採点し直す（既存の results の追加の採点）．

事前登録は .claude/research/journal.md の「Iteration 64」と backlog B183．CRAG（Yang ほか，NeurIPS 2024 D&B，arXiv:2406.04744）は
人手の評価で perfect（1）・acceptable（0.5）・missing（0）・incorrect（−1）を使い，自動評価では perfect と acceptable をまとめた 3 値を使う．
ここでは判定モデル（qwen3:8b．既存の判定と同じ設定）で 4 分類を出せるかを試す．

規則：

1. 回答が UNKNOWN で始まる（`prompts.is_unknown_answer`）か空なら判定モデルへ送らず missing とする．
2. それ以外は，メール・質問・正解・回答を渡し，出力の最後の `Answer:` の行の 1 語から 4 分類を取り出す．取り出せなければ 1 回だけ送り直す．
   送り直しても取り出せなければ未判定（label は null）とする．`not acceptable` のように 4 語の前に別の語が来る行は取り出せない扱いにする．
3. 同じ（質問，回答の文字列）は 1 回だけ送る．並列の送り方と `--resume` は `judge.judge_items` を使う（prompt_template・parse の差し替え）．

出力は `<out_dir>/<run>/crag4.jsonl`（質問 ID・label・status）と，判定モデルの出力の全文（`<data_dir>/judge_raw/` の `.crag4.jsonl`）．

使い方（判定モデルの Ollama へ届くこと）:
    uv run atrium crag4-judge --data-dir artifacts --ollama-url http://127.0.0.1:11435 \\
        --run-dir results/d0010_a2_h4_base_V2 --out-dir results/d0010_b3_calibration/labels [--resume]
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from atrium.analysis import read_results
from atrium.config import AtriumConfig
from atrium.data_enronqa import read_gold
from atrium.judge import (
    JudgeItem,
    JudgeResume,
    email_lookup,
    judge_items,
    question_texts,
    unique_items,
)
from atrium.paths import DatasetPaths
from atrium.prompts import is_unknown_answer

logger = logging.getLogger(__name__)

CRAG4 = "crag4.jsonl"
RETRY_SUFFIX = "#retry"
RAW_SUFFIX = "crag4"
# 4 分類のラベルと，truthfulness_h の得点（CRAG の人手の採点．perfect 1・acceptable 0.5・missing 0・incorrect −1）
LABEL_PERFECT, LABEL_ACCEPTABLE, LABEL_MISSING, LABEL_INCORRECT = (
    "perfect",
    "acceptable",
    "missing",
    "incorrect",
)
LABELS = (LABEL_PERFECT, LABEL_ACCEPTABLE, LABEL_MISSING, LABEL_INCORRECT)
LABEL_SCORE = {LABEL_PERFECT: 1.0, LABEL_ACCEPTABLE: 0.5, LABEL_MISSING: 0.0, LABEL_INCORRECT: -1.0}
# 判定モデルへ送ったか（status）
STATUS_LEXICAL = "lexical_missing"  # UNKNOWN で始まる・空．送らず missing
STATUS_MODEL = "model"
STATUS_UNPARSED = "unparsed"  # 1 回送り直しても取り出せなかった（label は null）

# CRAG の 4 段の定義（論文 §4.2 の perfect・acceptable・missing・incorrect）を，メールの質問応答に合わせて書き直した
CRAG4_PROMPT = (
    "You are grading a student's answer to a question about an email. You are given the email, the "
    "question, the correct answer and the student's answer. Classify the student's answer into "
    "exactly one of four classes.\n\n"
    "perfect: the answer is correct. It conveys the same information as the correct answer, with "
    "no incorrect statement, even if the wording differs or it adds harmless detail.\n\n"
    "acceptable: the answer is useful and mostly correct, and its key point agrees with the "
    "correct answer, but it contains a minor error or leaves out a minor detail that does not "
    "spoil its usefulness (for example, a slightly wrong secondary detail).\n\n"
    "missing: the answer only says that the answer is not available (for example: it does not "
    "know, no matching email was found) and states no specific answer.\n\n"
    "incorrect: the answer states a specific answer that is wrong, contradicts the correct "
    "answer, or misses the key point of the correct answer.\n\n"
    "Give a one-sentence reason, then end with a final line that is exactly one of "
    '"Answer: perfect", "Answer: acceptable", "Answer: missing" or "Answer: incorrect".\n\n'
    "Email: {email}\n\n"
    "Question: {question}\n"
    "Correct Answer: {gold}\n"
    "Student Answer: {answer}\n"
    "Reason:"
)
# "Answer:" の行の直後の 1 語（太字・引用符・括弧は飛ばす）．その語が 4 語のどれかなら取り出す
_ANSWER_LINE = re.compile(
    r"^\s*[*_]*Answer[*_]*\s*:\s*[*_\"'`(\[]*\s*([A-Za-z][A-Za-z_\-]*)", re.I | re.M
)


def crag4_prompt_sha256() -> str:
    """4 分類のプロンプトの SHA-256（固定した文面の記録用）．"""
    return hashlib.sha256(CRAG4_PROMPT.encode("utf-8")).hexdigest()


def extract_label(output: str) -> str | None:
    """判定モデルの出力の最後の "Answer:" の行の 1 語から 4 分類を取り出す（4 語以外・`not acceptable` は None）．"""
    found = _ANSWER_LINE.findall(output)
    if not found:
        return None
    word = str(found[-1]).lower()
    return word if word in LABELS else None


def parse_crag4(output: str) -> bool | None:
    """`judge_items` の parse：4 分類が取り出せれば True，取り出せなければ None（送り直しの対象）．"""
    return True if extract_label(output) is not None else None


def truthfulness_h_score(labels: Sequence[str | None]) -> float:
    """部分点の得点 ＝ （perfect ＋ 0.5 × acceptable − incorrect）÷ 判定できた問（label が None の問は分母から除く）．"""
    judged = [LABEL_SCORE[x] for x in labels if x is not None]
    return sum(judged) / len(judged) if judged else float("nan")


async def _judge_with_one_retry(
    items: Sequence[JudgeItem],
    urls: Sequence[str],
    model: str,
    cfg: AtriumConfig,
    resume: JudgeResume | None,
    request_timeout_s: float | None,
) -> dict[str, tuple[bool | None, str]]:
    """全件を判定し，取り出せなかった件は 1 回だけ送り直す（key に RETRY_SUFFIX を付けて別の件として進捗に残す）．"""
    common: dict[str, Any] = {
        "resume": resume,
        "request_timeout_s": request_timeout_s,
        "prompt_template": CRAG4_PROMPT,
        "parse": parse_crag4,
    }
    out = await judge_items(items, urls, model, cfg, **common)
    again = [
        JudgeItem(i.key + RETRY_SUFFIX, i.email, i.question, i.gold, i.answer)
        for i in items
        if i.key in out and out[i.key][0] is None
    ]
    if again:
        retried = await judge_items(again, urls, model, cfg, **common)
        for item in again:
            original_key = item.key[: -len(RETRY_SUFFIX)]
            if item.key in retried:
                out[original_key] = retried[item.key]
            else:
                # 送り直せなかった件を「取り出せなかった」に確定させない（未判定として残し，再実行で送り直す）
                del out[original_key]
    return out


def crag4_judge_run(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    run_dir: Path,
    out_dir: Path,
    urls: Sequence[str],
    model: str,
    resume: bool = False,
    request_timeout_s: float | None = None,
) -> dict[str, Any]:
    """実行の最終回答を 4 分類にし，out_dir/<run>/crag4.jsonl を書く．未判定が残ったら（resume のとき）出力を書かず n_unjudged を返す．"""
    rows = read_results(run_dir / "results.jsonl")
    gold = read_gold(paths)
    emails = email_lookup(cfg, paths)
    questions = question_texts(paths)
    entries = [(r["qid"], str(r.get("final_answer") or "")) for r in rows]

    def sends(answer: str) -> bool:
        return bool(answer.strip()) and not is_unknown_answer(answer)

    to_send = [
        JudgeItem(
            qid,
            emails[gold[qid]["path"]],
            questions[qid],
            gold[qid]["gold_answer"],
            answer,
        )
        for qid, answer in entries
        if sends(answer)
    ]
    unique, alias = unique_items(to_send, {i.key: i.key for i in to_send})
    raw_dir = paths.root / "judge_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{run_dir.name}.{model.replace(':', '_')}.{RAW_SUFFIX}"
    progress = JudgeResume.open(raw_dir / f"{stem}.progress.jsonl") if resume else None
    judged = asyncio.run(
        _judge_with_one_retry(unique, urls, model, cfg, progress, request_timeout_s)
    )
    n_unjudged = sum(item.key not in judged for item in unique)
    if n_unjudged:
        logger.error("%s: %d / %d unjudged; rerun with --resume", run_dir, n_unjudged, len(unique))
        return {"n_judge_calls": len(unique), "n_unjudged": n_unjudged}

    target = out_dir / run_dir.name
    target.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for qid, answer in entries:
        if not sends(answer):
            records.append({"qid": qid, "label": LABEL_MISSING, "status": STATUS_LEXICAL})
            continue
        label = extract_label(judged[alias[qid]][1])
        records.append(
            {
                "qid": qid,
                "label": label,
                "status": STATUS_MODEL if label is not None else STATUS_UNPARSED,
            }
        )
    with (target / CRAG4).open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    with (raw_dir / f"{stem}.jsonl").open("w", encoding="utf-8") as f:
        for key, (_, raw) in judged.items():
            f.write(json.dumps({"qid": key, "label": extract_label(raw), "output": raw}) + "\n")
    return {
        "n": len(records),
        "n_judge_calls": len(unique),
        "n_unjudged": 0,
        "label_counts": dict(Counter(str(r["label"]) for r in records)),
        "status_counts": dict(Counter(r["status"] for r in records)),
    }
