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

from atrium.arrays import I64Array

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
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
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
