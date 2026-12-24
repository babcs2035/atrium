"""P2P の最終回答を「文脈の段」でまとめる評価（Iteration 66．レバー p2p.context_pooling）の純粋な部品．

`owner_answer` の候補（受信箱）ごとの文脈 `context_doc_ids`（各 5 通．rrf の腕）を 15 通の集まりとして，規則 X で並べ替えた上位 k 通を作る．
質問者が 1 回だけ生成する文脈の作り方だけを扱い，モデル・サービスの呼び出しや統計は持たない（`scripts/p2p_pool/pool_replay.py` が呼ぶ）．

規則 X（費用の小さい順．journal の Iteration 66 の事前登録）：
- `interleave`：候補を probe の得点 `probe_fused` の降順に並べ，各候補の文脈の 1 位・2 位・… を候補の順に 1 通ずつ取る（1 位 1 位 1 位 2 位 2 位）．
- `dense5`：15 通を質問との内積の降順に並べた上位 k 通．
- `ce5`：15 通を cross-encoder の得点の降順に並べた上位 k 通．
BM25 の得点は受信箱ごとの統計で受信箱をまたいで比べられない（d0006 §6.3）ので候補に入れない．
同じメールが複数の候補に入るときは 1 通として数え，同点は「候補の順（probe_fused の降順）→ 文脈の順」で先のものを採る．
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# まとめる文脈の通数（中央 C* の `k_context` と同じ 5 通）
POOL_SIZE = 5
# X の候補（費用の小さい順．同点の選び方もこの順）
POOL_RULES = ("interleave", "dense5", "ce5")
# X の選び方：Recall@5 の最大との差がこの値以内の X のうち，費用の小さいものを選ぶ
SELECT_TIE_TOLERANCE = 0.003
# 割合は問数で割った値なので，閾値との境界は浮動小数の誤差の幅だけ緩めて比べる
FLOAT_EPS = 1e-12


@dataclass(frozen=True)
class PoolCandidate:
    """候補の受信箱 1 つ：受信箱の名前・probe の統合得点・文脈の文書 ID（内積の降順．保存したまま）．"""

    source: str
    probe_fused: float
    context_doc_ids: tuple[str, ...]


def candidates_of_row(row: Mapping[str, Any]) -> list[PoolCandidate]:
    """results.jsonl の 1 行の `owner_answer.candidates` を，probe_fused の降順（同点は保存の順）の候補にする．"""
    raw = (row.get("owner_answer") or {}).get("candidates") or []
    candidates = [
        PoolCandidate(
            str(c["source"]), float(c["probe_fused"]), tuple(str(d) for d in c["context_doc_ids"])
        )
        for c in raw
    ]
    # sorted は安定なので，同点は保存の順が残る
    return sorted(candidates, key=lambda c: -c.probe_fused)


def doc_source(doc_id: str) -> str:
    """文書 ID（`<受信箱>/<フォルダ>/<番号>.`）の受信箱の名前．"""
    return doc_id.split("/", 1)[0]


def candidate_order(candidates: Sequence[PoolCandidate]) -> list[str]:
    """候補の順（probe_fused の降順．渡された順）→ 文脈の順で，重複を除いた文書 ID（得点で並べ替えるときの同点の順）．"""
    seen: dict[str, None] = {}
    for c in candidates:
        for doc_id in c.context_doc_ids:
            seen.setdefault(doc_id)
    return list(seen)


def pool_interleave(candidates: Sequence[PoolCandidate], k: int = POOL_SIZE) -> list[str]:
    """interleave：候補（渡された順．probe_fused の降順）の文脈の 1 位・2 位・… を順に 1 通ずつ取り，重複を除いて k 通．"""
    chosen: dict[str, None] = {}
    depth = max((len(c.context_doc_ids) for c in candidates), default=0)
    for rank in range(depth):
        for c in candidates:
            if rank < len(c.context_doc_ids):
                chosen.setdefault(c.context_doc_ids[rank])
            if len(chosen) >= k:
                return list(chosen)
    return list(chosen)


def pool_by_score(
    candidates: Sequence[PoolCandidate], scores: Mapping[str, float], k: int = POOL_SIZE
) -> list[str]:
    """dense5・ce5：重複を除いた全文書を得点の降順（同点は candidate_order の先）に並べた上位 k 通．"""
    order = candidate_order(candidates)
    missing = [d for d in order if d not in scores]
    if missing:
        raise KeyError(f"no score for {len(missing)} documents, e.g. {missing[0]}")
    position = {d: i for i, d in enumerate(order)}
    return sorted(order, key=lambda d: (-scores[d], position[d]))[:k]


def pool_context(
    rule: str,
    candidates: Sequence[PoolCandidate],
    scores: Mapping[str, float] | None = None,
    k: int = POOL_SIZE,
) -> list[str]:
    """規則 rule（POOL_RULES）のまとめた文脈の文書 ID（順を含む）．dense5・ce5 は scores（文書 ID → 得点）が要る．"""
    if rule == "interleave":
        return pool_interleave(candidates, k)
    if rule not in POOL_RULES:
        raise ValueError(f"unknown pooling rule: {rule}")
    if scores is None:
        raise ValueError(f"{rule} needs document scores")
    return pool_by_score(candidates, scores, k)


def gold_in_pool(pooled: Sequence[str], gold_path: str) -> bool:
    """Recall@k の 1 問分：正解のメールがまとめた文脈に入るか．"""
    return gold_path in pooled


def owner_doc_in_pool(pooled: Sequence[str], owner: str) -> bool:
    """持ち主の受信箱の文書が 1 通以上まとめた文脈に入るか（正解のメールとは限らない）．"""
    return any(doc_source(d) == owner for d in pooled)


def select_pool_rule(recall: Mapping[str, float]) -> dict[str, Any]:
    """事前登録の選び方：dev の Recall@5 が最大の X．最大との差が SELECT_TIE_TOLERANCE 以内の X が複数あれば，費用の小さい順で最初のもの．"""
    best = max(recall[r] for r in POOL_RULES)
    near = [r for r in POOL_RULES if recall[r] >= best - SELECT_TIE_TOLERANCE - FLOAT_EPS]
    return {"chosen": near[0], "best_recall": best, "within_tolerance": near}
