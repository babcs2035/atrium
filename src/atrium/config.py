"""config.yaml の型定義と読み込み．

全ての処理は `load_config()` が返す `AtriumConfig` だけを参照し，設定値を個別に環境変数などで
上書きしない（実験条件を config.yaml の差分だけで追跡できるようにするため）．
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DatasetName = Literal["medrag", "feb4rag", "enronqa"]
# oracle〜multi_centroid は p0004 で追加（RQ-A．atrium.routing.advert）
RoutingName = Literal[
    "ragroute",
    "all",
    "random",
    "none",
    "oracle",
    "flood_score",
    "card_sim",
    "term_sketch",
    "centroid_sim",
    "multi_centroid",
    "centroid_probe",
    "device_probe",
    "term_probe",
    "hybrid_probe",
    # p0007 A4：1 段目は hybrid_probe と同じ要約の上位 D 台．probe の得点は，密ベクトルと本文の BM25（全体で共有した IDF）の標準化の和（atrium.routing.summary）
    "bm25_probe",
    # p0007 I4：質問者が全メールの 1 つの索引を持ち，ノードに問い合わせずに上位 k 通を取る（中央集約．atrium.routing.central）
    "central_local",
]
# snippet_return_small（B3）と delegate_gpu（B4）は p0004 で追加（RQ-B）．
# gold_context は p0006 の C0：検索せずに正解のメールを文脈として質問者が答える（評価専用．EnronQA のみ）
AnswerMode = Literal[
    "snippet_return",
    "local_answer",
    "retrieval_only",
    "snippet_return_small",
    "delegate_gpu",
    "gold_context",
    # p0007 I2：Router が選んだ上位 m 受信箱が，それぞれ自分の上位 k 通だけで答え，answer.aggregate で 1 つに統合する
    "owner_answer",
]
# owner_answer の回答の統合の規則（p0007 §6.2 A1）
AggregateName = Literal["max_score", "abstain", "agree", "llm_select", "cross_encoder"]
MergeName = Literal["score", "cross_encoder", "qrels_oracle"]
CeScoresName = Literal["live", "table"]
QueryEmbeddingMode = Literal["live", "cached"]
FusionName = Literal["none", "rrf"]
InboxContextName = Literal["rrf", "bm25"]
# 中央（routing=central_local）の文脈の選び方（d0010 E3）．default：従来（fusion に従う）／bm25：全体の BM25 の上位 k 通
CentralContextName = Literal["default", "bm25"]
Precision = Literal["fp32", "fp16_autocast"]

DEFAULT_CONFIG_PATH = Path("config.yaml")


class _Strict(BaseModel):
    """未知のキーを誤記として拒否する基底クラス．"""

    model_config = ConfigDict(extra="forbid", frozen=True)


# 実機の churn（EQ7b）で使える方式．見えているデータ源の中から選ぶ公開情報の方式と flood_score
CHURN_ROUTINGS = frozenset(
    {"card_sim", "term_sketch", "centroid_sim", "multi_centroid", "flood_score", "oracle"}
)


class ChurnConfig(_Strict):
    """実機の専門家の参加・離脱の再生（p0004 EQ7b）．省略すると離脱は起こさず，質問者も 1 台の失敗で問を失敗にする（従来どおり）．

    質問を 1 問ずつ順に処理し，1 問 = 1 刻みとして，専門家ごとの稼働状態を 2 状態のマルコフ連鎖（atrium.churn_eval と同じ）で
    動かす．離脱中のノードは `/v1/admin/availability` で応答を拒否する（プロセスは生きている）．
    質問者のメンバー表は refresh_steps 刻みごとにだけ更新する．
    """

    availability: float = Field(gt=0, le=1)
    refresh_steps: int = Field(default=1, ge=1)
    # 時刻表の種の番号（atrium.churn_eval の rng と同じ [experiment.seed, schedule_seed, availability×100] で引く）
    schedule_seed: int = Field(default=0, ge=0)
    # 稼働中の平均の長さ（刻み）．atrium.churn_eval.MEAN_UP_STEPS と同じ
    mean_up_steps: int = Field(default=200, ge=2)


class PeerHealthConfig(_Strict):
    """質問者の生存確認（d0009 B1．failure-run だけが使う）．止まったと判定したノードを問い合わせ先から外し，生存が戻れば戻す．

    ノードごとに interval_s ごとに `/v1/alive` を確かめ（1 回の打ち切りは timeout_s），連続 fail_threshold 回の失敗で外し，
    連続 recover_threshold 回の成功で戻す．
    """

    interval_s: float = Field(default=1.0, gt=0)
    timeout_s: float = Field(default=2.0, gt=0)
    fail_threshold: int = Field(default=1, ge=1)
    recover_threshold: int = Field(default=1, ge=1)


class ExperimentConfig(_Strict):
    """実験の種類と条件．"""

    kind: Literal["e0_measure", "e1_routing"]
    dataset: DatasetName
    routing: RoutingName
    answer_mode: AnswerMode
    question_limit: int | None = None
    # 流す質問の分割（p0007 A1）．test：questions.jsonl（従来）／dev：dev_questions.jsonl（設定の選択用．EnronQA のみ）／
    # holdout：holdout_questions.jsonl（test の並べ替えの 21〜40 番目．判定専用．EnronQA のみ．d0009 A3）／
    # holdout2：holdout2_questions.jsonl（同じ並べ替えの 41〜60 番目．判定専用．EnronQA のみ．d0009 B3）／
    # holdout_q：holdout と holdout2 の連結（1 つの実行で両方を流す．d0009 B3）／
    # holdout3：holdout3_questions.jsonl（同じ並べ替えの 61〜80 番目．判定専用．EnronQA のみ．d0009 B3_inbox_context_live）／
    # holdout4：holdout4_questions.jsonl（同じ並べ替えの 81〜100 番目．判定専用．EnronQA のみ．d0010 A2・F1）／
    # holdout5：holdout5_questions.jsonl（同じ並べ替えの 101〜120 番目．判定専用．EnronQA のみ．Iteration 74）／
    # dup_evidence：dup_evidence_questions.jsonl（除外した，根拠のメールが別の受信箱にもある test の問から受信箱ごとに最大 20 問．EnronQA のみ．d0010 C1）．
    # question_limit は選んだ分割の中で各問題集（EnronQA は受信箱）の先頭からの数
    # train：train_questions.jsonl（攻撃者が流す質問．d0010 A3．クエリ埋め込みは既存の queries/ にある．EnronQA のみ）
    question_split: Literal[
        "test",
        "dev",
        "train",
        "holdout",
        "holdout2",
        "holdout_q",
        "holdout3",
        "holdout4",
        "holdout5",
        "dup_evidence",
    ] = "test"
    # 流す質問を，この JSON（質問 ID の配列．データセットのディレクトリからの相対パス）にある質問だけにする（d0010 A3 の G0 の 200 問）．
    # null は絞らない（従来）
    question_ids_path: str | None = None
    parallel: int = Field(default=4, ge=1)
    seed: int = 12
    # 質問者の HTTP 接続の持ち方（Iteration 5）．shared：全ノードで 1 つの池（上限 512．従来の挙動）／
    # shared_unlimited：1 つの池のまま上限なし／per_node：ノードの origin ごとに別の池
    http_pool: Literal["shared", "shared_unlimited", "per_node"] = "shared"
    # 同じ質問者のデバイスの上で問を分けて同時に流すプロセスの数（Iteration 8．atrium.requester_procs）．
    # parallel は全プロセスの合計の同時の問の数で，各プロセスへほぼ均等に割る．1 は従来どおり 1 プロセス
    requester_procs: int = Field(default=1, ge=1)
    # 専門家ノード 1 台を動かすプロセス（uvicorn のサーバー）の数（Iteration 10．atrium.node）．2 以上では各プロセスが
    # シャードを読み込み，SO_REUSEPORT で同じポートを開く（メモリはシャードの W 倍）．1 は従来どおり 1 プロセス
    node_workers: int = Field(default=1, ge=1)
    # ホストをまたぐ HTTP（質問者 → ノード，ノード → 委託先の /v1/generate，質問者 → GPU のノードの /v1/generate）の通信路（d0010 F2）．
    # plain：HTTP（従来）／tls：HTTPS（私設の CA の署名．サーバの認証だけ．ノードは TLS だけで待ち受ける）．同じホストの Ollama は変えない．
    # tls_token：tls に加え，全ての要求に要求ごとの HMAC-SHA256 の署名（RFC 9421 の形．本文の SHA-256 を含む）を付け，ノードが検証する（d0010 F2．atrium.request_auth）．
    # 各ノードは deploy が配る config.yaml から読むので，変えたら deploy し直す
    transport: Literal["plain", "tls", "tls_token"] = "plain"
    # probe の本文の作り方（Iteration 11）．per_request：ノードごとに ProbeRequest → model_dump → httpx の json= で作る（従来の挙動）／
    # pre_encoded：問ごと（検索器ごと）に埋め込みの JSON を 1 回だけ作り，ノードごとに shard_ids だけを差し替えた bytes を送る．
    # ノードが受け取る本文はバイト単位で同じ
    probe_body: Literal["per_request", "pre_encoded"] = "per_request"
    # sniffio の import の扱い（Iteration 12）．search：今の挙動（httpcore 1.0.9 が要求のたびに import sniffio を試み，無ければ sys.path を探す）／
    # blocked：sniffio が入っていないときだけ質問者のプロセスの始めに sys.modules["sniffio"] = None を置いて探索を省く（httpcore は同じ ImportError の枝で asyncio とみなす）
    sniffio_lookup: Literal["search", "blocked"] = "search"
    # httpcore の接続の池の割り当て（Iteration 13）．stock：今の挙動／lean：質問者のプロセスの始めに httpcore 1.0.9 の
    # AsyncConnectionPool._assign_requests_to_connections の掃除を 1 回の走査にし，待機中の接続の生存の確かめを生のソケットへ直接問う（挙動は同じ．版が違えば止まる）
    pool_assign: Literal["stock", "lean"] = "stock"
    # /v1/retrieve の本文の作り方（Iteration 14）．per_request：シャードごとに RetrieveRequest → model_dump → httpx の json= で作る（従来）／
    # pre_encoded：問ごと（検索器ごと）の埋め込みの JSON を 1 回だけ作り（probe_body: pre_encoded なら probe と共有），faiss のシャードの本文を
    # bytes の連結で作って送る．ノードが受け取る本文はバイト単位で同じ
    retrieve_body: Literal["per_request", "pre_encoded"] = "per_request"
    # EQ7b．指定すると質問を 1 問ずつ順に流し，離脱したノードがあっても返事のあった分で続ける
    churn: ChurnConfig | None = None
    # p0007 D（準集権）．routing=central_local の生成の置き場所．requester：質問者の LLM で答える（従来．中央）／
    # gpu_nodes：質問者の索引の上位 k 通と質問を，GPU の専門家（placement.delegate_of の委託先）の /v1/generate へラウンドロビンで 1 台に送って答えさせる
    central_generation: Literal["requester", "gpu_nodes"] = "requester"
    # d0009 B1．指定すると failure-run の質問者が生存確認で止まったノードを問い合わせ先（visible_urls）から外す．null は従来どおり（全ノードを常に問い合わせ先とする）
    peer_health: PeerHealthConfig | None = None
    # d0010 F1（Iteration 51）．質問者へ渡す文書の閲覧権限による絞り込み．none：絞らない（従来．要求の本文は従来とバイト単位で同じ）／
    # sender_recipient：メールの Sender・Recipients のアドレスを閲覧権限とみなし，質問者の権限（acl_roles_path の viewer_inbox・viewer_addresses）で
    # ノードが probe・取得・生成の前に文書を絞る（ルーティングの信号には使わない）
    acl_filter: Literal["none", "sender_recipient"] = "none"
    # acl_filter=sender_recipient の質問者の表（データセットのディレクトリからの相対パス．{"<質問 ID>": {"viewer_inbox", "viewer_addresses"}}）．
    # 表にある質問だけを流す
    acl_roles_path: str | None = None

    @property
    def uses_tls(self) -> bool:
        """ホストをまたぐ HTTP を TLS にするか（tls と tls_token．TLS の判定はここだけで行う）．"""
        return self.transport != "plain"

    @property
    def uses_request_token(self) -> bool:
        """要求ごとの署名付きトークンを付けて検証するか（tls_token だけ）．"""
        return self.transport == "tls_token"

    @model_validator(mode="after")
    def _check_acl_filter(self) -> ExperimentConfig:
        """acl_filter は EnronQA のノードが持つメールの権限で絞るので，EnronQA の churn なし・本文を作り直さない経路でだけ使い，質問者の表が要る．"""
        if self.acl_filter == "none":
            if self.acl_roles_path is not None:
                raise ValueError("experiment.acl_roles_path requires experiment.acl_filter != none")
            return self
        if self.dataset != "enronqa" or self.churn is not None:
            raise ValueError("experiment.acl_filter requires dataset=enronqa and no churn")
        if self.answer_mode != "owner_answer" or self.routing != "bm25_probe":
            raise ValueError(
                "experiment.acl_filter requires routing=bm25_probe and answer_mode=owner_answer"
            )
        if self.acl_roles_path is None:
            raise ValueError("experiment.acl_filter requires experiment.acl_roles_path")
        if self.probe_body != "per_request" or self.retrieve_body != "per_request":
            raise ValueError(
                "experiment.acl_filter requires probe_body and retrieve_body = per_request"
            )
        return self

    @model_validator(mode="after")
    def _check_peer_health(self) -> ExperimentConfig:
        """peer_health は churn と同じメンバー表（visible_urls）を書き換えるので，churn とは併用できない．"""
        if self.peer_health is not None and self.churn is not None:
            raise ValueError("experiment.peer_health cannot be combined with experiment.churn")
        return self

    @model_validator(mode="after")
    def _check_requester_procs(self) -> ExperimentConfig:
        """各プロセスが 1 問以上を同時に持てるよう parallel ≥ requester_procs とし，churn（1 問ずつ順に流す）は
        質問者・ノードとも 1 プロセスのときだけ使える．"""
        if self.parallel < self.requester_procs:
            raise ValueError("experiment.parallel must be >= experiment.requester_procs")
        if self.churn is not None and self.requester_procs != 1:
            raise ValueError("experiment.churn requires experiment.requester_procs = 1")
        # 離脱の状態（/v1/admin/availability）はプロセスごとに持つので，複数のプロセスのノードでは全体を切り替えられない
        if self.churn is not None and self.node_workers != 1:
            raise ValueError("experiment.churn requires experiment.node_workers = 1")
        return self

    @model_validator(mode="after")
    def _check_question_split(self) -> ExperimentConfig:
        """dev・holdout の質問は EnronQA だけが持つ．churn は test の全問を再生するので併用できない．"""
        if self.question_split != "test" and (self.dataset != "enronqa" or self.churn is not None):
            raise ValueError(
                f"experiment.question_split={self.question_split} requires dataset=enronqa and no churn"
            )
        return self

    @model_validator(mode="after")
    def _check_gold_context(self) -> ExperimentConfig:
        """gold_context は正解のメールの本文を質問者が持つ評価専用の条件で，EnronQA の churn なしの実行でだけ使える．"""
        if self.answer_mode != "gold_context":
            return self
        if self.dataset != "enronqa" or self.churn is not None:
            raise ValueError("answer_mode=gold_context requires dataset=enronqa and no churn")
        return self

    @model_validator(mode="after")
    def _check_p0007_conditions(self) -> ExperimentConfig:
        """owner_answer は自由記述の回答を統合するので EnronQA だけで使える．central_local は質問者の 1 つの索引から
        取った断片を質問者の LLM で答える（B1 相当）EnronQA の条件で，索引をプロセスごとに持たないよう質問者は 1 プロセスに限る．"""
        if self.answer_mode == "owner_answer" and self.dataset != "enronqa":
            raise ValueError("answer_mode=owner_answer requires dataset=enronqa")
        if self.routing == "central_local":
            if self.dataset != "enronqa" or self.answer_mode != "snippet_return":
                raise ValueError(
                    "routing=central_local requires dataset=enronqa and answer_mode=snippet_return"
                )
            if self.requester_procs != 1 or self.churn is not None:
                raise ValueError(
                    "routing=central_local requires experiment.requester_procs = 1 and no churn"
                )
        elif self.central_generation != "requester":
            raise ValueError("experiment.central_generation requires routing=central_local")
        return self

    @model_validator(mode="after")
    def _check_churn_conditions(self) -> ExperimentConfig:
        """churn は EnronQA の検索だけの実験で，質問を 1 問ずつ流すときにだけ使える（1 問 = 1 刻みを保つため）．"""
        if self.churn is None:
            return self
        if self.dataset != "enronqa" or self.answer_mode != "retrieval_only" or self.parallel != 1:
            raise ValueError(
                "experiment.churn requires dataset=enronqa, answer_mode=retrieval_only and parallel=1"
            )
        # 見えているデータ源の中から選べる方式だけ（ragroute・random は全データ源の並びを前提にする）
        if self.routing not in CHURN_ROUTINGS:
            raise ValueError(f"experiment.churn supports routing in {sorted(CHURN_ROUTINGS)}")
        return self


class RetrievalConfig(_Strict):
    """検索と統合の条件．"""

    k_ret: int = Field(default=50, ge=1)
    k_rerank: int = Field(default=15, ge=1)
    merge: MergeName = "score"
    query_embedding: dict[DatasetName, QueryEmbeddingMode]
    # p0007 A2・I3：受信箱（シャード）の中の検索．none：密ベクトルの内積の上位 k 通（従来）／rrf：BM25 と密ベクトルの RRF（k = 60）の上位 k 通．
    # routing=central_local では全体の BM25 と密ベクトルの RRF（中央にも同じ改良を入れる）．EnronQA の faiss のシャードだけで使える
    fusion: FusionName = "none"
    # rrf で順位を付ける，密ベクトル・BM25 それぞれの上位の件数
    fusion_depth: int = Field(default=50, ge=1)
    # merge=cross_encoder の得点の出どころ（d0009 A3）．live：質問者の cross-encoder がその場で採点する（従来）／
    # table：事前に計算した表（<data_dir>/enronqa/ce_table/<split>.jsonl．`atrium ce-table`）を引く（質問者に GPU が無いとき）
    ce_scores: CeScoresName = "live"
    # ノードが候補の受信箱の中で生成へ渡す文脈 k 通の選び方（d0009 B3_inbox_context_live）．rrf：RRF の上位 k 通を内積の降順に並べる（従来）／
    # bm25：受信箱の BM25 の上位 k 通を BM25 の降順に並べる（score は内積のまま．同点は行の番号の小さい方）．bm25 は BM25 の索引が要るので fusion=rrf のときだけ使える
    inbox_context: InboxContextName = "rrf"
    # 中央（routing=central_local）の文脈の選び方（d0010 E3）．default：従来どおり（fusion=rrf なら RRF，none なら密ベクトル）／
    # bm25：全メールの BM25 の上位 k 通を BM25 の降順に並べる（score は内積のまま．同点は行の番号の小さい方）．
    # bm25 は BM25 の索引が要るので fusion=rrf・merge=score のときだけ使える．routing との組は AtriumConfig で検査する
    central_context: CentralContextName = "default"

    @model_validator(mode="after")
    def _check_inbox_context(self) -> RetrievalConfig:
        """inbox_context=bm25 は fusion=rrf が作る BM25 の索引を使うので，fusion が rrf でなければ拒否する．"""
        if self.inbox_context == "bm25" and self.fusion != "rrf":
            raise ValueError("retrieval.inbox_context=bm25 requires retrieval.fusion=rrf")
        if self.central_context == "bm25" and (self.fusion != "rrf" or self.merge != "score"):
            raise ValueError(
                "retrieval.central_context=bm25 requires retrieval.fusion=rrf and retrieval.merge=score"
            )
        return self


class RoutingConfig(_Strict):
    """ルーティング方式ごとのパラメータ．"""

    random_k: dict[DatasetName, int]
    ragroute_threshold: float = 0.5
    # 公開情報を使う方式と flood_score が問い合わせるデータ源の数（p0004．dev で選ぶ）
    top_m: dict[DatasetName, int] = Field(default_factory=dict)
    # centroid_probe が probe を送る候補の数 K（multi_centroid の上位 K 個．dev で事前登録の規則で選ぶ）
    probe_k: dict[DatasetName, int] = Field(default_factory=dict)
    # device_probe が probe を送るデバイスの数 D（multi_centroid の得点をデバイスごとに最大値でまとめた上位 D 台．
    # Iteration 7 の事前登録の規則で選ぶ）
    probe_d: dict[DatasetName, int] = Field(default_factory=dict)
    # term_probe・hybrid_probe（p0006 P4）が probe を送るデバイスの数 D．P2 の dev の規則で選んだ値
    term_probe_d: dict[DatasetName, int] = Field(default_factory=dict)
    hybrid_probe_d: dict[DatasetName, int] = Field(default_factory=dict)
    # hybrid_probe の併用の重み（本文の重心側．P2 の格子で最良の 0.5）
    summary_weight: float = Field(default=0.5, gt=0)
    # bm25_probe（p0007 A4）が probe を送るデバイスの数 D．A3 の事前登録の規則で dev から選んだ値（要約は hybrid_probe と同じ）
    bm25_probe_d: dict[DatasetName, int] = Field(default_factory=dict)
    # bm25_probe の probe の得点 z(密ベクトル) + w × z(BM25) の BM25 側の重み w（A3 の事前登録の wb = 2）
    bm25_weight: float = Field(default=2.0, gt=0)
    # bm25_probe の probe の 2 段目で受信箱を並べる得点の作り方（d0009 B3．Iteration 24）．fused_max：受信箱ごとの最大の
    # z(max dense) + bm25_weight × z(max bm25)（従来）／vote：node が返す受信箱の上位 owner_score_k 通の得点を，1 問の中で答えた全受信箱で
    # まとめて標準化し，owner_score_agg（sum・expsum）で受信箱の得点にして，z(agg dense) + bm25_weight × z(agg bm25)／
    # learned：owner_ranker_path の重み（dev で学習したロジスティック回帰．7 個の特徴量．atrium.owner_score）／
    # size_debiased（Iteration 68）：fused_max から受信箱の大きさ log(通数) の項を引く（atrium.owner_size_debias．probe の応答に受信箱の通数を載せる）
    owner_score: Literal["fused_max", "vote", "learned", "size_debiased"] = "fused_max"
    # size_debiased の補正の族（lin：f − β·z(log n)，resid：問ごとの回帰の傾きの分を γ 倍して引く）と重み（β か γ．0 は fused_max と同じ）
    owner_size_family: Literal["lin", "resid"] = "lin"
    owner_size_weight: float = Field(default=0.0, ge=0)
    owner_score_agg: Literal["sum", "expsum"] = "sum"
    owner_score_k: int = Field(default=1, ge=1)
    # learned の重みの JSON．`<data_dir>/enronqa/summary/` の下のファイル名（deploy が summary ごと質問者へ配る）
    owner_ranker_path: str | None = None


class LlmConfig(_Strict):
    """Ollama で動かす LLM の設定．"""

    ollama_version: str
    requester_model: str
    expert_model: str
    # GPU を持つ専門家（p0004 の wafl500〜509）が宿る型で使う LLM．省略すると expert_model と同じ
    expert_model_gpu: str | None = None
    num_predict: int = 2048
    num_ctx: int = 16384
    think: bool = False
    # 0 で貪欲な復号にする（同じ入力に同じ回答を返し，方式間を対応ありの検定で比べられるようにする）
    temperature: float = 0.0
    # 質問者の Ollama が同時に処理する要求の数（OLLAMA_NUM_PARALLEL）．8B と文脈長 16384 では，
    # 2 件分の KV キャッシュまでが 12 GB の GPU に収まる
    requester_num_parallel: int = Field(default=2, ge=1)
    timeout_s: float = 600.0
    # EnronQA の回答のプロンプトの user の文面（Iteration 27）．fill_in：原論文の穴埋めの書式（既定．従来の挙動）／
    # direct：理由を述べてから "Answer:" の行に 1 文で答えさせる直接の指示（Gemma 4 が穴埋めの書式で書き写しを続けたため）
    answer_prompt_format: Literal["fill_in", "direct"] = "fill_in"


class LocalAnswerConfig(_Strict):
    """宿る型（local_answer）の設定．"""

    k_context: int = Field(default=15, ge=1)
    aggregate: Literal["vote"] = "vote"
    # 1 台の専門家への回答の要求の打ち切り時間（秒）．専門家の Ollama は要求を順番に処理するので，
    # 質問者が並列に送ると待ち時間が積み重なる（生成 1 回の上限 llm.timeout_s とは別に持つ）
    timeout_s: float = 1800.0


class AnswerConfig(_Strict):
    """answer_mode=owner_answer（p0007 I2）の設定．他の answer_mode では使われない（既定のままで従来の挙動）．"""

    # 候補にする受信箱の数 m．Router がこの数だけ選ぶ（routing.top_m の代わりに使う．選ぶ数を持たない oracle・all などは従来どおり）
    owner_m: int = Field(default=2, ge=1)
    # 候補の回答の統合の規則．max_score：検索の最高得点の候補／abstain：UNKNOWN を許し，UNKNOWN でない回答のうち得点最高
    # （全て UNKNOWN なら max_score）／agree：正規化した文字列の一致の票数（同票は得点）／llm_select：質問者の LLM が 1 つを選ぶ／
    # cross_encoder（p0007 F-6．オフラインの R3′）：各候補が文脈にした上位 5 通を質問者へ返し，質問者の bge-reranker-v2-m3 で
    # 質問との関連度を測って最大の候補の回答を採る（通常のプロンプト．同点は候補の並びの先の方．候補の文書 15 通が質問者へ渡る）
    aggregate: AggregateName = "max_score"
    # p0007 A5：全候補の回答（"Answer:" の後ろだけ．commit の前に sanitize_results.py で整形する）と，候補ごとの選び方の特徴量
    # （密ベクトルの最高得点・probe の得点・受信箱の中の BM25 と RRF の最大・生成の対数確率の平均・文脈の文書 ID）を
    # results の owner_answer.candidates に残す．false（既定）は従来どおり採った 1 つの回答だけを残す
    save_candidates: bool = False


class GgufModel(_Strict):
    """llama-bench で測る GGUF ファイル．"""

    name: str
    repo: str
    file: str


class E0Config(_Strict):
    """E0（実機の性能実測）の設定．"""

    hosts: list[str]
    iperf_pairs: list[tuple[str, str]]
    gguf_models: list[GgufModel]
    faiss_vectors: list[int]
    faiss_queries: int = 20


class DeviceConfig(_Strict):
    """実験で使うデバイス 1 台．役割は，このデバイスを置いたリスト（requester / experts / gpu_workers）で決まる．"""

    host: str
    # 省略時は cluster.ssh_user
    ssh_user: str | None = None


class ClusterConfig(_Strict):
    """実機の構成．各ノードは制御点（control）から SSH で操作する．1 台のデバイスが同時に持つ役割は 1 つだけである．"""

    control: str
    ssh_user: str
    remote_dir: str
    data_dir: str
    registry_port: int
    node_port: int
    requester: DeviceConfig
    # 質問者の LLM（Ollama）を動かす GPU PC．省略すると質問者と同じホストで動かす．
    # 質問者の GPU で再ランク（bge-reranker-v2-m3）を動かすと，8B の Ollama と 12 GB の VRAM を取り合い，
    # Ollama の一部の層が CPU で動いて生成が約 4 倍遅くなった（2026-10-08 の s8）．別の GPU に分けると，
    # 同じモデル・同じ設定のまま全層を GPU に載せられる
    requester_llm: DeviceConfig | None = None
    # d0009 A1（Iteration 23）：追加の質問者．requester と合わせて N = 1 + len(extra_requesters) 台の質問者が，問を i mod N で分けて
    # 同時に流す．受信箱を持つ専門家（experts のデバイス）を置いてよい（そのデバイスは専門家と質問者を兼ねる）．既定は空で従来の 1 台
    extra_requesters: list[DeviceConfig] = Field(default_factory=list)
    experts: list[DeviceConfig] = Field(min_length=1)
    gpu_workers: list[DeviceConfig] = Field(default_factory=list)
    shard_budget_gb: float = Field(gt=0)
    # p0007 I5〜I7：専門家ノードの管理 API（参加・離脱の切り替え，メールの非表示・追加・取り出し，公開情報の作成）を有効にする．
    # true のノードは atrium-node-embed のイメージで動き（その場の埋め込みに CPU 版の torch を使う），質問者とノードの hf-cache に
    # 埋め込みモデルを配る．false（既定）は従来どおり（管理 API は experiment.churn のときの availability だけ）
    node_admin: bool = False
    # d0010 D1：専門家のデバイスの数を logical_devices 台に絞る（EnronQA の配置だけ．atrium plan が experts から等間隔に選ぶ）．
    # None（既定）は experts の全台．要約は summary_n{L}/ を読む．experts の数を超える値は今は plan が拒む
    logical_devices: int | None = Field(default=None, ge=1)
    # d0010 D1 devices_150：1 台に複数のノードを置くときのスロットへの配り方．slot_lpt（既定）は全スロットを通して文書数で釣り合わせる
    # （同点はスロットの並びの先）．host_split は k ＝ 1 と同じ配置でホストごとの受信箱を決め，ホストの中で k 個のスロットへ分ける
    slot_placement: Literal["slot_lpt", "host_split"] = "slot_lpt"

    @model_validator(mode="after")
    def _check_directories_are_absolute(self) -> ClusterConfig:
        """remote_dir・data_dir は絶対パスに限る（rsync・compose・docker の bind mount が `~` や相対パスを解決しないため）．"""
        for name in ("remote_dir", "data_dir"):
            if not getattr(self, name).startswith("/"):
                raise ValueError(
                    f"cluster.{name} must be an absolute path: {getattr(self, name)!r}"
                )
        return self

    @model_validator(mode="after")
    def _check_one_role_per_device(self) -> ClusterConfig:
        """同じホストが同時に複数の役割（または同じ役割に重複）に現れたら拒否する．

        experts と gpu_workers の両方に置くことだけは許す．GPU PC は，データ準備（gpu_workers）と
        実験（experts）で時間を分けて使い，同時には持たないため（p0004 §8.1．ユーザーの承認 U2）．
        extra_requesters（d0009 A1．backlog B83）は experts・gpu_workers との重なりも許す（受信箱を持つ PC が質問する
        ことそのものを測るため）．ただし extra_requesters の中の重複と，requester・requester_llm との重なりは拒否する．
        """
        extras = self.extra_requester_hosts()
        taken = [self.requester.host] + ([self.requester_llm.host] if self.requester_llm else [])
        extra_conflicts = sorted({h for h in extras if extras.count(h) > 1 or h in taken})
        if extra_conflicts:
            raise ValueError(
                f"extra_requesters must be distinct from each other and from requester(_llm): {extra_conflicts}"
            )
        experts = set(self.expert_hosts())
        # experts にもある GPU PC は，時間を分けて使うので gpu_workers の側では数えない
        workers_only = [h for h in self.gpu_worker_hosts() if h not in experts]
        llm = [self.requester_llm.host] if self.requester_llm is not None else []
        hosts = [self.requester.host, *llm, *self.expert_hosts(), *workers_only]
        repeated_workers = {
            h for h in self.gpu_worker_hosts() if self.gpu_worker_hosts().count(h) > 1
        }
        duplicated = sorted({h for h in hosts if hosts.count(h) > 1} | repeated_workers)
        if duplicated:
            raise ValueError(f"each device may have only one role; duplicated: {duplicated}")
        return self

    def devices(self) -> list[DeviceConfig]:
        """全デバイスを，質問者・質問者の LLM・専門家・埋め込みの分担の順に返す．"""
        llm = [self.requester_llm] if self.requester_llm is not None else []
        extras = [d for d in self.extra_requesters if d.host not in self.expert_hosts()]
        return [self.requester, *llm, *self.experts, *self.gpu_workers, *extras]

    def extra_requester_hosts(self) -> list[str]:
        """追加の質問者のホストの一覧（config.yaml の順）．"""
        return [d.host for d in self.extra_requesters]

    def requester_llm_host(self) -> str:
        """質問者の LLM（Ollama）が動くホスト（requester_llm を省略したら質問者自身）．"""
        return (self.requester_llm or self.requester).host

    def expert_hosts(self) -> list[str]:
        """専門家のホストの一覧（config.yaml の順）．"""
        return [d.host for d in self.experts]

    def gpu_worker_hosts(self) -> list[str]:
        """データ準備で埋め込みを分担する GPU PC のホストの一覧．"""
        return [d.host for d in self.gpu_workers]

    def ssh_user_of(self, device: DeviceConfig) -> str:
        """デバイスへ SSH するユーザー（個別の指定が無ければ cluster.ssh_user）．"""
        return device.ssh_user or self.ssh_user


class MedragDataConfig(_Strict):
    """MIRAGE ＋ MedRAG コーパスの取得・前処理の設定．"""

    sources: list[str]
    article_encoder: str
    query_encoder: str
    embed_batch_size: int = 128
    # MedCPT の埋め込みの計算精度（文書・クエリとも．atrium.encoders.MedcptEncoder の説明を参照）
    embed_precision: Precision = "fp16_autocast"
    medrag_commit: str
    mirage_url: str
    statpearls_url: str
    descriptions: dict[str, str]


class Feb4ragDataConfig(_Strict):
    """FeB4RAG の取得・前処理の設定．"""

    sources: list[str]
    feb4rag_commit: str
    beir_hf_repo: str
    centroid_sample: int = 2000
    centroid_sample_overrides: dict[str, int] = Field(default_factory=dict)


class EnronqaDataConfig(_Strict):
    """EnronQA（150 人の受信箱．p0004）の取得・前処理の設定．データ源は受信箱 1 個である．"""

    sources: list[str] = Field(min_length=1)
    hf_repo: str
    # 取得するリビジョンを固定して再現性を保つ
    hf_revision: str
    # メールとクエリの埋め込み（EnronQA の作成で使われた符号化器．クエリには検索用の接頭辞を付ける）
    encoder: str = "Snowflake/snowflake-arctic-embed-m-v1.5"
    embed_batch_size: int = Field(default=64, ge=1)
    # 評価に使うテスト質問の受信箱あたりの最大数（p0004 §8.7．20 問に満たない受信箱は全問）
    test_per_inbox: int = Field(default=20, ge=1)
    # 公開情報の大きさ（T・C・m）を選ぶための dev の質問と，中央の分類器（ragroute）の学習用の train の質問
    dev_per_inbox: int = Field(default=20, ge=1)
    train_per_inbox: int = Field(default=40, ge=1)
    # 他の受信箱にほぼ同じメールがある質問を主評価から除く Jaccard 類似度の閾値（p0004 §7.2 の V3）
    duplicate_jaccard: float = Field(default=0.9, gt=0, le=1)
    # 1 問の回答に使うメールの数（EnronQA の原論文と同じ 5．受信箱からの取得数と統合後の数の両方）
    k_context: int = Field(default=5, ge=1)
    # 所有者特定の評価（p0004 §8.5）で受信箱ごとに抜き出すメールの数
    owner_probe_per_inbox: int = Field(default=10, ge=1)
    # 公開情報の大きさ（dev で選ぶ．値の選び方は .claude/research/journal.md の事前登録に従う）
    card_subjects: int = Field(default=20, ge=1)
    term_sketch_size: int = Field(default=50, ge=1)
    n_centroids: int = Field(default=8, ge=1)
    # 中央の分類器（ragroute）の学習で，1 問あたりに使う関連の無い受信箱の数（150 個の全組は大きすぎるため）
    ragroute_negatives: int = Field(default=10, ge=1)
    # 自由記述の回答の採点（p0004 §8.6）．判定モデルは質問者の llama3.1:8b と別系統にして自己贔屓を避ける．
    # 参照モデルは判定モデルとの一致（Cohen の κ）を測る大きいモデル（12 GB の GPU に載る範囲）
    judge_model: str = "qwen3:8b"
    judge_reference_model: str = "qwen3:14b"
    judge_validate_n: int = Field(default=500, ge=1)
    judge_kappa_n: int = Field(default=300, ge=1)


class DataConfig(_Strict):
    """データセットごとの設定．"""

    medrag: MedragDataConfig
    feb4rag: Feb4ragDataConfig
    # p0004 で追加．既存の config.yaml がそのまま読めるよう省略できる
    enronqa: EnronqaDataConfig | None = None

    def sources_of(self, dataset: DatasetName) -> list[str]:
        """データセットのデータ源の一覧を，ルーターの one-hot と同じ順序で返す．"""
        if dataset == "medrag":
            return list(self.medrag.sources)
        if dataset == "feb4rag":
            return list(self.feb4rag.sources)
        return list(self.require_enronqa().sources)

    def require_enronqa(self) -> EnronqaDataConfig:
        """data.enronqa を返す（無ければ設定の誤りとして止める）．"""
        if self.enronqa is None:
            raise ValueError("data.enronqa is required for dataset=enronqa")
        return self.enronqa


class AtriumConfig(_Strict):
    """config.yaml 全体．"""

    experiment: ExperimentConfig
    retrieval: RetrievalConfig
    routing: RoutingConfig
    llm: LlmConfig
    local_answer: LocalAnswerConfig
    # p0007 で追加．既存の config.yaml がそのまま読めるよう省略できる
    answer: AnswerConfig = Field(default_factory=AnswerConfig)
    e0: E0Config
    cluster: ClusterConfig
    data: DataConfig

    @model_validator(mode="after")
    def _check_node_admin_workers(self) -> AtriumConfig:
        """管理 API の状態（離脱・外したメール・足したメール）はプロセスごとに持つので，node_admin は 1 プロセスのノードに限る．"""
        if self.cluster.node_admin and self.experiment.node_workers != 1:
            raise ValueError("cluster.node_admin requires experiment.node_workers = 1")
        return self

    @model_validator(mode="after")
    def _check_tls_scope(self) -> AtriumConfig:
        """transport: tls・tls_token の証明書・鍵は専門家ノードと質問者（requester）にだけ配るので，追加の質問者（cluster.extra_requesters）とは併用しない．"""
        if self.experiment.uses_tls and self.cluster.extra_requesters:
            raise ValueError(
                f"experiment.transport: {self.experiment.transport} does not support cluster.extra_requesters"
            )
        return self

    @model_validator(mode="after")
    def _check_extra_requesters(self) -> AtriumConfig:
        """複数の質問者（cluster.extra_requesters）は，各台が 1 プロセスで問を i mod N に分けて流すので，
        requester_procs・churn・central_local（質問者ごとに全メールの索引が要る）とは併用せず，各台が 1 問以上を同時に持てる parallel を要る．"""
        n_extra = len(self.cluster.extra_requesters)
        if n_extra == 0:
            return self
        exp = self.experiment
        if exp.peer_health is not None:
            raise ValueError(
                "experiment.peer_health cannot be combined with cluster.extra_requesters"
            )
        if (
            exp.requester_procs != 1
            or exp.churn is not None
            or exp.routing == "central_local"
            or exp.dataset != "enronqa"
        ):
            raise ValueError(
                "cluster.extra_requesters requires dataset=enronqa, experiment.requester_procs = 1, "
                "no churn and routing != central_local"
            )
        if exp.parallel < 1 + n_extra:
            raise ValueError("experiment.parallel must be >= the number of requesters")
        return self

    @model_validator(mode="after")
    def _check_owner_score(self) -> AtriumConfig:
        """fused_max 以外の得点は bm25_probe の probe の応答（上位 k 通の得点）を使うので routing=bm25_probe のときだけ使え，learned は重みのファイルを要る（d0009 B3）．"""
        r = self.routing
        if r.owner_score == "fused_max":
            return self
        if self.experiment.routing != "bm25_probe":
            raise ValueError(
                f"routing.owner_score={r.owner_score} requires experiment.routing=bm25_probe"
            )
        if r.owner_score == "learned" and r.owner_ranker_path is None:
            raise ValueError("routing.owner_score=learned requires routing.owner_ranker_path")
        return self

    @model_validator(mode="after")
    def _check_owner_size(self) -> AtriumConfig:
        """owner_size_family・owner_size_weight は owner_score=size_debiased のときだけ意味を持つので，既定以外の値は他の得点では拒否する（Iteration 68）．"""
        r = self.routing
        if r.owner_score != "size_debiased" and (
            r.owner_size_weight != 0.0 or r.owner_size_family != "lin"
        ):
            raise ValueError("routing.owner_size_* requires routing.owner_score=size_debiased")
        return self

    @model_validator(mode="after")
    def _check_central_context(self) -> AtriumConfig:
        """central_context=bm25 は中央の索引の検索（routing=central_local）の選び方なので，他の方式では拒否する．"""
        if (
            self.retrieval.central_context != "default"
            and self.experiment.routing != "central_local"
        ):
            raise ValueError("retrieval.central_context requires experiment.routing=central_local")
        return self

    @model_validator(mode="after")
    def _check_ce_table(self) -> AtriumConfig:
        """表から引く得点（ce_scores=table）は，中央の再ランク（central_local・merge=cross_encoder．d0009 A3）か，
        候補の文脈の採点（owner_answer・answer.aggregate=cross_encoder．d0009 A6）だけで使う．"""
        if self.retrieval.ce_scores != "table":
            return self
        central_rerank = (
            self.experiment.routing == "central_local" and self.retrieval.merge == "cross_encoder"
        )
        owner_scoring = (
            self.experiment.answer_mode == "owner_answer"
            and self.answer.aggregate == "cross_encoder"
        )
        if not (central_rerank or owner_scoring):
            raise ValueError(
                "retrieval.ce_scores=table requires routing=central_local and merge=cross_encoder, "
                "or answer_mode=owner_answer and answer.aggregate=cross_encoder"
            )
        return self

    @model_validator(mode="after")
    def _check_central_generation_model(self) -> AtriumConfig:
        """準集権（central_generation=gpu_nodes）は，中央と同じモデルで生成する比較なので，GPU の専門家のモデルが質問者のモデルと違う設定を拒否する．"""
        gpu_model = self.llm.expert_model_gpu or self.llm.expert_model
        if (
            self.experiment.central_generation == "gpu_nodes"
            and gpu_model != self.llm.requester_model
        ):
            raise ValueError(
                "experiment.central_generation=gpu_nodes requires llm.expert_model_gpu "
                "(or expert_model) to equal llm.requester_model"
            )
        return self

    @model_validator(mode="after")
    def _check_e0_hosts_are_experts(self) -> AtriumConfig:
        """E0 で測るホストと iperf の相手は，cluster.experts のデバイスでなければならない．"""
        experts = set(self.cluster.expert_hosts())
        named = [*self.e0.hosts, *(h for pair in self.e0.iperf_pairs for h in pair)]
        unknown = sorted({h for h in named if h not in experts})
        if unknown:
            raise ValueError(f"e0 hosts are not in cluster.experts: {unknown}")
        return self


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AtriumConfig:
    """config.yaml を読み込んで検証する．"""
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return AtriumConfig.model_validate(raw)
