"""Iteration 74（p2p.low_confidence_reexplore）：config.yaml を，H5 の実機の腕（P2P の上位集合の実行 p_sup・中央 C*）の条件にする（E3 の e3_config.py の薄い拡張）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない．駆動は scripts/p2p_low_conf/lc_h5_chain.sh）:
    uv run python scripts/p2p_low_conf/lc_config.py <arm> --split holdout5
arm:
    p_sup   E3 の P-rrf（bm25_probe・D ＝ 24・inbox_context: rrf・save_candidates）で answer.owner_m だけを 6 にした実行（全問で fused の上位 6 受信箱が答える）
    cstar   E3 の C*（中央の BM25 の上位 5 通．e3_config.py の rb）
config.yaml の既定は変えない（実行ごとに文字列で書き換え，実行後に元へ戻す）．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "d0010"))
sys.path.insert(0, str(HERE.parent / "d0009"))
from a3_config import COMMON, set_key  # noqa: E402  共通の条件と，キーの書き換え
from e3_config import ARMS as E3_ARMS  # noqa: E402  E3 の腕の条件

CONFIG = Path("config.yaml")
# 上位集合の実行で答える受信箱の数（fused の上位 6．1〜3 位が P-rrf，4〜6 位が足す候補）
OWNER_M_SUPERSET = "6"
ARMS: dict[str, dict[str, dict[str, str]]] = {
    "p_sup": {
        **E3_ARMS["p_rrf"],
        "answer": {**E3_ARMS["p_rrf"]["answer"], "owner_m": OWNER_M_SUPERSET},
    },
    "cstar": E3_ARMS["rb"],
}


def main() -> None:
    """腕の条件を config.yaml に書く（共通の条件と質問の分割を足す）．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=sorted(ARMS))
    parser.add_argument("--split", choices=["holdout5"], required=True)
    args = parser.parse_args()
    text = CONFIG.read_text(encoding="utf-8")
    settings = {k: dict(v) for k, v in COMMON.items()}
    for section, items in ARMS[args.arm].items():
        settings.setdefault(section, {}).update(items)
    settings["experiment"]["question_split"] = args.split
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
