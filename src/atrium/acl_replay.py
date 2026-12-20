"""d0010 F1（Iteration 51）の再生：質問者の権限で絞った P2P（`experiment.acl_filter: sender_recipient`）の選択・文脈・回答を，実機の質問者・ノードを流さずに作る．

`atrium.dp_advert_replay`（Iteration 50 の A2）と同じ部品（`question_inputs`・`generated_candidate`・`arm_row`・`run_generation`）を再利用し，
質問者の役（`atrium.acl_eval` の roles.json）ごとに，絞り込み無し（base）と絞り込みあり（acl）の 2 腕を作る．

- `replay-g0`：絞り込み無し（viewer なし）の再生の経路が，`results/d0010_a2_h4_base` の選択（上位 3 受信箱）・probe の得点・文脈の文書 ID に全問で一致するか（G0）．
- `replay-plan`：役ごとに，2 腕の選択（`selection.json`）・候補の和（`cands.jsonl`．キーは（質問，受信箱，文脈の文書 ID の列））・G-F の確認（`g_f.json`）．
  acl 腕の probe の得点は質問者の V(q) の文書だけから求め（密ベクトルの内積の最大・本文の BM25 の最大．受信箱の中の統計は絞らない），
  見てよい文書が無い受信箱は候補にしない．文脈は V(q) の行だけで RRF の上位 5 通（ノードの `FaissShardStore._search_rrf(allowed=…)` と同じ）．
- `replay-generate`：候補の和のうち，Iteration 50 の再生に同じ（質問，受信箱，文脈）の生成があれば写し，無いものだけを node の `POST /v1/generate` で作る．
- `replay-build`・`replay-assemble`：候補の和・各腕の実行のディレクトリ（`<前置き>{cands,base,acl}_<役>`）と，採点・検証の結果の写し．
- `replay-validate`：実機の実行（G-LIVE）を再生の acl 腕と照合する．
採点・検証・V2 の派生・判定は `scripts/d0010/f1_post.sh`・`f1_verdict.py`．メールの本文は計画・結果の JSON に含めない（文書 ID と数だけ．`gen_records.jsonl` は本文を含みうるので commit しない）．
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from atrium.acl import Viewer, visible_rows
from atrium.acl_eval import AclWorld, load_world, roles_of
from atrium.analysis import read_results
from atrium.arrays import BoolArray, F32Array, I64Array
from atrium.config import AtriumConfig
from atrium.dp_advert_eval import OWNER_M, baseline_config, load_base
from atrium.dp_advert_replay import arm_row, generated_candidate, question_inputs, write_jsonl
from atrium.frontier_methods import bm25_idf, bm25_index, zscore_masked
from atrium.hybrid import rrf_scores, rrf_top_k
from atrium.inbox_context_eval import (
    GEN_RECORDS,
    GenItem,
    InboxView,
    load_inbox_views,
    read_gen_records,
    read_jsonl,
    retrieve,
    run_generation,
)
from atrium.manifest import Placement
from atrium.paths import DatasetPaths
from atrium.protocol import DocOut
from atrium.routing.advert import top_m
from atrium.select_eval import CE_FEATURES

logger = logging.getLogger(__name__)

SPLIT = "holdout4"
A2_DIR = Path("results/d0010_a2_dp_adverts")
A2_SELECTION = A2_DIR / "a2_selection.json"
A2_PLAN_DIR = A2_DIR / "replay_plan"
A2_BASE_RESULTS = Path("results/d0010_a2_h4_base/results.jsonl")
BODY_KEEP_FILE = "body_emb.keep.json"
CANDS = "cands.jsonl"
SELECTION_FILE = "selection.json"
PLAN_JSON = "plan.json"
G0_FILE = "g0.json"
G_F_FILE = "g_f.json"
G_LIVE_FILE = "g_live.json"
CANDIDATE_JUDGEMENTS = "candidate_judgements.jsonl"
VERIFY_FEATURES = "verify_features.jsonl"
GEN_KEY_ARM = "cand"
# 実機の probe の要求の数（D = 24 台．絞り込みで変わらない）
PROBE_REQUESTS = 24
# G-LIVE
LIVE_MIN_AGREEMENT = 0.98
LIVE_MAX_FAILURE_SHARE = 0.01
ContextKey = tuple[str, str, tuple[str, ...]]


@dataclass(frozen=True)
class ArmSelection:
    """1 問・1 腕の選択：選んだ受信箱（名前の順）・probe の得点・受信箱ごとの見てよい行の印（絞り込み無しは None）．"""

    sources: list[str]
    probe: dict[str, dict[str, float]]
    allowed: dict[str, BoolArray | None]
    n_answered: int


class AclSelector:
    """主構成（bm25_probe・D = 24・idf published・wb = 2）の 2 段目の選択を，質問者の権限で絞って求める（実機の probe・`top_m` と同じ定義）．

    1 段目（公開情報の CORI の上位 D 台）は権限で絞らない（ルーティングの信号に権限を使わない）．2 段目は，D 台の受信箱のうち見てよい文書がある
    受信箱だけが答え，その密ベクトルの内積の最大・本文の BM25 の最大（V(q) の文書だけ）を，答えた受信箱の中で標準化して重み wb で足す．
    """

    def __init__(
        self,
        cfg: AtriumConfig,
        paths: DatasetPaths,
        placement: Placement,
        work_dir: Path,
        world: AclWorld,
    ) -> None:
        """基準の設定（Iteration 50 の G0 と同じ公開情報）・本文の BM25 の重み・本文の文書の行の対応を用意する．"""
        from scipy.sparse import csr_matrix

        self._csr = csr_matrix
        base_set, data = load_base(cfg, paths, placement, work_dir)
        self.base_set = base_set
        self.data = data
        self.world = world
        self.depth = cfg.routing.bm25_probe_d["enronqa"]
        # 文脈の RRF の深さ．probe の D（上の depth）とは別の設定（`retrieval.fusion_depth`）
        self.fusion_depth = cfg.retrieval.fusion_depth
        self.wb = 2.0
        self.config = baseline_config(data, self.depth, self.wb)
        selection = self.config.select(SPLIT)
        if selection.candidates is None:
            raise ValueError("the main configuration must probe candidate devices")
        self.candidates: BoolArray = selection.candidates
        self.qids = list(base_set.sets[SPLIT].qids)
        self.row_of = {q: i for i, q in enumerate(self.qids)}
        index = bm25_index(data)
        idf = bm25_idf(data, "published")
        self.weights_t = index["base"].multiply(idf[None, :]).tocsr().T.tocsr()
        self.vocab: dict[str, int] = index["vocab"]
        self.starts: list[int] = [int(s) for s in index["starts"]] + [int(index["n_docs"])]
        keep = json.loads((work_dir / BODY_KEEP_FILE).read_text(encoding="utf-8"))
        self.keep = [np.asarray(rows, dtype=np.int64) for rows in keep]
        self.index_of_name = {n: i for i, n in enumerate(data.names)}

    def doc_scores(self, row: int) -> F32Array:
        """質問の語に対する全メール（本文の BM25．published の IDF）の得点（`bm25_scores` と同じ行列の積）．"""
        terms = sorted({t for t in self.data.q_tokens[SPLIT][row] if t in self.vocab})
        cols = [self.vocab[t] for t in terms]
        q = self._csr(
            (np.ones(len(cols), dtype=np.float32), ([0] * len(cols), cols)),
            shape=(1, len(self.vocab)),
        )
        scores: F32Array = (q @ self.weights_t).toarray()[0]
        return scores

    def select(self, qid: str, viewer: Viewer | None) -> ArmSelection:
        """1 問の選択．viewer が None なら絞らない（G0 の経路）．"""
        row = self.row_of[qid]
        query = self.base_set.sets[SPLIT].emb[row]
        scores = self.doc_scores(row)
        n = len(self.data.names)
        dense = np.zeros(n, dtype=np.float32)
        bm25 = np.zeros(n, dtype=np.float32)
        answered = np.zeros(n, dtype=bool)
        allowed_of: dict[str, BoolArray | None] = {}
        view_mask = None if viewer is None else self.world.view_mask(viewer)
        for j in np.flatnonzero(self.candidates[row]):
            ib = self.base_set.inboxes[int(j)]
            rows: I64Array
            if viewer is None:
                allowed: BoolArray | None = None
                rows = np.arange(len(ib.paths), dtype=np.int64)
            else:
                allowed = visible_rows(viewer, ib.name, self.world.acls[ib.name])
                start, stop = self.world.inbox_span[ib.name]
                if view_mask is None or not np.array_equal(allowed, view_mask[start:stop]):
                    raise ValueError(f"the two ACL implementations disagree on {ib.name}")
                rows = np.flatnonzero(allowed).astype(np.int64)
                if rows.size == 0:
                    continue
            answered[j] = True
            allowed_of[ib.name] = allowed
            dense[j] = float((ib.emb[rows] @ query).max())
            kept = self.keep[int(j)]
            doc_part = scores[self.starts[int(j)] : self.starts[int(j)] + len(kept)]
            visible_kept = np.ones(len(kept), dtype=bool) if allowed is None else allowed[kept]
            bm25[j] = float(doc_part[visible_kept].max()) if visible_kept.any() else 0.0
        fused = (
            zscore_masked(dense[None, :], answered[None, :])
            + self.wb * zscore_masked(bm25[None, :], answered[None, :])
        ).astype(np.float32)
        ranked = np.where(answered[None, :], fused, -np.inf).astype(np.float32).astype(np.float64)
        chosen = top_m(self.data.names, ranked[0].tolist(), OWNER_M)
        sources = [s for s in chosen if answered[self.index_of_name[s]]]
        probe = {
            s: {
                "dense": float(dense[self.index_of_name[s]]),
                "bm25": float(bm25[self.index_of_name[s]]),
                "fused": float(fused[0, self.index_of_name[s]]),
            }
            for s in sources
        }
        return ArmSelection(
            sources, probe, {s: allowed_of[s] for s in sources}, int(answered.sum())
        )


def restricted_features(
    view: InboxView, query: F32Array, question: str, allowed: BoolArray | None, k: int, depth: int
) -> dict[str, Any]:
    """受信箱・質問・見てよい行 allowed で決まる候補の値（文脈・top_score・bm25_max・rrf_max）．

    ノードの `_search_rrf`・`fusion_maxima` と同じく，受信箱だけの統計の BM25 と内積を全行で求め，allowed の外の行を順位づけの対象から除く．
    """
    r = retrieve(view, query, question, depth)
    visible = np.arange(len(r.dense)) if allowed is None else np.flatnonzero(allowed)
    dense, bm25 = r.dense[visible], r.bm25[visible]
    picked = [int(visible[i]) for i in rrf_top_k(dense, bm25, k, depth)]
    picked.sort(key=lambda i: (-r.dense[i], i))
    return {
        "context_doc_ids": [view.paths[i] for i in picked],
        "top_score": float(r.dense[picked[0]]) if picked else None,
        "bm25_max": float(bm25.max()) if bm25.size else 0.0,
        "rrf_max": max(rrf_scores(dense, bm25, depth).values(), default=0.0),
    }


def run_replay_g0(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    placement: Placement,
    work_dir: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """G0：絞り込み無しの再生の経路が，`results/d0010_a2_h4_base` の選択・probe の得点・文脈の文書 ID に全問で一致するか．"""
    world = load_world(cfg, paths)
    selector = AclSelector(cfg, paths, placement, work_dir, world)
    views = load_inbox_views(cfg, paths)
    inputs = question_inputs(cfg, paths, SPLIT)
    k = cfg.data.require_enronqa().k_context
    rows = {r["qid"]: r for r in read_results(A2_BASE_RESULTS)}
    same_selection = same_context = n_context = 0
    max_diff = {"dense": 0.0, "bm25": 0.0, "fused": 0.0}
    features_diff = {"top_score": 0.0, "bm25_max": 0.0, "rrf_max": 0.0}
    for qid in selector.qids:
        arm = selector.select(qid, None)
        stored = rows[qid]
        stored_sources = [str(c["source"]) for c in stored["owner_answer"]["candidates"]]
        same_selection += sorted(arm.sources) == sorted(stored_sources)
        stored_by_source = {str(c["source"]): c for c in stored["owner_answer"]["candidates"]}
        for source in arm.sources:
            if source not in stored_by_source:
                continue
            c = stored_by_source[source]
            for key, stored_key in (
                ("dense", "probe_dense"),
                ("bm25", "probe_bm25"),
                ("fused", "probe_fused"),
            ):
                max_diff[key] = max(
                    max_diff[key], abs(arm.probe[source][key] - float(c[stored_key]))
                )
            mine = restricted_features(
                views[source],
                inputs[qid]["emb"],
                inputs[qid]["question"],
                None,
                k,
                selector.fusion_depth,
            )
            n_context += 1
            same_context += mine["context_doc_ids"] == list(c["context_doc_ids"])
            for key in features_diff:
                if c.get(key) is not None and mine[key] is not None:
                    features_diff[key] = max(
                        features_diff[key], abs(float(mine[key]) - float(c[key]))
                    )
    n = len(selector.qids)
    result = {
        "reference": str(A2_BASE_RESULTS),
        "n_questions": n,
        "selection_identical": same_selection,
        "selection_agreement": same_selection / n,
        "n_candidates_compared": n_context,
        "context_identical": same_context,
        "context_agreement": same_context / n_context if n_context else 0.0,
        "max_abs_diff_probe": max_diff,
        "max_abs_diff_features": features_diff,
        "passed": bool(same_selection == n and same_context == n_context),
    }
    (out_dir / G0_FILE).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def candidate_record(
    view: InboxView,
    inputs: Mapping[str, Mapping[str, Any]],
    qid: str,
    source: str,
    allowed: BoolArray | None,
    k: int,
    depth: int,
) -> dict[str, Any]:
    """（質問，受信箱，見てよい行）の候補の値に，質問 ID・受信箱を足したもの．"""
    return {
        "qid": qid,
        "source": source,
        **restricted_features(view, inputs[qid]["emb"], inputs[qid]["question"], allowed, k, depth),
    }


def context_key(c: Mapping[str, Any]) -> ContextKey:
    """候補の和のキー（質問 ID・受信箱・文脈の文書 ID の列）．"""
    return (str(c["qid"]), str(c["source"]), tuple(c["context_doc_ids"]))


def run_replay_plan(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    placement: Placement,
    work_dir: Path,
    out_dir: Path,
    roles: list[str],
) -> dict[str, Any]:
    """役ごとの 2 腕の選択・候補の和・G-F の確認を `replay_<役>/` に書く．"""
    world = load_world(cfg, paths)
    selector = AclSelector(cfg, paths, placement, work_dir, world)
    views = load_inbox_views(cfg, paths)
    inputs = question_inputs(cfg, paths, SPLIT)
    k = cfg.data.require_enronqa().k_context
    selection_doc = json.loads(A2_SELECTION.read_text(encoding="utf-8"))
    base_sel = selection_doc["selections"]["base"][SPLIT]
    base_probe = selection_doc["probe_scores"]["base"][SPLIT]
    roles_doc = json.loads((out_dir / "roles.json").read_text(encoding="utf-8"))
    summary: dict[str, Any] = {}
    for role in roles:
        viewers = roles_of(roles_doc, role)
        plan_dir = out_dir / f"replay_{role}"
        plan_dir.mkdir(parents=True, exist_ok=True)
        arms: dict[str, dict[str, list[str]]] = {"base": {}, "acl": {}}
        probes: dict[str, dict[str, Any]] = {"base": {}, "acl": {}}
        union: dict[ContextKey, dict[str, Any]] = {}
        g_f = {
            "n_questions": len(viewers),
            "acl_context_docs": 0,
            "acl_context_docs_outside_view": 0,
            "acl_candidates": 0,
            "acl_candidates_with_empty_context": 0,
            "questions_without_candidate": 0,
            "probe_requests_unchanged": PROBE_REQUESTS,
            "n_answered_inboxes_mean": 0.0,
            "n_questions_selection_differs_from_base": 0,
            "n_questions_context_differs_from_base": 0,
        }
        answered_total = 0
        for qid, viewer in viewers.items():
            base_sources = list(base_sel[qid])
            arms["base"][qid] = base_sources
            probes["base"][qid] = base_probe[qid]
            for source in base_sources:
                rec = candidate_record(
                    views[source], inputs, qid, source, None, k, selector.fusion_depth
                )
                union.setdefault(context_key(rec), {**rec, "arms": []})["arms"].append("base")
            acl = selector.select(qid, viewer)
            arms["acl"][qid] = acl.sources
            probes["acl"][qid] = acl.probe
            answered_total += acl.n_answered
            g_f["questions_without_candidate"] += not acl.sources
            g_f["n_questions_selection_differs_from_base"] += sorted(acl.sources) != sorted(
                base_sources
            )
            context_differs = False
            for source in acl.sources:
                rec = candidate_record(
                    views[source],
                    inputs,
                    qid,
                    source,
                    acl.allowed[source],
                    k,
                    selector.fusion_depth,
                )
                union.setdefault(context_key(rec), {**rec, "arms": []})["arms"].append("acl")
                g_f["acl_candidates"] += 1
                g_f["acl_candidates_with_empty_context"] += not rec["context_doc_ids"]
                for doc_id in rec["context_doc_ids"]:
                    g_f["acl_context_docs"] += 1
                    g_f["acl_context_docs_outside_view"] += not world.in_view(viewer, doc_id)
                base_rec = candidate_record(
                    views[source], inputs, qid, source, None, k, selector.fusion_depth
                )
                context_differs |= base_rec["context_doc_ids"] != rec["context_doc_ids"]
            g_f["n_questions_context_differs_from_base"] += context_differs
        g_f["n_answered_inboxes_mean"] = answered_total / max(len(viewers), 1)
        g_f["passed"] = g_f["acl_context_docs_outside_view"] == 0
        cands = [
            {"uid": uid, **c}
            for uid, c in enumerate(
                sorted(union.values(), key=lambda c: (c["qid"], c["source"], c["context_doc_ids"]))
            )
        ]
        write_jsonl(plan_dir / CANDS, cands)
        (plan_dir / SELECTION_FILE).write_text(
            json.dumps({"role": role, "selections": arms, "probe_scores": probes}), encoding="utf-8"
        )
        (plan_dir / G_F_FILE).write_text(json.dumps(g_f, indent=1), encoding="utf-8")
        summary[role] = {
            "n_questions": len(viewers),
            "n_candidates_union": len(cands),
            "n_candidates_by_arm": {a: sum(a in c["arms"] for c in cands) for a in ("base", "acl")},
            "n_candidates_only_in_acl": sum(c["arms"] == ["acl"] for c in cands),
            "g_f": g_f,
        }
        (plan_dir / PLAN_JSON).write_text(json.dumps(summary[role], indent=1), encoding="utf-8")
    return summary


def a2_generation_cache() -> dict[ContextKey, dict[str, Any]]:
    """Iteration 50 の再生の生成の記録を（質問，受信箱，文脈の文書 ID の列）から引ける形にする（失敗の記録は入れない．同じ入力は同じ生成）．"""
    records = read_gen_records(A2_PLAN_DIR / GEN_RECORDS)
    out: dict[ContextKey, dict[str, Any]] = {}
    for c in read_jsonl(A2_PLAN_DIR / CANDS):
        rec = records.get(f"{GEN_KEY_ARM}|{c['qid']}|{c['uid']}")
        if rec is not None and rec["error"] is None:
            out.setdefault(context_key(c), rec)
    return out


def seed_from_a2(cands: Sequence[Mapping[str, Any]], out_path: Path) -> dict[str, int]:
    """記録の済んでいない候補のうち，Iteration 50 の再生に同じ入力の生成があるものを out_path へ写す（由来を cache_from に残す）．"""
    cache = a2_generation_cache()
    done = {k for k, v in read_gen_records(out_path).items() if v["error"] is None}
    seeded = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a", encoding="utf-8") as out:
        for c in cands:
            key = f"{GEN_KEY_ARM}|{c['qid']}|{c['uid']}"
            hit = cache.get(context_key(c))
            if key in done or hit is None:
                continue
            record = {
                **hit,
                "key": key,
                "index": c["uid"],
                "cache_from": {"dir": str(A2_PLAN_DIR), "key": hit["key"]},
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            seeded += 1
    return {"n_seeded_from_iteration_50": seeded, "n_candidates": len(cands)}


def generation_items_for(
    cands: Sequence[Mapping[str, Any]],
    views: Mapping[str, InboxView],
    questions: Mapping[str, Mapping[str, Any]],
) -> list[GenItem]:
    """候補の和の生成の入力（key は `cand|<質問 ID>|<uid>`）．"""
    items = []
    for c in cands:
        view = views[c["source"]]
        docs = [
            DocOut(
                doc_id=d,
                title=view.titles[view.row_of[d]],
                content=view.contents[view.row_of[d]],
                score=0.0,
            )
            for d in c["context_doc_ids"]
        ]
        items.append(
            GenItem(GEN_KEY_ARM, c["qid"], int(c["uid"]), questions[c["qid"]]["question"], docs)
        )
    return items


def read_plan(out_dir: Path, role: str) -> tuple[Path, list[dict[str, Any]], dict[str, Any]]:
    """（計画のディレクトリ，候補の和，2 腕の選択）を読む（replay-plan の後）．"""
    plan_dir = out_dir / f"replay_{role}"
    if not (plan_dir / CANDS).exists():
        raise SystemExit(f"{plan_dir / CANDS} is missing; run --stage replay-plan first")
    selection = json.loads((plan_dir / SELECTION_FILE).read_text(encoding="utf-8"))
    return plan_dir, read_jsonl(plan_dir / CANDS), selection


def build_role_runs(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    out_dir: Path,
    role: str,
    prefix: str,
) -> dict[str, Any]:
    """候補の和の実行のディレクトリ `<前置き>cands_<役>` と，2 腕の実行のディレクトリ `<前置き>{base,acl}_<役>` の results.jsonl を書く．"""
    plan_dir, cands, selection = read_plan(out_dir, role)
    records = read_gen_records(plan_dir / GEN_RECORDS)
    questions = question_inputs(cfg, paths, SPLIT)
    roles_doc = json.loads((out_dir / "roles.json").read_text(encoding="utf-8"))
    viewers = roles_of(roles_doc, role)
    built = {
        context_key(c): generated_candidate(c, records.get(f"{GEN_KEY_ARM}|{c['qid']}|{c['uid']}"))
        for c in cands
    }
    # 候補の和：質問ごとに全候補（同じ受信箱でも文脈が違えば別の候補）．arm_row の候補の鍵は受信箱の名前なので `<受信箱>#<uid>` を使う
    by_qid: dict[str, list[dict[str, Any]]] = {}
    for c in cands:
        by_qid.setdefault(c["qid"], []).append(c)
    union_rows = []
    for qid, items in by_qid.items():
        labels = [f"{c['source']}#{c['uid']}" for c in items]
        union_rows.append(
            arm_row(
                qid,
                questions[qid],
                labels,
                {lab: {"dense": 0.0, "bm25": 0.0, "fused": 0.0} for lab in labels},
                {lab: built[context_key(c)] for lab, c in zip(labels, items, strict=True)},
            )
        )
    union_dir = Path(f"{prefix}cands_{role}")
    union_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(union_dir / "results.jsonl", union_rows)
    summary: dict[str, Any] = {
        "n_generation_failed_candidates": sum(c["generation_failed"] for c in built.values()),
        "n_candidates_union": len(cands),
        "union_dir": str(union_dir),
    }
    contexts = _arm_contexts(cands)
    for arm in ("base", "acl"):
        sel = selection["selections"][arm]
        probes = selection["probe_scores"][arm]
        rows = []
        for qid in viewers:
            chosen = sel[qid]
            built_arm = {s: built[(qid, s, contexts[(arm, qid, s)])] for s in chosen}
            row = arm_row(qid, questions[qid], chosen, probes[qid], built_arm)
            if arm == "acl":
                row["owner_answer"]["n_requests_total"] = PROBE_REQUESTS + len(chosen)
                row["acl_viewer_inbox"] = viewers[qid].inbox
                if not chosen:
                    row["final_answer"] = "UNKNOWN"
            rows.append(row)
        arm_dir = Path(f"{prefix}{arm}_{role}")
        arm_dir.mkdir(parents=True, exist_ok=True)
        write_jsonl(arm_dir / "results.jsonl", rows)
        summary[arm] = {"n_rows": len(rows), "dir": str(arm_dir)}
    (plan_dir / "build.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def _arm_contexts(
    cands: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, str, str], tuple[str, ...]]:
    """（腕，質問 ID，受信箱）→ その腕の候補の文脈の文書 ID の列（候補の和の arms から）．"""
    out: dict[tuple[str, str, str], tuple[str, ...]] = {}
    for c in cands:
        for arm in c["arms"]:
            out[(arm, c["qid"], c["source"])] = tuple(c["context_doc_ids"])
    return out


def assemble_role_features(out_dir: Path, role: str, prefix: str) -> dict[str, Any]:
    """候補の和の実行のディレクトリで作った ce_features・candidate_judgements・verify_features を，各腕の候補の番号へ写す（文脈の文書 ID の列で対応づける）．"""
    union_dir = Path(f"{prefix}cands_{role}")
    union_rows = read_results(union_dir / "results.jsonl")
    union_index = {
        (r["qid"], str(c["source"]), tuple(c["context_doc_ids"])): i
        for r in union_rows
        for i, c in enumerate(r["owner_answer"]["candidates"])
    }
    summary: dict[str, Any] = {}
    for arm in ("base", "acl"):
        arm_dir = Path(f"{prefix}{arm}_{role}")
        arm_rows = read_results(arm_dir / "results.jsonl")
        counts: dict[str, int] = {}
        for name in (CE_FEATURES, CANDIDATE_JUDGEMENTS, VERIFY_FEATURES):
            path = union_dir / name
            by_key = (
                {(j["qid"], int(j["index"])): j for j in read_jsonl(path)} if path.exists() else {}
            )
            out: list[dict[str, Any]] = []
            for r in arm_rows:
                for i, c in enumerate(r["owner_answer"]["candidates"]):
                    j = by_key.get(
                        (
                            r["qid"],
                            union_index[(r["qid"], str(c["source"]), tuple(c["context_doc_ids"]))],
                        )
                    )
                    if j is not None:
                        out.append({**j, "index": i})
            write_jsonl(arm_dir / name, out)
            counts[name] = len(out)
        summary[arm] = counts
    return summary


def validate_live(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    out_dir: Path,
    live_run: Path,
) -> dict[str, Any]:
    """G-LIVE：実機の実行（`acl_filter: sender_recipient`）を再生の acl 腕と照合する（生成の失敗・V(q) の外の文書・候補と文脈の一致）．"""
    world = load_world(cfg, paths)
    roles_doc = json.loads((out_dir / "roles.json").read_text(encoding="utf-8"))
    live_role = {q: "perm" for q in roles_doc["live"]["perm"]} | {
        q: "none" for q in roles_doc["live"]["none"]
    }
    viewers = {role: roles_of(roles_doc, role) for role in ("perm", "none")}
    replay = {
        role: json.loads((out_dir / f"replay_{role}" / SELECTION_FILE).read_text(encoding="utf-8"))
        for role in ("perm", "none")
    }
    replay_contexts = {
        role: _arm_contexts(read_jsonl(out_dir / f"replay_{role}" / CANDS))
        for role in ("perm", "none")
    }
    rows = read_results(live_run / "results.jsonl")
    n = n_failed = n_same = n_docs = n_outside = n_same_selection = 0
    n_zero_candidate = 0
    unexpected: list[str] = []
    for row in rows:
        qid = row["qid"]
        if qid not in live_role:
            unexpected.append(qid)
            continue
        n += 1
        if row.get("error") is not None:
            n_failed += 1
            continue
        role = live_role[qid]
        viewer = viewers[role][qid]
        cands = row["owner_answer"]["candidates"]
        n_zero_candidate += not cands
        live_sources = sorted(str(c["source"]) for c in cands)
        replay_sources = sorted(replay[role]["selections"]["acl"][qid])
        n_same_selection += live_sources == replay_sources
        same_contexts = all(
            tuple(c["context_doc_ids"]) == replay_contexts[role].get(("acl", qid, str(c["source"])))
            for c in cands
        )
        n_same += live_sources == replay_sources and same_contexts
        for c in cands:
            for doc_id in c["context_doc_ids"]:
                n_docs += 1
                n_outside += not world.in_view(viewer, doc_id)
    n_ok = n - n_failed
    result = {
        "live_run": str(live_run),
        "n_rows": n,
        "n_failed": n_failed,
        "failure_share": n_failed / n if n else None,
        "n_unexpected_rows": len(unexpected),
        "n_live_questions_expected": len(live_role),
        "context_docs_given_to_requester": n_docs,
        "context_docs_outside_view": n_outside,
        "selection_identical": n_same_selection,
        "selection_agreement": n_same_selection / n_ok if n_ok else None,
        "selection_and_context_identical": n_same,
        "selection_and_context_agreement": n_same / n_ok if n_ok else None,
        "n_questions_without_candidate": n_zero_candidate,
    }
    result["passed"] = bool(
        n
        and n_failed / n <= LIVE_MAX_FAILURE_SHARE
        and n_outside == 0
        and n_ok
        and n_same / n_ok >= LIVE_MIN_AGREEMENT
    )
    (out_dir / G_LIVE_FILE).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def run_replay_stage(
    stage: str,
    cfg: AtriumConfig,
    paths: DatasetPaths,
    placement: Placement | None,
    work_dir: Path | None,
    out_dir: Path,
    prefix: str,
    roles: list[str],
    node_urls: Sequence[str],
    live_run: Path | None,
) -> dict[str, Any]:
    """再生の段階 stage を実行して要約（標準出力に出す JSON）を返す．"""
    if stage in ("replay-g0", "replay-plan"):
        if placement is None or work_dir is None:
            raise SystemExit(f"--stage {stage} requires --placement and --work-dir")
        if stage == "replay-g0":
            return run_replay_g0(cfg, paths, placement, work_dir, out_dir)
        return run_replay_plan(cfg, paths, placement, work_dir, out_dir, roles)
    if stage == "replay-validate":
        if live_run is None:
            raise SystemExit("--stage replay-validate requires --live-run")
        return validate_live(cfg, paths, out_dir, live_run)
    summary: dict[str, Any] = {}
    for role in roles:
        if stage == "replay-generate":
            if not node_urls:
                raise SystemExit("--stage replay-generate requires --node-url")
            plan_dir, cands, _ = read_plan(out_dir, role)
            seeded = seed_from_a2(cands, plan_dir / GEN_RECORDS)
            views = load_inbox_views(cfg, paths)
            items = generation_items_for(cands, views, question_inputs(cfg, paths, SPLIT))
            summary[role] = {**seeded, **run_generation(items, node_urls, plan_dir / GEN_RECORDS)}
        elif stage == "replay-build":
            summary[role] = build_role_runs(cfg, paths, out_dir, role, prefix)
        elif stage == "replay-assemble":
            summary[role] = assemble_role_features(out_dir, role, prefix)
        else:
            raise SystemExit(f"unknown stage {stage}")
    return summary
