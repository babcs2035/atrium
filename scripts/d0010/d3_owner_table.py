"""d0010 D3（Iteration 56）：H4（holdout4）の P の候補の文脈の cross-encoder の得点の表 `holdout4_owner.jsonl` を GPU の PC の score-server で作る．

使い方（リポジトリの直下．wafl500〜509 の 1 台で score-server を起動し，SSH の転送を開いた後に．運用ルール 14）:
    uv run python scripts/d0010/d3_owner_table.py --data-dir artifacts --run results/d0010_d3_collect_p \
        --out-dir results/d0010_d3_load/table --scorer-url http://127.0.0.1:182NN
- `scripts/d0009/a6_owner_table.py` の P の部分と同じ手順：H4 の受信箱ごとの先頭 4 問（524 問）について，P を `aggregate: max_score`・`save_candidates` で流した
  実行（`--run`．d3_config.py の `--collect`）の候補ごとの `context_doc_ids` を，候補ごとに別の呼び出しで採点する（得点は live の `CrossEncoderReranker.scores` と同じ
  fp32・同じ revision の score-server が返す）．採点する文は live と同じ「題 + 改行 + 本文」．
- 既存の表は変えない：`<data-dir>/enronqa/ce_table/holdout4_owner.jsonl` が既にあれば何もせず終わる（新しいファイルだけを作る）．
- 結果の件数・採点の時間は `<out-dir>/table_check.json`．
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from atrium.analysis import read_results
from atrium.benchmarks import load_questions
from atrium.data_enronqa import QUESTION_FILES, read_inbox
from atrium.paths import dataset_paths
from atrium.requester import RemoteCandidateScorer

SPLIT = "holdout4"
QUESTIONS_PER_INBOX = 4


def main() -> None:
    """P の候補の文脈を採点して表を書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--run", required=True, help="P を max_score・save_candidates で流した実行")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--scorer-url", action="append", required=True)
    args = parser.parse_args()
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    table = paths.ce_table_owner(SPLIT)
    if table.exists():
        print(f"{table} already exists; nothing to do")
        return
    questions = load_questions(paths.questions.parent / QUESTION_FILES[SPLIT], QUESTIONS_PER_INBOX)
    question_of = {q.qid: q.question for q in questions}
    rows = {
        r["qid"]: r
        for r in read_results(Path(args.run) / "results.jsonl")
        if r.get("error") is None
    }
    missing = [qid for qid in question_of if qid not in rows]
    if missing:
        raise RuntimeError(f"{len(missing)} questions have no successful row in {args.run}")
    contexts = {
        qid: [list(c["context_doc_ids"]) for c in rows[qid]["owner_answer"]["candidates"]]
        for qid in question_of
    }
    inboxes = {d.split("/")[0] for lists in contexts.values() for ids in lists for d in ids}
    text_of = {
        d["id"]: f"{d['title']}\n{d['content']}".strip()
        for inbox in sorted(inboxes)
        for d in read_inbox(paths, inbox)
    }
    scorer = RemoteCandidateScorer(args.scorer_url)
    scores: dict[tuple[str, str], float] = {}
    call_times: list[float] = []
    for qid, lists in contexts.items():
        for ids in lists:
            start = time.perf_counter()
            values = scorer.scores(question_of[qid], [text_of[d] for d in ids])
            call_times.append(time.perf_counter() - start)
            scores.update({(qid, d): v for d, v in zip(ids, values, strict=True)})
    tmp = table.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for (qid, doc_id), score in scores.items():
            row = {"qid": qid, "query": question_of[qid], "doc_id": doc_id, "score": score}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(table)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    check = {
        "table": str(table),
        "n_questions": len(question_of),
        "n_calls": len(call_times),
        "n_unique_pairs": len(scores),
        "call_median_s": statistics.median(call_times),
        "scorer_urls": args.scorer_url,
    }
    (out_dir / "table_check.json").write_text(json.dumps(check, indent=1), encoding="utf-8")
    print(json.dumps(check, indent=1))


if __name__ == "__main__":
    main()
