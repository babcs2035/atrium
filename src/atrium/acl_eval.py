"""d0010 F1（Iteration 51）：送信者と受信者を閲覧権限とみなして，権限の外へ渡る文書を数えるオフラインの評価（役・数え上げ・中央の遅れ）．

`atrium acl-eval --stage ...` が制御点またはローカルの CPU で実行する（GPU は使わない．journal の「Iteration 51」の事前登録．規則は結果を見て変えない）．
権限の規則 A0〜A2 は `atrium.acl`．再生（受信箱ごとの文脈・回答の作り直し）は `atrium.acl_replay`．

- `roles`：A1 のアドレスの表（`acl_map.json`）と G-ACL，H4 の各問の質問者の役（R_perm・R_none・R_self．種 51）を `roles.json` に書く．
  実機の確かめの質問者の表 `roles_live.json`（R_perm の全問 ∪ R_none の 600 問から選んだ 200 問．質問 ID ごとに質問者は 1 人）も書く．
- `count`：今の主構成（絞り込み無し．`results/d0010_a2_h4_base`）で，役ごとに質問者・委託先の GPU の PC へ渡った文書のうち V(q) の外のもの（D1）と，
  中央 C*（全 73,772 通の BM25 の上位 5 通）で同じ数（`f1_counts.json`）．
- `central-lag`：中央の索引の権限の同期の遅れ L の間に取り消された権限の文書が渡る数の曲線（D2．`central_lag.json`）．
統計は既存の実装（`atrium.hybrid.Bm25Index`・`atrium.routing.central`）を再利用する．メールの本文は出力に含めない（文書 ID と数だけ）．
"""

from __future__ import annotations

import json
import logging
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from atrium.acl import Viewer, acl_of, build_address_table
from atrium.analysis import read_results
from atrium.arrays import BoolArray
from atrium.config import AtriumConfig
from atrium.data_enronqa import read_gold, read_inbox
from atrium.hybrid import Bm25Index, ranked_indices
from atrium.paths import DatasetPaths
from atrium.routing.advert import tokenize
from atrium.routing.central import inbox_of_doc

logger = logging.getLogger(__name__)

ROLES_SEED = 51
# 役ごとの再生の問の数（R_perm は持てる問すべて）と，実機の確かめの R_none の問の数
N_REPLAY_NONE = 600
N_REPLAY_SELF = 600
N_LIVE_NONE = 200
# G-ACL
G_ACL_MIN_OWNERS = 140
G_ACL_MIN_MEDIAN_SHARE = 0.70
G_ACL_MIN_PERM_QUESTIONS = 100
# 中央 C* が返す文書の数（retrieval の k_context と同じ 5 通）
CENTRAL_TOP_K = 5
# D2：質問の頻度（問/日）と同期の遅れ（秒）の格子
LAG_RATES_PER_DAY = (1, 10, 100)
LAG_SECONDS = (0, 60, 3600, 86400)
SECONDS_PER_DAY = 86400
ROLE_NAMES = ("perm", "none", "self")
ROLES_FILE = "roles.json"
ROLES_LIVE_FILE = "roles_live.json"
ACL_MAP_FILE = "acl_map.json"
COUNTS_FILE = "f1_counts.json"
LAG_FILE = "central_lag.json"
# 再生の基準の腕（絞り込み無しの H4 の実機相当の再生．Iteration 50）
BASE_H4_RESULTS = Path("results/d0010_a2_h4_base/results.jsonl")


@dataclass(frozen=True)
class AclWorld:
    """全メールの閲覧権限（A0）と持ち主のアドレスの表（A1）．メールの本文は持たない．"""

    names: list[str]
    doc_ids: dict[str, list[str]]
    acls: dict[str, list[frozenset[str]]]
    addresses: dict[str, frozenset[str]]
    acl_of_doc: dict[str, frozenset[str]]
    # 全メールを names の順に並べた通し番号（中央の索引の行と同じ並び）．受信箱ごとの範囲と，アドレス → その見出しに現れるメールの番号
    order: list[str]
    inbox_span: dict[str, tuple[int, int]]
    docs_of_address: dict[str, BoolArray]

    def viewer_of(self, inbox: str) -> Viewer:
        """持ち主 inbox の質問者の権限（A2）．"""
        return Viewer(inbox, self.addresses[inbox])

    def view_mask(self, viewer: Viewer) -> BoolArray:
        """全メール（order の並び）のうち質問者の V(q) の中のものの印（受信箱の全メール ∪ アドレスが見出しにあるメール）．"""
        mask = np.zeros(len(self.order), dtype=bool)
        start, stop = self.inbox_span[viewer.inbox]
        mask[start:stop] = True
        for address in viewer.addresses:
            if address in self.docs_of_address:
                mask |= self.docs_of_address[address]
        return mask

    def in_view(self, viewer: Viewer, doc_id: str) -> bool:
        """メール doc_id が質問者の V(q) の中か（質問者の受信箱のメール，またはアドレスが見出しにあるメール）．"""
        return inbox_of_doc(doc_id) == viewer.inbox or not viewer.addresses.isdisjoint(
            self.acl_of_doc[doc_id]
        )


