"""データ源・シャード・配置の共有データ構造と，それを決める純粋関数．

中継点が `manifest.json`（どのシャードに何が入っているか）を作り，deploy が `placement.json`
（どのホストがどのシャードを持つか）を作る．専門家ノードと質問者はこの 2 つだけを見て動く．
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from atrium.arrays import F32Array

FP16_BYTES = 2
GIB = 1024**3
SHARD_SPEC_FILENAME = "shard.json"

ShardKind = Literal["faiss", "search_results"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChunkFile(_Model):
    """シャードを構成する断片ファイル（MedRAG の chunk/*.jsonl 1 個）．"""

    name: str
    n_docs: int


class Advert(_Model):
    """データ源が見つけてもらうために事前に公開する情報（p0004 §6.1 の RQ-A）．EnronQA のシャードだけが持つ．

    terms は受信箱の中のメールで多く使われる語と，その語を含むメールの割合（語のスケッチ）．
    centroids は k-means の中心．card_embedding は Agent Card の説明文の埋め込み．
    いずれも受信箱の持ち主が自分のデータだけから計算でき，他の受信箱の統計は使わない．
    """

    terms: list[str]
    term_weights: list[float]
    centroids: list[list[float]]
    card_embedding: list[float]


class ShardSpec(_Model):
    """1 個のシャード．専門家ノードはこの単位で索引を持つ．

    kind="faiss" は MedRAG のように埋め込みと FAISS で検索するもの，
    kind="search_results" は FeB4RAG のように配布済みの検索結果を返すもの．
    """

    shard_id: str
    source: str
    kind: ShardKind
    files: list[ChunkFile]
    n_docs: int
    dim: int
    encoder: str
    centroid: list[float]
    description: str
    advert: Advert | None = None


class Manifest(_Model):
    """データセット 1 個分のシャードの一覧．"""

    dataset: str
    sources: list[str]
    shards: list[ShardSpec]

    def shards_of(self, source: str) -> list[ShardSpec]:
        """データ源に属するシャードを返す．"""
        return [s for s in self.shards if s.source == source]


class NodeAssignment(_Model):
    """専門家ノード 1 台に割り当てたシャード．"""

    host: str
    url: str
    shard_ids: list[str]


class Placement(_Model):
    """データセット 1 個分の配置．"""

    dataset: str
    nodes: list[NodeAssignment]
    # B4（delegate_gpu．p0004）：GPU の無い専門家のホスト → 回答を委託する GPU の専門家のホスト
    delegate_of: dict[str, str] = {}

    def url_of_shard(self) -> dict[str, str]:
        """シャード ID からそのシャードを持つノードの URL を引く表を返す．"""
        return {sid: node.url for node in self.nodes for sid in node.shard_ids}

    def slot_of_url(self) -> dict[str, tuple[str, int]]:
        """ノードの URL から (ホスト, スロットの番号 j) を引く表を返す（d0010 D1 devices_60）．

        1 台に複数のノードを置くとき，同じホストのノードは nodes の中で j ＝ 0, 1, … の順に並ぶ（1 台に 1 つなら j は常に 0）．
        """
        seen: dict[str, int] = {}
        slots: dict[str, tuple[str, int]] = {}
        for node in self.nodes:
            slots[node.url] = (node.host, seen.get(node.host, 0))
            seen[node.host] = seen.get(node.host, 0) + 1
        return slots


def group_files_into_shards(
    files: Sequence[ChunkFile], dim: int, budget_bytes: float
) -> list[list[ChunkFile]]:
    """断片ファイルを名前順のまま連続した塊に分け，各塊の fp16 埋め込みが予算に収まるようにする．

    1 ファイルが単独で予算を超える場合は，そのファイルだけで 1 シャードにする（ファイルは分割しない．
    MedRAG の埋め込みはファイル単位で計算・保存するため）．
    """
    groups: list[list[ChunkFile]] = []
    current: list[ChunkFile] = []
    current_bytes = 0
    for f in files:
        size = f.n_docs * dim * FP16_BYTES
        if current and current_bytes + size > budget_bytes:
            groups.append(current)
            current, current_bytes = [], 0
        current.append(f)
        current_bytes += size
    if current:
        groups.append(current)
    return groups


def shard_id_of(source: str, index: int) -> str:
    """シャード ID を作る（例: pubmed-03）．"""
    return f"{source}-{index:02d}"


def combine_centroids(n_docs: Sequence[int], centroids: Sequence[Sequence[float]]) -> F32Array:
    """シャードの重心を文書数で重み付けして平均し，データ源全体の重心を求める．

    全文書の埋め込みの平均と一致する（重心は各シャードの文書の平均であるため）．
    """
    weights = np.array(n_docs, dtype=np.float64)
    vectors = np.array(centroids, dtype=np.float64)
    if weights.sum() <= 0:
        raise ValueError("cannot combine centroids of empty shards")
    combined: F32Array = (vectors * weights[:, None]).sum(axis=0) / weights.sum()
    return combined.astype(np.float32)


def plan_placement(
    manifest: Manifest, hosts: Sequence[str], port: int, scheme: str = "http"
) -> Placement:
    """シャードを専門家ホストへ先頭から 1 個ずつ割り当てる．ホストが足りなければ巡回して重ねる．"""
    if not hosts:
        raise ValueError("no expert hosts are configured")
    assigned: dict[str, list[str]] = {}
    for i, shard in enumerate(manifest.shards):
        host = hosts[i % len(hosts)]
        assigned.setdefault(host, []).append(shard.shard_id)
    nodes = [
        NodeAssignment(host=host, url=f"{scheme}://{host}:{port}", shard_ids=shard_ids)
        for host, shard_ids in assigned.items()
    ]
    return Placement(dataset=manifest.dataset, nodes=nodes)


def select_logical_hosts(
    hosts: Sequence[str], gpu_hosts: Sequence[str], logical_devices: int
) -> list[str]:
    """専門家のホストを logical_devices 台に絞る（d0010 D1．GPU と CPU の比と config.yaml の順を保つ）．

    GPU のホストの数は round(L × GPU の数 ÷ 全体の数)，CPU のホストの数は残り．各群の中で config の順に等間隔
    （群の i 番目 ＝ 並びの ⌊i × 群の大きさ ÷ 選ぶ数⌋ 番目）に選ぶ．GPU 1 台に CPU 2 台という委託の形を 30 台と同じに
    保つための規則である．logical_devices が全体の数を超えるときは，全ホストを返し（1 台に複数のノードを置く．
    `slots_per_host` が 1 台あたりの数を返す），全体の数の倍数でなければ拒む．
    """
    if logical_devices > len(hosts):
        slots_per_host(len(hosts), logical_devices)
        return list(hosts)
    gpus = [h for h in hosts if h in set(gpu_hosts)]
    cpus = [h for h in hosts if h not in set(gpu_hosts)]
    n_gpu = int(logical_devices * len(gpus) / len(hosts) + 0.5)
    n_cpu = logical_devices - n_gpu

    def evenly(group: Sequence[str], k: int) -> list[str]:
        return [group[i * len(group) // k] for i in range(k)] if k > 0 else []

    chosen = set(evenly(gpus, n_gpu)) | set(evenly(cpus, n_cpu))
    return [h for h in hosts if h in chosen]


def slots_per_host(n_hosts: int, logical_devices: int | None) -> int:
    """1 台のホストに置くノードのプロセスの数 k（d0010 D1）．logical_devices が全体の数以下（または None）なら 1．

    全体の数を超えるときは，どのホストにも同じ数を置くため全体の数の倍数（60 台なら k ＝ 2）を求め，そうでなければ拒む．
    """
    if logical_devices is None or logical_devices <= n_hosts:
        return 1
    if logical_devices % n_hosts != 0:
        raise ValueError(
            f"cluster.logical_devices={logical_devices} exceeds the {n_hosts} expert hosts "
            "and is not a multiple of it (every host runs the same number of nodes)"
        )
    return logical_devices // n_hosts


def plan_placement_balanced(
    manifest: Manifest,
    hosts: Sequence[str],
    port: int,
    seed: int,
    gpu_hosts: Sequence[str],
    scheme: str = "http",
    slots: int = 1,
    slot_placement: Literal["slot_lpt", "host_split"] = "slot_lpt",
) -> Placement:
    """シャードを全ホストに同じ数ずつ，文書数がおおよそ均等になるよう配る（EnronQA の 150 受信箱．p0004 §8.1）．

    種で並べ替えたシャードを，文書数の多い順に，割り当て数が上限（シャード数 ÷ スロット数の切り上げ）に
    達していないスロットのうち文書数の合計が最小のものへ割り当てる（LPT）．種で並べ替えるので，
    GPU のホストに置かれる受信箱は無作為になる．
    GPU の無いホストは，config.yaml の順に GPU のホストへ同じ数ずつ対応づける（B4 の委託先）．
    slots（d0010 D1 devices_60）：1 台のホストに置くノードのプロセスの数 k．スロットは「ホスト 1 の j ＝ 0, 1, …，ホスト 2 の
    j ＝ 0, 1, …」の順に並べ，j 番目の URL のポートは port + j．slots ＝ 1 なら従来と同じ配置になる．
    slot_placement（d0010 D1 devices_150）：slot_lpt は上の規則（既定）．host_split は，まず slots ＝ 1 の配置でホストごとの
    受信箱を決め（ホストごとの受信箱・文書数・委託の群が台数に依らない），各ホストの受信箱をそのホストの slots 個のスロットへ
    文書数の多い順に LPT で配る（同点は j の小さい方）．slots ＝ 1 では slot_lpt と同じ配置になる．
    """
    if not hosts:
        raise ValueError("no expert hosts are configured")
    if slots < 1:
        raise ValueError(f"slots must be at least 1 (got {slots})")
    if slot_placement == "host_split" and slots > 1:
        return _split_hosts_into_slots(
            plan_placement_balanced(manifest, hosts, port, seed, gpu_hosts, scheme, 1),
            manifest,
            port,
            scheme,
            slots,
        )
    slot_list = [(h, j) for h in hosts for j in range(slots)]
    rng = np.random.default_rng(seed)
    shuffled = [manifest.shards[int(i)] for i in rng.permutation(len(manifest.shards))]
    ordered = sorted(shuffled, key=lambda s: -s.n_docs)
    cap = -(-len(ordered) // len(slot_list))
    base, n_cap_slots = divmod(len(ordered), len(slot_list))
    assigned: dict[tuple[str, int], list[str]] = {s: [] for s in slot_list}
    load = dict.fromkeys(slot_list, 0)

    def has_room(slot: tuple[str, int]) -> bool:
        """スロットがもう 1 つ受け取れるか．

        slots ＝ 1 は従来どおり上限 cap だけで決める（過去の配置を変えない）．slots ≥ 2 は，上限に届くスロットを割り切れない余りの数
        （150 ÷ 60 なら 30 スロットが 3 つ，残りが 2 つ）までにして，受信箱が 1 つだけのスロットができるのを防ぐ（LPT が上限に早く
        届いたスロットを作り，残りに余りが偏るため）．
        """
        n = len(assigned[slot])
        if slots == 1 or n_cap_slots == 0:
            return n < cap
        at_cap = sum(len(a) == cap for a in assigned.values())
        return n < base or (n == base and at_cap < n_cap_slots)

    for shard in ordered:
        slot = min(
            (s for s in slot_list if has_room(s)), key=lambda s: (load[s], slot_list.index(s))
        )
        assigned[slot].append(shard.shard_id)
        load[slot] += shard.n_docs
    gpus = [h for h in hosts if h in set(gpu_hosts)]
    cpus = [h for h in hosts if h not in set(gpu_hosts)]
    delegate_of: dict[str, str] = {}
    if gpus:
        per_gpu = -(-len(cpus) // len(gpus))
        delegate_of = {cpu: gpus[i // per_gpu] for i, cpu in enumerate(cpus)}
    nodes = [
        NodeAssignment(host=h, url=f"{scheme}://{h}:{port + j}", shard_ids=sorted(assigned[(h, j)]))
        for h, j in slot_list
        if assigned[(h, j)]
    ]
    return Placement(dataset=manifest.dataset, nodes=nodes, delegate_of=delegate_of)


def _split_hosts_into_slots(
    per_host: Placement, manifest: Manifest, port: int, scheme: str, slots: int
) -> Placement:
    """slots ＝ 1 の配置の各ホストの受信箱を，そのホストの slots 個のスロットへ文書数の多い順に LPT で配る（host_split）．"""
    n_docs = {s.shard_id: s.n_docs for s in manifest.shards}
    nodes: list[NodeAssignment] = []
    for node in per_host.nodes:
        per_slot: list[list[str]] = [[] for _ in range(slots)]
        load = [0] * slots
        for shard_id in sorted(node.shard_ids, key=lambda sid: (-n_docs[sid], sid)):
            j = min(range(slots), key=lambda i: (load[i], i))
            per_slot[j].append(shard_id)
            load[j] += n_docs[shard_id]
        nodes.extend(
            NodeAssignment(
                host=node.host, url=f"{scheme}://{node.host}:{port + j}", shard_ids=sorted(ids)
            )
            for j, ids in enumerate(per_slot)
            if ids
        )
    return Placement(dataset=per_host.dataset, nodes=nodes, delegate_of=per_host.delegate_of)


def read_manifest(path: Path) -> Manifest:
    """manifest.json を読む．"""
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def read_placement(path: Path) -> Placement:
    """placement.json を読む．"""
    return Placement.model_validate_json(path.read_text(encoding="utf-8"))


def write_json_model(path: Path, model: BaseModel) -> None:
    """pydantic モデルを整形した JSON で書く（途中で落ちても壊れたファイルを残さない）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(model.model_dump(mode="json"), indent=1), encoding="utf-8")
    tmp.replace(path)
