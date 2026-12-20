"""d0010 E3（Iteration 48）：P の新しい 4 回の verify_features.jsonl に，（質問・候補の番号・文脈・回答）が既存の r1 と同じ候補の検証の得点を種として書く．

使い方（リポジトリの直下．`e3_post.sh verify` の前．GPU は使わない）:
    uv run python scripts/d0010/e3_seed_verify.py <run_dir>... [--from <r1_run_dir>...]
検証の入力は文脈・質問・回答だけで温度 0 の判定なので，入力が同じ候補の得点は使い回せる（Iteration 42・43 の `seed_verify_rows` と同じ扱い．
`atrium.inbox_context_eval.previous_verify_index` を使う）．残りの候補は `verify-features --resume` が採点する．書く前に既に行があれば何もしない．
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from atrium.inbox_context_eval import VERIFY_FEATURES, previous_verify_index, read_jsonl

R1_RUNS = ("results/d0009_b3icl_h3_rrf", "results/d0009_b3icl_h3_bm25")


def main() -> None:
    """各実行の候補のうち，入力が r1 と同じ候補の得点の行を verify_features.jsonl に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", nargs="+")
    parser.add_argument("--from", dest="sources", nargs="+", default=list(R1_RUNS))
    args = parser.parse_args()
    previous = previous_verify_index([Path(d) for d in args.sources])
    for run in args.run_dir:
        out = Path(run) / VERIFY_FEATURES
        if out.exists() and out.stat().st_size > 0:
            print(json.dumps({"run": run, "skipped": "verify_features.jsonl exists"}))
            continue
        rows = []
        n_candidates = 0
        for row in read_jsonl(Path(run) / "results.jsonl"):
            for i, cand in enumerate((row.get("owner_answer") or {}).get("candidates") or []):
                n_candidates += 1
                key = (row["qid"], i, tuple(cand["context_doc_ids"]), cand["answer"])
                if key in previous:
                    rows.append(previous[key])
        out.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
        )
        print(json.dumps({"run": run, "n_candidates": n_candidates, "n_seeded": len(rows)}))


if __name__ == "__main__":
    main()
