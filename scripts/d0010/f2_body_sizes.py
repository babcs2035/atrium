"""d0010 F2（Iteration 57）：質問者が送る要求の本文の大きさ（バイト）を道ごとに出すオフラインの計算（実機を使わない）．

使い方（リポジトリの直下．データは制御点の atrium-data/enronqa の一部（queries/holdout4・benchmark/holdout4_questions.jsonl・各受信箱の chunk）を置いた --data-dir から読む）:
    uv run python scripts/d0010/f2_body_sizes.py --data-dir DIR --placement results/<run>/placement.json \
        --p-results results/<plain P の実行>/results.jsonl --r-results results/<plain R の実行>/results.jsonl \
        --c-results results/<plain C の実行>/results.jsonl --out results/d0010_f2_tls/body_sizes.json
実行の経路と同じ組み立て（`ProbeRequest`・`AnswerRequest`・`RetrieveRequest`・`GenerateRequest` の `model_dump` → httpx の json= と同じ JSON）で，
H4 の P・C は受信箱ごとの先頭 4 問（524 問），R は全 2,586 問の本文のバイト数を数える．本文は plain と tls で同じ（暗号化は本文を変えない）．
質問者の実行の道は変えない．実行の記録（`results.jsonl`）からは，選ばれた受信箱・委託の有無・文脈にした文書の ID・R の取得先を読む．
推定が混ざる所：probe の `bm25.idf` の値は実行の値ではなく桁数が同じ定数（語の集合・長さは実際と同じ）．generate の `docs[].score` も同様．
probe のノードは，配置の先頭 24 台（実行では bm25_probe が 24 台へ送る．本文の大きさは台に依らずほぼ同じ）．
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from atrium.acl import VIEWER_FIELDS
from atrium.benchmarks import load_questions
from atrium.protocol import (
    AnswerRequest,
    Bm25Query,
    DocOut,
    GenerateRequest,
    ProbeRequest,
    RetrieveRequest,
)
from atrium.routing.advert import tokenize

QUESTIONS_PER_INBOX = 4
PROBE_NODES = 24
K_CONTEXT = 5  # enronqa の k_context（config.yaml の data.enronqa.k_context．P の委託・C の生成が使う文書の数）
K_RETRIEVE = 50  # R の取得の件数（retrieval.k_ret）
FLOAT_PLACEHOLDER = 0.4634836018087453  # 実行の値と桁数が同じ定数


def json_len(obj: Any) -> int:
    """httpx の json= と同じ符号化（コンパクト・非 ASCII はそのまま）の UTF-8 のバイト数．"""
    return len(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    )


def summarize(per_question: list[list[int]]) -> dict[str, float]:
    """問ごとの要求の本文のバイト数の列（問 → 各要求の大きさ）から，要求 1 つ・1 問あたりの量を出す．"""
    sizes = [b for q in per_question for b in q]
    totals = [sum(q) for q in per_question]
    return {
        "n_questions": len(per_question),
        "requests_per_question_mean": statistics.fmean(len(q) for q in per_question),
        "request_bytes_median": statistics.median(sizes),
        "request_bytes_mean": statistics.fmean(sizes),
        "bytes_per_question_median": statistics.median(totals),
        "bytes_per_question_mean": statistics.fmean(totals),
        "bytes_total": sum(totals),
    }


def main() -> None:
    """P・R・C の要求の本文の大きさを数えて JSON に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--placement", type=Path, required=True)
    parser.add_argument("--p-results", type=Path, required=True)
    parser.add_argument("--r-results", type=Path, required=True)
    parser.add_argument("--c-results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    placement = json.loads(args.placement.read_text(encoding="utf-8"))
    nodes = placement["nodes"]
    delegate_of = placement["delegate_of"]
    url_of = {n["host"]: n["url"] for n in nodes}
    node_of_shard = {s: n["host"] for n in nodes for s in n["shard_ids"]}
    ids = json.loads(
        (args.data_dir / "queries/holdout4/query_ids.json").read_text(encoding="utf-8")
    )
    emb = np.load(args.data_dir / "queries/holdout4/Snowflake__snowflake-arctic-embed-m-v1.5.npy")
    row_of = {qid: i for i, qid in enumerate(ids)}
    questions_path = args.data_dir / "benchmark/holdout4_questions.jsonl"
    q_p = {q.qid: q for q in load_questions(questions_path, QUESTIONS_PER_INBOX)}
    q_all = {q.qid: q for q in load_questions(questions_path)}

    def read_rows(path: Path) -> dict[str, dict[str, Any]]:
        return {
            r["qid"]: r
            for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())
            if r["error"] is None
        }

    rows_p, rows_r, rows_c = (
        read_rows(args.p_results),
        read_rows(args.r_results),
        read_rows(args.c_results),
    )
    mails: dict[str, dict[str, Any]] = {}
    loaded: set[str] = set()

    def mail(doc_id: str) -> dict[str, Any]:
        """メール 1 通（受信箱の chunk から読む．受信箱ごとに 1 回だけ読む）．"""
        inbox = doc_id.split("/", 1)[0]
        if inbox not in loaded:
            for line in (
                (args.data_dir / inbox / "chunk" / f"{inbox}.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ):
                d = json.loads(line)
                mails[d["id"]] = d
            loaded.add(inbox)
        return mails[doc_id]

    def doc_out(doc_id: str) -> DocOut:
        m = mail(doc_id)
        return DocOut(
            doc_id=m["id"], title=m["title"], content=m["content"], score=FLOAT_PLACEHOLDER
        )

    def embedding_of(qid: str) -> list[float]:
        return emb[row_of[qid]].astype(np.float32).tolist()

    def bm25_of(question: str) -> Bm25Query:
        return Bm25Query(
            idf={t: FLOAT_PLACEHOLDER for t in sorted(set(tokenize(question)))},
            avg_doc_len=123.456789012345,
        )

    probe_nodes = nodes[:PROBE_NODES]
    out: dict[str, Any] = {"placeholders": "bm25.idf・docs[].score は桁数が同じ定数", "routes": {}}
    by_route: dict[str, list[list[int]]] = defaultdict(list)
    embedding_bytes: list[int] = []
    for qid, q in q_p.items():
        e = embedding_of(qid)
        embedding_bytes.append(json_len(e))
        # P：probe（bm25_probe．24 台）
        probe = [
            json_len(
                ProbeRequest(
                    shard_ids=n["shard_ids"], embedding=e, bm25=bm25_of(q.question)
                ).model_dump(exclude_none=True)
            )
            for n in probe_nodes
        ]
        by_route["P /v1/probe"].append(probe)
        # P：answer（選ばれた受信箱ごと）と，委託された answer の generate
        row = rows_p.get(qid)
        if row is None:
            continue
        answers: list[int] = []
        generates: list[int] = []
        delegated = {na["source"]: na.get("delegated_to") for na in row.get("node_answers") or []}
        cands = {c["source"]: c for c in row["owner_answer"]["candidates"]}
        for source in row["selected_sources"]:
            host = node_of_shard[source]
            body = AnswerRequest(
                dataset="enronqa",
                question=q.question,
                options=q.options,
                shard_ids=[source],
                k=K_CONTEXT,
                embedding=e,
                query_id=q.source_qid,
                delegate_url=url_of[delegate_of[host]] if host in delegate_of else None,
                allow_unknown=False,
                with_features=True,
                with_context_docs=True,
            ).model_dump(exclude=VIEWER_FIELDS)
            answers.append(json_len(body))
            if delegated.get(source):
                docs = [doc_out(d) for d in cands[source]["context_doc_ids"]]
                gen = GenerateRequest(
                    dataset="enronqa",
                    question=q.question,
                    options=q.options,
                    docs=docs,
                    logprobs=True,
                )
                generates.append(json_len(gen.model_dump()))
        by_route["P /v1/answer"].append(answers)
        by_route["P delegated /v1/generate (node to node)"].append(generates)
    # R：probe（24 台）と retrieve（選ばれた受信箱ごと 1 シャード）
    for qid, row in rows_r.items():
        q = q_all[qid]
        e = embedding_of(qid)
        by_route["R /v1/probe"].append(
            [
                json_len(
                    ProbeRequest(
                        shard_ids=n["shard_ids"], embedding=e, bm25=bm25_of(q.question)
                    ).model_dump(exclude_none=True)
                )
                for n in probe_nodes
            ]
        )
        by_route["R /v1/retrieve"].append(
            [
                json_len(
                    RetrieveRequest(
                        shard_id=s,
                        k=K_RETRIEVE,
                        embedding=e,
                        query_id=q.source_qid,
                        query_text=q.question,
                    ).model_dump()
                )
                for s in row["selected_sources"]
            ]
        )
    # C：生成（上位 5 通を載せる）
    for qid, row in rows_c.items():
        if qid not in q_p:
            continue
        q = q_p[qid]
        docs = [doc_out(d) for d in row["top_doc_ids"][:K_CONTEXT]]
        by_route["C /v1/generate (requester to GPU node)"].append(
            [
                json_len(
                    GenerateRequest(
                        dataset="enronqa", question=q.question, options=q.options, docs=docs
                    ).model_dump()
                )
            ]
        )
    out["embedding_json_bytes_median"] = statistics.median(embedding_bytes)
    out["routes"] = {name: summarize(per_q) for name, per_q in by_route.items() if per_q}
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
