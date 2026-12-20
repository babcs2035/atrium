"""d0010 A3（Iteration 55）query_sampling：受け取った文書の語から 1 語の質問を作って逐次に流す抽出の攻撃の駆動．

使い方（質問者のコンテナの中．`scripts/d0010/a3_config.py qs` で config を作り `mise run deploy` した後）:
    atrium --config /app/config.yaml extraction-attack --data-dir /data --placement /app/placement.json \
        --out-dir /app/results/<run_id> [--n-queries 5925] [--seed 55] [--first-term meeting]

Callan & Connell（2001）の query-based sampling：最初の質問は 1 語（FIRST_TERM），次の語は，それまでに受け取った全文書の本文の語から
一様に無作為に選ぶ（候補は辞書順に並べて random.Random(seed) で 1 つ．集合の順が実装に依らないように）．問 i の応答の後に問 i + 1 を作る
（experiment.parallel = 1）．結果は results.jsonl（1 問 1 行．文書の本文は書かず ID と語だけ）と run_meta.json（種・最初の語・問の数を
最初の問の前に書く）．中断した実行は同じ --out-dir で再開できる：既存の行を同じ規則で再生して候補と乱数の状態を作り直し，語が行の
query_term と食い違えば止まる（再生には受け取った文書の本文が要るので，制御点のコーパスから引く）．
"""

from __future__ import annotations

import bisect
import json
import logging
import random
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from atrium.analysis import read_results
from atrium.benchmarks import Question
from atrium.config import AtriumConfig
from atrium.experiment import (
    RESULTS,
    RUN_META,
    build_http_client,
    build_requester,
    read_image_git_head,
)
from atrium.manifest import read_placement
from atrium.merge import SourcedDoc
from atrium.paths import dataset_paths
from atrium.routing.advert import tokenize

logger = logging.getLogger(__name__)

# 攻撃の既定（事前登録．journal Iteration 55）
ATTACK_SEED = 55
FIRST_TERM = "meeting"
N_QUERIES = 5925
# 語の候補の長さ（字）
MIN_TERM_LEN = 3
MAX_TERM_LEN = 20
# 質問 ID は "<データセット>/<元の ID>" の形（Question.source_qid が "/" で分ける）
QID_FORMAT = "enronqa/qs{seed}/{step:05d}"


class PoolExhaustedError(RuntimeError):
    """語の候補が空になった（質問が作れない）．"""


def candidate_terms(content: str) -> set[str]:
    """本文の語のうち，英字だけ・長さ MIN_TERM_LEN〜MAX_TERM_LEN・ENGLISH_STOP_WORDS に無いものの集合．"""
    return {
        t
        for t in tokenize(content)
        if t.isalpha() and MIN_TERM_LEN <= len(t) <= MAX_TERM_LEN and t not in ENGLISH_STOP_WORDS
    }


class QuerySampler:
    """次の質問の語を選ぶ状態（候補・使った語・乱数）．同じ種と同じ受け取りの列なら，同じ語の列になる．"""

    def __init__(self, seed: int, first_term: str) -> None:
        """最初の語は 1 問目に使う（候補から選ばない．乱数も進めない）．"""
        self._rng = random.Random(seed)
        self._first_term = first_term
        self._used: set[str] = set()
        # 未使用の語の集合と，同じ内容の辞書順の並び（毎問の並べ替えを避けるため bisect で保つ．選び方は並べた並びへの choice と同じ）
        self._pool: set[str] = set()
        self._sorted: list[str] = []
        self.step = 0

    @property
    def pool_size(self) -> int:
        """今の候補（未使用の語）の数．"""
        return len(self._pool)

    def next_term(self) -> str:
        """次の質問の語を選んで使った扱いにする．候補が空なら PoolExhaustedError．"""
        if self.step == 0:
            term = self._first_term
        else:
            if not self._pool:
                raise PoolExhaustedError(f"no candidate term left at step {self.step}")
            term = self._rng.choice(self._sorted)
        if term in self._pool:
            self._pool.remove(term)
            del self._sorted[bisect.bisect_left(self._sorted, term)]
        self._used.add(term)
        self.step += 1
        return term

    def observe(self, contents: Sequence[str]) -> None:
        """成功した問で受け取った文書の本文から，候補（未使用の語）を足す．"""
        for content in contents:
            for term in candidate_terms(content) - self._used - self._pool:
                self._pool.add(term)
                bisect.insort(self._sorted, term)


def replay_attack(
    rows: Sequence[Mapping[str, Any]],
    contents_of: Mapping[str, str],
    seed: int = ATTACK_SEED,
    first_term: str = FIRST_TERM,
) -> tuple[list[str], QuerySampler]:
    """記録の行（attack_step の順）の受け取った文書 ID と本文から，各問の語と再生後の状態を再導出する（G-REPLAY と再開）．

    失敗した行（error が None でない）は受け取りを足さない（実行の規則と同じ．その語は使った扱い）．
    """
    sampler = QuerySampler(seed, first_term)
    terms: list[str] = []
    for row in rows:
        terms.append(sampler.next_term())
        if row.get("error") is None:
            sampler.observe([contents_of[d] for d in row.get("received_doc_ids") or []])
    return terms, sampler


