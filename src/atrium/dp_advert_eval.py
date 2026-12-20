"""公開情報（語の文書頻度・本文の重心）への差分プライバシーの雑音とマスクのオフライン評価（d0010 A2．Iteration 50．`atrium dp-advert-eval`）．

実機のノードは使わない（制御点の CPU）．主構成（`bm25_probe`・V = 64,000・w = 0.5・D = 24・idf published・wb = 2）の公開情報
（デバイスごとの語の文書頻度の上位 V 語と，受信箱ごとの本文の重心 32 個）に，次の防御を入れて，持ち主の特定（top-1・AUC）と
dev・H の hit@3 を測る．**保証が及ぶのは公開情報（語の統計・重心）だけ**で，質問者・委託先へ渡る文書，probe の質問の語，回答文には及ばない．

- `laplace_df`：語彙を全受信箱の CORI の語彙に固定し（保証の外），各メールの重複なしの語を先頭の L 語に切って（寄与の制限．
  メール 1 通の追加・削除による文書頻度の L1 の変化は L 以下），デバイスごとに全語彙の文書頻度に Lap(L / ε) を足す．
  0 未満は 0 にし，上位 V 語を公開する（後処理）．CORI の cw は公開した文書頻度の和で置き換える（後処理）．
- `gaussian_centroid`：受信箱ごとの DPLloyd（Su ら．各反復でクラスタの和・数にガウス雑音）．和・数の L2 感度はどちらも 1
  （埋め込みは単位ノルム），1 回の反復で 2 回公開するので，zCDP の ρ を 2T 等分し（Bun & Steinke 2016），(ε, δ) に換算する．
- `mask_rare_terms`：デバイスの中の文書頻度が k 未満の語を，上位 V 語を選ぶ前に落とす（DP の保証なし）．
- 組み合わせ `laplace_df+gaussian_centroid`：ε を 2 つに等分する（基本の合成）．

雑音の差し込み口は `frontier_methods.PUBLIC_TERM_STATS_KEY`（語の統計．`cori_weights` が読む）と `data.cache["centers_body"]`（重心）で，
どちらも無ければ既存の挙動のまま．段階（`--stage`）：

- `grid`：ゲート G0・G-DP と，ε × k × 雑音の種の格子の曲線（`a2_curve.json`）．
- `select`：格子から S_sel・S_half を事前登録の規則で選び，種 50 の実現値の公開情報で H3・H4 の選択（上位 3 受信箱）を書く（`a2_selection.json`）．
"""

from __future__ import annotations

import dataclasses
import json
import logging
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium.arrays import F32Array, F64Array
from atrium.config import AtriumConfig
from atrium.frontier_core import (
    Config,
    FrontierData,
    ProbeDocs,
    attribution_scores,
    evaluate_selection,
)
from atrium.frontier_eval import EnronqaBase
from atrium.frontier_methods import (
    BM25_FIRST_STAGE,
    BODY_CENTROIDS,
    PUBLIC_TERM_STATS_KEY,
    TERM_ENTRY_BYTES,
    bm25_scores,
    build_bm25_probe,
    filter_terms,
    probe_docs,
    term_index,
)
from atrium.manifest import Placement
from atrium.paths import DatasetPaths
from atrium.routing.advert import top_m

logger = logging.getLogger(__name__)

# 1 通のメールの重複なしの語の数の上限 L（寄与の制限．公開する統計の感度になる）
MAX_TERMS_PER_EMAIL = 100
# DPLloyd の反復の数 T・(ε, δ) の δ・初期値の種（データに依らない）
LLOYD_ITERATIONS = 5
DP_DELTA = 1e-5
LLOYD_INIT_SEED = 50
# 雑音の種（5 個）と，再生に使う実現値の種
NOISE_SEEDS = (50, 51, 52, 53, 54)
REPLAY_SEED = 50
EPSILONS = (math.inf, 8.0, 4.0, 2.0, 1.0, 0.5)
MASK_KS = (1, 2, 5, 10)
# 1 回の反復で公開する量の数（クラスタの和・数）
RELEASES_PER_ITERATION = 2
# 防御の方式の名前
LAPLACE = "laplace_df"
GAUSSIAN = "gaussian_centroid"
COMBINED = "laplace_df+gaussian_centroid"
MASK = "mask_rare_terms"
# 基準の公開情報（G0．journal Iteration 50）と，基準の持ち主の特定（小数 3 桁）・公開情報のバイト数
G0_TOP1 = 0.726
G0_AUC = 0.975
G0_ADVERT_BYTES = 29_727_744
# G-DP：雑音の実現値の標準偏差と理論値の許容する相対差
G_DP_TOLERANCE = 0.05
G_DP_EPSILON = 1.0
# S_sel の dev の hit@3 の低下の上限・S_half の top-1（基準の半分）
SEL_MAX_HIT3_DROP = 0.01
HALF_TOP1 = 0.363
# 判定の対象にしない参照の点（防御ではなく，k-means を替えた損・L で切る損を分けるための点）
REFERENCE_METHODS = ("dpllyod_noiseless", "laplace_df_truncation_only")
HIT_SPLITS = ("dev", "holdout")
SELECTION_SPLITS = ("holdout3", "holdout4")
OWNER_M = 3
# 質問ごとの選択を比べるときの，基準の選択の鍵（offline_selection.json）
OFFLINE_SELECTION_KEY = "bm25_probe_m3"


