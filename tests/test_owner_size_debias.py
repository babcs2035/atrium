"""受信箱の大きさの補正（owner_size_debias）の仕様：β・γ ＝ 0 で元の得点，同じ大きさなら選択が変わらない，mask 外を回帰に入れない，退化の扱い．"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from atrium.arrays import F64Array
from atrium.config import AtriumConfig
from atrium.frontier_core import BoolMat
from atrium.owner_size_debias import debias_lin, debias_resid
from atrium.routing.summary import Bm25ProbeRouter
from tests.conftest import with_experiment
from tests.test_bm25_probe import (
    BM25_WEIGHT,
    ENCODER,
    _artifact_without_files,
    _mail,
    _node_client,
    _write_mails,
)
from tests.test_frontier import DIM

LOG_N: F64Array = np.log(np.asarray([10.0, 100.0, 1000.0, 50.0]))
FUSED = np.asarray([[1.0, 2.0, 3.0, 0.5], [0.2, 0.1, 0.9, 0.4]], dtype=np.float32)
MASK: BoolMat = np.asarray([[True, True, True, True], [True, True, True, False]])


def test_zero_weight_keeps_fused_score() -> None:
    assert np.array_equal(debias_lin(FUSED, MASK, LOG_N, 0.0), FUSED)
    assert np.allclose(debias_resid(FUSED, MASK, LOG_N, 0.0), FUSED)


def test_equal_sizes_do_not_change_the_ranking() -> None:
    equal = np.full(4, np.log(240.0))
    for out in (debias_lin(FUSED, MASK, equal, 1.0), debias_resid(FUSED, MASK, equal, 1.0)):
        assert np.allclose(out[MASK], FUSED[MASK])
        assert np.argmax(np.where(MASK, out, -np.inf), axis=1).tolist() == [2, 2]


def test_lin_lowers_the_largest_inbox_score() -> None:
    out = debias_lin(FUSED, MASK, LOG_N, 1.0)
    assert out[0, 2] < FUSED[0, 2]
    assert out[0, 0] > FUSED[0, 0]


def test_resid_removes_the_linear_trend_at_gamma_one() -> None:
    fused = (2.0 * LOG_N + 1.0)[None, :].astype(np.float32)
    mask = np.ones((1, 4), dtype=bool)
    out = debias_resid(fused, mask, LOG_N, 1.0)
    assert np.allclose(out, out[0, 0], atol=1e-4)


def test_unanswered_inboxes_are_excluded_from_the_regression() -> None:
    fused = FUSED.copy()
    fused[1, 3] = 100.0  # mask 外．回帰に入れると傾きが大きく変わる
    clean = debias_resid(FUSED, MASK, LOG_N, 1.0)
    dirty = debias_resid(fused, MASK, LOG_N, 1.0)
    assert np.allclose(clean[1, :3], dirty[1, :3])
    lin_clean = debias_lin(FUSED, MASK, LOG_N, 1.0)
    changed_size = LOG_N.copy()
    changed_size[3] = 50.0
    assert np.allclose(lin_clean[1, :3], debias_lin(FUSED, MASK, changed_size, 1.0)[1, :3])


def test_single_answered_inbox_has_zero_slope() -> None:
    mask = np.asarray([[False, True, False, False]])
    out = debias_resid(FUSED[:1], mask, LOG_N, 1.0)
    assert out[0, 1] == FUSED[0, 1]
    assert np.isfinite(debias_lin(FUSED[:1], mask, LOG_N, 1.0)[0, 1])


def test_zero_size_variance_has_zero_slope() -> None:
    equal = np.full(4, 5.0)
    assert np.allclose(debias_resid(FUSED, MASK, equal, 1.0), FUSED)


# ── Router・設定・node の probe の応答 ───────────────────────────────────────


def test_router_size_debiased_prefers_the_smaller_inbox_when_scores_are_close() -> None:
    """a（10 万通）と b（10 通）の CombMAX が僅差のとき，lin の補正で b が上がる．重み 0 なら今の選択のまま．"""
    artifact = _artifact_without_files()
    dense = {"a": 0.80, "b": 0.78, "c": 0.1}
    bm25 = {"a": 8.0, "b": 7.9, "c": 1.0}
    sizes = {"a": 100_000, "b": 10, "c": 500}
    plain = Bm25ProbeRouter(1, 2, artifact, ENCODER, 0.5, BM25_WEIGHT)
    assert plain.with_sizes is False
    assert plain.select_among(["a", "b", "c"], dense, bm25) == ["a"]
    zero = Bm25ProbeRouter(
        1, 2, artifact, ENCODER, 0.5, BM25_WEIGHT, "size_debiased", owner_size_weight=0.0
    )
    debiased = Bm25ProbeRouter(
        1, 2, artifact, ENCODER, 0.5, BM25_WEIGHT, "size_debiased", owner_size_weight=1.0
    )
    assert zero.with_sizes is True
    candidates = ["a", "b", "c"]
    args = (candidates, dense, bm25, None, None, None, sizes)
    assert zero.select_among(*args) == ["a"]
    assert debiased.select_among(*args) == ["b"]


def test_router_size_debiased_treats_inboxes_without_n_docs_as_unanswered() -> None:
    router = Bm25ProbeRouter(
        1,
        2,
        _artifact_without_files(),
        ENCODER,
        0.5,
        BM25_WEIGHT,
        "size_debiased",
        owner_size_weight=0.5,
    )
    out = router.fused_scores(
        ["a", "b"], {"a": 0.5, "b": 0.4}, {"a": 5.0, "b": 4.0}, n_docs={"a": 10}
    )
    assert list(out) == ["a"]


def test_the_default_config_keeps_the_size_debias_off(cfg: AtriumConfig) -> None:
    assert cfg.routing.owner_size_family == "lin"
    assert cfg.routing.owner_size_weight == 0.0


def test_size_debias_keys_require_owner_score_size_debiased(cfg: AtriumConfig) -> None:
    ok = with_experiment(cfg, dataset="enronqa", routing="bm25_probe", answer_mode="owner_answer")
    stray = cfg.routing.model_copy(update={"owner_size_weight": 0.5})
    with pytest.raises(ValueError, match="owner_size_"):
        AtriumConfig.model_validate({**ok.model_dump(), "routing": stray.model_dump()})
    fine = cfg.routing.model_copy(update={"owner_score": "size_debiased", "owner_size_weight": 0.5})
    AtriumConfig.model_validate({**ok.model_dump(), "routing": fine.model_dump()})


async def test_probe_returns_n_docs_only_when_with_sizes_is_requested(
    cfg: AtriumConfig, tmp_path: Path
) -> None:
    mails = [_mail("a", "alpha beta"), _mail("b", "alpha alpha"), _mail("c", "gamma")]
    shard_dir = _write_mails(tmp_path, "inbox", mails)
    body = {
        "shard_ids": ["inbox"],
        "embedding": [0.1] * DIM,
        "bm25": {"idf": {"alpha": 2.0}, "avg_doc_len": 2.0},
    }
    async with _node_client(cfg, shard_dir, True) as client:
        plain = (await client.post("/v1/probe", json=body)).json()
        sized = (await client.post("/v1/probe", json={**body, "with_sizes": True})).json()
    assert sorted(plain) == ["bm25", "duration_s", "node_id", "scores"]
    assert sized["n_docs"] == {"inbox": 3}
