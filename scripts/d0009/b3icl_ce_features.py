"""d0009 B3_inbox_context_live（Iteration 43）：実機の実行の全候補の ce_features.jsonl（R3′・V2 の特徴量 ce_max・ce_top1）を score-server で求める．

使い方（リポジトリの直下．`b3ic_hosts.sh scorers-up`・`tunnels-open scorer` の後．gpu4 の GPU は使わない）:
    uv run python scripts/d0009/b3icl_ce_features.py <run_dir> --scorer-url <URL>... [--resume]
計算は `atrium select-features` と同じ `select_eval.cross_encoder_features`（質問と文脈の各文の関連度の最大・先頭の文の関連度）で，
採点だけを `RemoteCandidateScorer`（fp16・最大長 1,024 の score-server）へ送る（Iteration 42 の new 腕と同じ採点）．
質問 1 行（3 候補）の結果を ce_features.jsonl へ追記し，--resume では書いてある質問を飛ばす．採点に失敗した質問が残れば終了コード 3．
"""

from __future__ import annotations

import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from atrium.analysis import read_results
from atrium.data_enronqa import read_inbox
from atrium.inbox_context_eval import SCORE_STREAMS_PER_SERVER
from atrium.judge import question_texts
from atrium.paths import dataset_paths
from atrium.requester import RemoteCandidateScorer
from atrium.select_eval import CE_FEATURES, cross_encoder_features

EXIT_INCOMPLETE = 3


def main() -> int:
    """未計算の質問の ce_features を求めて追記し，結果の要約を標準出力へ出す．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir")
    parser.add_argument("--data-dir", default="artifacts")
    parser.add_argument("--scorer-url", action="append", required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    run_dir = Path(args.run_dir)
    out_path = run_dir / CE_FEATURES
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    done: set[str] = set()
    if args.resume and out_path.exists():
        done = {
            json.loads(line)["qid"] for line in out_path.read_text("utf-8").splitlines() if line
        }
    elif out_path.exists():
        out_path.unlink()
    todo = [r for r in rows if r["qid"] not in done]
    inboxes = {
        str(c["source"])
        for r in todo
        for c in (r.get("owner_answer") or {}).get("candidates") or []
    }
    text_of = {
        d["id"]: f"{d['title']}\n{d['content']}".strip()
        for inbox in sorted(inboxes)
        for d in read_inbox(paths, inbox)
    }
    question_of = question_texts(paths)
    scorer = RemoteCandidateScorer(args.scorer_url)
    lock = threading.Lock()
    n_failed = 0
    with out_path.open("a", encoding="utf-8") as out:

        def one(row: dict[str, object]) -> None:
            nonlocal n_failed
            try:
                features = cross_encoder_features([row], question_of, text_of, scorer.scores)
            except (httpx.HTTPError, ValueError):
                with lock:
                    n_failed += 1
                return
            with lock:
                for item in features:
                    out.write(json.dumps(item) + "\n")
                out.flush()

        with ThreadPoolExecutor(
            max_workers=SCORE_STREAMS_PER_SERVER * len(args.scorer_url)
        ) as pool:
            list(pool.map(one, todo))
    summary = {
        "run": run_dir.name,
        "n_questions": len(rows),
        "n_already": len(done),
        "n_todo": len(todo),
        "n_failed": n_failed,
        "counts_by_server": scorer.counts(),
    }
    print(json.dumps(summary))
    return EXIT_INCOMPLETE if n_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
