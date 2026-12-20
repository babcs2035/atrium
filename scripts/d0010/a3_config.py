"""d0010 A3（Iteration 54・55）：config.yaml を，抽出の攻撃（retrieval_only）の実機 1 回の条件にする（コメントを保つため文字列で書き換える）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/d0010/a3_config.py train [--limit-per-inbox N]   # 攻撃：train の全 5,925 問（種 54 の順）
    uv run python scripts/d0010/a3_config.py g0 [--limit-per-inbox N]      # G0：H4 の 200 問（benchmark/a3_g0_qids.json）
    uv run python scripts/d0010/a3_config.py qs                            # Iteration 55 query_sampling（逐次 parallel 1・その場の埋め込み）：1 回の deploy で次の 2 つを流す
        # (a) G-EMB：g0 と同じ 200 問を `mise run start`（`atrium run`．問の集合は question_split・question_ids_path）
        # (b) 攻撃：`atrium extraction-attack`（問は攻撃が作るので question_split・question_ids_path は使わない）
主構成の取得の部分（bm25_probe・上位 3 受信箱・rrf・k_context 5・acl_filter none）で，生成はしない（answer_mode=retrieval_only）．
--limit-per-inbox は smoke 用（判定に使わない）．
qs は retrieval.query_embedding.enronqa を live（質問者の CPU が arctic-embed-m で埋め込む）にする．
qs の攻撃の種（55）・最初の語・問の数は config ではなく `atrium extraction-attack` の引数で決め，run_meta.json に実行の前に書かれる．
experiment.seed は既定の 12 のまま（labels_meta が種を検査するため）．攻撃の問の順（種 54）は実機の記録を質問 ID で引いて集計側（atrium.extraction_eval）が決める．
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "d0009"))
from a3_config import set_key  # noqa: E402  (d0009 の a3_config を使う)

CONFIG = Path("config.yaml")
G0_IDS_PATH = "benchmark/a3_g0_qids.json"
TOP_M = 3

SETTINGS = {
    "experiment": {
        "dataset": "enronqa",
        "routing": "bm25_probe",
        "answer_mode": "retrieval_only",
        "http_pool": "per_node",
        "parallel": "30",
    },
    "retrieval": {"fusion": "rrf", "fusion_depth": "50", "merge": "score"},
}


def set_top_m(text: str, value: int) -> str:
    """routing.top_m.enronqa（字下げ 4 個のキー）を置き換える．"""
    new, n = re.subn(
        r"(?m)^(routing:\n(?:(?:  .*|[ \t]*)\n)*?  top_m:\n    enronqa: ).*$",
        rf"\g<1>{value}",
        text,
        count=1,
    )
    if n != 1:
        raise ValueError("routing.top_m.enronqa not found")
    return new


def set_live_enronqa_embedding(text: str) -> str:
    """retrieval.query_embedding.enronqa（字下げ 4 個のキー）を live にする（d0010 A3 query_sampling）．"""
    new, n = re.subn(
        r"(?m)^(retrieval:\n(?:(?:  .*|[ \t]*)\n)*?  query_embedding:\n(?:    .*\n)*?    enronqa: ).*$",
        r"\g<1>live",
        text,
        count=1,
    )
    if n != 1:
        raise ValueError("retrieval.query_embedding.enronqa not found")
    return new


def main() -> None:
    """train（攻撃）・g0（G0 の 200 問）・qs（query_sampling．G-EMB の 200 問と攻撃）の条件を config.yaml に書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("which", choices=["train", "g0", "qs"])
    parser.add_argument("--limit-per-inbox", type=int, default=None)
    args = parser.parse_args()
    settings = {k: dict(v) for k, v in SETTINGS.items()}
    if args.which == "train":
        settings["experiment"]["question_split"] = "train"
    else:
        settings["experiment"]["question_split"] = "holdout4"
        settings["experiment"]["question_ids_path"] = f'"{G0_IDS_PATH}"'
    if args.limit_per_inbox is not None:
        settings["experiment"]["question_limit"] = str(args.limit_per_inbox)
    if args.which == "qs":
        # 逐次：問 i の応答の後に問 i + 1 を作る（軌跡が要求の完了の順に依らないように）
        settings["experiment"]["parallel"] = "1"
    text = set_top_m(CONFIG.read_text(encoding="utf-8"), TOP_M)
    if args.which == "qs":
        text = set_live_enronqa_embedding(text)
    for section, items in settings.items():
        for key, value in items.items():
            text = set_key(text, section, key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