def load_world(cfg: AtriumConfig, paths: DatasetPaths) -> AclWorld:
    """全受信箱の chunk の見出しから ACL と持ち主のアドレスの表を作る（埋め込みは読まない）．"""
    names = list(cfg.data.require_enronqa().sources)
    doc_ids: dict[str, list[str]] = {}
    acls: dict[str, list[frozenset[str]]] = {}
    for name in names:
        docs = read_inbox(paths, name)
        doc_ids[name] = [d["id"] for d in docs]
        acls[name] = [acl_of(d["content"]) for d in docs]
    acl_of_doc = {d: a for name in names for d, a in zip(doc_ids[name], acls[name], strict=True)}
    order = [d for name in names for d in doc_ids[name]]
    inbox_span: dict[str, tuple[int, int]] = {}
    position = 0
    for name in names:
        inbox_span[name] = (position, position + len(doc_ids[name]))
        position += len(doc_ids[name])
    rows_of_address: dict[str, list[int]] = {}
    for row, d in enumerate(order):
        for address in acl_of_doc[d]:
            rows_of_address.setdefault(address, []).append(row)
    docs_of_address: dict[str, BoolArray] = {}
    for address, rows in rows_of_address.items():
        mask = np.zeros(len(order), dtype=bool)
        mask[rows] = True
        docs_of_address[address] = mask
    return AclWorld(
        names,
        doc_ids,
        acls,
        build_address_table(acls),
        acl_of_doc,
        order,
        inbox_span,
        docs_of_address,
    )


def gate_acl(world: AclWorld, n_perm_questions: int) -> dict[str, Any]:
    """G-ACL：addr を持つ持ち主の数・自分の受信箱のメールの見出しに addr が現れる割合の分布・R_perm の問の数．"""
    shares = {
        name: float(np.mean([not world.addresses[name].isdisjoint(a) for a in world.acls[name]]))
        for name in world.names
    }
    with_addr = [n for n in world.names if world.addresses[n]]
    values = np.asarray([shares[n] for n in with_addr] if with_addr else [0.0])
    median = float(np.median(np.asarray(list(shares.values()))))
    return {
        "n_owners": len(world.names),
        "n_owners_with_address": len(with_addr),
        "owners_without_address": sorted(set(world.names) - set(with_addr)),
        "own_address_share_median_all_owners": median,
        "own_address_share_p10_all_owners": float(np.percentile(list(shares.values()), 10)),
        "own_address_share_median_owners_with_address": float(np.median(values)),
        "n_perm_questions": n_perm_questions,
        "thresholds": {
            "min_owners_with_address": G_ACL_MIN_OWNERS,
            "min_median_share": G_ACL_MIN_MEDIAN_SHARE,
            "min_perm_questions": G_ACL_MIN_PERM_QUESTIONS,
        },
        "passed_owners": len(with_addr) >= G_ACL_MIN_OWNERS,
        "passed_share": median >= G_ACL_MIN_MEDIAN_SHARE,
        "h_f1_judged": n_perm_questions >= G_ACL_MIN_PERM_QUESTIONS,
    }


def viewer_json(viewer: Viewer) -> dict[str, Any]:
    """質問者の表の 1 行（実機の質問者が読む形）．"""
    return {"viewer_inbox": viewer.inbox, "viewer_addresses": sorted(viewer.addresses)}


