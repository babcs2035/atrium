"""シャードの分割・重心の合成・配置の仕様．"""

from __future__ import annotations

import numpy as np
import pytest

from atrium.manifest import (
    ChunkFile,
    Manifest,
    ShardSpec,
    combine_centroids,
    group_files_into_shards,
    plan_placement,
    plan_placement_balanced,
    select_logical_hosts,
    slots_per_host,
)


def test_group_files_starts_new_shard_when_budget_would_be_exceeded() -> None:
    # 1 文書 = 4 次元 × 2 バイト = 8 バイト．予算 24 バイトなら 3 文書まで
    files = [ChunkFile(name=n, n_docs=k) for n, k in (("a", 2), ("b", 1), ("c", 2))]
    groups = group_files_into_shards(files, dim=4, budget_bytes=24)
    assert [[f.name for f in g] for g in groups] == [["a", "b"], ["c"]]


def test_group_files_puts_oversized_file_alone() -> None:
    files = [ChunkFile(name="big", n_docs=10), ChunkFile(name="small", n_docs=1)]
    groups = group_files_into_shards(files, dim=4, budget_bytes=24)
    assert [[f.name for f in g] for g in groups] == [["big"], ["small"]]


def test_combine_centroids_equals_mean_of_all_documents() -> None:
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=(3, 5)), rng.normal(size=(7, 5))
    combined = combine_centroids([3, 7], [a.mean(axis=0).tolist(), b.mean(axis=0).tolist()])
    np.testing.assert_allclose(combined, np.concatenate([a, b]).mean(axis=0), rtol=1e-5)


def test_combine_centroids_rejects_empty_shards() -> None:
    with pytest.raises(ValueError):
        combine_centroids([0], [[1.0]])


def _manifest(n_shards: int) -> Manifest:
    shards = [
        ShardSpec(
            shard_id=f"s-{i}",
            source="s",
            kind="faiss",
            files=[],
            n_docs=1,
            dim=1,
            encoder="e",
            centroid=[0.0],
            description="",
        )
        for i in range(n_shards)
    ]
    return Manifest(dataset="medrag", sources=["s"], shards=shards)


def test_plan_placement_assigns_one_shard_per_host_in_order() -> None:
    placement = plan_placement(_manifest(2), ["h1", "h2", "h3"], port=8100)
    assert [(n.host, n.shard_ids, n.url) for n in placement.nodes] == [
        ("h1", ["s-0"], "http://h1:8100"),
        ("h2", ["s-1"], "http://h2:8100"),
    ]


def test_plan_placement_wraps_around_when_hosts_are_fewer_than_shards() -> None:
    placement = plan_placement(_manifest(3), ["h1", "h2"], port=8100)
    assert {n.host: n.shard_ids for n in placement.nodes} == {"h1": ["s-0", "s-2"], "h2": ["s-1"]}


def test_balanced_placement_gives_every_host_the_same_number_and_pairs_cpus_with_gpus() -> None:
    shards = [
        ShardSpec(
            shard_id=f"s{i}",
            source=f"s{i}",
            kind="faiss",
            files=[],
            n_docs=10 + i,
            dim=2,
            encoder="e",
            centroid=[0.0, 0.0],
            description="",
        )
        for i in range(12)
    ]
    manifest = Manifest(dataset="enronqa", sources=[s.source for s in shards], shards=shards)
    hosts = ["c1", "c2", "c3", "c4", "g1", "g2"]
    placement = plan_placement_balanced(manifest, hosts, 8100, seed=0, gpu_hosts=["g1", "g2"])
    assert sorted(len(n.shard_ids) for n in placement.nodes) == [2] * 6
    assert sorted(s for n in placement.nodes for s in n.shard_ids) == sorted(
        s.shard_id for s in shards
    )
    assert placement.delegate_of == {"c1": "g1", "c2": "g1", "c3": "g2", "c4": "g2"}


def _thirty_hosts() -> tuple[list[str], list[str]]:
    """config.yaml と同じ並び（13.x の CPU 10 台，14.x の CPU 10 台，15.x の GPU 10 台）の 30 台．"""
    hosts = [f"192.168.{s}.10{n}" for s in (13, 14, 15) for n in range(10)]
    return hosts, [h for h in hosts if h.startswith("192.168.15.")]


def test_select_logical_hosts_keeps_the_gpu_cpu_ratio_and_picks_evenly() -> None:
    hosts, gpus = _thirty_hosts()
    chosen = select_logical_hosts(hosts, gpus, 15)
    assert chosen == [f"192.168.{s}.10{n}" for s in (13, 14, 15) for n in (0, 2, 4, 6, 8)]
    assert sum(h in gpus for h in chosen) == 5


def test_select_logical_hosts_returns_all_hosts_when_equal_to_the_number_of_hosts() -> None:
    hosts, gpus = _thirty_hosts()
    assert select_logical_hosts(hosts, gpus, 30) == hosts


def test_select_logical_hosts_returns_all_hosts_for_a_multiple_of_the_number_of_hosts() -> None:
    hosts, gpus = _thirty_hosts()
    assert select_logical_hosts(hosts, gpus, 60) == hosts


def test_select_logical_hosts_rejects_more_devices_than_hosts_that_is_not_a_multiple() -> None:
    hosts, gpus = _thirty_hosts()
    with pytest.raises(ValueError, match="not a multiple"):
        select_logical_hosts(hosts, gpus, 45)


