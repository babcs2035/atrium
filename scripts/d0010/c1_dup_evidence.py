"""d0010 C1 の値 duplicated_evidence（Iteration 60）：根拠のメールが別の受信箱にもある問（質問集合 HD．question_split: dup_evidence）の準備と集計．

**この集合の問は「根拠のメールとほぼ同じメール（Jaccard >= 0.9）が別の受信箱にもある」問であり，複数の持ち主にまたがる情報の統合を要する質問ではない（根拠の重複である）．**
事前登録は journal の Iteration 60，設計の自動判断は backlog B174．

使い方（リポジトリの直下．CPU のみ．データは --data-dir の enronqa/ から読む）:
    uv run python scripts/d0010/c1_dup_evidence.py select
        HD の質問・gold（`atrium data enronqa dup-evidence` で作ったもの）から，ゲート G-DSET・G-HD-N・G-DISJ・G-HOLD を確かめ，
        results/d0010_c1_dup_evidence/dup_questions_summary.json（数だけ）と dup_holders.json（メールの path だけ．本文は入れない）を書く．
        実機の前に commit して push する（選び方を結果の前に固定するため）．
出力は results/d0010_c1_dup_evidence/ の下だけ．既存の run・質問ファイルは書き換えない．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from atrium.benchmarks import load_questions
from atrium.config import load_config
from atrium.data_enronqa import (
    DUP_EVIDENCE_GOLD_FILE,
    DUP_EVIDENCE_PER_INBOX,
    EXTRA_SPLIT_GOLD_FILES,
    GOLD_FILE,
    QUESTION_FILES,
    SPLITS,
    _duplicate_email_paths,
    _read_split,
    dup_evidence_holders,
    read_emails,
)
from atrium.paths import dataset_paths

RESULTS = Path("results")
OUT = RESULTS / "d0010_c1_dup_evidence"
SUMMARY_FILE = OUT / "dup_questions_summary.json"
HOLDERS_FILE = OUT / "dup_holders.json"
EQ0_DUPLICATE_PATHS = RESULTS / "20261009_eq0_data_check" / "v3_duplicate_paths.json"
# 事前登録のゲートの値（結果を見る前に固定）
G_DSET_MIN_JACCARD = 0.95
G_HD_N_RANGE = (800, 2820)
EXPECTED_SDUP_PATHS = 2250
EXPECTED_SDUP_TEST_QUESTIONS = 2722


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """JSON Lines を読む（gold の形）．"""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def select(data_dir: Path) -> int:
    """HD のゲートを確かめて，dup_questions_summary.json・dup_holders.json を書く．ゲートが 1 つでも落ちれば書かずに 1 を返す．"""
    cfg = load_config(Path("config.yaml"))
    e = cfg.data.require_enronqa()
    paths = dataset_paths(data_dir, "enronqa")
    bench = paths.questions.parent
    gates: dict[str, Any] = {}

    # G-DSET：除外の集合と EQ0 の集合の一致
    s_dup = _duplicate_email_paths(cfg, paths)
    eq0 = set(json.loads(EQ0_DUPLICATE_PATHS.read_text(encoding="utf-8")))
    jaccard = len(s_dup & eq0) / len(s_dup | eq0)
    gates["G-DSET"] = {
        "n_sdup_paths": len(s_dup),
        "n_eq0_paths": len(eq0),
        "n_intersection": len(s_dup & eq0),
        "jaccard": jaccard,
        "pass": jaccard >= G_DSET_MIN_JACCARD,
    }

    # G-HD-N：数
    test_rows = _read_split(paths, "test", ["path", "user", "questions"])
    n_sdup_questions = sum(len(r["questions"]) for r in test_rows if r["path"] in s_dup)
    hd_questions = load_questions(bench / QUESTION_FILES["dup_evidence"])
    hd_gold = read_jsonl(bench / DUP_EVIDENCE_GOLD_FILE)
    per_inbox = Counter(q.bank for q in hd_questions)
    gates["G-HD-N"] = {
        "n_sdup_test_questions": n_sdup_questions,
        "n_sdup_test_questions_eq0": EXPECTED_SDUP_TEST_QUESTIONS,
        "n_hd_questions": len(hd_questions),
        "n_hd_inboxes": len(per_inbox),
        "max_per_inbox": max(per_inbox.values()),
        "n_inboxes_at_cap": sum(n == DUP_EVIDENCE_PER_INBOX for n in per_inbox.values()),
        "pass": G_HD_N_RANGE[0] <= len(hd_questions) <= G_HD_N_RANGE[1]
        and max(per_inbox.values()) <= DUP_EVIDENCE_PER_INBOX,
    }

    # G-DISJ：既存の全ての質問・gold と qid・正解のメールの path が重ならない（既存の質問の正解のメールが S_dup に無いことの確かめ）
    other_qids: set[str] = set()
    for split in (*SPLITS, *EXTRA_SPLIT_GOLD_FILES):
        if split != "dup_evidence" and (bench / QUESTION_FILES[split]).exists():
            other_qids |= {q.qid for q in load_questions(bench / QUESTION_FILES[split])}
    other_gold = read_jsonl(bench / GOLD_FILE)
    for split, name in EXTRA_SPLIT_GOLD_FILES.items():
        if split != "dup_evidence" and (bench / name).exists():
            other_gold += read_jsonl(bench / name)
    hd_paths = {g["path"] for g in hd_gold}
    qid_overlap = {q.qid for q in hd_questions} & other_qids
    path_overlap = hd_paths & {g["path"] for g in other_gold}
    gates["G-DISJ"] = {
        "n_other_questions": len(other_qids),
        "n_other_gold": len(other_gold),
        "n_qid_overlap": len(qid_overlap),
        "n_path_overlap": len(path_overlap),
        "hd_paths_all_in_sdup": hd_paths <= s_dup,
        "pass": not qid_overlap and not path_overlap and hd_paths <= s_dup,
    }

    # G-HOLD：全ての問で |D(q)| >= 1
    holders = dup_evidence_holders(
        read_emails(paths), hd_gold, e.duplicate_jaccard, cfg.experiment.seed
    )
    sizes = Counter(min(len(h["holders"]), 3) for h in holders.values())
    gates["G-HOLD"] = {
        "n_questions": len(holders),
        "n_questions_without_holder": sum(not h["holders"] for h in holders.values()),
        "holder_count_distribution_capped_at_3": {str(k): sizes[k] for k in sorted(sizes)},
        "n_questions_with_same_inbox_copy": sum(
            bool(h["same_inbox_copies"]) for h in holders.values()
        ),
        "pass": all(h["holders"] for h in holders.values()) and len(holders) == len(hd_questions),
    }

    summary = {
        "split": "dup_evidence",
        "seed": cfg.experiment.seed,
        "per_inbox_cap": DUP_EVIDENCE_PER_INBOX,
        "duplicate_jaccard": e.duplicate_jaccard,
        "per_inbox_questions": dict(sorted(per_inbox.items())),
        "gates": gates,
        "all_pass": all(g["pass"] for g in gates.values()),
    }
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "per_inbox_questions"},
            ensure_ascii=False,
            indent=2,
        )
    )
    if not summary["all_pass"]:
        print("GATE FAILED: nothing written", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    HOLDERS_FILE.write_text(
        json.dumps(holders, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return 0


def main() -> int:
    """サブコマンドを実行する．"""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["select"])
    parser.add_argument("--data-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    return select(args.data_dir)


if __name__ == "__main__":
    sys.exit(main())
