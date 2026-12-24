"""ルーティング（問い合わせ先のデータ源の選択）．

新しい方式（E2 以降の RQ1 の手法など）は `Router` プロトコルを満たすクラスを作り，
`make_router()` に名前を登録する．入力はクエリと各データ源の自己紹介（SourceProfile）だけであり，
中央で全データ源のラベルを見て学習した情報を使うかどうかは方式の側で明示する．
"""

from __future__ import annotations

import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

import numpy as np

from atrium.arrays import F32Array
from atrium.config import AtriumConfig
from atrium.manifest import Advert, ShardKind, combine_centroids
from atrium.protocol import ShardProfile


@dataclass(frozen=True)
class RoutingQuery:
    """ルーターへの入力となるクエリ．embeddings は検索器名 → クエリ埋め込み．"""

    query_id: str
    question: str
    embeddings: dict[str, F32Array]
    # 質問文の語（term_sketch が使う．atrium.routing.advert.tokenize で分けたもの）
    tokens: tuple[str, ...] = ()
    # flood_score の 1 段目で集めた，データ源ごとの最高の検索スコア
    probe_scores: dict[str, float] | None = None


@dataclass(frozen=True)
class SourceProfile:
    """データ源の自己紹介．各ノードの /v1/profile をデータ源単位にまとめたもの．"""

    source: str
    kind: ShardKind
    description: str
    encoder: str
    centroid: F32Array
    n_docs: int
    shard_ids: tuple[str, ...]
    # 事前に公開する情報（EnronQA は 1 データ源 1 シャードなので，そのシャードの advert．
    # MedRAG の card_sim は，受け取った側が with_card_embeddings で付ける）
    advert: Advert | None = None
    # advert の k-means の中心を (C, 次元) の fp32 の行列にしたもの（advert が無ければ None）．
    # multi_centroid の採点が問ごと・データ源ごとに JSON のリストから変換すると，150 受信箱 × 32 × 768 で
    # 1 問あたり約 0.1 秒かかり，質問者の処理量を決めていた（Iteration 5）．読み込み時に 1 回だけ変換する．
    advert_centroids: F32Array | None = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """advert の中心の行列を前計算する（frozen なので object.__setattr__ で入れる）．"""
        matrix = None if self.advert is None else np.asarray(self.advert.centroids, np.float32)
        object.__setattr__(self, "advert_centroids", matrix)


class Router(Protocol):
    """ルーティング方式の共通インタフェース．"""

    name: str

    def select(self, query: RoutingQuery, sources: Sequence[SourceProfile]) -> list[str]:
        """問い合わせるデータ源の名前を返す．"""
        ...


def build_source_profiles(
    shards: Sequence[ShardProfile], source_order: Sequence[str]
) -> list[SourceProfile]:
    """シャードの自己紹介をデータ源ごとにまとめ，source_order の順に並べる．"""
    profiles: list[SourceProfile] = []
    for source in source_order:
        members = [s for s in shards if s.source == source]
        if not members:
            continue
        profiles.append(
            SourceProfile(
                source=source,
                kind=members[0].kind,
                description=members[0].description,
                encoder=members[0].encoder,
                centroid=combine_centroids(
                    [m.n_docs for m in members], [m.centroid for m in members]
                ),
                n_docs=sum(m.n_docs for m in members),
                shard_ids=tuple(sorted(m.shard_id for m in members)),
                advert=members[0].advert if len(members) == 1 else None,
            )
        )
    return profiles


def with_card_embeddings(
    profiles: Sequence[SourceProfile], embeddings: Mapping[str, F32Array]
) -> list[SourceProfile]:
    """自己紹介文の埋め込みを，card_embedding だけを持つ広告として各データ源に付ける．

    MedRAG のデータ源は複数のシャードからなるので，シャードの広告を持たない（build_source_profiles）．
    card_sim を MedRAG で使うときは，自己紹介文を受け取った側（質問者・LOSO の評価）が埋め込んで付ける
    （p0003 S4・S5．CardSimRouter.advert_bytes が自己紹介文の文章だけを数えるのと同じ考え方）．
    """
    return [
        replace(
            p,
            advert=Advert(
                terms=[],
                term_weights=[],
                centroids=[],
                card_embedding=embeddings[p.source].tolist(),
            ),
        )
        for p in profiles
    ]


class AllRouter:
    """全てのデータ源に問い合わせる（RAGRoute の all）．"""

    name = "all"

    def select(self, query: RoutingQuery, sources: Sequence[SourceProfile]) -> list[str]:
        """全データ源を返す．"""
        return [s.source for s in sources]


class NoneRouter:
    """どのデータ源にも問い合わせない（RAGRoute の none）．"""

    name = "none"

    def select(self, query: RoutingQuery, sources: Sequence[SourceProfile]) -> list[str]:
        """空の一覧を返す．"""
        return []


class RandomRouter:
    """データ源を k 個無作為に選ぶ（RAGRoute の random）．

    質問 ID と種から乱数を作るので，同じ設定なら並列度や実行順によらず同じ選択になる．
    """

    name = "random"

    def __init__(self, k: int, seed: int) -> None:
        """選ぶ数と乱数の種を持つ．"""
        self._k = k
        self._seed = seed

    def select(self, query: RoutingQuery, sources: Sequence[SourceProfile]) -> list[str]:
        """k 個（データ源が少なければ全て）を選ぶ．"""
        names = [s.source for s in sources]
        rng = random.Random(f"{self._seed}:{query.query_id}")
        chosen = set(rng.sample(names, min(self._k, len(names))))
        return [n for n in names if n in chosen]


