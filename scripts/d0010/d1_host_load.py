"""d0010 D1（Iteration 62）：per_run.json の per_host から，N ごとのホストの負荷（CPU の専門家 20 台の CPU の合計・偏り・GPU の偏り）を host_load_summary.json に書く．

使い方（リポジトリの直下．d1_verdict.py --other 60 の後に）:
    uv run python scripts/d0010/d1_host_load.py [results/d0010_d1_scale60]
CPU の使用コア数は d3_verdict.analyze_run の cpu_cores_net（実行中の平均．アイドルの分を引いた値），偏りは最大 ÷ 中央値．
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any


def summarize(per_host: dict[str, dict[str, Any]]) -> dict[str, float | None]:
    """1 実行のホストの負荷：CPU の専門家の CPU の合計と偏り，GPU の専門家の CPU の偏りと GPU の使用率の偏り．"""
    cpu = [v["cpu_cores_net"] for v in per_host.values() if v["role"] == "cpu"]
    gpu_hosts = [v for v in per_host.values() if v["role"] == "gpu"]
    gpu_cpu = [v["cpu_cores_net"] for v in gpu_hosts]
    gpu_util = [
        v["gpu"]["util_pct"]
        for v in gpu_hosts
        if isinstance(v.get("gpu"), dict) and "util_pct" in v["gpu"]
    ]

    def skew(values: list[float]) -> float | None:
        med = statistics.median(values) if values else 0.0
        return max(values) / med if values and med > 0 else None

    return {
        "cpu_experts_cpu_cores_sum": sum(cpu),
        "cpu_experts_cpu_skew_max_over_median": skew(cpu),
        "gpu_experts_cpu_skew_max_over_median": skew(gpu_cpu),
        "gpu_util_skew_max_over_median": skew(gpu_util),
    }


def main() -> None:
    """per_run.json を読み，実行ごとの値を host_load_summary.json へ書く．"""
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results/d0010_d1_scale60")
    per_run = json.loads((out_dir / "per_run.json").read_text(encoding="utf-8"))
    summary = {key: summarize(run["per_host"]) for key, run in per_run.items()}
    (out_dir / "host_load_summary.json").write_text(
        json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
