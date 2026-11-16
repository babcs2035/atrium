"""d0009 B3_inbox_context_live（Iteration 43）：H3（holdout3）の質問集合の確認（G-Q）を results/d0009_b3icl_h3_questions.json に書く．

使い方（リポジトリの直下．`atrium data enronqa holdout3`・`holdout3-queries` の後．CPU だけ）:
    uv run python scripts/d0009/b3icl_questions.py <作る前の sha256 の一覧>
一覧は作る前に `(cd artifacts/enronqa && sha256sum benchmark/*.jsonl queries/holdout*/*.npy queries/holdout*/query_ids.json queries/*.npy queries/query_ids.json)` で取る．
G-Q：H3 の qid が test・dev・train・H・H2 と重ならない／既存のファイルの sha256 が変わらない．問の数・受信箱の数・正解のメールの重なりも記録する．
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

DATA = Path("artifacts/enronqa")
OUT = Path("results/d0009_b3icl_h3_questions.json")
OTHER_SPLITS = {
    "test": "questions.jsonl",
    "dev": "dev_questions.jsonl",
    "train": "train_questions.jsonl",
    "holdout": "holdout_questions.jsonl",
    "holdout2": "holdout2_questions.jsonl",
}
H3_FILE = "holdout3_questions.jsonl"
H3_GOLD = "holdout3_gold.jsonl"
UPPER_BOUND_H3 = 2726


def read_jsonl(path: Path) -> list[dict[str, object]]:
    """jsonl の全行を読む．"""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha256_of(path: Path) -> str:
    """ファイルの sha256．"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    """G-Q の確認の結果を書く．"""
    before = dict(
        reversed(line.split(maxsplit=1)) for line in Path(sys.argv[1]).read_text().splitlines()
    )
    bench = DATA / "benchmark"
    h3 = read_jsonl(bench / H3_FILE)
    h3_qids = {str(q["qid"]) for q in h3}
    overlaps = {
        name: len(h3_qids & {str(q["qid"]) for q in read_jsonl(bench / file)})
        for name, file in OTHER_SPLITS.items()
    }
    gold = {str(g["qid"]): g for g in read_jsonl(bench / H3_GOLD)}
    other_paths = {
        str(g["path"])
        for g in read_jsonl(bench / "gold.jsonl")
        + read_jsonl(bench / "holdout_gold.jsonl")
        + read_jsonl(bench / "holdout2_gold.jsonl")
    }
    query_ids = json.loads((DATA / "queries/holdout3/query_ids.json").read_text())
    changed = {
        name: sha256_of(DATA / name) != digest for name, digest in before.items() if name != ""
    }
    per_inbox = Counter(str(q["bank"]) for q in h3)
    passed = (
        not any(overlaps.values())
        and not any(changed.values())
        and set(gold) == h3_qids
        and query_ids == [str(q["qid"]) for q in h3]
    )
    OUT.write_text(
        json.dumps(
            {
                "n_questions": len(h3),
                "n_inboxes": len(per_inbox),
                "upper_bound_before_dedup": UPPER_BOUND_H3,
                "qid_overlap_with": overlaps,
                "gold_covers_all_qids": set(gold) == h3_qids,
                "query_ids_match_questions": query_ids == [str(q["qid"]) for q in h3],
                "n_h3_gold_emails_also_gold_of_other_splits": sum(
                    str(g["path"]) in other_paths for g in gold.values()
                ),
                "existing_files_changed": changed,
                "sha256_checked_files": len(before),
                "G_Q_passed": passed,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print(OUT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
