"""Iteration 68：config.yaml を P_sd（P-rrf ＋ owner_score: size_debiased と dev で選んだ θ*）の条件にする（e3_config.py の p_rrf に 3 つのキーを足す）．

使い方（リポジトリの直下で．実行の後は `git checkout -- config.yaml` で元へ戻し，commit しない）:
    uv run python scripts/p2p_size_debias/sd_config.py --split holdout3 [--limit-per-inbox N]
θ* は results/p2p_probe_size_debias/dev_selection.json から読む（H3 で選び直さない．運用ルール 10・19）．
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "d0009"))
from a3_config import set_key  # noqa: E402

CONFIG = Path("config.yaml")
SELECTION = Path("results/p2p_probe_size_debias/dev_selection.json")


def main() -> None:
    """e3_config.py p_rrf で P-rrf の条件を書いた後，routing の 3 つのキーを足す."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["holdout3", "dev"], required=True)
    parser.add_argument("--limit-per-inbox", type=int, default=None)
    args = parser.parse_args()
    cmd = [sys.executable, "scripts/d0010/e3_config.py", "p_rrf", "--split", args.split]
    if args.limit_per_inbox is not None:
        cmd += ["--limit-per-inbox", str(args.limit_per_inbox)]
    subprocess.run(cmd, check=True)
    family, weight = json.loads(SELECTION.read_text(encoding="utf-8"))["theta_star"]
    text = CONFIG.read_text(encoding="utf-8")
    for key, value in (
        ("owner_score", "size_debiased"),
        ("owner_size_family", str(family)),
        ("owner_size_weight", str(weight)),
    ):
        text = set_key(text, "routing", key, value)
    CONFIG.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
