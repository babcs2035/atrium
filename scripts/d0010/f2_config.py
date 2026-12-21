"""d0010 F2（Iteration 57）：config.yaml を，通信の暗号化の費用の測定の条件 P・R・C と通信路（plain | tls）にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/f2_config.py {p,r,c} --parallel N --transport {plain,tls,tls_token} [--limit-per-inbox N] [--split holdout4]
- P：d3_config.py の P（P2P の主構成．受信箱ごとの先頭 4 問．生成が律速）．
- R：P の取得だけ（P の P_COLLECT_ARM の bm25_probe D＝24・inbox_context: rrf のまま answer_mode: retrieval_only．routing.top_m.enronqa を P の owner_m と同じ 3 にする．
     質問者の CPU が律速．H4 の全 2,586 問なので question_limit は null．`--limit-per-inbox` を付けると smoke 用に絞る）．
- C：d3_config.py の C（中央 C*．受信箱ごとの先頭 4 問）．
`--transport` は experiment.transport（plain は既定の挙動．tls は質問者とノードの HTTP を HTTPS にする．tls_token は tls に加え要求ごとの署名付きトークンを付ける（Iteration 58）．ノードが読むので変えたら deploy し直す）．
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from d3_config import (  # noqa: E402  (d3_config を使う)
    C_ARM,
    COMMON,
    CONFIG,
    P_ARM,
    P_COLLECT_ARM,
    merge_settings,
    set_key,
)

QUESTION_LIMIT_PER_INBOX = 4
R_TOP_M_ENRONQA = 3
R_ARM = merge_settings(P_COLLECT_ARM, {"experiment": {"answer_mode": "retrieval_only"}})


def set_top_m_enronqa(text: str, value: int) -> str:
    """routing.top_m.enronqa（字下げ 4 個のキー）を置き換える．"""
    new_text, n = re.subn(r"(?m)^(  top_m:\n    enronqa: )\d+$", rf"\g<1>{value}", text, count=1)
    if n != 1:
        raise ValueError("routing.top_m.enronqa not found")
    return new_text


def main() -> None:
    """P・R・C の条件と通信路を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=["p", "r", "c"])
    parser.add_argument("--parallel", type=int, required=True, help="experiment.parallel")
    parser.add_argument("--transport", choices=["plain", "tls", "tls_token"], required=True)
    parser.add_argument(
        "--limit-per-inbox",
        type=int,
        default=None,
        help="受信箱ごとの先頭の数（P・C の既定 4．R の既定は絞らない．smoke 用に小さくする）",
    )
    parser.add_argument("--split", default="holdout4")
    args = parser.parse_args()
    arm = {"p": P_ARM, "r": R_ARM, "c": C_ARM}[args.condition]
    settings = merge_settings(COMMON, arm)
    limit = args.limit_per_inbox
    if limit is None and args.condition != "r":
        limit = QUESTION_LIMIT_PER_INBOX
    settings["experiment"]["question_split"] = args.split
    settings["experiment"]["question_limit"] = "null" if limit is None else str(limit)
    settings["experiment"]["parallel"] = str(args.parallel)
    settings["experiment"]["transport"] = args.transport
    text = CONFIG.read_text(encoding="utf-8")
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    if args.condition == "r":
        text = set_top_m_enronqa(text, R_TOP_M_ENRONQA)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
