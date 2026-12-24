"""Iteration 67（p2p.probe_query_rewrite）：bm25_probe の持ち主の特定に使う質問の書き換え（kw・q2d・hyde）のプロンプト・後処理・語と埋め込みの合成．

書き換えは probe の語の列と埋め込みにだけ使う．受信箱の中の検索・生成・採点は元の質問のまま．
プロンプトの指示は事前登録（journal の Iteration 67）の 3 つの指示で固定する．
使い方: `build_messages(kind, question)` を Ollama の /api/chat へ送り，出力を `clean_output` で整え，
`rewrite_terms`（語の列）と `hyde_embedding`（埋め込み）で probe の入力を作る．
"""

from __future__ import annotations

import re

import numpy as np

from atrium.arrays import F32Array
from atrium.routing.advert import tokenize

KINDS = ("kw", "q2d", "hyde")

# 事前登録の指示（英語のメールが対象なので英語で出す）
_KW_INSTRUCTION = (
    "List up to 10 words (names of people, companies, projects, specialist terms) that are likely to "
    "appear in the email that answers this question. Separate them with commas. Do not write any explanation."
)
_Q2D_INSTRUCTION = (
    "Write a short business email (subject and body, within 100 words) that answers this question."
)
INSTRUCTIONS: dict[str, str] = {
    "kw": _KW_INSTRUCTION,
    "q2d": _Q2D_INSTRUCTION,
    "hyde": _Q2D_INSTRUCTION,
}
NUM_PREDICT: dict[str, int] = {"kw": 64, "q2d": 192, "hyde": 192}
MAX_CHARS: dict[str, int] = {"kw": 300, "q2d": 1200, "hyde": 1200}
# hyde は q2d と同じ疑似のメールを使う（生成は 1 回で済ませる）
GENERATION_KIND: dict[str, str] = {"kw": "kw", "q2d": "q2d", "hyde": "q2d"}

OLLAMA_NUM_CTX = 4096
_CAPITALIZED = re.compile(r"\b[A-Z][a-zA-Z]+")


def build_messages(kind: str, question: str) -> list[dict[str, str]]:
    """Ollama の /api/chat へ送る messages（指示 + 質問）."""
    if kind not in INSTRUCTIONS:
        raise ValueError(f"unknown rewrite kind: {kind}")
    return [{"role": "user", "content": f"{INSTRUCTIONS[kind]}\n\nQuestion: {question}"}]


def clean_output(kind: str, text: str) -> str:
    """出力の前後の空白を除き，型ごとの上限の字数で切る（空なら空文字．呼び出し側が元の質問へ戻す）."""
    return text.strip()[: MAX_CHARS[kind]]


def rewrite_terms(question: str, rewrite: str) -> list[str]:
    """probe の語の列 ＝ 元の質問の語 ∪ 書き換えの語（出現順で重複を除く）．書き換えが空なら元の質問の語だけ."""
    seen: set[str] = set()
    out: list[str] = []
    for tok in (*tokenize(question), *tokenize(rewrite)):
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def question_plus_rewrite(question: str, rewrite: str) -> str:
    """q2d の埋め込みの入力（元の質問 ＋ 空白 ＋ 疑似のメール）．書き換えが空なら元の質問."""
    return f"{question} {rewrite}" if rewrite else question


def hyde_embedding(question_emb: F32Array, doc_emb: F32Array) -> F32Array:
    """HyDE 式：正規化（質問の埋め込み ＋ 疑似のメールの埋め込み）．行ごと．疑似のメールが無い行は呼び出し側が質問の埋め込みへ戻す."""
    total = question_emb + doc_emb
    norm = np.linalg.norm(total, axis=-1, keepdims=True)
    return np.asarray(total / np.maximum(norm, 1e-12), dtype=np.float32)


def is_fabricated(question: str, rewrite: str) -> bool:
    """書き換えに，質問に無い大文字で始まる語がある（作り話の固有名詞の目安．記述用）."""
    in_question = {w.lower() for w in _CAPITALIZED.findall(question)}
    return any(w.lower() not in in_question for w in _CAPITALIZED.findall(rewrite))
