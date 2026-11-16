"""データディレクトリの構成（中継点・質問者・操作端末で共通）．

    <data_dir>/<dataset>/
      benchmark/questions.jsonl      質問（atrium.benchmarks の書式）
      corpus/<source>/chunk/*.jsonl  断片の本文（medrag のみ）
      corpus/<source>/emb/*.f16.npy  断片の埋め込み（medrag のみ）
      shards/<shard_id>/             専門家へ配るシャード（atrium.store の構成．medrag は corpus への symlink）
      manifest.json                  シャードの一覧
      queries/<encoder>.npy          全質問のクエリ埋め込み（行は query_ids.json の順）
      queries/query_ids.json
      ce_table/<split>.jsonl         中央の再ランクの cross-encoder の得点の表（retrieval.ce_scores=table）
      ce_table/<split>_owner.jsonl   P2P の候補の文脈の cross-encoder の得点の表（owner_answer・retrieval.ce_scores=table）
      queries/holdout/               holdout（d0009 A3）の質問のクエリ埋め込みと query_ids.json（既存の queries/ は変えない）
      queries/holdout2/              holdout2（d0009 B3）の同じもの
      queries/holdout_q/             holdout と holdout2 の連結（d0009 B3）の同じもの
      queries/holdout3/              holdout3（d0009 B3_inbox_context_live）の同じもの
      labels/labels.json             質問 ID → 関連ありのデータ源
      labels/split.json              ルーター学習の train / val / test の質問 ID
      router/                        学習済みルーター（atrium.routing.ragroute）
      qrels/BEIR-QRELS-RM.txt        FeB4RAG の結果統合用ラベル（merge=qrels_oracle で使う）

質問者へは shards/ と corpus/ 以外を，操作端末へは benchmark/ と labels/ を配る．
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def safe_name(encoder: str) -> str:
    """検索器名をファイル名に使える形にする（"ncbi/MedCPT-Query-Encoder" → "ncbi__MedCPT-Query-Encoder"）．"""
    return encoder.replace("/", "__")


@dataclass(frozen=True)
class DatasetPaths:
    """データセット 1 個分のパス．"""

    root: Path

    @property
    def questions(self) -> Path:
        """質問ファイル．"""
        return self.root / "benchmark" / "questions.jsonl"

    def corpus(self, source: str) -> Path:
        """データ源のコーパスのディレクトリ．"""
        return self.root / "corpus" / source

    @property
    def shards(self) -> Path:
        """シャードのディレクトリの親．"""
        return self.root / "shards"

    @property
    def manifest(self) -> Path:
        """manifest.json．"""
        return self.root / "manifest.json"

    @property
    def queries(self) -> Path:
        """クエリ埋め込みのディレクトリ．"""
        return self.root / "queries"

    def query_embeddings(self, encoder: str) -> Path:
        """検索器ごとのクエリ埋め込み．"""
        return self.queries / f"{safe_name(encoder)}.npy"

    @property
    def query_ids(self) -> Path:
        """クエリ埋め込みの行と質問 ID の対応．"""
        return self.queries / "query_ids.json"

    @property
    def holdout_queries(self) -> Path:
        """holdout（d0009 A3）のクエリ埋め込みのディレクトリ（既存の queries/ とは別）．"""
        return self.queries / "holdout"

    def holdout_query_embeddings(self, encoder: str) -> Path:
        """holdout の検索器ごとのクエリ埋め込み．"""
        return self.holdout_queries / f"{safe_name(encoder)}.npy"

    @property
    def holdout_query_ids(self) -> Path:
        """holdout のクエリ埋め込みの行と質問 ID の対応．"""
        return self.holdout_queries / "query_ids.json"

    def split_queries(self, split: str) -> Path:
        """追加の質問集合（holdout・holdout2・holdout_q・holdout3）のクエリ埋め込みのディレクトリ．"""
        return self.queries / split

    def split_query_embeddings(self, split: str, encoder: str) -> Path:
        """追加の質問集合の検索器ごとのクエリ埋め込み．"""
        return self.split_queries(split) / f"{safe_name(encoder)}.npy"

    def split_query_ids(self, split: str) -> Path:
        """追加の質問集合のクエリ埋め込みの行と質問 ID の対応．"""
        return self.split_queries(split) / "query_ids.json"

    def ce_table(self, split: str) -> Path:
        """分割ごとの cross-encoder の得点の表（retrieval.ce_scores=table．`atrium ce-table` が書く．d0009 A3）．"""
        return self.root / "ce_table" / f"{split}.jsonl"

    def ce_table_owner(self, split: str) -> Path:
        """分割ごとの，P2P の候補の文脈の cross-encoder の得点の表（owner_answer で retrieval.ce_scores=table．d0009 A6）．"""
        return self.root / "ce_table" / f"{split}_owner.jsonl"

    @property
    def labels(self) -> Path:
        """関連ラベル．"""
        return self.root / "labels" / "labels.json"

    @property
    def split(self) -> Path:
        """ルーター学習の分割．"""
        return self.root / "labels" / "split.json"

    @property
    def router(self) -> Path:
        """学習済みルーターのディレクトリ．"""
        return self.root / "router"

    @property
    def rm_qrels(self) -> Path:
        """FeB4RAG の結果統合用ラベル．"""
        return self.root / "qrels" / "BEIR-QRELS-RM.txt"


def dataset_paths(data_dir: Path, dataset: str) -> DatasetPaths:
    """データセットのパスを返す．"""
    return DatasetPaths(data_dir / dataset)