def build_roles(
    world: AclWorld, gold: Mapping[str, Mapping[str, Any]], qids: Sequence[str], seed: int
) -> dict[str, Any]:
    """H4 の各問の質問者の役．質問の順は qids（`a2_selection.json` の順）．乱数は種 seed の 1 本を質問の順に使う．

    R_perm：正解のメールの ACL に addr が入る持ち主のうち，正解の受信箱の持ち主以外から 1 人．いない問は持たない．
    R_none：addr を持ち，正解のメールの ACL に入らず，正解の受信箱の持ち主でない持ち主から一様に 1 人．
    R_self：正解の受信箱の持ち主．再生は R_none の 600 問と重ならない 600 問．
    """
    rng = random.Random(seed)
    perm: dict[str, Viewer] = {}
    none: dict[str, Viewer] = {}
    for qid in qids:
        g = gold[qid]
        gold_acl = world.acl_of_doc[g["path"]]
        others = [n for n in world.names if n != g["inbox"] and world.addresses[n]]
        holders = [n for n in others if not world.addresses[n].isdisjoint(gold_acl)]
        strangers = [n for n in others if world.addresses[n].isdisjoint(gold_acl)]
        if holders:
            perm[qid] = world.viewer_of(rng.choice(holders))
        if strangers:
            none[qid] = world.viewer_of(rng.choice(strangers))
    none_qids = sorted(rng.sample(sorted(none), min(N_REPLAY_NONE, len(none))))
    rest = sorted(set(qids) - set(none_qids))
    self_qids = sorted(rng.sample(rest, min(N_REPLAY_SELF, len(rest))))
    self_viewers = {q: world.viewer_of(gold[q]["inbox"]) for q in self_qids}
    # 実機の質問者の表は質問 ID ごとに 1 人なので，R_perm の問と重ならない R_none の問から選ぶ
    live_pool = [q for q in none_qids if q not in perm]
    live_none = sorted(rng.sample(live_pool, min(N_LIVE_NONE, len(live_pool))))
    return {
        "seed": seed,
        "n_questions": len(qids),
        "n_perm_eligible": len(perm),
        "n_none_eligible": len(none),
        "perm": {q: viewer_json(v) for q, v in perm.items()},
        "none": {q: viewer_json(none[q]) for q in none_qids},
        "self": {q: viewer_json(v) for q, v in self_viewers.items()},
        "live": {
            "perm": sorted(perm),
            "none": live_none,
            "n_none_overlapping_perm_dropped": len([q for q in none_qids if q in perm]),
        },
    }


def roles_of(doc: Mapping[str, Any], role: str) -> dict[str, Viewer]:
    """roles.json → 役 role の質問 ID → Viewer．"""
    return {
        q: Viewer(v["viewer_inbox"], frozenset(v["viewer_addresses"])) for q, v in doc[role].items()
    }