def make_router(cfg: AtriumConfig, router_dir: Path, labels_path: Path | None = None) -> Router:
    """config.yaml の experiment.routing に対応するルーターを作る．

    oracle は labels_path（質問 → 関連ありのデータ源）を読む．公開情報を使う方式と flood_score は，
    routing.top_m のデータ源に問い合わせる．answer_mode=owner_answer では，候補の数 m を answer.owner_m にする
    （routing.top_m の存在の確認は従来どおり）．central_local は問い合わせ先を選ばない（索引は質問者が持つ）．
    """
    dataset = cfg.experiment.dataset
    name = cfg.experiment.routing
    if name == "central_local":
        from atrium.routing.central import CentralLocalRouter

        return CentralLocalRouter()
    owner = cfg.experiment.answer_mode == "owner_answer"
    if name == "all":
        return AllRouter()
    if name == "none":
        return NoneRouter()
    if name == "random":
        return RandomRouter(cfg.routing.random_k[dataset], cfg.experiment.seed)
    from atrium.routing import advert

    if name == "oracle":
        if labels_path is None:
            raise ValueError("routing=oracle requires labels")
        labels: dict[str, list[str]] = json.loads(labels_path.read_text(encoding="utf-8"))
        return advert.OracleRouter(labels)
    by_name: dict[str, type[advert.FloodScoreRouter] | type[advert._AdvertRouter]] = {
        "flood_score": advert.FloodScoreRouter,
        "card_sim": advert.CardSimRouter,
        "term_sketch": advert.TermSketchRouter,
        "centroid_sim": advert.CentroidSimRouter,
        "multi_centroid": advert.MultiCentroidRouter,
    }
    if name == "centroid_probe":
        if dataset not in cfg.routing.top_m or dataset not in cfg.routing.probe_k:
            raise ValueError(
                f"routing={name} requires routing.top_m.{dataset} and probe_k.{dataset}"
            )
        return advert.CentroidProbeRouter(
            cfg.answer.owner_m if owner else cfg.routing.top_m[dataset],
            cfg.routing.probe_k[dataset],
        )
    if name == "device_probe":
        if dataset not in cfg.routing.top_m or dataset not in cfg.routing.probe_d:
            raise ValueError(
                f"routing={name} requires routing.top_m.{dataset} and probe_d.{dataset}"
            )
        return advert.DeviceProbeRouter(
            cfg.answer.owner_m if owner else cfg.routing.top_m[dataset],
            cfg.routing.probe_d[dataset],
        )
    if name in ("term_probe", "hybrid_probe"):
        from atrium.routing.summary import SummaryProbeRouter, load_summary, summary_dirname

        depth = cfg.routing.term_probe_d if name == "term_probe" else cfg.routing.hybrid_probe_d
        if dataset != "enronqa" or dataset not in cfg.routing.top_m or dataset not in depth:
            raise ValueError(
                f"routing={name} requires dataset=enronqa and routing.top_m.{dataset}, "
                f"routing.{name}_d.{dataset}"
            )
        return SummaryProbeRouter(
            "term" if name == "term_probe" else "hybrid",
            cfg.answer.owner_m if owner else cfg.routing.top_m[dataset],
            depth[dataset],
            load_summary(router_dir.parent / summary_dirname(cfg.cluster.logical_devices)),
            cfg.data.require_enronqa().encoder,
            cfg.routing.summary_weight,
        )
    if name == "bm25_probe":
        from atrium.routing.summary import Bm25ProbeRouter, load_summary, summary_dirname

        if (
            dataset != "enronqa"
            or dataset not in cfg.routing.top_m
            or dataset not in cfg.routing.bm25_probe_d
        ):
            raise ValueError(
                f"routing={name} requires dataset=enronqa and routing.top_m.{dataset}, "
                f"routing.bm25_probe_d.{dataset}"
            )
        summary_dir = router_dir.parent / summary_dirname(cfg.cluster.logical_devices)
        ranker = None
        if cfg.routing.owner_score == "learned":
            from atrium.owner_score import load_ranker

            if cfg.routing.owner_ranker_path is None:
                raise ValueError("routing.owner_score=learned requires routing.owner_ranker_path")
            ranker = load_ranker(summary_dir / cfg.routing.owner_ranker_path)
        return Bm25ProbeRouter(
            cfg.answer.owner_m if owner else cfg.routing.top_m[dataset],
            cfg.routing.bm25_probe_d[dataset],
            load_summary(summary_dir),
            cfg.data.require_enronqa().encoder,
            cfg.routing.summary_weight,
            cfg.routing.bm25_weight,
            cfg.routing.owner_score,
            cfg.routing.owner_score_agg,
            cfg.routing.owner_score_k,
            ranker,
            cfg.routing.owner_size_family,
            cfg.routing.owner_size_weight,
        )
    if name in by_name:
        if dataset not in cfg.routing.top_m:
            raise ValueError(f"routing={name} requires routing.top_m.{dataset}")
        return by_name[name](cfg.answer.owner_m if owner else cfg.routing.top_m[dataset])
    # torch を必要とするので，使うときだけ読み込む
    from atrium.routing.ragroute import RagrouteRouter

    return RagrouteRouter(router_dir, cfg.data.sources_of(dataset), cfg.routing.ragroute_threshold)
