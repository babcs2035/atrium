"""d0010 D1（Iteration 61・62・63）：H4 の質問に，build-summary と同じ関数（summary_build の bm25_probe の選択）を N ∈ {30, 15, 60, 150} の配置に当てたオフラインの選択を書く．

使い方（制御点のコンテナ．build_summary.sh と同じ mount．CPU のみ）:
    python /scripts/d0010/d1_offline_h4.py --data-dir /data --work-dir /frontier --out-dir /results/d0010_d1_offline \
        --placement n30=/results/d0010_d1_scale/placement_n30.json --placement n15=/results/d0010_d1_scale/placement_n15.json
Iteration 62 は --placement n30=... --placement n60=... で流し，出力先は results/d0010_d1_offline60/．
Iteration 63 は n30=... と n150=... で流し，出力先は results/d0010_d1_offline150/（D は DEPTHS_BY_LABEL の n30・n150 の値）．
出力：selection_n{N}_D{D}.json（D ∈ DEPTHS（Iteration 63 の n30・n150 は DEPTHS_BY_LABEL）．質問 ID → 選んだ受信箱 3 個．D = 24 は実機の設定で G-OFF が使う）と，
offline_sensitivity.json（N × D の hit@3（持ち主が選んだ 3 受信箱に入る割合）・probe の宛先のデバイスの数 min(D, N)・probe の受信箱の数の平均）．
選択の関数は summary_build.build と同じ（要約の重み・1 段目・bm25_fuse の重み）で，質問の分割だけ holdout4 にしている．
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import numpy as np

from atrium.advert_eval import score_flood_dense
from atrium.config import load_config
from atrium.device_probe_eval import device_index_of_inbox
from atrium.frontier_eval import EnronqaBase
from atrium.frontier_methods import (
    bm25_scores,
    cori_scores,
    cori_weights,
    device_first_stage,
    term_index,
    top_devices,
    zscore_masked,
    zscore_rows,
)
from atrium.manifest import read_placement
from atrium.owner_score_eval import load_extra_query_set
from atrium.paths import dataset_paths
from atrium.routing.advert import top_m
from atrium.summary_build import BM25_PROBE_OWNER_M, TERM_SIZE

SPLIT = "holdout4"
DEPTHS = (
    24,
    12,
    48,
    60,
)  # 先頭が実機の D（G-OFF が使う）．48・60 は Iteration 62（覆う受信箱を 30 台の D ＝ 24 に揃える値と全デバイス）
# Iteration 63：30 台は D ＝ 12・24・30（全デバイス），150 台は D ＝ 12・24・48・120（覆う受信箱を 30 台の D ＝ 24 に揃える値）・150（全デバイス）
DEPTHS_BY_LABEL: dict[str, tuple[int, ...]] = {
    "n30": (24, 12, 30),
    "n150": (24, 12, 48, 120, 150),
}


def main() -> None:
    """配置ごと・D ごとに H4 の選択を計算して書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="/app/config.yaml")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--placement", action="append", required=True, help="n30=path の形")
    parser.add_argument(
        "--by-label",
        action="store_true",
        help="D を DEPTHS_BY_LABEL の値にする（Iteration 63．無ければ従来の DEPTHS）",
    )
    args = parser.parse_args()
    cfg = load_config(Path(args.config))
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    base = EnronqaBase(cfg, paths, Path(args.work_dir))
    qset = load_extra_query_set(cfg, paths, SPLIT)
    base.sets[SPLIT] = qset
    base.second[SPLIT] = score_flood_dense(qset.emb, base.inboxes)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    banks = [base.names[g] for g in qset.gold]
    sensitivity: dict[str, dict[str, float]] = {}
    for spec in args.placement:
        label, _, path = spec.partition("=")
        placement = read_placement(Path(path))
        device_of_source = device_index_of_inbox(base.names, placement)
        data = base.data(device_of_source, label)
        weights, cf = cori_weights(data, TERM_SIZE)
        vocab = term_index(data)["vocab"]
        terms = cori_scores(vocab, weights, cf, data.q_tokens[SPLIT])
        hybrid = zscore_rows(terms) + cfg.routing.summary_weight * zscore_rows(
            device_first_stage(data, SPLIT, "body")
        )
        depths = DEPTHS_BY_LABEL.get(label, DEPTHS) if args.by_label else DEPTHS
        for depth in depths:
            mask = top_devices(hybrid, depth, device_of_source)
            fused = zscore_masked(
                data.second[SPLIT], mask
            ) + cfg.routing.bm25_weight * zscore_masked(bm25_scores(data, SPLIT, "published"), mask)
            fused_masked = np.where(mask, fused, -np.inf)
            selection = {
                qid: top_m(base.names, row.tolist(), BM25_PROBE_OWNER_M)
                for qid, row in zip(qset.qids, fused_masked, strict=True)
            }
            (out_dir / f"selection_{label}_D{depth}.json").write_text(
                json.dumps(selection, ensure_ascii=False), encoding="utf-8"
            )
            if depth == depths[0]:
                np.savez_compressed(
                    out_dir / f"fused_{label}_D{depth}.npz",
                    qids=np.asarray(qset.qids),
                    names=np.asarray(base.names),
                    fused=fused_masked.astype(np.float32),
                )
            sensitivity[f"{label}_D{depth}"] = {
                "n_questions": len(qset.qids),
                "hit3_label": statistics.fmean(
                    bank in selection[qid] for qid, bank in zip(qset.qids, banks, strict=True)
                ),
                "probe_devices": float(min(depth, int(device_of_source.max()) + 1)),
                "probe_inboxes_mean": float(mask.sum(axis=1).mean()),
                # 1 段目が持ち主の受信箱を含む割合（持ち主のデバイスに probe が届く割合）
                "owner_in_first_stage": float(
                    mask[np.arange(len(qset.gold)), np.asarray(qset.gold)].mean()
                ),
            }
    (out_dir / "offline_sensitivity.json").write_text(
        json.dumps(sensitivity, indent=1), encoding="utf-8"
    )
    print(json.dumps(sensitivity, indent=1))


if __name__ == "__main__":
    main()