# ── 感度・雑音の大きさ ───────────────────────────────────────────────────


def laplace_scale(epsilon: float, max_terms: int = MAX_TERMS_PER_EMAIL) -> float:
    """ラプラス機構の尺度 b = Δ / ε（Δ = 1 通のメールの寄与の L1 の上限 = max_terms）．ε = ∞ は 0．"""
    return 0.0 if math.isinf(epsilon) else max_terms / epsilon


def zcdp_rho(epsilon: float, delta: float = DP_DELTA) -> float:
    """(ε, δ)-DP を満たす ρ-zCDP の最大の ρ．Bun & Steinke (2016) の ε = ρ + 2√(ρ ln(1/δ)) を ρ について解く．ε = ∞ は ∞．"""
    if math.isinf(epsilon):
        return math.inf
    log_term = math.log(1.0 / delta)
    root = math.sqrt(log_term + epsilon) - math.sqrt(log_term)
    return root * root


def gaussian_sigma(
    epsilon: float, delta: float = DP_DELTA, iterations: int = LLOYD_ITERATIONS
) -> float:
    """DPLloyd の各公開（和・数．L2 感度 1）のガウス雑音の標準偏差．ρ を 2T 等分するので，1 公開あたり ρ/(2T) = 1/(2σ²)．ε = ∞ は 0．"""
    if math.isinf(epsilon):
        return 0.0
    rho = zcdp_rho(epsilon, delta)
    return math.sqrt(iterations * RELEASES_PER_ITERATION / (2.0 * rho))


# ── 語の統計：寄与の制限・ラプラス雑音・マスク ───────────────────────────────


