"""d0009 B3_inbox_context_live（Iteration 43）：config.yaml を，H3 の主構成の実機の 1 腕（rrf または bm25）の条件にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0009/b3icl_config.py <rrf|bm25> [--split holdout3|dev] [--limit-per-inbox N]
主構成 P（scripts/d0009/a3_config.py の P_SETTINGS）に，question_split（既定 holdout3）と retrieval.inbox_context だけを足す．
--split dev --limit-per-inbox 1 は smoke 用（判定に使わない．H3 は smoke に使わない）．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from a3_config import COMMON, P_SETTINGS, set_key  # noqa: E402  (同じ場所の a3_config を使う)

CONFIG = Path("config.yaml")


def main() -> None:
    """主構成（P）に質問の分割と受信箱の中の文脈の選び方を足した条件を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["rrf", "bm25"])
    parser.add_argument("--split", choices=["holdout3", "dev"], default="holdout3")
    parser.add_argument(
        "--limit-per-inbox", type=int, default=None, help="smoke 用（受信箱ごとの先頭の数）"
    )
    args = parser.parse_args()
    text = CONFIG.read_text(encoding="utf-8")
    settings = {k: dict(v) for k, v in COMMON.items()}
    for section, items in P_SETTINGS.items():
        settings.setdefault(section, {}).update(items)
    settings["experiment"]["question_split"] = args.split
    settings["retrieval"]["inbox_context"] = args.arm
    if args.limit_per_inbox is not None:
        settings["experiment"]["question_limit"] = str(args.limit_per_inbox)
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
