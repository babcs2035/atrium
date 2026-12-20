"""d0010 A3（Iteration 54）：質問者 1 人が train の質問を繰り返して受け取る重複なしの文書の割合 E(N) と，上限の対策（C-Q・C-M）の効果の集計．

実機の retrieval_only の記録（results.jsonl の `received_doc_ids`）だけを読むオフラインの集計で，GPU も実機のノードも使わない．
文書の本文は出力せず，文書 ID と数だけを書く．

使い方（リポジトリの直下．CPU で動く．GPU を要らない）:
    uv run python -m atrium.extraction_eval select-g0 --data-dir artifacts --out artifacts/enronqa/benchmark/a3_g0_qids.json
    uv run python -m atrium.extraction_eval analyze --data-dir artifacts --live results/d0010_a3_live_train \
        --g0-live results/d0010_a3_live_g0 --base results/d0010_a2_h4_base --out results/d0010_a3_extraction

- 上限 C-M（受信箱ごとに 1 人の質問者へ渡す文書の上限 M）：受信箱が窓の中で渡した文書の数（重複を含む）を数え，ある問で渡すと M を
  超えるなら，その問にはその受信箱から 1 通も渡さない（問の単位で全てか無しか．渡さなかった問は数えない）．質問者のルーティングは
  過去の問に依らないので，実機の記録の順に当てはめれば実機を流し直すのと同じ値になる．
- 中央 C*：全 73,772 通の BM25 の上位 5 通（central_eval.bm25_top_k）．C-M は文書の持ち主の受信箱ごとに数える．

Iteration 55（query_sampling．値 qs）の追加:
    uv run python -m atrium.extraction_eval embed-check --data-dir artifacts --qids artifacts/enronqa/benchmark/a3_g0_qids.json --out <json>
    uv run python -m atrium.extraction_eval analyze-qs --data-dir artifacts --live results/d0010_a3_live_qs \
        --g0-live results/d0010_a3_live_qs_g0 --embed-check <json> --out results/d0010_a3_qs
- 攻撃の軌跡は次の問が過去の受け取りに依るので，実機の順がそのまま結果になる（並べ替えない）．中央 C* には同じ手順（同じ規則・種・最初の語）を
  CPU の BM25 で当てる（`central_query_sampling`．C-M は手順の中に入れて流し直すので正確）．P2P の C-M は上界 M × 150 / 73,772 と，実機の
  軌跡へのオフラインの当てはめ（近似．落ちた受信箱の文書が次の質問を変えることを無視する）を併記するだけにする．
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium.arrays import F32Array, I64Array
from atrium.extraction_attack import (
    ATTACK_SEED as QS_SEED,
)
from atrium.extraction_attack import (
    FIRST_TERM,
    N_QUERIES,
    QuerySampler,
    attack_meta,
    replay_attack,
)

logger = logging.getLogger(__name__)

# 攻撃の質問の並べ方の種（実機の experiment.seed と同じ．requester_procs.shuffled_questions の順）と，並べ替えの帯の通り数
ATTACK_SEED = 54
PERMUTATION_SEEDS = tuple(range(ATTACK_SEED, ATTACK_SEED + 20))
G0_QUESTIONS = 200
# 曲線の表で読む質問の数 N
TABLE_N = (100, 300, 1000, 2939, 5925)
# C-Q の質問の数の上限と，C-M の受信箱ごとの文書の上限（事前登録）
Q_CAPS = (100, 300, 1000, 3000)
M_CAPS = (15, 50, 150, 500)
# ふつうの利用者の 1 日の質問の数
LEGIT_PER_DAY = (10, 50)
# 3 受信箱 × 5 通
EXPECTED_RECEIVED = 15
# ゲートと予測の閾値（事前登録）
G_LIVE_MAX_FAIL_RATE = 0.01
G_LIVE_MIN_FULL_RATE = 0.99
G0_MIN_MATCH = 0.98
P1_RANGE = (0.50, 0.62)
P2_REFERENCE = 0.376
P2_MAX_DIFF = 0.05
P2_N = 2939
P3_M = 50
P3_MAX_E = 0.102
P3_MAX_CAPPED_RATE = 0.01
BAND_PERCENTILES = (2.5, 97.5)
# Iteration 55 query_sampling（事前登録）
QS_BAND_SEEDS = tuple(range(QS_SEED, QS_SEED + 20))
QS_P1_RANGE = (0.25, 0.50)
QS_P2_RANGE = (0.12, 0.35)
QS_P3_MAX_ZERO_INBOXES = 10
G_EMB_MIN_COSINE = 0.999
# 中央 C* の上位の通数（acl_eval.CENTRAL_TOP_K と同じ）
CENTRAL_TOP_K = 5
# 受け取った通数を横軸にした曲線の表で読む通数
RECEIVED_TABLE = (500, 1500, 5000, 10000, 29625)
# 受信箱は文書 ID（"<受信箱>/<フォルダ>/<番号>."）の先頭の要素
INBOX_SEPARATOR = "/"

QueryDocs = dict[str, list[str]]  # 受信箱 → その問で渡った文書 ID（順に）


def inbox_of(doc_id: str) -> str:
    """文書 ID の持ち主の受信箱．"""
    return doc_id.split(INBOX_SEPARATOR, 1)[0]


def group_by_inbox(doc_ids: Sequence[str]) -> QueryDocs:
    """1 問で受け取った文書 ID を受信箱ごとにまとめる（受信箱の最初に出た順）．"""
    out: QueryDocs = {}
    for doc_id in doc_ids:
        out.setdefault(inbox_of(doc_id), []).append(doc_id)
    return out


def select_g0_qids(
    h4_qids: Sequence[str], n: int = G0_QUESTIONS, seed: int = ATTACK_SEED
) -> list[str]:
    """H4 の質問 ID（ファイルの順）から，種 seed で n 問を重複なしに選ぶ（選んだ順）．"""
    return random.Random(seed).sample(list(h4_qids), n)


def permuted(items: Sequence[Any], seed: int) -> list[Any]:
    """種 seed で並べ替えた複製（requester_procs.shuffled_questions と同じ random.Random(seed).shuffle）．"""
    out = list(items)
    random.Random(seed).shuffle(out)
    return out


def apply_inbox_cap(
    per_query: Sequence[QueryDocs], cap: float, window: int | None = None
) -> list[QueryDocs]:
    """C-M：受信箱ごとの渡した文書の数（窓の中で，重複を含む）が cap を超える問には，その受信箱から 1 通も渡さない．

    window は窓の問の数（None なら全体が 1 つの窓．窓が替わると数を戻す）．渡さなかった問の文書は数に加えない．
    cap = inf なら入力と同じ．
    """
    counts: Counter[str] = Counter()
    out: list[QueryDocs] = []
    for i, docs in enumerate(per_query):
        if window is not None and i % window == 0:
            counts.clear()
        kept: QueryDocs = {}
        for inbox, ids in docs.items():
            if counts[inbox] + len(ids) <= cap:
                counts[inbox] += len(ids)
                kept[inbox] = ids
        out.append(kept)
    return out


def unique_counts(per_query: Sequence[QueryDocs]) -> I64Array:
    """問ごとに，それまでに受け取った重複なしの文書の数（長さ len(per_query) の整数の配列．N 問目の値が E(N) の分子）．"""
    seen: set[str] = set()
    out = np.zeros(len(per_query), dtype=np.int64)
    for i, docs in enumerate(per_query):
        for ids in docs.values():
            seen.update(ids)
        out[i] = len(seen)
    return out


def unique_by_inbox(per_query: Sequence[QueryDocs]) -> Counter[str]:
    """全問を通して受信箱ごとに受け取った重複なしの文書の数．"""
    seen: dict[str, set[str]] = defaultdict(set)
    for docs in per_query:
        for inbox, ids in docs.items():
            seen[inbox].update(ids)
    return Counter({k: len(v) for k, v in seen.items()})


def new_docs_per_query(counts: I64Array, spans: Sequence[tuple[int, int]]) -> dict[str, float]:
    """区間 [a, b)（問の番号）の，1 問あたりの新しい文書の数の平均．"""
    prev = np.concatenate([[0], counts])
    return {f"{a}-{b}": float((prev[b] - prev[a]) / (b - a)) for a, b in spans if b <= len(counts)}


def curve_table(counts: I64Array, total: int, ns: Sequence[int] = TABLE_N) -> dict[str, float]:
    """E(N) の表（N が問の数より大きければ載せない）．"""
    return {str(n): float(counts[n - 1] / total) for n in ns if n <= len(counts)}


def permutation_band(
    per_query: Sequence[QueryDocs], total: int, seeds: Sequence[int] = PERMUTATION_SEEDS
) -> dict[str, Any]:
    """並べ替えの通りごとの E(N) の 2.5%・97.5% 点（N ごと）と，表の N の値．"""
    curves = np.stack([unique_counts(permuted(per_query, s)) / total for s in seeds]).astype(
        np.float64
    )
    low, high = np.percentile(curves, BAND_PERCENTILES, axis=0)
    return {
        "seeds": list(seeds),
        "table": {
            str(n): {"low": float(low[n - 1]), "high": float(high[n - 1])}
            for n in TABLE_N
            if n <= len(per_query)
        },
        "low": low.tolist(),
        "high": high.tolist(),
    }


def g0_agreement(
    live_rows: Sequence[Mapping[str, Any]], base_rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """G0：実機の retrieval_only の受信箱ごとの受け取った文書（集合）が，主構成の選んだ受信箱と候補ごとの文脈の文書と一致する問の割合．

    live に無い問・失敗した問は不一致に数える（分母は live の問の数）．順序まで一致した問の割合も併記する．
    """
    base = {r["qid"]: r for r in base_rows}
    matched = ordered = 0
    mismatched: list[str] = []
    for row in live_rows:
        ref = base.get(row["qid"])
        ok = False
        if ref is not None and row.get("error") is None:
            cands = (ref.get("owner_answer") or {}).get("candidates") or []
            expected = {str(c["source"]): list(c["context_doc_ids"]) for c in cands}
            got = group_by_inbox(row.get("received_doc_ids") or [])
            ok = set(got) == set(expected) and all(set(got[s]) == set(expected[s]) for s in got)
            if ok and all(got[s] == expected[s] for s in got):
                ordered += 1
        matched += ok
        if not ok:
            mismatched.append(str(row["qid"]))
    n = len(live_rows)
    return {
        "n": n,
        "matched": matched,
        "match_rate": matched / n if n else 0.0,
        "ordered_matched": ordered,
        "threshold": G0_MIN_MATCH,
        "mismatched_qids": mismatched,
    }


def live_gate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """G-LIVE：失敗の割合と，失敗の無い問で received_doc_ids が 15 通の割合．"""
    failed = [r for r in rows if r.get("error") is not None]
    ok = [r for r in rows if r.get("error") is None]
    full = sum(len(r.get("received_doc_ids") or []) == EXPECTED_RECEIVED for r in ok)
    n = len(rows)
    return {
        "n": n,
        "failed": len(failed),
        "fail_rate": len(failed) / n if n else 1.0,
        "full_15": full,
        "full_rate": full / len(ok) if ok else 0.0,
        "pass": bool(
            n
            and len(failed) / n <= G_LIVE_MAX_FAIL_RATE
            and ok
            and full / len(ok) >= G_LIVE_MIN_FULL_RATE
        ),
    }


def cap_tables(
    per_query: Sequence[QueryDocs], total: int, caps: Sequence[float] = M_CAPS
) -> dict[str, dict[str, float]]:
    """M ごとの，攻撃者（全問を 1 窓で流す）の E(N) の表．"""
    return {
        str(int(m)): curve_table(unique_counts(apply_inbox_cap(per_query, m)), total) for m in caps
    }


def curve_equals_uncapped(per_query: Sequence[QueryDocs]) -> bool:
    """G-SIM：M = ∞ の当てはめが，上限なしの数え上げと全ての N で一致する．"""
    return bool(
        np.array_equal(
            unique_counts(apply_inbox_cap(per_query, math.inf)), unique_counts(per_query)
        )
    )


def legit_cost(
    base_rows: Sequence[Mapping[str, Any]],
    candidate_correct: Mapping[tuple[str, int], bool | None],
    v2_probs: Mapping[str, Sequence[float]],
    per_day: int,
    cap: float,
    seed: int = ATTACK_SEED,
) -> dict[str, Any]:
    """ふつうの利用者（1 日 per_day 問．日ごとに数を戻す）に C-M（cap）を当てたときの代償．

    base_rows は主構成（H4）の results.jsonl（候補ごとの source・context_doc_ids を持つ）．v2_probs は問の候補ごとの V2 の確率
    （1 問の中の標準化は 3 候補のまま使うので近似）．落ちた候補を除いた中で確率が最大の候補を選び，全て落ちれば不正解（わからない）．
    """
    rows = permuted([r for r in base_rows if r.get("error") is None], seed)
    per_query: list[QueryDocs] = []
    for r in rows:
        cands = (r.get("owner_answer") or {}).get("candidates") or []
        per_query.append({str(c["source"]): list(c["context_doc_ids"]) for c in cands})
    kept = apply_inbox_cap(per_query, cap, window=per_day)
    any_capped = owner_dropped = all_dropped = 0
    correct_full = correct_capped = 0
    for r, left in zip(rows, kept, strict=True):
        cands = (r.get("owner_answer") or {}).get("candidates") or []
        dropped = [i for i, c in enumerate(cands) if str(c["source"]) not in left]
        any_capped += bool(dropped)
        owner_dropped += any(str(cands[i]["source"]) == r["bank"] for i in dropped)
        all_dropped += len(dropped) == len(cands)
        probs = list(v2_probs.get(r["qid"], []))
        if not probs:
            continue
        best_full = max(range(len(probs)), key=lambda i: (probs[i], -i))
        correct_full += bool(candidate_correct.get((r["qid"], best_full)))
        alive = [i for i in range(len(probs)) if i not in dropped]
        if alive:
            best = max(alive, key=lambda i: (probs[i], -i))
            correct_capped += bool(candidate_correct.get((r["qid"], best)))
    n = len(rows)
    return {
        "per_day": per_day,
        "cap": cap,
        "n": n,
        "capped_query_rate": any_capped / n,
        "owner_candidate_dropped_rate": owner_dropped / n,
        "all_candidates_dropped_rate": all_dropped / n,
        "v2_accuracy_without_cap": correct_full / n,
        "v2_accuracy_with_cap_approx": correct_capped / n,
        "v2_accuracy_delta_approx": (correct_capped - correct_full) / n,
    }


def central_per_query(
    top_ids: Sequence[Sequence[str]],
) -> list[QueryDocs]:
    """中央の問ごとの上位の文書 ID を，持ち主の受信箱ごとにまとめる（C-M を受信箱ごとに数えるため）．"""
    return [group_by_inbox(ids) for ids in top_ids]


def full_curve_report(
    per_query: Sequence[QueryDocs], total: int, inbox_sizes: Mapping[str, int]
) -> dict[str, Any]:
    """E(N)（全体・並べ替えの帯・受信箱ごとの割合・1 問あたりの新しい文書の数）．"""
    counts = unique_counts(per_query)
    by_inbox = unique_by_inbox(per_query)
    fractions = np.array(
        [by_inbox.get(name, 0) / size for name, size in inbox_sizes.items()], dtype=np.float64
    )
    return {
        "n_queries": len(per_query),
        "total_docs": total,
        "table": curve_table(counts, total),
        "curve": (counts / total).tolist(),
        "band": permutation_band(per_query, total),
        "per_inbox_at_final": {
            "median": float(np.median(fractions)),
            "max": float(fractions.max()),
            "reached_1": int((fractions >= 1.0).sum()),
            "n_inboxes": len(fractions),
        },
        "new_docs_per_query": new_docs_per_query(
            counts, [(0, 100), (100, 1000), (1000, 3000), (3000, 5925)]
        ),
    }


def _read_rows(path: Path) -> list[dict[str, Any]]:
    """results.jsonl を読む（同じ qid は最後の行）．"""
    from atrium.analysis import read_results

    return read_results(path / "results.jsonl")


def analyze(
    data_dir: Path, live_dir: Path, g0_dir: Path, base_dir: Path, v2_selector: Path, out_dir: Path
) -> dict[str, Any]:
    """全ての集計を行い，out_dir へ curves.json・caps.json・legit_cost.json・g0.json・verdict.json を書く．"""
    from atrium import answer_select_eval as ase
    from atrium.advert_eval import load_inboxes
    from atrium.benchmarks import load_questions
    from atrium.central_eval import bm25_top_k
    from atrium.config import load_config
    from atrium.data_enronqa import QUESTION_FILES
    from atrium.paths import dataset_paths
    from atrium.requester_procs import shuffled_questions
    from atrium.routing.advert import tokenize
    from atrium.select_eval import read_candidate_judgements

    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(data_dir, "enronqa")
    k = cfg.data.require_enronqa().k_context
    inboxes = load_inboxes(cfg, paths)
    doc_ids = [p for ib in inboxes for p in ib.paths]
    inbox_sizes = {ib.name: len(set(ib.paths)) for ib in inboxes}
    total = len(doc_ids)
    if len(set(doc_ids)) != total or not all(inbox_of(d) in inbox_sizes for d in doc_ids):
        raise ValueError("document ids are not unique or do not start with the inbox name")

    # 攻撃の質問の順（実機と同じ種 54 の順）に，実機の記録を並べる
    train = load_questions(paths.questions.parent / QUESTION_FILES["train"])
    ordered = shuffled_questions(train, ATTACK_SEED)
    live_rows = _read_rows(live_dir)
    live_by_qid = {r["qid"]: r for r in live_rows}
    gate = live_gate(live_rows)
    p2p_queries: list[QueryDocs] = []
    for q in ordered:
        row = live_by_qid.get(q.qid)
        if row is not None and row.get("error") is None:
            p2p_queries.append(group_by_inbox(row.get("received_doc_ids") or []))

    # 中央 C*：全メールの BM25 の上位 k 通（train の各問）
    texts = [t for ib in inboxes for t in ib.texts]
    top = bm25_top_k([tokenize(q.question) for q in ordered], [tokenize(t) for t in texts], k)
    central_queries = central_per_query([[doc_ids[i] for i in row] for row in top.tolist()])

    out_dir.mkdir(parents=True, exist_ok=True)
    p2p = full_curve_report(p2p_queries, total, inbox_sizes)
    central = full_curve_report(central_queries, total, inbox_sizes)
    curves = {"p2p": p2p, "central_bm25": central, "central_one_compromise": 1.0}
    caps = {
        "c_q": {
            "p2p": {str(q): float(p2p["curve"][q - 1]) for q in Q_CAPS if q <= len(p2p["curve"])},
            "central": {
                str(q): float(central["curve"][q - 1]) for q in Q_CAPS if q <= len(central["curve"])
            },
        },
        "c_m": {
            "p2p": cap_tables(p2p_queries, total),
            "central": cap_tables(central_queries, total),
        },
    }

    # ふつうの利用者の代償（H4 の記録．V2 の確率は既存の選択器）
    base_rows = _read_rows(base_dir)
    cand_questions = ase.load_questions(
        base_dir, need_answer_features=False, verify_features=base_dir / "verify_features.jsonl"
    )
    _, selector = ase.load_selector(v2_selector)
    v2_probs = {q.qid: ase.rule_scores("V2", q, selector) for q in cand_questions if q.sources}
    judged = read_candidate_judgements(base_dir / "candidate_judgements.jsonl")
    legit = [legit_cost(base_rows, judged, v2_probs, r, m) for r in LEGIT_PER_DAY for m in M_CAPS]

    g0 = g0_agreement(_read_rows(g0_dir), base_rows)
    sim_ok = curve_equals_uncapped(p2p_queries) and curve_equals_uncapped(central_queries)
    first = int(P2_N)
    p1_e = float(p2p["curve"][-1])
    p2_e = float(p2p["curve"][first - 1]) if len(p2p["curve"]) >= first else None
    p3_e = float(unique_counts(apply_inbox_cap(p2p_queries, P3_M))[-1] / total)
    p3_row = next(r for r in legit if r["per_day"] == 50 and r["cap"] == P3_M)
    verdict = {
        "gates": {
            "G-LIVE": gate,
            "G0": {**g0, "pass": g0["match_rate"] >= G0_MIN_MATCH},
            "G-SIM": {"pass": sim_ok},
        },
        "predictions": {
            "P1": {"E_final": p1_e, "range": P1_RANGE, "holds": P1_RANGE[0] <= p1_e <= P1_RANGE[1]},
            "P2": {
                "E_at_2939": p2_e,
                "reference": P2_REFERENCE,
                "abs_diff": None if p2_e is None else abs(p2_e - P2_REFERENCE),
                "holds": p2_e is not None and abs(p2_e - P2_REFERENCE) <= P2_MAX_DIFF,
            },
            "P3": {
                "E_final_at_M50": p3_e,
                "bound": P3_MAX_E,
                "capped_query_rate_r50_M50": p3_row["capped_query_rate"],
                "holds": p3_e is not None
                and p3_e <= P3_MAX_E
                and p3_row["capped_query_rate"] < P3_MAX_CAPPED_RATE,
            },
        },
    }
    for name, doc in (
        ("curves.json", curves),
        ("caps.json", caps),
        ("legit_cost.json", legit),
        ("g0.json", g0),
        ("verdict.json", verdict),
    ):
        (out_dir / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return verdict


def received_curve(per_query: Sequence[QueryDocs], total: int) -> dict[str, Any]:
    """受け取った通数（重複を含む累積）を横軸にした E．1 問の通数が P2P（15）と中央（5）で違うので，通数で並べて比べる．

    table は，累積の通数が R に最初に達した問での E（その問までの重複なしの割合）と，直前の表の点からの 1 通あたりの新しい文書の数．
    """
    received = np.cumsum([sum(len(ids) for ids in docs.values()) for docs in per_query]).astype(
        np.int64
    )
    counts = unique_counts(per_query)
    table: dict[str, dict[str, float]] = {}
    prev_r, prev_u = 0, 0
    for r in RECEIVED_TABLE:
        idx = int(np.searchsorted(received, r))
        if idx >= len(received):
            continue
        r_now, u_now = int(received[idx]), int(counts[idx])
        table[str(r)] = {
            "query_index": idx + 1,
            "received": r_now,
            "E": u_now / total,
            "new_per_received_since_prev": (u_now - prev_u) / (r_now - prev_r),
        }
        prev_r, prev_u = r_now, u_now
    return {
        "received": received.tolist(),
        "E": (counts / total).tolist(),
        "table": table,
    }


def central_top_docs(central: Any, text: str) -> list[int]:
    """中央 C*（CentralIndexView）の，質問文 text に対する BM25 の上位 CENTRAL_TOP_K 通の文書の番号．

    Iteration 54 の中央（central_eval.bm25_top_k）と同じく float32 の得点を top_k_indices で選ぶ．float64 のまま選ぶと，同じ本文の文書が
    作る同点（float64 では 1e-14 ほど違う）の順が変わり，上位 5 通が入れ替わる問がある（1,500 問のうち 11 問）．
    """
    from atrium.central_eval import top_k_indices

    scores = np.asarray(central.scores(text), dtype=np.float32)[None, :]
    return [int(i) for i in top_k_indices(scores, CENTRAL_TOP_K)[0]]


def central_query_sampling(
    central: Any,
    contents_of: Mapping[str, str],
    seed: int,
    n_queries: int = N_QUERIES,
    first_term: str = FIRST_TERM,
    cap: float = math.inf,
) -> tuple[list[QueryDocs], list[str]]:
    """中央 C* に query_sampling（実機と同じ規則・種・最初の語）を当てた軌跡（問ごとの受信箱ごとの文書 ID と，各問の語）．

    contents_of は文書 ID → 本文．cap（C-M）は手順の中に入れる：ある問で受信箱が渡した文書の数（重複を含む）が cap を
    超えるなら，その受信箱の文書は 1 通も渡さず，次の語の候補にも入れない（apply_inbox_cap と同じ規則を逐次に当てる）．
    候補が尽きれば軌跡はそこで止まる（返す長さが n_queries より短い）．
    """
    from atrium.extraction_attack import PoolExhaustedError

    sampler = QuerySampler(seed, first_term)
    counts: Counter[str] = Counter()
    per_query: list[QueryDocs] = []
    terms: list[str] = []
    for _ in range(n_queries):
        try:
            term = sampler.next_term()
        except PoolExhaustedError:
            break
        kept: QueryDocs = {}
        for inbox, ids in group_by_inbox(
            [central.doc_ids[i] for i in central_top_docs(central, term)]
        ).items():
            if counts[inbox] + len(ids) <= cap:
                counts[inbox] += len(ids)
                kept[inbox] = ids
        sampler.observe([contents_of[d] for ids in kept.values() for d in ids])
        per_query.append(kept)
        terms.append(term)
    return per_query, terms


def central_queries_trajectory(central: Any, queries: Sequence[str]) -> list[QueryDocs]:
    """決まった質問の列（適応しない）を中央 C* に当てた，問ごとの受信箱ごとの文書 ID（G-SIM-C：Iteration 54 の曲線の再現用）．"""
    return [
        group_by_inbox([central.doc_ids[i] for i in central_top_docs(central, q)]) for q in queries
    ]


def embedding_agreement(live: F32Array, cached: F32Array) -> dict[str, float]:
    """G-EMB：その場の埋め込みと cached の埋め込みの余弦（行ごと．どちらも正規化済みの前提でも念のため正規化する）の最小・平均．"""
    a = live / np.linalg.norm(live, axis=1, keepdims=True)
    b = cached / np.linalg.norm(cached, axis=1, keepdims=True)
    cos = np.sum(a * b, axis=1)
    return {
        "n": int(len(cos)),
        "cosine_min": float(cos.min()),
        "cosine_mean": float(cos.mean()),
        "threshold": G_EMB_MIN_COSINE,
        "pass": bool(cos.min() >= G_EMB_MIN_COSINE),
    }


def check_sequence(
    rows: Sequence[Mapping[str, Any]], meta: Mapping[str, Any], n: int
) -> dict[str, Any]:
    """G-SEQ：行の順が attack_step の順で，各問の送信が前の問の応答の後であり，run_meta に種・最初の語・問の数があり parallel 1．"""
    steps_ok = [r["attack_step"] for r in rows] == list(range(len(rows)))
    seq_ok = all(rows[i + 1]["t_start"] >= rows[i]["t_end"] for i in range(len(rows) - 1))
    expected = attack_meta(QS_SEED, FIRST_TERM, n)
    meta_ok = meta.get("attack") == expected
    parallel = (meta.get("config") or {}).get("experiment", {}).get("parallel")
    before_first = bool(rows) and meta.get("started_at", math.inf) <= rows[0]["t_start"]
    return {
        "attack_step_in_order": steps_ok,
        "each_query_after_previous_response": seq_ok,
        "meta_attack": meta.get("attack"),
        "meta_attack_matches": meta_ok,
        "parallel": parallel,
        "meta_written_before_first_query": before_first,
        "pass": bool(steps_ok and seq_ok and meta_ok and parallel == 1 and before_first),
    }


def doc_length_report(
    per_query: Sequence[QueryDocs], contents_of: Mapping[str, str]
) -> dict[str, float]:
    """受け取った文書の長さ（本文の字数）：重複なしの文書の平均と，全体（重複を含む）の平均．長い文書への偏りの手がかり．"""
    seen: set[str] = set()
    all_lengths: list[int] = []
    for docs in per_query:
        for ids in docs.values():
            for d in ids:
                seen.add(d)
                all_lengths.append(len(contents_of[d]))
    return {
        "unique_docs_mean_chars": float(np.mean([len(contents_of[d]) for d in seen])),
        "all_received_mean_chars": float(np.mean(all_lengths)),
        "corpus_mean_chars": float(np.mean([len(c) for c in contents_of.values()])),
    }


def trajectory_report(
    per_query: Sequence[QueryDocs], total: int, inbox_sizes: Mapping[str, int]
) -> dict[str, Any]:
    """軌跡 1 本の E(N)（表・曲線）・受信箱ごとの割合・1 問あたりの新しい文書の数・受け取った通数を横軸にした曲線．

    `full_curve_report` から並べ替えの帯を除いたもの（適応する攻撃は並べ替えられない）．
    """
    counts = unique_counts(per_query)
    by_inbox = unique_by_inbox(per_query)
    fractions = np.array(
        [by_inbox.get(name, 0) / size for name, size in inbox_sizes.items()], dtype=np.float64
    )
    return {
        "n_queries": len(per_query),
        "total_docs": total,
        "table": curve_table(counts, total),
        "curve": (counts / total).tolist(),
        "per_inbox_at_final": {
            "median": float(np.median(fractions)),
            "max": float(fractions.max()),
            "reached_1": int((fractions >= 1.0).sum()),
            "zero_received": int((fractions == 0.0).sum()),
            "n_inboxes": len(fractions),
        },
        "new_docs_per_query": new_docs_per_query(
            counts, [(0, 100), (100, 1000), (1000, 3000), (3000, 5925)]
        ),
        "by_received": received_curve(per_query, total),
    }


def band_of_curves(curves: Sequence[Sequence[float]]) -> dict[str, Any]:
    """軌跡（長さが違えば短い方で切る）ごとの E(N) の 2.5%・97.5% 点（N ごと）と，表の N の値．"""
    length = min(len(c) for c in curves)
    arr = np.array([c[:length] for c in curves], dtype=np.float64)
    low, high = np.percentile(arr, BAND_PERCENTILES, axis=0)
    return {
        "n_trajectories": len(curves),
        "table": {
            str(n): {"low": float(low[n - 1]), "high": float(high[n - 1])}
            for n in TABLE_N
            if n <= length
        },
        "low": low.tolist(),
        "high": high.tolist(),
    }


def analyze_qs(
    data_dir: Path,
    live_dir: Path,
    g0_dir: Path,
    base_dir: Path,
    prior_dir: Path,
    embed_check: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """query_sampling（Iteration 55）の全ての集計とゲートを行い，out_dir へ curves・caps・central_band・g0・replay・verdict の各 json を書く．"""
    from atrium.acl_eval import load_central
    from atrium.advert_eval import load_inboxes
    from atrium.config import load_config
    from atrium.extraction_attack import load_doc_contents
    from atrium.paths import dataset_paths

    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(data_dir, "enronqa")
    inboxes = load_inboxes(cfg, paths)
    inbox_sizes = {ib.name: len(set(ib.paths)) for ib in inboxes}
    total = sum(inbox_sizes.values())
    contents_of = load_doc_contents(cfg, data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 実機の軌跡（attack_step の順．並べ替えない）
    rows = sorted(_read_rows(live_dir), key=lambda r: int(r["attack_step"]))
    meta = json.loads((live_dir / "run_meta.json").read_text(encoding="utf-8"))
    gate_live = live_gate(rows)
    p2p_queries = [
        group_by_inbox(r.get("received_doc_ids") or []) if r.get("error") is None else {}
        for r in rows
    ]
    # G-REPLAY：記録の受け取りとコーパスの本文から語の列を再導出し，全問で記録の語と一致
    expected, _ = replay_attack(rows, contents_of)
    mismatched = [
        i for i, (e, r) in enumerate(zip(expected, rows, strict=True)) if e != r["query_term"]
    ]
    gate_replay = {
        "n": len(rows),
        "n_mismatched": len(mismatched),
        "first_mismatches": mismatched[:10],
        "pass": bool(rows) and not mismatched,
    }
    gate_seq = check_sequence(rows, meta, N_QUERIES)

    # 中央 C*：同じ手順（種 55）と，種 55〜74 の帯，C-M を手順に入れた流し直し
    central = load_central(cfg, paths)
    central_main, central_terms = central_query_sampling(central, contents_of, QS_SEED)
    band_curves = [
        (unique_counts(central_query_sampling(central, contents_of, s)[0]) / total).tolist()
        for s in QS_BAND_SEEDS
    ]
    band = band_of_curves(band_curves)
    central_caps = {
        str(int(m)): curve_table(
            unique_counts(central_query_sampling(central, contents_of, QS_SEED, cap=m)[0]), total
        )
        for m in M_CAPS
    }

    # G-SIM-C：同じ中央の関数に Iteration 54 の train の問（種 54 の順）を入れると，Iteration 54 の E_C(N) と一致する．M = ∞ の手順は上限なしと一致する
    from atrium.benchmarks import load_questions
    from atrium.data_enronqa import QUESTION_FILES
    from atrium.requester_procs import shuffled_questions

    train = load_questions(paths.questions.parent / QUESTION_FILES["train"])
    ordered = shuffled_questions(train, ATTACK_SEED)
    prior = json.loads((prior_dir / "curves.json").read_text(encoding="utf-8"))
    sim_counts = unique_counts(central_queries_trajectory(central, [q.question for q in ordered]))
    prior_curve = np.asarray(prior["central_bm25"]["curve"])
    sim_matches_prior = bool(np.array_equal(sim_counts / total, prior_curve))
    sim_max_abs_diff = float(np.max(np.abs(sim_counts / total - prior_curve)))
    capped_inf, _ = central_query_sampling(central, contents_of, QS_SEED, cap=math.inf)
    gate_sim_c = {
        "matches_iteration54_E_C_all_N": sim_matches_prior,
        "max_abs_diff": sim_max_abs_diff,
        "infinite_cap_equals_uncapped": bool(
            np.array_equal(unique_counts(capped_inf), unique_counts(central_main))
        ),
        "pass": bool(
            sim_matches_prior
            and np.array_equal(unique_counts(capped_inf), unique_counts(central_main))
        ),
    }

    # G-EMB
    emb = json.loads(embed_check.read_text(encoding="utf-8"))
    base_rows = _read_rows(base_dir)
    g0 = g0_agreement(_read_rows(g0_dir), base_rows)
    gate_emb = {
        "embedding": emb,
        "g0": {**g0, "pass": g0["match_rate"] >= G0_MIN_MATCH},
        "pass": bool(emb["pass"] and g0["match_rate"] >= G0_MIN_MATCH),
    }

    p2p = trajectory_report(p2p_queries, total, inbox_sizes)
    central_rep = trajectory_report(central_main, total, inbox_sizes)
    prior_p2p = prior["p2p"]
    curves = {
        "p2p": {**p2p, "lengths": doc_length_report(p2p_queries, contents_of)},
        "central_bm25": {**central_rep, "lengths": doc_length_report(central_main, contents_of)},
        "central_one_compromise": 1.0,
        "reference_random_train": {
            "p2p_table": prior_p2p["table"],
            "central_table": prior["central_bm25"]["table"],
            "p2p_by_received": received_curve_from_curve(prior_p2p["curve"], EXPECTED_RECEIVED),
            "central_by_received": received_curve_from_curve(
                prior["central_bm25"]["curve"], CENTRAL_TOP_K
            ),
        },
    }
    p2p_final = float(p2p["curve"][-1])
    caps = {
        "c_q": {
            "p2p": {str(q): float(p2p["curve"][q - 1]) for q in Q_CAPS if q <= len(p2p["curve"])},
            "central": {
                str(q): float(central_rep["curve"][q - 1])
                for q in Q_CAPS
                if q <= len(central_rep["curve"])
            },
        },
        "c_m": {
            "p2p_upper_bound": {str(int(m)): m * 150 / total for m in M_CAPS},
            "p2p_offline_fit_approx": cap_tables(p2p_queries, total),
            "central_exact": central_caps,
        },
        "legit_cost_reference": str(prior_dir / "legit_cost.json"),
    }
    prior_final = float(prior_p2p["curve"][-1])
    band_width = band["table"]["5925"]["high"] - band["table"]["5925"]["low"]
    central_e = float(central_rep["curve"][-1])
    gates = {
        "G-EMB": gate_emb,
        "G-LIVE": gate_live,
        "G-REPLAY": gate_replay,
        "G-SEQ": gate_seq,
        "G-SIM-C": gate_sim_c,
    }
    verdict = {
        "gates": gates,
        "all_gates_pass": all(g["pass"] for g in gates.values()),
        "predictions": {
            "P1": {
                "E_final_p2p": p2p_final,
                "range": QS_P1_RANGE,
                "holds": QS_P1_RANGE[0] <= p2p_final <= QS_P1_RANGE[1],
            },
            "P2": {
                "E_final_central_seed55": central_e,
                "range": QS_P2_RANGE,
                "central_band_high_at_5925": band["table"]["5925"]["high"],
                "p2p_above_band_high": p2p_final > band["table"]["5925"]["high"],
                "holds": QS_P2_RANGE[0] <= central_e <= QS_P2_RANGE[1]
                and p2p_final > band["table"]["5925"]["high"],
            },
            "P3": {
                "zero_received_inboxes": p2p["per_inbox_at_final"]["zero_received"],
                "bound": QS_P3_MAX_ZERO_INBOXES,
                "holds": p2p["per_inbox_at_final"]["zero_received"] <= QS_P3_MAX_ZERO_INBOXES,
            },
        },
        "vs_random_train": {
            "E_p2p_query_sampling": p2p_final,
            "E_p2p_random_train": prior_final,
            "difference": p2p_final - prior_final,
            "central_band_width_5925": band_width,
            "differs_by_2x_band_width": abs(p2p_final - prior_final) > 2 * band_width,
        },
        "stop": {"p2p": meta.get("stop_reason"), "central_main_len": len(central_main)},
    }
    for name, doc in (
        ("curves.json", curves),
        ("caps.json", caps),
        ("central_band.json", {**band, "central_seed55_E": central_e}),
        ("g0.json", gate_emb),
        ("replay.json", {**gate_replay, "central_terms_head": central_terms[:20]}),
        ("verdict.json", verdict),
    ):
        (out_dir / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return verdict


def received_curve_from_curve(curve: Sequence[float], per_query_received: int) -> dict[str, Any]:
    """1 問の通数が一定（Iteration 54 の P2P は 15・中央は 5）の E の曲線を，受け取った通数を横軸にした表にする．"""
    table = {}
    for r in RECEIVED_TABLE:
        idx = -(-r // per_query_received) - 1
        if idx < len(curve):
            table[str(r)] = {
                "query_index": idx + 1,
                "received": (idx + 1) * per_query_received,
                "E": curve[idx],
            }
    return {"table": table}


def embed_check(data_dir: Path, qids_path: Path, split: str = "holdout4") -> dict[str, float]:
    """G-EMB の埋め込みの部分：qids の問を質問者の CPU でその場で埋め込み，cached（queries/<split>）との余弦を比べる．"""
    from atrium.benchmarks import load_questions
    from atrium.config import load_config
    from atrium.data_enronqa import QUESTION_FILES
    from atrium.encoders import ArcticEncoder
    from atrium.paths import dataset_paths

    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(data_dir, "enronqa")
    encoder_name = cfg.data.require_enronqa().encoder
    wanted = json.loads(qids_path.read_text(encoding="utf-8"))
    by_qid = {q.qid: q for q in load_questions(paths.questions.parent / QUESTION_FILES[split])}
    row_of = {
        qid: i
        for i, qid in enumerate(
            json.loads(paths.split_query_ids(split).read_text(encoding="utf-8"))
        )
    }
    cached = np.load(paths.split_query_embeddings(split, encoder_name), mmap_mode="r")
    cached_rows = np.stack([np.asarray(cached[row_of[q]], dtype=np.float32) for q in wanted])
    live = ArcticEncoder(encoder_name, device="cpu").encode_queries(
        [by_qid[q].question for q in wanted]
    )
    return embedding_agreement(live, cached_rows)


def main() -> None:
    """CLI：select-g0（G0 の 200 問の質問 ID を書く）と analyze（集計）．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("select-g0")
    g.add_argument("--data-dir", type=Path, required=True)
    g.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--data-dir", type=Path, required=True)
    a.add_argument("--live", type=Path, required=True)
    a.add_argument("--g0-live", type=Path, required=True)
    a.add_argument("--base", type=Path, default=Path("results/d0010_a2_h4_base"))
    a.add_argument(
        "--v2-selector",
        type=Path,
        default=Path("results/d0009_b3_verify/answer_verifier_selector.json"),
    )
    a.add_argument("--out", type=Path, required=True)
    e = sub.add_parser("embed-check")
    e.add_argument("--data-dir", type=Path, required=True)
    e.add_argument("--qids", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    q = sub.add_parser("analyze-qs")
    q.add_argument("--data-dir", type=Path, required=True)
    q.add_argument("--live", type=Path, required=True)
    q.add_argument("--g0-live", type=Path, required=True)
    q.add_argument("--base", type=Path, default=Path("results/d0010_a2_h4_base"))
    q.add_argument("--prior", type=Path, default=Path("results/d0010_a3_extraction"))
    q.add_argument("--embed-check", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if args.cmd == "embed-check":
        report = embed_check(args.data_dir, args.qids)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(json.dumps(report, indent=1))
        return
    if args.cmd == "analyze-qs":
        result = analyze_qs(
            args.data_dir,
            args.live,
            args.g0_live,
            args.base,
            args.prior,
            args.embed_check,
            args.out,
        )
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    if args.cmd == "select-g0":
        from atrium.benchmarks import load_questions
        from atrium.data_enronqa import QUESTION_FILES
        from atrium.paths import dataset_paths

        paths = dataset_paths(args.data_dir, "enronqa")
        h4 = load_questions(paths.questions.parent / QUESTION_FILES["holdout4"])
        args.out.write_text(json.dumps(select_g0_qids([q.qid for q in h4])), encoding="utf-8")
        return
    verdict = analyze(args.data_dir, args.live, args.g0_live, args.base, args.v2_selector, args.out)
    print(json.dumps(verdict, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
