"""d0010 D3（Iteration 56）：config.yaml を，同時の質問の数を変える負荷の測定の条件 P・C にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/d3_config.py {p,c} --parallel N [--limit-per-inbox N] [--split holdout4] [--collect]
- 共通：H4（`--split` の既定 holdout4）の受信箱ごとの先頭 4 問（524 問）・per_node の接続の池・RRF（a3_config.py の COMMON）．
- P：P2P の主構成（a3_config.py の P_SETTINGS．inbox_context: rrf）＋ answer.aggregate: cross_encoder・retrieval.ce_scores: table（A6 の P と同じ形）．
- C：中央 C*（e3_config.py の rb．BM25 の上位 5 通・生成は wafl500〜509 に分ける）．wafl509 は専門家のまま．
`--parallel` は experiment.parallel（同時の質問の数）．ノードが読まない値なので，p だけを替えるときは sync_config で足りる．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
from a3_config import COMMON, CONFIG, P_SETTINGS, set_key  # noqa: E402  (d0009 の a3_config を使う)
from a6_config import P_EXTRA, merge_settings  # noqa: E402  (d0009 の a6_config を使う)
from e3_config import ARMS  # noqa: E402  (d0010 の e3_config の rb を使う)

QUESTION_LIMIT_PER_INBOX = 4
P_COLLECT_ARM = merge_settings(P_SETTINGS, {"retrieval": {"inbox_context": "rrf"}})
P_ARM = merge_settings(P_COLLECT_ARM, P_EXTRA)
C_ARM = ARMS["rb"]


def main() -> None:
    """P または C の条件と同時の質問の数を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=["p", "c"])
    parser.add_argument("--parallel", type=int, required=True, help="experiment.parallel")
    parser.add_argument(
        "--limit-per-inbox",
        type=int,
        default=QUESTION_LIMIT_PER_INBOX,
        help="受信箱ごとの先頭の数（既定 4．smoke 用に小さくする）",
    )
    parser.add_argument("--split", default="holdout4")
    parser.add_argument(
        "--collect",
        action="store_true",
        help="P の候補の文脈を集める smoke（aggregate: max_score・表を引かない．d3_owner_table.py の入力）",
    )
    args = parser.parse_args()
    if args.collect and args.condition != "p":
        parser.error("--collect is only for the P condition")
    p_arm = P_COLLECT_ARM if args.collect else P_ARM
    settings = merge_settings(COMMON, p_arm if args.condition == "p" else C_ARM)
    settings["experiment"]["question_split"] = args.split
    settings["experiment"]["question_limit"] = str(args.limit_per_inbox)
    settings["experiment"]["parallel"] = str(args.parallel)
    text = CONFIG.read_text(encoding="utf-8")
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
