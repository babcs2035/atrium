"""d0010 E3（Iteration 48）：config.yaml を，E3 の腕（P2P の主構成・中央の 4 規則・oracle）の条件にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/e3_config.py <arm> --split <dev|holdout3|dup_evidence> [--limit-per-inbox N]
arm:
    p_rrf / p_bm25  P2P の主構成（scripts/d0009/a3_config.py の P．受信箱の中の文脈 inbox_context = rrf / bm25）
    ra              中央の規則 R_A：RRF の上位 50 通の cross-encoder の並べ替えの上位 5 通（今の C1-RRF-CE．表を引く）
    rb              R_B：BM25 の上位 5 通（retrieval.central_context: bm25）
    rc              R_C：RRF の上位 5 通（merge: score）
    rd              R_D：密ベクトルの上位 50 通の cross-encoder の並べ替えの上位 5 通（fusion: none．`<split>_dense` の表を引く）
    oracle          持ち主の受信箱だけ（routing: oracle・owner_m 1．文脈は P と同じ rrf）
中央の 4 規則は生成を GPU の専門家（wafl500〜509）に分ける（experiment.central_generation: gpu_nodes．dev・H3 で共通）．
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
from a3_config import COMMON, P_SETTINGS, set_key  # noqa: E402  (d0009 の a3_config を使う)

CONFIG = Path("config.yaml")

CENTRAL_BASE = {
    "experiment": {
        "routing": "central_local",
        "answer_mode": "snippet_return",
        "central_generation": "gpu_nodes",
    },
}
ARMS: dict[str, dict[str, dict[str, str]]] = {
    "p_rrf": {**P_SETTINGS, "retrieval": {"inbox_context": "rrf"}},
    "p_bm25": {**P_SETTINGS, "retrieval": {"inbox_context": "bm25"}},
    "ra": {
        **CENTRAL_BASE,
        "retrieval": {"merge": "cross_encoder", "ce_scores": "table", "central_context": "default"},
    },
    "rb": {**CENTRAL_BASE, "retrieval": {"merge": "score", "central_context": "bm25"}},
    "rc": {**CENTRAL_BASE, "retrieval": {"merge": "score", "central_context": "default"}},
    "rd": {
        **CENTRAL_BASE,
        "retrieval": {
            "fusion": "none",
            "merge": "cross_encoder",
            "ce_scores": "table",
            "central_context": "default",
        },
    },
    "oracle": {
        "experiment": {"routing": "oracle", "answer_mode": "owner_answer"},
        "answer": {"owner_m": "1", "save_candidates": "false"},
        "retrieval": {"inbox_context": "rrf"},
    },
}


def main() -> None:
    """腕の条件を config.yaml に書く（COMMON は fusion: rrf・EnronQA・per_node・parallel 30．質問の分割を足す）．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=sorted(ARMS))
    parser.add_argument("--split", choices=["holdout3", "dev", "dup_evidence"], required=True)
    parser.add_argument(
        "--limit-per-inbox", type=int, default=None, help="smoke 用（受信箱ごとの先頭の数）"
    )
    args = parser.parse_args()
    text = CONFIG.read_text(encoding="utf-8")
    settings = {k: dict(v) for k, v in COMMON.items()}
    for section, items in ARMS[args.arm].items():
        settings.setdefault(section, {}).update(items)
    settings["experiment"]["question_split"] = args.split
    if args.limit_per_inbox is not None:
        settings["experiment"]["question_limit"] = str(args.limit_per_inbox)
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
