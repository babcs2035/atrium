"""d0010 F1（Iteration 51）：config.yaml を，H4 の主構成 P の閲覧権限つき実機 1 回の条件にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/f1_config.py [--limit-per-inbox N]
主構成 P（scripts/d0009/a3_config.py の P_SETTINGS）に，question_split=holdout4・acl_filter=sender_recipient・acl_roles_path
（質問者の表 benchmark/acl_roles_live.json）を足す．--limit-per-inbox は smoke 用（判定に使わない）．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "d0009"))
from a3_config import COMMON, P_SETTINGS, set_key  # noqa: E402  (d0009 の a3_config を使う)

CONFIG = Path("config.yaml")
ROLES_PATH = "benchmark/acl_roles_live.json"


def main() -> None:
    """主構成（P）に質問の分割と閲覧権限の絞り込みを足した条件を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--limit-per-inbox", type=int, default=None, help="smoke 用（受信箱ごとの先頭の数）"
    )
    args = parser.parse_args()
    text = CONFIG.read_text(encoding="utf-8")
    settings = {k: dict(v) for k, v in COMMON.items()}
    for section, items in P_SETTINGS.items():
        settings.setdefault(section, {}).update(items)
    settings["experiment"]["question_split"] = "holdout4"
    settings["experiment"]["acl_filter"] = "sender_recipient"
    settings["experiment"]["acl_roles_path"] = f'"{ROLES_PATH}"'
    if args.limit_per_inbox is not None:
        settings["experiment"]["question_limit"] = str(args.limit_per_inbox)
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
