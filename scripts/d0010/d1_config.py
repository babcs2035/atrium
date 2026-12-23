"""d0010 D1（Iteration 61）：config.yaml を，デバイスの数の測定の条件 R・P と台数 N にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/d1_config.py {r,p} --parallel N --devices {30,15,60,150} [--limit-per-inbox N] [--split holdout4]
- R：取得だけ（f2_config.py の R_ARM．bm25_probe D＝24・answer_mode: retrieval_only・routing.top_m.enronqa＝3）．H4 の全 2,586 問．
- P：P2P の主構成 P-rrf（e3_config.py の p_rrf．owner_answer・aggregate: max_score・save_candidates: true）．
  `--limit-per-inbox 2` で受信箱ごとの先頭 2 問（P1 の 262 問）．指定しなければ全問．
- `--devices 15`・`--devices 60`（Iteration 62．同じ 30 ホストに 2 つのノードのプロセス）は cluster.logical_devices を足す
  （30 は既定の挙動なのでキーを書かない）．
- `--devices 150`（Iteration 63．同じ 30 ホストに 5 つのノードのプロセス．1 デバイス 1 受信箱）は cluster.logical_devices: 150 に加えて
  cluster.slot_placement: host_split（ホストごとの受信箱を 30 台と同じにして，ホストの中で 5 スロットへ分ける）を足す．
  ノードが読むので（atrium plan・質問者の要約の置き場所），N を変えたら deploy し直す．`--parallel` はノードが読まない値．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# d0010 にも a3_config.py があるので，d0009 の a3_config を使えるよう d0009 を先頭にする（e3_config.py・d3_config.py と同じ）
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
from a3_config import COMMON, CONFIG, set_key  # noqa: E402  (d0009 の a3_config を使う)
from e3_config import ARMS  # noqa: E402  (d0010 の e3_config の p_rrf を使う)
from f2_config import R_ARM, R_TOP_M_ENRONQA, set_top_m_enronqa  # noqa: E402

REDUCED_DEVICES = 15
FULL_DEVICES = 30
MULTIPLEXED_DEVICES = 60
SPLIT_DEVICES = 150  # Iteration 63：host_split の配置で 1 台 5 プロセス


def main() -> None:
    """R または P の条件・同時の質問の数・デバイスの数を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=["r", "p"])
    parser.add_argument("--parallel", type=int, required=True, help="experiment.parallel")
    parser.add_argument(
        "--devices",
        type=int,
        choices=[FULL_DEVICES, REDUCED_DEVICES, MULTIPLEXED_DEVICES, SPLIT_DEVICES],
        required=True,
    )
    parser.add_argument(
        "--limit-per-inbox", type=int, default=None, help="受信箱ごとの先頭の数（既定は絞らない）"
    )
    parser.add_argument("--split", default="holdout4")
    args = parser.parse_args()
    arm = R_ARM if args.condition == "r" else ARMS["p_rrf"]
    settings = {k: dict(v) for k, v in COMMON.items()}
    for section, items in arm.items():
        settings.setdefault(section, {}).update(items)
    settings["experiment"]["question_split"] = args.split
    settings["experiment"]["question_limit"] = (
        "null" if args.limit_per_inbox is None else str(args.limit_per_inbox)
    )
    settings["experiment"]["parallel"] = str(args.parallel)
    text = CONFIG.read_text(encoding="utf-8")
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    if args.condition == "r":
        text = set_top_m_enronqa(text, R_TOP_M_ENRONQA)
    if args.devices != FULL_DEVICES:
        text = set_key(text, "cluster", "logical_devices", str(args.devices))
    if args.devices == SPLIT_DEVICES:
        text = set_key(text, "cluster", "slot_placement", "host_split")
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
