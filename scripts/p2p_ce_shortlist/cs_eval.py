"""Iteration 72（p2p.probe_ce_shortlist）：probe の 2 段目（fused_max）の上位 N 受信箱を cross-encoder の ce_max で並べ直し，持ち主の特定（hit@3）を上げる試みのオフラインの評価．

使い方（リポジトリの直下．採点は b3ic_hosts.sh の scorers-up・tunnels-open scorer の後．運用ルール 8・14）:
    uv run python scripts/p2p_ce_shortlist/cs_eval.py score --split dev --n 8 --scorer-url <URL>...   # 短い一覧の受信箱の上位 5 通（rrf の文脈）を採点して cache へ
    uv run python scripts/p2p_ce_shortlist/cs_eval.py g0                 # G0（既存の ce_features.jsonl・context_doc_ids との一致，基準の hit@3）
    uv run python scripts/p2p_ce_shortlist/cs_eval.py dev-select         # G-X（12 通りの dev の記述）・θ*・5 分割の CV-hit
    uv run python scripts/p2p_ce_shortlist/cs_eval.py gate-dev           # G-D（g_d.json）
    uv run python scripts/p2p_ce_shortlist/cs_eval.py h3-offline         # G-H（G-D を通った後だけ．H3 の θ* の N の受信箱を採点済みであること）
    uv run python scripts/p2p_ce_shortlist/cs_eval.py verdict            # verdict.json
出力は results/p2p_ce_shortlist/ の下だけ．2 段目の入力（fused・mask・gold）は Iteration 68 が保存したオフラインの npz を使い，選択の順位は size_debias_eval.py の top_m と同じ同点の扱い（受信箱の番号が先）．
統計は既存の実装（atrium.verdict.paired_bootstrap_ci・atrium.rerun_variance.two_stage_bootstrap の 1 実行・受信箱で束ねる形）．
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from atrium.advert_eval import QuerySet, load_query_set
from atrium.arrays import F32Array, F64Array, I64Array
from atrium.config import AtriumConfig, load_config
from atrium.inbox_context_eval import (
    ScoreJob,
    load_inbox_views,
    read_ce_cache,
    retrieve,
    rrf_context,
    run_score_jobs,
)
from atrium.owner_score_eval import load_extra_query_set
from atrium.paths import DatasetPaths, dataset_paths
from atrium.rerun_variance import two_stage_bootstrap
from atrium.verdict import paired_bootstrap_ci

OUT = Path("results/p2p_ce_shortlist")
OFFLINE_IN = Path("results/p2p_probe_size_debias/offline")
SEED = 72
BOOTSTRAP_SAMPLES = 10_000
GATE_MIN_DIFF = 0.010
THETA_TOLERANCE = 0.002
N_FOLDS = 5
M_CANDIDATES = 3
MAX_N = 8
GRID_N = (5, 6, 8)
GRID_W = (0.5, 1.0, 2.0, float("inf"))
# 基準 → 小さい N・小さい w の順（θ* と CV の同点の扱い）
THETAS: tuple[tuple[int, float], ...] = tuple((n, w) for n in GRID_N for w in GRID_W)
BASE_LABEL = "base"
DEV_HIT3_EXPECTED = 0.92605
H3_HIT3_EXPECTED = 0.94076
HIT3_TOL = 0.0005
CE_TOL = 1e-4
G0_RUNS = {
    "dev": Path("results/p2p_rt_dev_p_rrf"),
    "holdout3": Path("results/d0009_b3icl_h3_rrf"),
}
CE_CACHE = {s: OUT / f"ce_scores_{s}.jsonl" for s in ("dev", "holdout3")}


def label_of(theta: tuple[int, float]) -> str:
    """θ（N・w）の名前（N6_w1.0 など．w ＝ ∞ は winf）."""
    w = "inf" if np.isinf(theta[1]) else str(theta[1])
    return f"N{theta[0]}_w{w}"


def load_split(split: str) -> tuple[AtriumConfig, DatasetPaths, QuerySet]:
    """設定・データのパス・質問の集合（dev か holdout3）を読む."""
    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(Path("artifacts"), "enronqa")
    qset = (
        load_query_set(cfg, paths, "dev")
        if split == "dev"
        else load_extra_query_set(cfg, paths, split)
    )
    return cfg, paths, qset


def load_inputs(split: str) -> dict[str, Any]:
    """Iteration 68 が保存した 2 段目の入力（fused・mask・gold・通数・受信箱の名前）と，fused の降順の上位 MAX_N 受信箱（同点は番号の小さい方）."""
    stored = np.load(OFFLINE_IN / f"{split}_inputs.npz")
    names: list[str] = json.loads((OFFLINE_IN / "inbox_names.json").read_text(encoding="utf-8"))
    fused: F32Array = stored["fused"]
    masked = np.where(stored["mask"], fused, -np.inf)
    order: I64Array = np.argsort(-masked, axis=1, kind="stable")[:, :MAX_N]
    return {
        "qids": [str(q) for q in stored["qids"]],
        "fused": fused,
        "order": order,
        "gold": stored["gold"],
        "n_docs": stored["n_docs"],
        "names": names,
    }


def cmd_score(args: argparse.Namespace) -> int:
    """短い一覧（fused の上位 n 受信箱）の各受信箱の rrf の上位 k 通を採点し cache へ追記する（既に採点した組は飛ばす）."""
    inp = load_inputs(args.split)
    cfg, paths, qset = load_split(args.split)
    if [str(q) for q in qset.qids] != inp["qids"]:
        raise SystemExit("query order differs from the stored offline inputs")
    views = load_inbox_views(cfg, paths)
    k_context = cfg.data.require_enronqa().k_context
    jobs: list[ScoreJob] = []
    for qi, qid in enumerate(inp["qids"]):
        for g in inp["order"][qi, : args.n]:
            name = inp["names"][g]
            view = views[name]
            rows = rrf_context(
                retrieve(view, qset.emb[qi], qset.texts[qi], cfg.retrieval.fusion_depth),
                k_context,
            )
            jobs.append(
                ScoreJob(
                    qid,
                    name,
                    qset.texts[qi],
                    [view.paths[i] for i in rows],
                    [view.ce_text(i) for i in rows],
                )
            )
    OUT.mkdir(parents=True, exist_ok=True)
    summary = run_score_jobs(jobs, args.scorer_url, CE_CACHE[args.split])
    summary["split"] = args.split
    summary["n"] = args.n
    print(json.dumps(summary))
    return 3 if summary["n_failed"] or summary["n_nonfinite"] else 0


def ce_matrix(inp: dict[str, Any], split: str, n: int) -> F64Array:
    """問 × 短い一覧の位置 → ce_max（採点済みの cache から．未採点があれば例外）."""
    cache = read_ce_cache(CE_CACHE[split])
    out = np.zeros((len(inp["qids"]), n), dtype=np.float64)
    for qi, qid in enumerate(inp["qids"]):
        for k in range(n):
            _, scores = cache[(qid, inp["names"][inp["order"][qi, k]])]
            out[qi, k] = max(scores)
    return out


def zscore(x: F64Array) -> F64Array:
    """行ごとの標準化（母標準偏差．0 なら 0）."""
    std = x.std(axis=1, keepdims=True)
    z: F64Array = np.where(
        std > 0, (x - x.mean(axis=1, keepdims=True)) / np.where(std > 0, std, 1.0), 0.0
    )
    return z


def select_theta(inp: dict[str, Any], ce: F64Array, theta: tuple[int, float] | None) -> I64Array:
    """θ の 3 候補（受信箱の番号．問 × 3）．None ＝ 基準（fused の上位 3）．並べ直しの同点は fused の順位が先."""
    order: I64Array = inp["order"]
    if theta is None:
        return order[:, :M_CANDIDATES]
    n, w = theta
    f = np.take_along_axis(inp["fused"].astype(np.float64), order[:, :n], axis=1)
    c = ce[:, :n]
    if np.isinf(w):
        picks = np.stack(
            [np.lexsort((np.arange(n), -f[i], -c[i]))[:M_CANDIDATES] for i in range(len(f))]
        )
    else:
        s = zscore(f) + w * zscore(c)
        picks = np.argsort(-s, axis=1, kind="stable")[:, :M_CANDIDATES]
    chosen: I64Array = np.take_along_axis(order[:, :n], picks, axis=1)
    return chosen


def hit3_of(inp: dict[str, Any], chosen: I64Array) -> F64Array:
    """問ごとの hit@3（持ち主が 3 候補に入るか）."""
    hit: F64Array = (chosen == inp["gold"][:, None]).any(axis=1).astype(np.float64)
    return hit


def pick_theta(
    hits: dict[str, F64Array], rows: I64Array, candidates: tuple[tuple[int, float], ...]
) -> tuple[int, float]:
    """rows の問の hit@3 が最大の θ．最大との差が 0.002 以内なら candidates の順で先のもの."""
    means = {label_of(t): float(hits[label_of(t)][rows].mean()) for t in candidates}
    best = max(means.values())
    return next(t for t in candidates if best - means[label_of(t)] <= THETA_TOLERANCE)


def cmd_g0(_args: argparse.Namespace) -> int:
    """G0：採点した ce_max が既存の ce_features.jsonl と差 ≤ 1e-4，文脈の文書が context_doc_ids と一致，基準の hit@3 が dev 0.9261・H3 0.9408."""
    out: dict[str, Any] = {}
    for split, run in G0_RUNS.items():
        inp = load_inputs(split)
        ce = ce_matrix(inp, split, M_CANDIDATES)
        cache = read_ce_cache(CE_CACHE[split])
        base = select_theta(inp, ce, None)
        hit = hit3_of(inp, base)
        # 既存の特徴量との照合
        stored = [
            json.loads(line)
            for line in (run / "ce_features.jsonl").read_text("utf-8").splitlines()
            if line
        ]
        diffs: list[float] = []
        n_missing = 0
        for item in stored:
            key = (item["qid"], item["source"])
            if key not in cache:
                n_missing += 1
                continue
            diffs.append(abs(max(cache[key][1]) - float(item["ce_max"])))
        # 文脈の文書の照合（保存した実行の context_doc_ids と，この評価が作る rrf の上位 k 通）
        results = [
            json.loads(line) for line in (run / "results.jsonl").read_text("utf-8").splitlines()
        ]
        n_ctx = n_ctx_same = 0
        for row in results:
            for c in (row.get("owner_answer") or {}).get("candidates") or []:
                key = (row["qid"], str(c["source"]))
                if key not in cache:
                    continue
                n_ctx += 1
                n_ctx_same += list(cache[key][0]) == list(c["context_doc_ids"])
        # 基準の選択が実行の候補と同じか
        by_qid = {r["qid"]: r for r in results if r.get("error") is None}
        n_sel = n_sel_same = 0
        for qi, qid in enumerate(inp["qids"]):
            row = by_qid.get(qid)
            if row is None:
                continue
            live = {
                str(c["source"]) for c in (row.get("owner_answer") or {}).get("candidates") or []
            }
            n_sel += 1
            n_sel_same += live == {inp["names"][g] for g in base[qi]}
        out[split] = {
            "n_questions": len(inp["qids"]),
            "hit3": float(hit.mean()),
            "n_stored_ce": len(stored),
            "n_stored_ce_missing": n_missing,
            "ce_max_abs_diff_max": max(diffs),
            "ce_max_abs_diff_mean": float(np.mean(diffs)),
            "ce_ok": bool(max(diffs) <= CE_TOL and n_missing == 0),
            "n_context_compared": n_ctx,
            "n_context_identical": n_ctx_same,
            "n_selection_compared": n_sel,
            "n_selection_identical": n_sel_same,
        }
    out["dev"]["hit3_ok"] = abs(out["dev"]["hit3"] - DEV_HIT3_EXPECTED) <= HIT3_TOL
    out["holdout3"]["hit3_ok"] = abs(out["holdout3"]["hit3"] - H3_HIT3_EXPECTED) <= HIT3_TOL
    out["g0_passed"] = bool(all(out[s]["ce_ok"] and out[s]["hit3_ok"] for s in G0_RUNS))
    (OUT / "g0.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def cmd_dev_select(_args: argparse.Namespace) -> int:
    """G-X・θ*・5 分割の CV-hit：12 通りの dev の hit@3・入れ替わり，θ*，受信箱で束ねた 5 分割の CV-hit."""
    inp = load_inputs("dev")
    ce = ce_matrix(inp, "dev", MAX_N)
    hits: dict[str, F64Array] = {BASE_LABEL: hit3_of(inp, select_theta(inp, ce, None))}
    table: dict[str, Any] = {}
    for theta in THETAS:
        hits[label_of(theta)] = hit3_of(inp, select_theta(inp, ce, theta))
    for label, h in hits.items():
        diff = h - hits[BASE_LABEL]
        table[label] = {
            "hit3": float(h.mean()),
            "gain": int((diff > 0).sum()),
            "loss": int((diff < 0).sum()),
        }
    all_rows = np.arange(len(inp["qids"]))
    theta_star = pick_theta(hits, all_rows, THETAS)
    # 受信箱で束ねた 5 分割（150 受信箱を種 72 で並べ替えて 30 個ずつ．質問の持ち主だけを分け，競う受信箱は全 150）
    perm = np.random.default_rng(SEED).permutation(len(inp["names"]))
    fold_of_inbox = np.empty(len(perm), dtype=np.int64)
    for f, chunk in enumerate(np.array_split(perm, N_FOLDS)):
        fold_of_inbox[chunk] = f
    fold_of_question = fold_of_inbox[inp["gold"]]
    cv_hit = np.zeros(len(all_rows), dtype=np.float64)
    folds: list[dict[str, Any]] = []
    # CV の選択の集合には基準を先頭に含める（同点なら基準．Iteration 68 と同じ）
    cv_order = (None, *THETAS)
    for f in range(N_FOLDS):
        test = fold_of_question == f
        train = np.flatnonzero(~test)
        means = {
            BASE_LABEL if t is None else label_of(t): float(
                hits[BASE_LABEL if t is None else label_of(t)][train].mean()
            )
            for t in cv_order
        }
        best = max(means.values())
        chosen = next(
            t
            for t in cv_order
            if best - means[BASE_LABEL if t is None else label_of(t)] <= THETA_TOLERANCE
        )
        chosen_label = BASE_LABEL if chosen is None else label_of(chosen)
        cv_hit[test] = hits[chosen_label][test]
        folds.append({"fold": f, "n_test": int(test.sum()), "chosen": chosen_label})
    # G-X：θ* の 3 候補に入った持ち主の元の順位（fused の順位）の分布
    star_chosen = select_theta(inp, ce, theta_star)
    owner_rank = np.array(
        [
            int(np.flatnonzero(inp["order"][i] == inp["gold"][i])[0]) + 1
            if (inp["order"][i] == inp["gold"][i]).any()
            else 0
            for i in all_rows
        ]
    )
    in_star = (star_chosen == inp["gold"][:, None]).any(axis=1)
    descriptive = {
        "owner_fused_rank_among_hits_theta_star": {
            str(r): int(((owner_rank == r) & in_star).sum()) for r in range(1, MAX_N + 1)
        },
        "owner_fused_rank_distribution": {
            str(r): int((owner_rank == r).sum()) for r in range(0, MAX_N + 1)
        },
        "median_n_docs_of_swapped_in_non_owner": float(
            np.median(
                [
                    inp["n_docs"][g]
                    for i in all_rows
                    for g in star_chosen[i]
                    if g not in inp["order"][i, :M_CANDIDATES] and g != inp["gold"][i]
                ]
                or [0]
            )
        ),
        "n_questions_candidate_set_changed": int(
            sum(
                set(star_chosen[i].tolist()) != set(inp["order"][i, :M_CANDIDATES].tolist())
                for i in all_rows
            )
        ),
    }
    result = {
        "table": table,
        "theta_star": list(theta_star),
        "theta_star_label": label_of(theta_star),
        "theta_star_rule": "max dev hit3 among the 12 non-base thetas; within 0.002 of the max -> smaller N, then smaller w",
        "cv": {
            "seed": SEED,
            "n_folds": N_FOLDS,
            "folds": folds,
            "cv_hit3": float(cv_hit.mean()),
            "base_hit3": float(hits[BASE_LABEL].mean()),
            "diff": float(cv_hit.mean() - hits[BASE_LABEL].mean()),
            "selection_set": "12 thetas incl. base (base first in tie order)",
        },
        "descriptive_theta_star": descriptive,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        OUT / "dev_hits.npz",
        labels=np.asarray([BASE_LABEL, *[label_of(t) for t in THETAS]]),
        hits=np.stack([hits[BASE_LABEL], *[hits[label_of(t)] for t in THETAS]]),
        cv_hit=cv_hit,
    )
    (OUT / "dev_selection.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


def bootstrap_pair(hit_t: F64Array, hit_b: F64Array, owners: list[str]) -> dict[str, Any]:
    """問の単位（対応あり）と受信箱で束ねた 2 つの 95% 区間（10,000 回・種 72）と，閾値の判定."""
    diff = hit_t - hit_b
    q_lo, q_hi = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    c_lo, c_hi = two_stage_bootstrap(
        hit_t[None, :], hit_b[None, :], BOOTSTRAP_SAMPLES, SEED, owners
    )
    return {
        "diff": float(diff.mean()),
        "question_ci95": [q_lo, q_hi],
        "inbox_clustered_ci95": [c_lo, c_hi],
        "passed": bool(diff.mean() >= GATE_MIN_DIFF and q_lo > 0 and c_lo > 0),
    }


def owners_of(inp: dict[str, Any]) -> list[str]:
    """問ごとの持ち主の受信箱の名前."""
    return [inp["names"][g] for g in inp["gold"]]


def cmd_gate_dev(_args: argparse.Namespace) -> int:
    """G-D：CV-hit − 基準 ≥ ＋0.010 かつ 問の単位・受信箱で束ねた 95% 区間の下端 > 0."""
    inp = load_inputs("dev")
    sel = json.loads((OUT / "dev_selection.json").read_text(encoding="utf-8"))
    stored = np.load(OUT / "dev_hits.npz")
    labels = [str(x) for x in stored["labels"]]
    base_hit = stored["hits"][labels.index(BASE_LABEL)]
    gate = bootstrap_pair(stored["cv_hit"], base_hit, owners_of(inp))
    star = sel["theta_star_label"]
    g_d = {
        "cv_hit3": sel["cv"]["cv_hit3"],
        "base_hit3": sel["cv"]["base_hit3"],
        "fold_choices": [f["chosen"] for f in sel["cv"]["folds"]],
        **gate,
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "min_diff": GATE_MIN_DIFF,
        "theta_star": star,
        "theta_star_dev_diff_descriptive": bootstrap_pair(
            stored["hits"][labels.index(star)], base_hit, owners_of(inp)
        ),
        "n_questions": len(inp["qids"]),
    }
    (OUT / "g_d.json").write_text(json.dumps(g_d, indent=1), encoding="utf-8")
    print(json.dumps(g_d, indent=1))
    return 0


def cmd_h3_offline(_args: argparse.Namespace) -> int:
    """G-H：θ* の H3 の hit@3 − 基準 ≥ ＋0.010 かつ 両方の区間の下端 > 0．G-D を通っていなければ計算しない."""
    g_d = json.loads((OUT / "g_d.json").read_text(encoding="utf-8"))
    if not g_d["passed"]:
        raise SystemExit("G-D not passed: H3 must not be computed")
    sel = json.loads((OUT / "dev_selection.json").read_text(encoding="utf-8"))
    theta = (int(sel["theta_star"][0]), float(sel["theta_star"][1]))
    inp = load_inputs("holdout3")
    ce = ce_matrix(inp, "holdout3", theta[0])
    base_chosen = select_theta(inp, ce, None)
    star_chosen = select_theta(inp, ce, theta)
    base_hit = hit3_of(inp, base_chosen)
    star_hit = hit3_of(inp, star_chosen)
    gate = bootstrap_pair(star_hit, base_hit, owners_of(inp))
    diff = star_hit - base_hit
    result = {
        "theta_star": list(theta),
        "n_questions": len(inp["qids"]),
        "base_hit3": float(base_hit.mean()),
        "theta_star_hit3": float(star_hit.mean()),
        **gate,
        "min_diff": GATE_MIN_DIFF,
        "gain": int((diff > 0).sum()),
        "loss": int((diff < 0).sum()),
    }
    (OUT / "h3_offline.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    names = inp["names"]
    for fname, chosen in (("holdout3_theta_star_selection.json", star_chosen),):
        (OUT / fname).write_text(
            json.dumps(
                {q: [names[g] for g in row] for q, row in zip(inp["qids"], chosen, strict=True)},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    print(json.dumps(result, indent=1))
    return 0


def cmd_verdict(_args: argparse.Namespace) -> int:
    """verdict.json：G-D を通らなければ棄却（dev）．通って G-H を通らなければ棄却（H3 オフライン）．通れば H3 の実機へ."""
    g_d = json.loads((OUT / "g_d.json").read_text(encoding="utf-8"))
    h3_path = OUT / "h3_offline.json"
    h3 = json.loads(h3_path.read_text(encoding="utf-8")) if h3_path.exists() else None
    if not g_d["passed"]:
        decision, label = "reject_dev", "棄却（dev）"
    elif h3 is None:
        decision, label = "pending_h3_offline", "H3 のオフラインが未実行"
    elif not h3["passed"]:
        decision, label = "reject_h3_offline", "棄却（H3 オフライン）"
    else:
        decision, label = "pending_live", "決まらない（H3 の実機が必要）"
    verdict = {"decision": decision, "label": label, "g_d": g_d, "g_h": h3}
    (OUT / "verdict.json").write_text(
        json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドを振り分ける."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    commands: dict[str, Callable[[argparse.Namespace], int]] = {
        "g0": cmd_g0,
        "dev-select": cmd_dev_select,
        "gate-dev": cmd_gate_dev,
        "h3-offline": cmd_h3_offline,
        "verdict": cmd_verdict,
    }
    for name, fn in commands.items():
        sub.add_parser(name).set_defaults(fn=fn)
    score = sub.add_parser("score")
    score.add_argument("--split", choices=("dev", "holdout3"), required=True)
    score.add_argument("--n", type=int, required=True)
    score.add_argument("--scorer-url", action="append", required=True)
    score.set_defaults(fn=cmd_score)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
