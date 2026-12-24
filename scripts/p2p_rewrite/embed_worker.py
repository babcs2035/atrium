"""Iteration 67：wafl500〜509 の GPU の PC の container で arctic-embed-m-v1.5 の埋め込みを作る作業用の小さなスクリプト（rewrite_eval.py embed が転送して流す）．

入力 /work/in.json（{"queries": [...], "texts": [...]}）→ 出力 /work/out.npz（queries: 質問の接頭辞つき，texts: 接頭辞なし）．
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from atrium.encoders import ArcticEncoder

WORK = Path("/work")
MODEL = "Snowflake/snowflake-arctic-embed-m-v1.5"
BATCH_SIZE = 64


def main() -> None:
    """in.json を読み，質問として・文書として埋め込んで out.npz へ書く（GPU は container の cuda）．"""
    data = json.loads((WORK / "in.json").read_text(encoding="utf-8"))
    enc = ArcticEncoder(MODEL, BATCH_SIZE)
    np.savez(
        WORK / "out.npz",
        queries=enc.encode_queries(data["queries"]),
        texts=enc.encode_texts(data["texts"]),
    )


if __name__ == "__main__":
    main()
