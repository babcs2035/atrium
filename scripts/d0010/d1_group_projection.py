"""d0010 D1（Iteration 63）：委託の群ごと・GPU のホストごとの純粋な生成時間の最大 ÷ 平均（見込みと実測）とホストの文書数の最大 ÷ 最小を group_projection.json に書く．

使い方（リポジトリの直下．config.yaml の cluster.experts と experiment.seed を読む）:
    uv run python scripts/d0010/d1_group_projection.py project --run results/d0010_d1e_n30_p30_r1 \
        --manifest /tmp/manifest.json --out results/d0010_d1_scale150/group_projection.json
        既存の P30 の実行の受信箱ごとの生成時間（node_answers の prefill_s ＋ decode_s の和）を，k ＝ 1（30 台）・k ＝ 2（60 台 slot_lpt）・
        k ＝ 5（150 台 slot_lpt と host_split）の配置の群へ当てた見込みを出す（配置は manifest.plan_placement_balanced．G-PROJ が見る）．
    uv run python scripts/d0010/d1_group_projection.py measured --run results/<P30 の実行> --out <同じ json> --key n150_p30_r1
        実行の node_answers を実際に答えたホスト（delegated_to があればその GPU のホスト）ごとに集め，実行の placement.json の群で出した実測を json へ足す．
委託の群 ＝ GPU のホスト 1 台 ＋ その GPU のホストへ委託する CPU のホスト（placement.delegate_of）．群の仕事は群の受信箱の回答の生成時間の和で，
CPU のホストの回答は GPU のホストの Ollama で生成するので，群ごとの値と GPU のホストごとの値は同じ（実測で確かめる）．
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from atrium.config import load_config
from atrium.manifest import Manifest, Placement, ShardSpec, plan_placement_balanced, read_manifest

GPU_HOST_PREFIX = "192.168.15."  # config.yaml の GPU のホスト（wafl500〜509）
PORT = 8100
# 見込みの配置：(名前，スロットの数 k，slot_placement)
PROJECTIONS: tuple[tuple[str, int, str], ...] = (
    ("n30", 1, "slot_lpt"),
    ("n60_slot_lpt", 2, "slot_lpt"),
    ("n150_slot_lpt", 5, "slot_lpt"),
    ("n150_host_split", 5, "host_split"),
)


def generation_seconds_by_inbox(run_dir: Path) -> dict[str, float]:
    """受信箱ごとの純粋な生成時間（node_answers の prefill_s ＋ decode_s の和）．"""
    gen: dict[str, float] = defaultdict(float)
    for line in (run_dir / "results.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        for answer in row.get("node_answers") or []:
            gen[str(answer["source"])] += (answer.get("prefill_s") or 0) + (
                answer.get("decode_s") or 0
            )
    return dict(gen)


def group_stats(
    gen_by_inbox: dict[str, float],
    docs_by_inbox: dict[str, int],
    placement: Placement,
    gpu_hosts: list[str],
) -> dict[str, Any]:
    """配置の委託の群ごと（群 ＝ GPU のホスト ＋ その委託元）の生成時間・受信箱の数・文書数と，最大 ÷ 平均・ホストの文書数の最大 ÷ 最小．"""
    group_of_host = {g: g for g in gpu_hosts} | placement.delegate_of
    time: dict[str, float] = defaultdict(float)
    inboxes: dict[str, int] = defaultdict(int)
    host_docs: dict[str, int] = defaultdict(int)
    for node in placement.nodes:
        for shard_id in node.shard_ids:
            group = group_of_host[node.host]
            time[group] += gen_by_inbox.get(shard_id, 0.0)
            inboxes[group] += 1
            host_docs[node.host] += docs_by_inbox[shard_id]
    mean = statistics.fmean(time.values())
    return {
        "n_nodes": len(placement.nodes),
        "n_groups": len(time),
        "group_gen_max_over_mean": max(time.values()) / mean,
        "group_gen_max_s": max(time.values()),
        "group_gen_mean_s": mean,
        "group_gen_total_s": sum(time.values()),
        "group_inboxes_min": min(inboxes.values()),
        "group_inboxes_max": max(inboxes.values()),
        "host_docs_max_over_min": max(host_docs.values()) / min(host_docs.values()),
        "host_docs_by_host": dict(host_docs),
    }


def measured_stats(run_dir: Path, docs_by_inbox: dict[str, int]) -> dict[str, Any]:
    """実行の placement.json の群で見た実測と，実際に答えた GPU のホスト（delegated_to か自分）ごとの生成時間の最大 ÷ 平均．"""
    placement = Placement.model_validate_json(
        (run_dir / "placement.json").read_text(encoding="utf-8")
    )
    gpu_hosts = sorted(set(placement.delegate_of.values()))
    gen = generation_seconds_by_inbox(run_dir)
    out = group_stats(gen, docs_by_inbox, placement, gpu_hosts)
    by_host: dict[str, float] = defaultdict(float)
    for line in (run_dir / "results.jsonl").open(encoding="utf-8"):
        for answer in json.loads(line).get("node_answers") or []:
            host = str(answer.get("delegated_to") or answer["node_id"]).partition("#")[0]
            by_host[host] += (answer.get("prefill_s") or 0) + (answer.get("decode_s") or 0)
    out["gpu_host_gen_max_over_mean"] = max(by_host.values()) / statistics.fmean(by_host.values())
    out["gpu_host_gen_n_hosts"] = len(by_host)
    return out


def main() -> None:
    """見込み（project）か実測（measured）を json へ書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["project", "measured"])
    parser.add_argument("--run", required=True)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--out", required=True)
    parser.add_argument("--key", default=None)
    args = parser.parse_args()
    run_dir = Path(args.run)
    out_path = Path(args.out)
    result: dict[str, Any] = (
        json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    )
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    docs_by_inbox = {str(s["source"]): int(s["n_docs"]) for s in meta["sources"]}
    if args.mode == "measured":
        result.setdefault("measured", {})[args.key or run_dir.name] = measured_stats(
            run_dir, docs_by_inbox
        )
    else:
        cfg = load_config(Path("config.yaml"))
        hosts = [d.host for d in cfg.cluster.experts]
        gpus = [h for h in hosts if h.startswith(GPU_HOST_PREFIX)]
        manifest = (
            read_manifest(Path(args.manifest))
            if args.manifest
            else Manifest(
                dataset="enronqa",
                sources=list(docs_by_inbox),
                shards=[
                    ShardSpec(
                        shard_id=s,
                        source=s,
                        kind="faiss",
                        files=[],
                        n_docs=n,
                        dim=1,
                        encoder="x",
                        centroid=[0.0],
                        description="",
                    )
                    for s, n in docs_by_inbox.items()
                ],
            )
        )
        gen = generation_seconds_by_inbox(run_dir)
        result["projection_source_run"] = run_dir.name
        result["projection"] = {}
        for name, slots, mode in PROJECTIONS:
            placement = plan_placement_balanced(
                manifest,
                hosts,
                PORT,
                cfg.experiment.seed,
                gpus,
                slots=slots,
                slot_placement=mode,  # type: ignore[arg-type]
            )
            result["projection"][name] = group_stats(gen, docs_by_inbox, placement, gpus)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False)[:2000])


if __name__ == "__main__":
    main()