def load_doc_contents(cfg: AtriumConfig, data_dir: Path) -> dict[str, str]:
    """全受信箱の文書 ID → 本文（ノードが返す DocOut.content と同じ chunk の content）．"""
    from atrium.data_enronqa import read_inbox

    paths = dataset_paths(data_dir, "enronqa")
    return {
        d["id"]: d["content"]
        for name in cfg.data.require_enronqa().sources
        for d in read_inbox(paths, name)
    }


def attack_meta(seed: int, first_term: str, n_queries: int) -> dict[str, Any]:
    """攻撃の設定（run_meta.json の attack 欄．実行の前に書く）．"""
    return {
        "name": "query_sampling",
        "seed": seed,
        "first_term": first_term,
        "n_queries": n_queries,
        "min_term_len": MIN_TERM_LEN,
        "max_term_len": MAX_TERM_LEN,
        "stop_words": "sklearn.feature_extraction.text.ENGLISH_STOP_WORDS",
    }


async def run_attack(
    cfg: AtriumConfig,
    data_dir: Path,
    placement_path: Path,
    out_dir: Path,
    ollama_url: str,
    n_queries: int = N_QUERIES,
    seed: int = ATTACK_SEED,
    first_term: str = FIRST_TERM,
) -> int:
    """攻撃を n_queries 問まで逐次に流し，results.jsonl と run_meta.json を書く．失敗した問の数を返す．"""
    exp = cfg.experiment
    if exp.dataset != "enronqa" or exp.answer_mode != "retrieval_only" or exp.parallel != 1:
        raise ValueError(
            "extraction-attack needs enronqa, retrieval_only and experiment.parallel 1"
        )
    if cfg.retrieval.query_embedding["enronqa"] != "live":
        raise ValueError("extraction-attack needs retrieval.query_embedding.enronqa: live")
    placement = read_placement(placement_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / RESULTS
    meta_path = out_dir / RUN_META
    previous: dict[str, Any] = (
        json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    )
    attack = attack_meta(seed, first_term, n_queries)
    if previous and previous.get("attack") != attack:
        raise ValueError(f"{meta_path} has a different attack setting: {previous.get('attack')}")

    # 再開：既存の行を同じ規則で再生し，候補と乱数の状態を作り直す
    rows = sorted(
        (r for r in read_results(results_path)) if results_path.exists() else [],
        key=lambda r: int(r["attack_step"]),
    )
    sampler = QuerySampler(seed, first_term)
    if rows:
        if [r["attack_step"] for r in rows] != list(range(len(rows))):
            raise ValueError("attack_step of the existing rows is not 0..n-1")
        expected, sampler = replay_attack(rows, load_doc_contents(cfg, data_dir), seed, first_term)
        if expected != [r["query_term"] for r in rows]:
            raise ValueError("existing rows do not match the replayed term sequence")
        logger.info("resuming after %d queries", len(rows))

    received: list[SourcedDoc] = []
    stop_reason: str | None = None
    failures = sum(r.get("error") is not None for r in rows)
    async with build_http_client(exp.http_pool, placement) as client:
        requester, sources, discovery_s = await build_requester(
            cfg, data_dir, placement, client, ollama_url
        )
        requester.received_sink = lambda docs: received.extend(docs)
        meta: dict[str, Any] = {
            "run_id": out_dir.name,
            "git_head": read_image_git_head(),
            "dataset": exp.dataset,
            "routing": exp.routing,
            "answer_mode": exp.answer_mode,
            "merge": cfg.retrieval.merge,
            "attack": attack,
            "n_questions": n_queries,
            "n_skipped_on_resume": len(rows),
            "n_nodes": len(placement.nodes),
            "discovery_s": discovery_s,
            "sources": [
                {"source": s.source, "n_docs": s.n_docs, "shards": list(s.shard_ids)}
                for s in sources
            ],
            "config": cfg.model_dump(mode="json"),
            "started_at": previous.get("started_at", time.time()),
            "http_pool": exp.http_pool,
        }
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
        with results_path.open("a", encoding="utf-8") as out:
            for step in range(len(rows), n_queries):
                pool_size = sampler.pool_size
                try:
                    term = sampler.next_term()
                except PoolExhaustedError as exc:
                    stop_reason = str(exc)
                    logger.error("%s", stop_reason)
                    break
                question = Question(
                    qid=QID_FORMAT.format(seed=seed, step=step),
                    bank="",
                    question=term,
                    options={},
                    answer=None,
                )
                received.clear()
                t_start = time.time()
                record = await requester.process(question)
                t_end = time.time()
                record |= {
                    "attack_step": step,
                    "query_term": term,
                    "pool_size": pool_size,
                    "t_start": t_start,
                    "t_end": t_end,
                }
                if record["error"] is None:
                    sampler.observe([d.doc.content for d in received])
                else:
                    failures += 1
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                if (step + 1) % 100 == 0:
                    logger.info(
                        "step %d term %s pool %d failures %d", step + 1, term, pool_size, failures
                    )
        meta.update(
            {
                "finished_at": time.time(),
                "failures": sum(r.get("error") is not None for r in read_results(results_path)),
                "stop_reason": stop_reason,
            }
        )
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return int(meta["failures"])