def truncated_term_matrix(data: FrontierData, max_terms: int) -> tuple[Any, float]:
    """メールごとの重複なしの語（`filter_terms` の出現順の先頭 max_terms 語）の 2 値行列 (メール, 語)．語彙は `term_index` と同じ．

    戻り値の 2 つ目は，語の数が max_terms を超えて切られたメールの割合．
    """
    from scipy.sparse import csr_matrix

    if data.summary_tokens is None:
        raise ValueError("this dataset has no body tokens")
    vocab: dict[str, int] = term_index(data)["vocab"]
    rows: list[int] = []
    cols: list[int] = []
    doc = 0
    n_truncated = 0
    for docs in data.summary_tokens:
        for toks in docs:
            terms = list(dict.fromkeys(filter_terms(toks)))
            if len(terms) > max_terms:
                n_truncated += 1
                terms = terms[:max_terms]
            rows += [doc] * len(terms)
            cols += [vocab[t] for t in terms]
            doc += 1
    matrix = csr_matrix(
        (np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(doc, len(vocab))
    )
    return matrix, n_truncated / max(doc, 1)


def device_document_frequencies(data: FrontierData, matrix: Any) -> Any:
    """メール × 語の 2 値行列を，デバイスごとの文書頻度 (デバイス, 語) の疎行列にする（`term_index` のメールの並びと同じ）．"""
    from scipy.sparse import csr_matrix

    owner = term_index(data)["owner"]
    indicator = csr_matrix(
        (np.ones(len(owner), dtype=np.float32), (owner, np.arange(len(owner)))),
        shape=(data.n_devices, len(owner)),
    )
    return (indicator @ matrix).tocsr()


def published_sum(dense_df: F64Array, size: int) -> F64Array:
    """デバイスごとの，文書頻度の上位 size 語の和（公開した語の和．CORI の cw を置き換える後処理の値）．"""
    top = np.partition(dense_df, dense_df.shape[1] - size, axis=1)[:, -size:]
    out: F64Array = top.sum(axis=1)
    return out


def laplace_public_stats(
    data: FrontierData, truncated: Any, epsilon: float, seed: int, size: int
) -> dict[str, Any]:
    """ラプラス雑音を足した (デバイス, 全語彙) の文書頻度（0 未満は 0．後処理）と，cw の置き換え（公開する上位 size 語の和）．

    ε = ∞ は雑音なし（L で切るだけ）．`noise_std` は雑音の実現値（0 未満にする前）の標準偏差で，G-DP が理論値 √2·b と比べる．
    """
    from scipy.sparse import csr_matrix

    exact = device_document_frequencies(data, truncated).toarray().astype(np.float64)
    scale = laplace_scale(epsilon)
    noise = np.random.default_rng([seed, 1]).laplace(0.0, scale, size=exact.shape)
    noisy = np.maximum(exact + noise, 0.0)
    return {
        "df": csr_matrix(noisy),
        "cw": published_sum(noisy, size),
        "noise_std": float(noise.std()),
        "noise_expected_std": math.sqrt(2.0) * scale,
    }


def masked_public_stats(data: FrontierData, min_df: int) -> dict[str, Any]:
    """デバイスの中の文書頻度が min_df 未満の語を落とした (デバイス, 語) の文書頻度（cw は既定のまま）．"""
    df = device_document_frequencies(data, term_index(data)["matrix"]).copy()
    df.data[df.data < min_df] = 0.0
    df.eliminate_zeros()
    return {"df": df, "cw": None}


# ── 重心：DPLloyd ────────────────────────────────────────────────────────


def dp_lloyd(
    emb: F32Array,
    k: int,
    sigma: float,
    init_rng: np.random.Generator,
    noise_rng: np.random.Generator,
    iterations: int = LLOYD_ITERATIONS,
    noise_log: list[F64Array] | None = None,
) -> F32Array:
    """DPLloyd：初期値はデータに依らない乱数の単位ベクトル．各反復で，最も内積の大きい重心にメールを割り当て，
    クラスタの和・数にガウス雑音（標準偏差 sigma）を足し，和 / max(数, 1) を単位ノルムに直す（後処理）．

    sigma = 0 は雑音なし（k-means を替えた損を測る参照）．和が 0 のクラスタは，前の重心を残す．
    noise_log があれば，足した雑音を入れる（G-DP が標準偏差を確かめる）．
    """
    from scipy.sparse import csr_matrix

    n, dim = emb.shape
    centers = init_rng.normal(size=(k, dim))
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    points = emb.astype(np.float64)
    onehot_values = np.ones(n)
    for _ in range(iterations):
        assign = np.argmax(points @ centers.T, axis=1)
        member = csr_matrix((onehot_values, (assign, np.arange(n))), shape=(k, n))
        sums = np.asarray(member @ points)
        counts = np.bincount(assign, minlength=k).astype(np.float64)
        if sigma > 0:
            sum_noise = noise_rng.normal(0.0, sigma, size=sums.shape)
            count_noise = noise_rng.normal(0.0, sigma, size=counts.shape)
            sums = sums + sum_noise
            counts = counts + count_noise
            if noise_log is not None:
                noise_log += [sum_noise.ravel(), count_noise]
        means = sums / np.maximum(counts, 1.0)[:, None]
        norms = np.linalg.norm(means, axis=1, keepdims=True)
        centers = np.where(norms > 0, means / np.maximum(norms, 1e-12), centers)
    return centers.astype(np.float32)


def dp_centers(
    data: FrontierData, epsilon: float, seed: int, noise_log: list[F64Array] | None = None
) -> list[F32Array]:
    """受信箱ごとの DPLloyd の重心（k = min(32, メールの数)）．初期値は種 LLOYD_INIT_SEED・受信箱の番号だけで決まる．"""
    if data.summary_emb is None:
        raise ValueError("this dataset has no body embeddings")
    sigma = gaussian_sigma(epsilon)
    noise_rng = np.random.default_rng([seed, 2])
    return [
        dp_lloyd(
            emb,
            min(BODY_CENTROIDS, len(emb)),
            sigma,
            np.random.default_rng([LLOYD_INIT_SEED, source]),
            noise_rng,
            noise_log=noise_log,
        )
        for source, emb in enumerate(data.summary_emb)
    ]


# ── 防御を入れたデータ・評価 ──────────────────────────────────────────────

# 防御に依らず使い回せる派生物（語彙・BM25 の索引・probe の文書・exact の BM25）
SHARED_CACHE_KEYS = ("term_index", "bm25_index", "device_emb", "device_order", "probe_docs")


@dataclasses.dataclass(frozen=True)
class Defense:
    """防御の設定 1 点．epsilon は全体の ε（組み合わせは半分ずつ），min_df はマスクの k．"""

    method: str
    epsilon: float = math.inf
    min_df: int = 1
    # laplace_df で L に切るか（基準の ε = ∞ は切らない）
    truncate: bool = True

    @property
    def name(self) -> str:
        """結果の鍵．"""
        eps = "inf" if math.isinf(self.epsilon) else f"{self.epsilon:g}"
        if self.method == MASK:
            return f"{self.method}_k{self.min_df}"
        return f"{self.method}_eps{eps}"

    @property
    def stochastic(self) -> bool:
        """雑音の種で結果が変わるか（マスク・基準は決定的）．"""
        return self.method in (LAPLACE, GAUSSIAN, COMBINED, "dpllyod_noiseless") and (
            not math.isinf(self.epsilon)
        )


def derive_data(
    base: FrontierData, stats: dict[str, Any] | None, centers: list[F32Array] | None
) -> FrontierData:
    """基準のデータを元に，語の統計・重心に防御を入れた評価の入力を作る（既定の挙動は変えず，派生のキャッシュだけ作り直す）．

    語の統計を変えないとき（重心だけの防御）は，IDF・BM25 の得点のキャッシュも使い回す．
    """
    cache: dict[str, Any] = {k: base.cache[k] for k in SHARED_CACHE_KEYS if k in base.cache}
    cache.update({k: v for k, v in base.cache.items() if k.startswith("bm25_exact_")})
    if stats is None:
        cache.update({k: v for k, v in base.cache.items() if k.startswith("bm25_published_")})
        for key in (f"published_df_{BM25_FIRST_STAGE[0]}",):
            if key in base.cache:
                cache[key] = base.cache[key]
    else:
        cache[PUBLIC_TERM_STATS_KEY] = stats
    if centers is not None:
        cache["centers_body"] = centers
    elif "centers_body" in base.cache:
        cache["centers_body"] = base.cache["centers_body"]
    return dataclasses.replace(base, cache=cache)


def public_stats_for(
    base: FrontierData, defense: Defense, seed: int, truncated: Any
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """防御の語の統計の差し込み（無ければ None）と，その実現値の記述（雑音の標準偏差など）．"""
    if defense.method == MASK:
        return (masked_public_stats(base, defense.min_df) if defense.min_df > 1 else None), {}
    size = BM25_FIRST_STAGE[0]
    if defense.method in (LAPLACE, COMBINED) and not math.isinf(defense.epsilon):
        eps = defense.epsilon / 2 if defense.method == COMBINED else defense.epsilon
        stats = laplace_public_stats(base, truncated, eps, seed, size)
        return stats, {
            "laplace_noise_std": stats["noise_std"],
            "laplace_noise_expected_std": stats["noise_expected_std"],
        }
    if defense.method == LAPLACE and defense.truncate:
        # ε = ∞ で L に切るだけ（切る損を分ける参照）
        return laplace_public_stats(base, truncated, math.inf, seed, size), {}
    return None, {}


def baseline_config(data: FrontierData, depth: int, wb: float) -> Config:
    """主構成の公開情報・選択の設定（bm25_probe・V = 64,000・w = 0.5・D = depth・idf published・wb）．"""
    size, weight = BM25_FIRST_STAGE
    (config,) = [
        c
        for c in build_bm25_probe(data)
        if c.params == {"V": size, "w": weight, "D": depth, "idf": "published", "wb": wb}
    ]
    return config


def selected_sources(
    data: FrontierData, config: Config, split: str, qids: Sequence[str]
) -> dict[str, list[str]]:
    """質問 ID → 選んだ受信箱（probe した候補の 2 段目の得点の上位 OWNER_M 個．実機の `top_m` と同じ並び・同点の扱い）．"""
    sel = config.select(split)
    if sel.candidates is None or sel.second is None:
        raise ValueError("the main configuration must probe and score the second stage")
    fused = np.where(sel.candidates, sel.second, -np.inf).astype(np.float32).astype(np.float64)
    return {q: top_m(data.names, row.tolist(), OWNER_M) for q, row in zip(qids, fused, strict=True)}


def probe_scores_of(
    data: FrontierData,
    config: Config,
    split: str,
    qids: Sequence[str],
    selected: dict[str, list[str]],
) -> dict[str, dict[str, dict[str, float]]]:
    """質問 ID → 選んだ受信箱 → probe の得点（dense = 受信箱の内積の最大，bm25 = published の IDF の BM25 の最大，fused = 標準化して足した 2 段目の得点）．

    実機の `probe_selected_scores` と同じ定義（候補の受信箱の中で標準化．防御を入れた公開情報の IDF・候補で決まる）．
    """
    sel = config.select(split)
    if sel.second is None:
        raise ValueError("the main configuration must score the second stage")
    bm25 = bm25_scores(data, split, "published")
    index = {name: i for i, name in enumerate(data.names)}
    out: dict[str, dict[str, dict[str, float]]] = {}
    for row, qid in enumerate(qids):
        out[qid] = {
            name: {
                "dense": float(data.second[split][row, index[name]]),
                "bm25": float(bm25[row, index[name]]),
                "fused": float(sel.second[row, index[name]]),
            }
            for name in selected[qid]
        }
    return out


def evaluate_defense(
    base: FrontierData,
    defense: Defense,
    seed: int,
    depth: int,
    wb: float,
    probes: ProbeDocs | None,
    truncated: Any,
    splits: Sequence[str] = HIT_SPLITS,
) -> tuple[FrontierData, Config, dict[str, Any]]:
    """防御 1 点・種 1 個の公開情報を作り，top-1・AUC・hit@3・公開情報の大きさを測る．派生のデータと設定も返す（選択の書き出し用）．"""
    stats, realized = public_stats_for(base, defense, seed, truncated)
    centers: list[F32Array] | None = None
    if defense.method in (GAUSSIAN, COMBINED, "dpllyod_noiseless"):
        eps = defense.epsilon / 2 if defense.method == COMBINED else defense.epsilon
        noise_log: list[F64Array] = []
        centers = dp_centers(base, eps, seed, noise_log)
        if noise_log:
            realized["gaussian_noise_std"] = float(np.concatenate(noise_log).std())
            realized["gaussian_noise_expected_std"] = gaussian_sigma(eps)
    data = derive_data(base, stats, centers)
    config = baseline_config(data, depth, wb)
    pub = data.cache[f"published_df_{BM25_FIRST_STAGE[0]}"]
    attribution = attribution_scores(data, config, probes)
    hit3 = {
        split: float(evaluate_selection(data, config.select(split), split).hit3.mean())
        for split in splits
    }
    centers_used = data.cache.get("centers_body")
    centroid_bytes = (
        sum(int(c.shape[0]) * int(c.shape[1]) * 4 for c in centers_used) if centers_used else None
    )
    metrics = {
        "attribution_top1": attribution["attribution_top1"],
        "attribution_auc": attribution["attribution_auc"],
        "hit3": hit3,
        "advert_bytes": config.advert_bytes,
        "published_entries": int(pub.nnz),
        "published_bytes_actual": (
            int(pub.nnz) * TERM_ENTRY_BYTES + (centroid_bytes or 0)
            if centroid_bytes is not None
            else None
        ),
        "published_nan": bool(np.isnan(np.asarray(pub.sum(axis=0))).any()),
        **realized,
    }
    return data, config, metrics


def grid_points() -> list[Defense]:
    """事前登録の格子（基準を除く）と参照の点．基準（ε = ∞・L で切らない，マスク k = 1）は呼び出し側が別に評価する．"""
    finite = [e for e in EPSILONS if not math.isinf(e)]
    points = [Defense(method, e) for method in (LAPLACE, GAUSSIAN, COMBINED) for e in finite]
    points += [Defense(MASK, min_df=k) for k in MASK_KS if k > 1]
    points += [
        Defense("dpllyod_noiseless", math.inf),
        Defense(LAPLACE, math.inf, truncate=True),
    ]
    return points


def aggregate_seeds(per_seed: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """種ごとの測定の平均・最小・最大（top-1・AUC・dev と H の hit@3）．"""
    out: dict[str, Any] = {}
    flat: dict[str, list[float]] = {"attribution_top1": [], "attribution_auc": []}
    for split in HIT_SPLITS:
        flat[f"hit3_{split}"] = []
    for metrics in per_seed.values():
        flat["attribution_top1"].append(metrics["attribution_top1"])
        flat["attribution_auc"].append(metrics["attribution_auc"])
        for split in HIT_SPLITS:
            flat[f"hit3_{split}"].append(metrics["hit3"][split])
    for key, values in flat.items():
        out[key] = {"mean": float(np.mean(values)), "min": min(values), "max": max(values)}
    return out


# ── 選び方（事前登録）──────────────────────────────────────────────────────


def point_weakness(point: dict[str, Any]) -> tuple[float, int]:
    """同点のときに弱い方を選ぶ並び（ε が大きい方・k が小さい方が先）．"""
    eps = point["epsilon"]
    return (-(math.inf if eps is None else eps), point["min_df"])


def select_s_sel(points: Sequence[dict[str, Any]], base_hit3: float) -> dict[str, Any] | None:
    """S_sel：基準以外の格子の点のうち dev の hit@3 の低下（種の平均）が SEL_MAX_HIT3_DROP 以下で，top-1（種の平均）が最も低い点．同点は弱い方．"""
    eligible = [
        p
        for p in points
        if p["method"] not in REFERENCE_METHODS
        and base_hit3 - p["summary"]["hit3_dev"]["mean"] <= SEL_MAX_HIT3_DROP + 1e-12
    ]
    if not eligible:
        return None
    return min(
        eligible,
        key=lambda p: (round(p["summary"]["attribution_top1"]["mean"], 12), *point_weakness(p)),
    )


def select_s_half(points: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """S_half：top-1（種の平均）が HALF_TOP1 以下の点のうち dev の hit@3 が最も高い点．同点は弱い方．"""
    eligible = [
        p
        for p in points
        if p["method"] not in REFERENCE_METHODS
        and p["summary"]["attribution_top1"]["mean"] <= HALF_TOP1 + 1e-12
    ]
    if not eligible:
        return None
    return min(
        eligible,
        key=lambda p: (-round(p["summary"]["hit3_dev"]["mean"], 12), *point_weakness(p)),
    )


def defense_of_point(point: dict[str, Any]) -> Defense:
    """a2_curve.json の点から防御の設定を復元する．"""
    eps = math.inf if point["epsilon"] is None else float(point["epsilon"])
    return Defense(point["method"], eps, int(point["min_df"]), bool(point.get("truncate", True)))


def point_record(
    defense: Defense, per_seed: dict[int, dict[str, Any]], extra: dict[str, Any]
) -> dict[str, Any]:
    """a2_curve.json の点 1 つ（JSON にできる形．ε = ∞ は null）．"""
    return {
        "name": defense.name,
        "method": defense.method,
        "epsilon": None if math.isinf(defense.epsilon) else defense.epsilon,
        "min_df": defense.min_df,
        "truncate": defense.truncate,
        "seeds": {str(s): m for s, m in per_seed.items()},
        "summary": aggregate_seeds(per_seed),
        **extra,
    }


def write_json(path: Path, doc: dict[str, Any]) -> None:
    """JSON を書く（インデント付き）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


# ── 段階の実行（`atrium dp-advert-eval`）────────────────────────────────────

CURVE_FILE = "a2_curve.json"
SELECTION_FILE = "a2_selection.json"
BASELINE_NAME = "baseline"
# 質問集合（H = holdout は記述だけ．H3 は G-REP の照合，H4 は判定）
EXTRA_SPLITS = ("holdout", "holdout3", "holdout4")


def load_base(
    cfg: AtriumConfig, paths: DatasetPaths, placement: Placement, work_dir: Path | None
) -> tuple[EnronqaBase, FrontierData]:
    """EnronQA の入力に，追加の質問集合（holdout・holdout3・holdout4）を足した評価の入力（n30．`owner_score_eval.run` と同じ作り方）．"""
    from atrium.advert_eval import score_flood_dense
    from atrium.device_probe_eval import device_index_of_inbox
    from atrium.frontier_eval import EnronqaBase
    from atrium.owner_score_eval import load_extra_query_set

    base = EnronqaBase(cfg, paths, work_dir)
    for split in EXTRA_SPLITS:
        qset = load_extra_query_set(cfg, paths, split)
        base.sets[split] = qset
        base.second[split] = score_flood_dense(qset.emb, base.inboxes)
    device_of_source = device_index_of_inbox(base.names, placement)
    return base, base.data(device_of_source, "n30")


def agreement(chosen: dict[str, list[str]], reference: dict[str, list[str]]) -> dict[str, Any]:
    """選んだ受信箱の集合が reference と一致する質問の数（reference にある質問だけ）．"""
    same = [sorted(c) == sorted(reference[q]) for q, c in chosen.items() if q in reference]
    return {
        "n_compared": len(same),
        "n_questions": len(chosen),
        "n_identical": int(sum(same)),
        "agree": float(np.mean(same)) if same else None,
    }


def adopt_baseline_cache(data: FrontierData, baseline: FrontierData) -> None:
    """基準の評価で作った重心・IDF・BM25 の得点（防御に依らない）を，以降の点で使い回せるように基準のデータへ戻す．"""
    for key, value in baseline.cache.items():
        if key == "centers_body" or key.startswith(("bm25_published_", "published_df_")):
            data.cache.setdefault(key, value)


def run_gates(
    base_set: EnronqaBase, data: FrontierData, depth: int, wb: float, offline_selection: Path
) -> tuple[dict[str, Any], dict[str, Any], Any]:
    """G0（基準の再現と差し込み口の恒等）と G-DP（雑音の大きさ・寄与の上限）．基準の点の測定と，寄与を切った行列も返す．"""
    probes = probe_docs(data)
    truncated, truncated_share = truncated_term_matrix(data, MAX_TERMS_PER_EMAIL)
    baseline = Defense(LAPLACE, math.inf, truncate=False)
    base_data, base_config_, metrics = evaluate_defense(
        data, baseline, REPLAY_SEED, depth, wb, probes, truncated
    )
    reference = json.loads(offline_selection.read_text(encoding="utf-8"))[OFFLINE_SELECTION_KEY]
    # 基準の重心・BM25 の得点は防御に依らないので，基準のデータへ戻して以降の点で使い回す
    adopt_baseline_cache(data, base_data)
    selections = {
        split: selected_sources(base_data, base_config_, split, base_set.sets[split].qids)
        for split in ("dev", "test")
    }
    # 差し込み口の恒等：雑音なし・L で切らない文書頻度を差し込んでも，基準と選択・得点が同じ
    exact_df = device_document_frequencies(data, term_index(data)["matrix"])
    identity_data = derive_data(data, {"df": exact_df, "cw": None}, None)
    identity_config = baseline_config(identity_data, depth, wb)
    identity = attribution_scores(identity_data, identity_config, probes)
    identity_same = {
        split: selected_sources(identity_data, identity_config, split, base_set.sets[split].qids)
        == selections[split]
        for split in ("dev", "test")
    }
    g0 = {
        "attribution_top1": metrics["attribution_top1"],
        "attribution_auc": metrics["attribution_auc"],
        "advert_bytes": metrics["advert_bytes"],
        "expected": {"top1": G0_TOP1, "auc": G0_AUC, "advert_bytes": G0_ADVERT_BYTES},
        "test_vs_offline_selection": agreement(selections["test"], reference),
        "dev_selection_identical_under_identity_injection": identity_same["dev"],
        "test_selection_identical_under_identity_injection": identity_same["test"],
        "identity_injection_top1": identity["attribution_top1"],
        "identity_injection_auc": identity["attribution_auc"],
    }
    g0["passed"] = bool(
        round(metrics["attribution_top1"], 3) == G0_TOP1
        and round(metrics["attribution_auc"], 3) == G0_AUC
        and metrics["advert_bytes"] == G0_ADVERT_BYTES
        and g0["test_vs_offline_selection"]["n_identical"] == len(selections["test"])
        and g0["test_vs_offline_selection"]["n_compared"] == len(selections["test"])
        and all(identity_same.values())
        and identity["attribution_top1"] == metrics["attribution_top1"]
    )
    # G-DP：ε = 1 の雑音の実現値の標準偏差が理論値の 5% 以内（種 50〜54）・全メールの寄与が L 以下
    laplace_rows = []
    gaussian_rows = []
    size = BM25_FIRST_STAGE[0]
    for seed in NOISE_SEEDS:
        stats = laplace_public_stats(data, truncated, G_DP_EPSILON, seed, size)
        laplace_rows.append(
            {"seed": seed, "std": stats["noise_std"], "expected": stats["noise_expected_std"]}
        )
        log: list[F64Array] = []
        dp_centers(data, G_DP_EPSILON, seed, log)
        gaussian_rows.append(
            {
                "seed": seed,
                "std": float(np.concatenate(log).std()),
                "expected": gaussian_sigma(G_DP_EPSILON),
            }
        )
    for row in (*laplace_rows, *gaussian_rows):
        row["relative_difference"] = abs(row["std"] - row["expected"]) / row["expected"]
    max_contribution = int(np.diff(truncated.indptr).max())
    g_dp = {
        "epsilon": G_DP_EPSILON,
        "laplace": laplace_rows,
        "gaussian": gaussian_rows,
        "tolerance": G_DP_TOLERANCE,
        "max_terms_per_email": MAX_TERMS_PER_EMAIL,
        "max_contribution": max_contribution,
        "share_of_emails_truncated": truncated_share,
        "passed": bool(
            all(r["relative_difference"] <= G_DP_TOLERANCE for r in (*laplace_rows, *gaussian_rows))
            and max_contribution <= MAX_TERMS_PER_EMAIL
        ),
    }
    return {"G0": g0, "baseline_metrics": metrics}, {"G_DP": g_dp}, truncated


def run_grid(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    placement: Placement,
    work_dir: Path | None,
    out_dir: Path,
    offline_selection: Path,
) -> dict[str, Any]:
    """ゲートと格子の曲線を a2_curve.json に書く（点ごとに追記して保存．再実行は済んだ点を飛ばす）．"""
    base_set, data = load_base(cfg, paths, placement, work_dir)
    depth = cfg.routing.bm25_probe_d["enronqa"]
    wb = 2.0
    curve_path = out_dir / CURVE_FILE
    gates_g0, gates_dp, truncated = run_gates(base_set, data, depth, wb, offline_selection)
    result: dict[str, Any] = {
        "preregistration": "journal Iteration 50 / d0010 A2",
        "guarantee_scope": "public information only (term statistics and centroids)",
        **gates_g0,
        **gates_dp,
        "n_questions": {s: len(base_set.sets[s].qids) for s in ("dev", "test", *EXTRA_SPLITS)},
        "points": [],
    }
    if curve_path.exists():
        previous = json.loads(curve_path.read_text(encoding="utf-8"))
        result["points"] = previous.get("points", [])
    done = {p["name"] for p in result["points"]}
    if not (result["G0"]["passed"] and result["G_DP"]["passed"]):
        write_json(curve_path, result)
        logger.error("a gate failed; the grid is not run")
        return result
    probes = probe_docs(data)
    for defense in grid_points():
        if defense.name in done:
            continue
        seeds = NOISE_SEEDS if defense.stochastic else (REPLAY_SEED,)
        per_seed: dict[int, dict[str, Any]] = {}
        for seed in seeds:
            _, _, metrics = evaluate_defense(data, defense, seed, depth, wb, probes, truncated)
            per_seed[seed] = metrics
            logger.info(
                "%s seed %d: top1 %.4f hit3 dev %.4f",
                defense.name,
                seed,
                metrics["attribution_top1"],
                metrics["hit3"]["dev"],
            )
        result["points"].append(point_record(defense, per_seed, {}))
        write_json(curve_path, result)
    return result


def run_select(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    placement: Placement,
    work_dir: Path | None,
    out_dir: Path,
    h3_run: Path,
) -> dict[str, Any]:
    """S_sel・S_half を選び，種 REPLAY_SEED の実現値の公開情報で H3・H4 の選択を書く．基準の H3 の選択は実機の実行と照合する（G-REP）．"""
    from atrium.owner_score_eval import p1_candidate_sources

    curve = json.loads((out_dir / CURVE_FILE).read_text(encoding="utf-8"))
    if not (curve["G0"]["passed"] and curve["G_DP"]["passed"]):
        raise SystemExit("G0 or G-DP was not passed; no setting is selected")
    base_set, data = load_base(cfg, paths, placement, work_dir)
    depth = cfg.routing.bm25_probe_d["enronqa"]
    base_hit3 = curve["baseline_metrics"]["hit3"]["dev"]
    s_sel = select_s_sel(curve["points"], base_hit3)
    s_half = select_s_half(curve["points"])
    settings: dict[str, Defense | None] = {
        "base": Defense(LAPLACE, math.inf, truncate=False),
        "sel": None if s_sel is None else defense_of_point(s_sel),
        "half": None if s_half is None else defense_of_point(s_half),
    }
    probes = probe_docs(data)
    truncated, _ = truncated_term_matrix(data, MAX_TERMS_PER_EMAIL)
    out: dict[str, Any] = {
        "S_sel": s_sel
        and {k: s_sel[k] for k in ("name", "method", "epsilon", "min_df", "summary")},
        "S_half": s_half
        and {k: s_half[k] for k in ("name", "method", "epsilon", "min_df", "summary")},
        "replay_seed": REPLAY_SEED,
        "baseline_dev_hit3": base_hit3,
        "settings": {},
        "selections": {},
        "probe_scores": {},
    }
    for label, defense in settings.items():
        if defense is None:
            out["settings"][label] = None
            continue
        seed = REPLAY_SEED
        splits = ("dev", "holdout", *SELECTION_SPLITS)
        derived, config, metrics = evaluate_defense(
            data, defense, seed, depth, 2.0, probes, truncated, splits
        )
        out["settings"][label] = {"defense": defense.name, **metrics}
        if label == "base":
            adopt_baseline_cache(data, derived)
        out["selections"][label] = {
            split: selected_sources(derived, config, split, base_set.sets[split].qids)
            for split in SELECTION_SPLITS
        }
        out["probe_scores"][label] = {
            split: probe_scores_of(
                derived, config, split, base_set.sets[split].qids, out["selections"][label][split]
            )
            for split in SELECTION_SPLITS
        }
    base_sel = out["selections"]["base"]
    for label in ("sel", "half"):
        if label not in out["selections"]:
            continue
        for split in SELECTION_SPLITS:
            chosen = out["selections"][label][split]
            changed = [q for q, s in chosen.items() if sorted(s) != sorted(base_sel[split][q])]
            pairs = sum(len(set(chosen[q]) - set(base_sel[split][q])) for q in chosen)
            out["settings"][label][f"{split}_n_questions_selection_changed"] = len(changed)
            out["settings"][label][f"{split}_n_candidates_changed"] = pairs
    h4 = base_set.sets["holdout4"]
    gold_names = {data.names[g] for g in h4.gold}
    out["G_H4"] = {
        "n_questions": len(h4.qids),
        "n_inboxes_with_questions": len(gold_names),
        "wide_interval_below_1000_questions": len(h4.qids) < 1000,
    }
    reference = p1_candidate_sources(h3_run)
    out["G_REP_selection"] = {
        "h3_run": str(h3_run),
        **agreement(out["selections"]["base"]["holdout3"], reference),
    }
    write_json(out_dir / SELECTION_FILE, out)
    return out