def test_slots_per_host_is_one_up_to_the_number_of_hosts_and_the_quotient_above() -> None:
    assert [slots_per_host(30, n) for n in (None, 15, 30)] == [1, 1, 1]
    assert [slots_per_host(30, n) for n in (60, 150)] == [2, 5]


def test_balanced_placement_on_15_logical_devices_gives_ten_inboxes_per_host() -> None:
    hosts, gpus = _thirty_hosts()
    shards = [
        ShardSpec(
            shard_id=f"s{i}",
            source=f"s{i}",
            kind="faiss",
            files=[],
            n_docs=10 + i % 7,
            dim=2,
            encoder="e",
            centroid=[0.0, 0.0],
            description="",
        )
        for i in range(150)
    ]
    manifest = Manifest(dataset="enronqa", sources=[s.source for s in shards], shards=shards)
    chosen = select_logical_hosts(hosts, gpus, 15)
    placement = plan_placement_balanced(manifest, chosen, 8100, seed=12, gpu_hosts=gpus)
    assert [len(n.shard_ids) for n in placement.nodes] == [10] * 15
    assert sorted(s for n in placement.nodes for s in n.shard_ids) == sorted(
        s.shard_id for s in shards
    )
    delegates = list(placement.delegate_of.values())
    assert len(placement.delegate_of) == 10
    assert all(delegates.count(g) == 2 for g in set(delegates)) and len(set(delegates)) == 5


def _enron_manifest() -> Manifest:
    shards = [
        ShardSpec(
            shard_id=f"s{i}",
            source=f"s{i}",
            kind="faiss",
            files=[],
            n_docs=10 + i % 7,
            dim=2,
            encoder="e",
            centroid=[0.0, 0.0],
            description="",
        )
        for i in range(150)
    ]
    return Manifest(dataset="enronqa", sources=[s.source for s in shards], shards=shards)


def test_balanced_placement_with_one_slot_per_host_is_unchanged_by_the_slots_argument() -> None:
    hosts, gpus = _thirty_hosts()
    manifest = _enron_manifest()
    default = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus)
    explicit = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=1)
    assert default == explicit
    assert [n.url for n in default.nodes] == [f"http://{h}:8100" for h in hosts]


def test_balanced_placement_on_60_slots_runs_two_nodes_per_host_with_two_or_three_inboxes() -> None:
    hosts, gpus = _thirty_hosts()
    manifest = _enron_manifest()
    placement = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=2)
    assert len(placement.nodes) == 60
    assert len({n.url for n in placement.nodes}) == 60
    assert {len(n.shard_ids) for n in placement.nodes} <= {2, 3}
    assert sorted(s for n in placement.nodes for s in n.shard_ids) == sorted(
        s.shard_id for s in manifest.shards
    )
    assert [n.url for n in placement.nodes[:2]] == [
        f"http://{hosts[0]}:8100",
        f"http://{hosts[0]}:8101",
    ]
    assert all(sum(n.host == h for n in placement.nodes) == 2 for h in hosts)
    assert len(placement.delegate_of) == 20  # CPU のホスト 20 台 → GPU のホスト 10 台は 30 台と同じ


def test_slot_of_url_numbers_the_nodes_of_a_host_in_order() -> None:
    hosts, gpus = _thirty_hosts()
    placement = plan_placement_balanced(
        _enron_manifest(), hosts, 8100, seed=12, gpu_hosts=gpus, slots=2
    )
    slots = placement.slot_of_url()
    assert slots[f"http://{hosts[3]}:8100"] == (hosts[3], 0)
    assert slots[f"http://{hosts[3]}:8101"] == (hosts[3], 1)


def test_host_split_on_150_slots_gives_one_inbox_per_node_and_keeps_the_inboxes_of_each_host() -> (
    None
):
    hosts, gpus = _thirty_hosts()
    manifest = _enron_manifest()
    per_host = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus)
    split = plan_placement_balanced(
        manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=5, slot_placement="host_split"
    )
    assert len(split.nodes) == 150
    assert [len(n.shard_ids) for n in split.nodes] == [1] * 150
    assert len({n.url for n in split.nodes}) == 150
    assert sorted(s for n in split.nodes for s in n.shard_ids) == sorted(
        s.shard_id for s in manifest.shards
    )
    assert {n.url.rsplit(":", 1)[1] for n in split.nodes} == {
        "8100",
        "8101",
        "8102",
        "8103",
        "8104",
    }
    for host_node in per_host.nodes:
        split_ids = {s for n in split.nodes if n.host == host_node.host for s in n.shard_ids}
        assert split_ids == set(host_node.shard_ids)
    assert split.delegate_of == per_host.delegate_of


def test_host_split_with_one_slot_equals_slot_lpt() -> None:
    hosts, gpus = _thirty_hosts()
    manifest = _enron_manifest()
    lpt = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=1)
    split = plan_placement_balanced(
        manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=1, slot_placement="host_split"
    )
    assert lpt == split


def test_default_slot_placement_is_slot_lpt() -> None:
    hosts, gpus = _thirty_hosts()
    manifest = _enron_manifest()
    default = plan_placement_balanced(manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=2)
    explicit = plan_placement_balanced(
        manifest, hosts, 8100, seed=12, gpu_hosts=gpus, slots=2, slot_placement="slot_lpt"
    )
    assert default == explicit
