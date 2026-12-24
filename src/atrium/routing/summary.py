"""語の統計・本文の重心による要約で上位 D 台を選ぶ二段の Router（p0006 P4．hybrid_probe・term_probe）．

オフラインの評価（atrium.frontier_eval の term_stats・hybrid_summary）と同じ関数で採点する．要約は `atrium build-summary` が
配置ごとに作った成果物（`<data_dir>/<dataset>/summary/`）で，質問者が読む．ノードの API と公開情報の構造は変えない．
実機の質問者は `candidates` で probe を送るデバイスを決め，`select_among` で probe の最高スコアの上位 m 個を選ぶ（device_probe と同じ流れ）．

- term_probe：CORI 型の語の統計の得点で上位 D 台．
- hybrid_probe：語の統計の得点と，本文の重心のデバイスごとの最大を，質問ごとにデバイス間で標準化して weight（重心側）で足した得点で上位 D 台．
- bm25_probe（p0007 A4）：1 段目は hybrid_probe と同じ．probe に答えた受信箱の中で，密ベクトルの最高の内積と，本文の BM25 の最大
  （質問者が probe の要求に載せた IDF・長さの平均で，ノードが採点する）をそれぞれ標準化して `z(dense) + w × z(bm25)` の上位 m 個を選ぶ．
  IDF は，各デバイスが hybrid_probe で既に公開した語の文書頻度の合計（published）から作る（追加の公開なし．
  成果物の `bm25_stats.npz`）．オフラインの評価（frontier_methods の bm25_fuse・published）と同じ式．
成果物の公開情報（語の統計・重心）は，デバイスが質問者へ一度だけ公開するものとして，ここでは質問者が読み込む．
その送信の費用と待ち時間は実機で測っていない（質問ごとの要求数には含まれない）．
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

from atrium.arrays import F32Array, F64Array
from atrium.owner_score import (
    LEARNED_K,
    AggName,
    LearnedRanker,
    learned_features,
    vote_scores,
)
from atrium.protocol import Bm25Query
from atrium.routing import RoutingQuery, SourceProfile
from atrium.routing.advert import top_m

SUMMARY_DIRNAME = "summary"


def summary_dirname(logical_devices: int | None) -> str:
    """要約の置き場所の名前．cluster.logical_devices が数なら配置が違うので別のディレクトリ（summary_n15 など）を読む．"""
    return SUMMARY_DIRNAME if logical_devices is None else f"{SUMMARY_DIRNAME}_n{logical_devices}"


META_FILE = "meta.json"
VOCAB_FILE = "vocab.json"
WEIGHTS_FILE = "weights.npz"
CENTERS_FILE = "centers.npz"
BM25_STATS_FILE = "bm25_stats.npz"
FLOAT32_BYTES = 4
# 語の統計の 1 組（語の番号と文書頻度）を float32 の 2 個として数える（frontier_methods と同じ）
TERM_ENTRY_BYTES = 8
Mode = Literal["term", "hybrid"]
OwnerScoreName = Literal["fused_max", "vote", "learned", "size_debiased"]


@dataclass(frozen=True)
class Bm25Stats:
    """bm25_probe の IDF の元（全デバイスが公開済みの文書頻度の合計と，全体の文書の数・長さの平均）．"""

    # 要約の語彙の番号 → 各デバイスが公開した（上位 term_size 語の）文書頻度の合計．公開されなかった語は 0
    published_df: np.ndarray[Any, Any]
    # 全メール（本文が空でないもの）の数
    n_docs: int
    # 全メールの本文の語数（`tokenize` で分けた数．フィルタ前）の平均
    avg_doc_len: float

    def idf_of(self, vocab: Mapping[str, int], term: str) -> float:
        """語の IDF = log(1 + (N − df + 0.5) / (df + 0.5)）．要約の語彙に無い語（短い語・数字・機能語）は df = N（IDF ≈ 0）．"""
        j = vocab.get(term)
        df = float(self.n_docs) if j is None else float(self.published_df[j])
        return float(np.log(1 + (self.n_docs - df + 0.5) / (df + 0.5)))


@dataclass(frozen=True)
class SummaryArtifact:
    """配置ごとの要約：デバイスごとの語の統計と，データ源ごとの本文の重心．"""

    groups: list[list[str]]
    vocab: dict[str, int]
    weights: Any
    cf: np.ndarray[Any, Any]
    centers: list[F32Array]
    term_size: int
    names: list[str]
    # bm25_probe だけが使う（成果物に bm25_stats.npz が無ければ None．hybrid_probe・term_probe は使わない）
    bm25: Bm25Stats | None = None


def write_summary(
    out_dir: Path,
    names: list[str],
    groups: list[list[str]],
    vocab: dict[str, int],
    weights: Any,
    cf: np.ndarray[Any, Any],
    centers: list[F32Array],
    term_size: int,
    bm25: Bm25Stats | None = None,
) -> None:
    """要約の成果物を書く（デバイスの並びは groups の順．データ源の並びは names の順．bm25 があれば bm25_stats.npz も書く）．"""
    from scipy import sparse

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / META_FILE).write_text(
        json.dumps({"names": names, "groups": groups, "term_size": term_size}, ensure_ascii=False),
        encoding="utf-8",
    )
    (out_dir / VOCAB_FILE).write_text(
        json.dumps(sorted(vocab, key=lambda t: vocab[t]), ensure_ascii=False), encoding="utf-8"
    )
    sparse.save_npz(out_dir / WEIGHTS_FILE, weights.tocsr())
    np.savez(
        out_dir / CENTERS_FILE,
        cf=cf,
        flat=np.concatenate(centers).astype(np.float32),
        lens=np.asarray([len(c) for c in centers]),
    )
    if bm25 is not None:
        np.savez(
            out_dir / BM25_STATS_FILE,
            published_df=bm25.published_df,
            n_docs=np.asarray(bm25.n_docs),
            avg_doc_len=np.asarray(bm25.avg_doc_len),
        )


def load_summary(summary_dir: Path) -> SummaryArtifact:
    """要約の成果物を読む．"""
    from scipy import sparse

    meta = json.loads((summary_dir / META_FILE).read_text(encoding="utf-8"))
    terms = json.loads((summary_dir / VOCAB_FILE).read_text(encoding="utf-8"))
    centers_file = np.load(summary_dir / CENTERS_FILE)
    flat, lens = centers_file["flat"], centers_file["lens"]
    bm25: Bm25Stats | None = None
    if (summary_dir / BM25_STATS_FILE).exists():
        stats = np.load(summary_dir / BM25_STATS_FILE)
        bm25 = Bm25Stats(
            published_df=stats["published_df"],
            n_docs=int(stats["n_docs"]),
            avg_doc_len=float(stats["avg_doc_len"]),
        )
    return SummaryArtifact(
        groups=meta["groups"],
        vocab={t: i for i, t in enumerate(terms)},
        weights=sparse.load_npz(summary_dir / WEIGHTS_FILE),
        cf=centers_file["cf"],
        centers=list(np.split(flat, np.cumsum(lens)[:-1])),
        term_size=int(meta["term_size"]),
        names=list(meta["names"]),
        bm25=bm25,
    )


class SummaryProbeRouter:
    """要約の得点の上位 D 台にだけ probe を送り，probe の最高スコアの上位 m 個に本照会する二段の方式．"""

    def __init__(
        self,
        mode: Mode,
        m: int,
        probe_d: int,
        artifact: SummaryArtifact,
        encoder: str,
        weight: float,
    ) -> None:
        """本照会するデータ源の数 m，probe を送るデバイスの数 D，要約，クエリ埋め込みの検索器名，併用の重みを持つ．"""
        if probe_d < 1:
            raise ValueError(f"probe_d ({probe_d}) must be at least 1")
        self.name = f"{mode}_probe"
        self.mode = mode
        self.m = m
        self.probe_d = probe_d
        self._artifact = artifact
        self._encoder = encoder
        self._weight = weight

    @property
    def artifact(self) -> SummaryArtifact:
        """このルーターが使う要約の成果物（公開情報の組み立ての確かめに読む）．"""
        return self._artifact

    def _device_index(self, names: Sequence[str], device_of_source: Mapping[str, str]) -> list[int]:
        """データ源ごとのデバイスの番号（names の中で最初に現れた順．要約のデバイスの並びと同じでなければならない）．"""
        order: dict[str, int] = {}
        index = [order.setdefault(device_of_source[n], len(order)) for n in names]
        live_groups = [
            sorted(n for n, i in zip(names, index, strict=True) if i == d)
            for d in range(len(order))
        ]
        if live_groups != [sorted(g) for g in self._artifact.groups]:
            raise ValueError(
                "the summary was built for a different placement; rerun atrium build-summary"
            )
        return index

    def candidates(
        self,
        query: RoutingQuery,
        sources: Sequence[SourceProfile],
        device_of_source: Mapping[str, str],
    ) -> list[str]:
        """1 段目：要約の得点の上位 D 台のデバイスに載る全てのデータ源（probe を送る先）を names の順で返す．"""
        return self.candidates_with_scores(query, sources, device_of_source)[0]

    def candidates_with_scores(
        self,
        query: RoutingQuery,
        sources: Sequence[SourceProfile],
        device_of_source: Mapping[str, str],
        visible: AbstractSet[str] | None = None,
    ) -> tuple[list[str], dict[str, float]]:
        """`candidates` と，候補のデータ源 → 載るデバイスの 1 段目の得点（bm25_probe の learned が特徴量に使う．d0009 B3）．

        visible（d0009 B1．質問者の生存確認が外したノードを除く）：見えているデータ源の集合．要約は配置の全データ源に対して作ってあるので
        sources は全データ源のまま渡し，見えているデータ源を 1 つも持たないデバイスを，上位 D 台を選ぶ前に候補から外す
        （外したデバイスの分だけ候補が減るのではなく，見えているデバイスの中の上位 D 台になる）．None は全て見える（従来どおり）．
        """
        from atrium.frontier_methods import aggregate_max, cori_scores, multi_scores, zscore_rows

        names = [s.source for s in sources]
        if names != self._artifact.names:
            raise ValueError("the sources differ from those the summary was built for")
        index = np.asarray(self._device_index(names, device_of_source), dtype=np.int64)
        terms = cori_scores(
            self._artifact.vocab, self._artifact.weights, self._artifact.cf, [list(query.tokens)]
        )
        if self.mode == "term":
            scores = terms
        else:
            emb = np.asarray(query.embeddings[self._encoder], dtype=np.float32)[None, :]
            centroid = aggregate_max(multi_scores(emb, self._artifact.centers), index)
            scores = zscore_rows(terms) + self._weight * zscore_rows(centroid)
        ranking = np.argsort(-scores[0], kind="stable")
        if visible is not None:
            visible_devices = {
                d for n, d in zip(names, index.tolist(), strict=True) if n in visible
            }
            ranking = np.asarray(
                [d for d in ranking.tolist() if d in visible_devices], dtype=np.int64
            )
        chosen = set(ranking[: self.probe_d].tolist())
        picked = [(n, d) for n, d in zip(names, index.tolist(), strict=True) if d in chosen]
        return [n for n, _ in picked], {n: float(scores[0, d]) for n, d in picked}

    def select(self, query: RoutingQuery, sources: Sequence[SourceProfile]) -> list[str]:
        """デバイスの対応はルーターの外にあるので，質問者の candidates と select_among を使う．"""
        raise ValueError(f"{self.name} needs the device of each source; use candidates()")

    def select_among(
        self, candidates: Sequence[str], probe_scores: Mapping[str, float]
    ) -> list[str]:
        """求め済みの候補のうち，probe の最高スコアの上位 m 個を返す．"""
        scores = [probe_scores.get(c, float("-inf")) for c in candidates]
        return top_m(candidates, scores, self.m)

    def advert_bytes(self, sources: Sequence[SourceProfile]) -> int:
        """公開する要約の大きさ（float32 で数えた値．語の統計はデバイスごとに term_size 個の組）．"""
        terms = self._artifact.term_size * TERM_ENTRY_BYTES * len(self._artifact.groups)
        if self.mode == "term":
            return terms
        return terms + sum(c.shape[0] * c.shape[1] * FLOAT32_BYTES for c in self._artifact.centers)


class Bm25ProbeRouter(SummaryProbeRouter):
    """bm25_probe（p0007 A4）：1 段目は hybrid_probe と同じ．probe の得点を，密ベクトルと本文の BM25 の標準化の和にする．

    owner_score（d0009 B3）で 2 段目の得点の作り方を替えられる（既定の fused_max は A4 のまま）：vote は probe の応答の上位 k 個の得点の投票，
    learned は dev で学習した重み（atrium.owner_score）．vote・learned では probe の要求に topk を付け，node が上位の得点を返す．
    """

    def __init__(
        self,
        m: int,
        probe_d: int,
        artifact: SummaryArtifact,
        encoder: str,
        weight: float,
        bm25_weight: float,
        owner_score: OwnerScoreName = "fused_max",
        owner_score_agg: AggName = "sum",
        owner_score_k: int = 1,
        ranker: LearnedRanker | None = None,
        owner_size_family: Literal["lin", "resid"] = "lin",
        owner_size_weight: float = 0.0,
    ) -> None:
        """hybrid_probe と同じ引数に，probe の得点の BM25 側の重みと 2 段目の得点の作り方を足す（要約に bm25_stats.npz が無ければ拒否する）．"""
        super().__init__("hybrid", m, probe_d, artifact, encoder, weight)
        if artifact.bm25 is None:
            raise ValueError(
                "the summary has no bm25_stats.npz; rerun atrium build-summary (routing=bm25_probe)"
            )
        if owner_score == "learned" and ranker is None:
            raise ValueError("owner_score=learned needs the ranker weights")
        self.name = "bm25_probe"
        self._bm25_weight = bm25_weight
        self._stats: Bm25Stats = artifact.bm25
        self._owner_score = owner_score
        self._agg = owner_score_agg
        self._k = owner_score_k
        self._ranker = ranker
        self._size_family = owner_size_family
        self._size_weight = owner_size_weight

    @property
    def with_sizes(self) -> bool:
        """probe の要求に with_sizes を付けるか（size_debiased のときだけ．応答に受信箱ごとの文書の数が載る）．"""
        return self._owner_score == "size_debiased"

    @property
    def topk(self) -> int | None:
        """probe の要求に付ける topk（fused_max は付けない）．"""
        if self._owner_score == "vote":
            return self._k
        return LEARNED_K if self._owner_score == "learned" else None

    def bm25_query(self, query: RoutingQuery) -> Bm25Query:
        """probe の要求に載せる，質問の語（重複を除く）ごとの IDF と，長さの平均．"""
        vocab = self._artifact.vocab
        return Bm25Query(
            idf={t: self._stats.idf_of(vocab, t) for t in sorted(set(query.tokens))},
            avg_doc_len=self._stats.avg_doc_len,
        )

    def fused_scores(
        self,
        candidates: Sequence[str],
        probe_scores: Mapping[str, float],
        bm25_scores: Mapping[str, float],
        dense_topk: Mapping[str, Sequence[float]] | None = None,
        bm25_topk: Mapping[str, Sequence[float]] | None = None,
        first_stage: Mapping[str, float] | None = None,
        n_docs: Mapping[str, int] | None = None,
    ) -> dict[str, float]:
        """probe に答えた候補 → 2 段目の得点．fused_max は `z(dense) + w × z(bm25)`（密ベクトルと BM25 の得点をそれぞれ標準化．平均・母標準偏差）．

        vote・learned は dense_topk・bm25_topk（候補 → 降順の上位の得点）から atrium.owner_score の得点を作る（learned は first_stage も要る）．
        size_debiased は fused_max の得点から，受信箱の文書の数 n_docs の log を使う補正（atrium.owner_size_debias）を引く
        （n_docs を返さなかった候補は答えなかった扱い）．答えなかった候補（得点が無い・有限でない）は標準化に含めず，結果にも入れない．
        """
        from atrium.frontier_methods import Z_EPSILON

        answered = [
            c
            for c in candidates
            if np.isfinite(probe_scores.get(c, float("-inf")))
            and c in bm25_scores
            and (self._owner_score != "size_debiased" or (n_docs is not None and c in n_docs))
        ]
        if not answered:
            return {}
        if self._owner_score not in ("fused_max", "size_debiased"):
            return self._topk_scores(answered, dense_topk, bm25_topk, first_stage)
        dense = np.asarray([probe_scores[c] for c in answered], dtype=np.float64)
        bm25 = np.asarray([bm25_scores[c] for c in answered], dtype=np.float64)

        def z(values: F64Array) -> F64Array:
            standardized: F64Array = (values - values.mean()) / (values.std() + Z_EPSILON)
            return standardized

        fused = z(dense) + self._bm25_weight * z(bm25)
        if self._owner_score == "size_debiased":
            if n_docs is None:
                raise ValueError("owner_score=size_debiased needs n_docs of the probe responses")
            # オフラインの評価（scripts/p2p_size_debias）と同じ関数に，質問 1 つ分の (1, 答えた受信箱) の配列を渡す
            from atrium.owner_size_debias import debias_lin, debias_resid

            debias = debias_lin if self._size_family == "lin" else debias_resid
            log_n = np.log(np.asarray([n_docs[c] for c in answered], dtype=np.float64))
            fused = debias(
                fused[None, :].astype(np.float32),
                np.ones((1, len(answered)), dtype=bool),
                log_n,
                self._size_weight,
            )[0].astype(np.float64)
        return dict(zip(answered, fused.tolist(), strict=True))

    def _topk_scores(
        self,
        answered: Sequence[str],
        dense_topk: Mapping[str, Sequence[float]] | None,
        bm25_topk: Mapping[str, Sequence[float]] | None,
        first_stage: Mapping[str, float] | None,
    ) -> dict[str, float]:
        """vote・learned の得点（質問 1 つ分の配列にして atrium.owner_score を呼ぶ．上位の得点を返さなかった候補は答えなかった扱い）．"""
        if dense_topk is None or bm25_topk is None:
            raise ValueError(f"owner_score={self._owner_score} needs the top-k scores of the probe")
        usable = [c for c in answered if dense_topk.get(c) and bm25_topk.get(c)]
        if not usable:
            return {}
        width = self.topk or 1

        def padded(lists: Mapping[str, Sequence[float]]) -> F64Array:
            out = np.full((1, len(usable), width), np.nan, dtype=np.float64)
            for i, c in enumerate(usable):
                values = list(lists[c])[:width]
                out[0, i, : len(values)] = values
            return out

        dense_top, bm25_top = padded(dense_topk), padded(bm25_topk)
        mask = np.ones((1, len(usable)), dtype=bool)
        if self._owner_score == "vote":
            scores = vote_scores(dense_top, bm25_top, mask, self._agg, self._k, self._bm25_weight)
        else:
            if first_stage is None or self._ranker is None:
                raise ValueError("owner_score=learned needs the first-stage scores and the ranker")
            first = np.asarray([[first_stage[c] for c in usable]], dtype=np.float64)
            scores = self._ranker.scores(learned_features(dense_top, bm25_top, mask, first), mask)
        return dict(zip(usable, scores[0].tolist(), strict=True))

    def select_among(
        self,
        candidates: Sequence[str],
        probe_scores: Mapping[str, float],
        bm25_scores: Mapping[str, float] | None = None,
        dense_topk: Mapping[str, Sequence[float]] | None = None,
        bm25_topk: Mapping[str, Sequence[float]] | None = None,
        first_stage: Mapping[str, float] | None = None,
        n_docs: Mapping[str, int] | None = None,
    ) -> list[str]:
        """`fused_scores` の上位 m 個を返す（probe に答えなかった候補は選ばれない）．"""
        if bm25_scores is None:
            raise ValueError("bm25_probe needs the BM25 scores of the probe responses")
        fused = self.fused_scores(
            candidates, probe_scores, bm25_scores, dense_topk, bm25_topk, first_stage, n_docs
        )
        scores = [fused.get(c, float("-inf")) for c in candidates]
        return top_m(candidates, scores, self.m)