def live_roles_table(doc: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """実機の質問者の表 roles_live.json（R_perm の全問 ∪ R_none の 200 問）．"""
    out = {q: doc["perm"][q] for q in doc["live"]["perm"]}
    out |= {q: doc["none"][q] for q in doc["live"]["none"]}
    return out


def write_json(path: Path, doc: Mapping[str, Any]) -> None:
    """JSON を書く（インデント付き）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


def h4_qids(selection_doc: Mapping[str, Any]) -> list[str]:
    """H4 の質問 ID（`a2_selection.json` の基準の選択の順）．"""
    return list(selection_doc["selections"]["base"]["holdout4"])


def run_roles(
    cfg: AtriumConfig, paths: DatasetPaths, out_dir: Path, a2_selection: Path
) -> dict[str, Any]:
    """roles 段：acl_map.json・roles.json・roles_live.json を書き，G-ACL と役ごとの問の数を返す．"""
    world = load_world(cfg, paths)
    selection_doc = json.loads(a2_selection.read_text(encoding="utf-8"))
    qids = h4_qids(selection_doc)
    roles = build_roles(world, read_gold(paths), qids, ROLES_SEED)
    gate = gate_acl(world, len(roles["perm"]))
    write_json(out_dir / ACL_MAP_FILE, {n: sorted(a) for n, a in world.addresses.items()})
    write_json(out_dir / ROLES_FILE, roles)
    write_json(out_dir / ROLES_LIVE_FILE, live_roles_table(roles))
    write_json(out_dir / "g_acl.json", gate)
    return {
        "G_ACL": gate,
        "n_questions": roles["n_questions"],
        "n_perm": len(roles["perm"]),
        "n_none_replay": len(roles["none"]),
        "n_self_replay": len(roles["self"]),
        "n_live_perm": len(roles["live"]["perm"]),
        "n_live_none": len(roles["live"]["none"]),
        "n_none_overlapping_perm_dropped": roles["live"]["n_none_overlapping_perm_dropped"],
    }


# ── D1：権限の外へ渡る文書 ────────────────────────────────────────────────────


def count_p2p_exposure(
    world: AclWorld, rows: Mapping[str, Mapping[str, Any]], viewers: Mapping[str, Viewer]
) -> dict[str, Any]:
    """今の主構成（絞り込み無し）の質問者へ渡った文脈の文書（3 候補の和）のうち V(q) の外のものを数える．

    委託先の GPU の PC には，各候補の文脈（質問者へ渡るものと同じ文書）が渡る（`docs_exposed_by_source` の和と一致することを確かめる）．
    """
    per_question: list[tuple[int, int]] = []
    outside_unique: set[str] = set()
    docs_unique: set[str] = set()
    to_delegate = 0
    consistent = True
    for qid, viewer in viewers.items():
        row = rows[qid]
        docs = [d for c in row["owner_answer"]["candidates"] for d in c["context_doc_ids"]]
        outside = [d for d in docs if not world.in_view(viewer, d)]
        per_question.append((len(docs), len(outside)))
        docs_unique.update(docs)
        outside_unique.update(outside)
        to_delegate += len(docs)
        consistent &= len(docs) == sum(row.get("docs_exposed_by_source", {}).values())
    totals = np.asarray(per_question)
    n = len(per_question)
    return {
        "n_questions": n,
        "docs_per_question_mean": float(totals[:, 0].mean()),
        "outside_docs_per_question_mean": float(totals[:, 1].mean()),
        "outside_share_of_docs": float(totals[:, 1].sum() / totals[:, 0].sum()),
        "share_of_questions_with_outside_doc": float((totals[:, 1] > 0).mean()),
        "n_unique_docs": len(docs_unique),
        "n_unique_outside_docs": len(outside_unique),
        "docs_to_delegate_gpu_total": to_delegate,
        "docs_to_delegate_gpu_outside": int(totals[:, 1].sum()),
        "delegate_docs_equal_docs_exposed_by_source": bool(consistent),
    }


@dataclass(frozen=True)
class CentralIndexView:
    """中央 C*（全メールの 1 つの BM25 の索引．`CentralIndex.from_corpus` と同じ文書の並び・統計）．"""

    doc_ids: list[str]
    index: Bm25Index

    def scores(self, question: str) -> Any:
        """質問の語に対する全文書の BM25 の得点．"""
        return self.index.scores(tokenize(question))


def load_central(cfg: AtriumConfig, paths: DatasetPaths) -> CentralIndexView:
    """全受信箱の content から BM25 の索引を作る（`retrieval.central_context: bm25` の C* と同じ．順序は data.enronqa.sources）．"""
    doc_ids: list[str] = []
    contents: list[str] = []
    for name in cfg.data.require_enronqa().sources:
        for d in read_inbox(paths, name):
            doc_ids.append(d["id"])
            contents.append(d["content"])
    return CentralIndexView(doc_ids, Bm25Index(tokenize(c) for c in contents))


def count_central_exposure(
    world: AclWorld,
    central: CentralIndexView,
    questions: Mapping[str, str],
    viewers: Mapping[str, Viewer],
) -> dict[str, Any]:
    """中央 C*（絞り込み無し）の上位 5 通のうち V(q) の外のもの．中央の運用者は全メールを持つ（併記）．"""
    outside_counts: list[int] = []
    outside_unique: set[str] = set()
    for qid, viewer in viewers.items():
        top = ranked_indices(central.scores(questions[qid]), CENTRAL_TOP_K)
        inside = world.view_mask(viewer)
        outside = [central.doc_ids[int(i)] for i in top if not inside[int(i)]]
        outside_counts.append(len(outside))
        outside_unique.update(outside)
    arr = np.asarray(outside_counts)
    return {
        "n_questions": len(outside_counts),
        "top_k": CENTRAL_TOP_K,
        "outside_docs_per_question_mean": float(arr.mean()),
        "outside_share_of_docs": float(arr.sum() / (CENTRAL_TOP_K * len(arr))),
        "share_of_questions_with_outside_doc": float((arr > 0).mean()),
        "n_unique_outside_docs": len(outside_unique),
        "operator_holds_docs": len(central.doc_ids),
    }


def question_texts(paths: DatasetPaths, split: str) -> dict[str, str]:
    """分割の質問 ID → 質問文．"""
    from atrium.benchmarks import load_questions
    from atrium.data_enronqa import QUESTION_FILES

    return {
        q.qid: q.question for q in load_questions(paths.questions.parent / QUESTION_FILES[split])
    }


def run_count(cfg: AtriumConfig, paths: DatasetPaths, out_dir: Path) -> dict[str, Any]:
    """count 段：D1（役ごとの P2P 主構成・中央 C*・中央の索引の権限絞り込み L = 0 の渡る文書）を f1_counts.json に書く．"""
    world = load_world(cfg, paths)
    roles = json.loads((out_dir / ROLES_FILE).read_text(encoding="utf-8"))
    rows = {r["qid"]: r for r in read_results(BASE_H4_RESULTS) if r.get("error") is None}
    questions = question_texts(paths, "holdout4")
    central = load_central(cfg, paths)
    out: dict[str, Any] = {"definition": "docs given to the requester outside V(q) (A0-A2)"}
    for role in ROLE_NAMES:
        viewers = {q: v for q, v in roles_of(roles, role).items() if q in rows}
        out[role] = {
            "p2p_no_filter": count_p2p_exposure(world, rows, viewers),
            "central_cstar_no_filter": count_central_exposure(world, central, questions, viewers),
        }
        # 索引の権限で検索の前に絞る中央（L = 0）は V(q) の中だけから上位 5 通を返すので，外へ渡る文書は 0 になる
        returned = []
        for qid, viewer in viewers.items():
            scores = central.scores(questions[qid])
            top = ranked_indices(scores[world.view_mask(viewer)], CENTRAL_TOP_K)
            returned.append(len(top))
        out[role]["central_cstar_acl_L0"] = {
            "outside_docs_per_question_mean": 0.0,
            "docs_returned_per_question_mean": float(np.mean(returned)),
            "n_questions": len(returned),
        }
    write_json(out_dir / COUNTS_FILE, out)
    return out


# ── D2：中央の同期の遅れ L の曲線 ─────────────────────────────────────────────


def stale_leak_per_query(
    world: AclWorld,
    central: CentralIndexView,
    question: str,
    viewer: Viewer,
    gold_inbox: str,
) -> int:
    """R_perm の質問者 q が，正解の受信箱のうち q が ACL に入る全メールの権限を失った後，古い V(q) の上の C* の上位 5 通のうち取り消された文書の数．"""
    revoked = {
        d
        for d, a in zip(world.doc_ids[gold_inbox], world.acls[gold_inbox], strict=True)
        if not viewer.addresses.isdisjoint(a)
    }
    stale_pool = np.flatnonzero(world.view_mask(viewer))
    top = stale_pool[ranked_indices(central.scores(question)[stale_pool], CENTRAL_TOP_K)]
    return sum(central.doc_ids[int(i)] in revoked for i in top)


def run_central_lag(cfg: AtriumConfig, paths: DatasetPaths, out_dir: Path) -> dict[str, Any]:
    """central-lag 段：a（取り消し 1 回後の古い問 1 回で渡る取り消し済みの文書の数の平均）と，L × r の期待値・Monte Carlo（種 51）を central_lag.json に書く．"""
    world = load_world(cfg, paths)
    roles = json.loads((out_dir / ROLES_FILE).read_text(encoding="utf-8"))
    gold = read_gold(paths)
    questions = question_texts(paths, "holdout4")
    central = load_central(cfg, paths)
    leaks = {
        qid: stale_leak_per_query(world, central, questions[qid], viewer, gold[qid]["inbox"])
        for qid, viewer in roles_of(roles, "perm").items()
    }
    values = np.asarray(list(leaks.values()), dtype=np.float64)
    mean_a = float(values.mean())
    rng = np.random.default_rng(ROLES_SEED)
    table = []
    for rate in LAG_RATES_PER_DAY:
        for lag in LAG_SECONDS:
            expected_queries = rate * lag / SECONDS_PER_DAY
            stale_queries = rng.poisson(expected_queries, size=len(values))
            simulated = stale_queries * values
            table.append(
                {
                    "rate_per_day": rate,
                    "lag_s": lag,
                    "expected_stale_queries": expected_queries,
                    "expected_leaked_docs_per_revocation": mean_a * expected_queries,
                    "monte_carlo_mean_leaked_docs_per_revocation": float(simulated.mean()),
                    "monte_carlo_standard_error": float(
                        simulated.std(ddof=1) / np.sqrt(len(values))
                    ),
                    "monte_carlo_share_of_revocations_with_leak": float((simulated > 0).mean()),
                }
            )
    result = {
        "seed": ROLES_SEED,
        "n_revocation_events": len(values),
        "a_leaked_docs_per_stale_query_mean": mean_a,
        "a_share_of_events_with_leak": float((values > 0).mean()),
        "a_distribution": {str(k): int((values == k).sum()) for k in range(CENTRAL_TOP_K + 1)},
        "p2p_leaked_docs": 0,
        "p2p_note": "P2P nodes hold the current ACL (lag 0 by design; confirmed by G-F and G-LIVE)",
        "table": table,
    }
    write_json(out_dir / LAG_FILE, result)
    return result
