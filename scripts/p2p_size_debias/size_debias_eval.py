"""Iteration 68（p2p.probe_size_debias）：bm25_probe の 2 段目の得点から受信箱の大きさ log(通数) の項を引き，持ち主の特定（hit@3）を上げる試みのオフラインの評価．

使い方（リポジトリの直下．CPU のみ．運用ルール 8・14）:
    uv run python scripts/p2p_size_debias/size_debias_eval.py g0            # G0（β ＝ 0 が既存の選択と一致・通数の合計）
    uv run python scripts/p2p_size_debias/size_debias_eval.py dev-select    # G-X（8 通りの dev の記述）・θ*・5 分割の CV-hit
    uv run python scripts/p2p_size_debias/size_debias_eval.py gate-dev      # G-D（g_d.json）
    uv run python scripts/p2p_size_debias/size_debias_eval.py h3-offline    # G-H（G-D を通り，その結果を commit した後だけ）
    uv run python scripts/p2p_size_debias/size_debias_eval.py verdict       # verdict.json
出力は results/p2p_probe_size_debias/ の下だけ．選択の関数は rewrite_eval.py の cmd_offline_hit（orig）と同じで，2 段目の得点にだけ補正を当てる．
統計は既存の実装（atrium.verdict.paired_bootstrap_ci・atrium.rerun_variance.two_stage_bootstrap の 1 実行・受信箱で束ねる形）．
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from atrium.advert_eval import QuerySet, load_query_set, score_flood_dense
from atrium.arrays import F32Array, F64Array, I64Array
from atrium.config import AtriumConfig, load_config
from atrium.device_probe_eval import device_index_of_inbox
from atrium.frontier_core import BoolMat
from atrium.frontier_eval import EnronqaBase
from atrium.frontier_methods import (
    bm25_scores,
    cori_scores,
    cori_weights,
    device_first_stage,
    term_index,
    top_devices,
    zscore_masked,
    zscore_rows,
)
from atrium.manifest import read_placement
from atrium.owner_score_eval import load_extra_query_set
from atrium.owner_size_debias import debias_lin, debias_resid
from atrium.paths import DatasetPaths, dataset_paths
from atrium.rerun_variance import two_stage_bootstrap
from atrium.routing.advert import tokenize, top_m
from atrium.summary_build import BM25_PROBE_OWNER_M, TERM_SIZE
from atrium.verdict import paired_bootstrap_ci

OUT = Path("results/p2p_probe_size_debias")
OFFLINE = OUT / "offline"
PLACEMENT = Path("results/d0010_e3_h3_p_rrf_r2/placement.json")
RUN_META = Path("results/d0010_e3_h3_p_rrf_r2/run_meta.json")
REWRITE_OFFLINE = Path("results/p2p_probe_query_rewrite/offline")
PROBE_D = 24
SEED = 68
BOOTSTRAP_SAMPLES = 10_000
GATE_MIN_DIFF = 0.005
THETA_TOLERANCE = 0.002
N_FOLDS = 5
DEV_HIT3_EXPECTED = 0.92605
DEV_HIT3_TOL = 0.0005
TOTAL_DOCS_EXPECTED = 73_772
SCORE_TIE_TOL = 1e-4
QUARTILE_BOUNDS = (130.5, 240.5, 498.5)  # Iteration 59 の 4 分位の境界（受信箱の通数）
LIN_BETAS = (0.25, 0.5, 0.75, 1.0, 1.5)
RESID_GAMMAS = (0.5, 1.0)
# 基準 → lin（β の小さい順）→ resid（γ の小さい順）．θ* と CV の同点の扱い（先のものを採る）の順序
THETAS: tuple[tuple[str, float], ...] = (
    ("lin", 0.0),
    *(("lin", b) for b in LIN_BETAS),
    *(("resid", g) for g in RESID_GAMMAS),
)
BASE_LABEL = "lin_0.0"


def load_split(split: str) -> tuple[AtriumConfig, DatasetPaths, QuerySet]:
    """設定・データのパス・質問の集合（dev か holdout3）を読む（rewrite_eval.py の load_split と同じ）."""
    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(Path("artifacts"), "enronqa")
    qset = (
        load_query_set(cfg, paths, "dev")
        if split == "dev"
        else load_extra_query_set(cfg, paths, split)
    )
    return cfg, paths, qset


def label_of(theta: tuple[str, float]) -> str:
    """θ（族・重み）の名前（lin_0.5 など）."""
    return f"{theta[0]}_{theta[1]}"


def apply_theta(
    theta: tuple[str, float], fused: F32Array, mask: BoolMat, log_n: F64Array
) -> F32Array:
    """θ の補正を当てた 2 段目の得点（mask 外の扱いは呼び出し側）."""
    family, weight = theta
    fn = debias_lin if family == "lin" else debias_resid
    return fn(fused, mask, log_n, weight)


def load_inputs(split: str) -> dict[str, Any]:
    """split の補正前の 2 段目の得点・probe に答えた受信箱の mask・持ち主・受信箱の通数（初回だけ全パイプラインを走らせ，npz に保存する）."""
    path = OFFLINE / f"{split}_inputs.npz"
    names_path = OFFLINE / "inbox_names.json"
    if path.exists() and names_path.exists():
        stored = np.load(path)
        return {
            "qids": [str(q) for q in stored["qids"]],
            "fused": stored["fused"],
            "mask": stored["mask"],
            "gold": stored["gold"],
            "n_docs": stored["n_docs"],
            "names": json.loads(names_path.read_text(encoding="utf-8")),
        }
    cfg, paths, qset = load_split(split)
    base = EnronqaBase(cfg, paths, Path("artifacts/enronqa/frontier"))
    placement = read_placement(PLACEMENT)
    device_of_source = device_index_of_inbox(base.names, placement)
    data = base.data(device_of_source, "n30")
    weights, cf = cori_weights(data, TERM_SIZE)
    vocab = term_index(data)["vocab"]
    key = f"{split}_orig"
    tokens = [tokenize(t) for t in qset.texts]
    data.q_tokens[key] = tokens
    data.q_emb[key] = qset.emb
    data.second[key] = score_flood_dense(qset.emb, base.inboxes)
    terms = cori_scores(vocab, weights, cf, tokens)
    hybrid = zscore_rows(terms) + cfg.routing.summary_weight * zscore_rows(
        device_first_stage(data, key, "body")
    )
    mask = top_devices(hybrid, PROBE_D, device_of_source)
    fused = zscore_masked(data.second[key], mask) + cfg.routing.bm25_weight * zscore_masked(
        bm25_scores(data, key, "published"), mask
    )
    meta = json.loads(RUN_META.read_text(encoding="utf-8"))
    docs_of = {s["source"]: int(s["n_docs"]) for s in meta["sources"]}
    n_docs = np.asarray([docs_of[n] for n in base.names], dtype=np.int64)
    OFFLINE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        qids=np.asarray(qset.qids),
        fused=fused.astype(np.float32),
        mask=mask,
        gold=np.asarray(qset.gold),
        n_docs=n_docs,
    )
    names_path.write_text(json.dumps(base.names), encoding="utf-8")
    return load_inputs(split)


def select_all(
    inp: dict[str, Any], theta: tuple[str, float], rounded: bool = False
) -> tuple[list[list[str]], F64Array, F64Array, F32Array]:
    """θ の選択（上位 m 受信箱．top_m の同点の扱いは本番と同じ）・hit@3・hit@1・補正後の得点を返す."""
    n_docs = inp["n_docs"].astype(np.float64)
    # 丸めの腕（記述のみ）：log2 の整数の段でだけ大きさを渡す
    log_n: F64Array = np.rint(np.log2(n_docs)) * np.log(2.0) if rounded else np.log(n_docs)
    scores = apply_theta(theta, inp["fused"], inp["mask"], log_n)
    masked = np.where(inp["mask"], scores, -np.inf)
    names = inp["names"]
    selection = [top_m(names, row.tolist(), BM25_PROBE_OWNER_M) for row in masked]
    banks = [names[g] for g in inp["gold"]]
    hit3 = np.asarray([b in sel for b, sel in zip(banks, selection, strict=True)], dtype=np.float64)
    hit1 = (masked.argmax(axis=1) == inp["gold"]).astype(np.float64)
    return selection, hit3, hit1, masked


def quartile_of(n: I64Array) -> I64Array:
    """受信箱の通数 → 4 分位の番号（0〜3．境界は Iteration 59）."""
    return np.searchsorted(np.asarray(QUARTILE_BOUNDS), n, side="left")


def quartile_hits(inp: dict[str, Any], hit: F64Array) -> dict[str, float]:
    """持ち主の大きさの 4 分位ごとの hit@3（Q1〜Q4）."""
    q = quartile_of(inp["n_docs"][inp["gold"]])
    return {f"Q{i + 1}": float(hit[q == i].mean()) for i in range(4)} | {
        f"n_Q{i + 1}": float((q == i).sum()) for i in range(4)
    }


def pick_theta(
    hits: dict[str, F64Array], rows: I64Array, candidates: tuple[tuple[str, float], ...]
) -> tuple[str, float]:
    """rows の問の hit@3 が最大の θ．最大との差が 0.002 以内なら candidates の順で先のもの（lin を resid より，小さい重みを先に）."""
    means = {label_of(t): float(hits[label_of(t)][rows].mean()) for t in candidates}
    best = max(means.values())
    return next(t for t in candidates if best - means[label_of(t)] <= THETA_TOLERANCE)


def cmd_g0(_args: argparse.Namespace) -> int:
    """G0：β ＝ 0 の dev・H3 の選択が既存のオフラインの選択と一致し，dev の hit@3 が 0.92605，通数の合計が 73,772."""
    out: dict[str, Any] = {}
    base = (BASE_LABEL, ("lin", 0.0))
    for split, stored_name in (
        ("dev", "dev_orig_selection.json"),
        ("holdout3", "holdout3_orig_selection.json"),
    ):
        inp = load_inputs(split)
        selection, hit3, _, masked = select_all(inp, base[1])
        stored = json.loads((REWRITE_OFFLINE / stored_name).read_text(encoding="utf-8"))
        names = inp["names"]
        index = {n: i for i, n in enumerate(names)}
        same = 0
        tie_ok = 0
        for qid, sel, row in zip(inp["qids"], selection, masked, strict=True):
            if set(sel) == set(stored[qid]):
                same += 1
                continue
            ours = sorted((row[index[n]] for n in sel), reverse=True)
            theirs = sorted((row[index[n]] for n in stored[qid]), reverse=True)
            if all(abs(a - b) <= SCORE_TIE_TOL for a, b in zip(ours, theirs, strict=True)):
                tie_ok += 1
        out[split] = {
            "n_questions": len(inp["qids"]),
            "n_selection_equal": same,
            "n_selection_tie_equivalent": tie_ok,
            "all_match": same + tie_ok == len(inp["qids"]),
            "hit3": float(hit3.mean()),
        }
    out["dev"]["hit3_ok"] = abs(out["dev"]["hit3"] - DEV_HIT3_EXPECTED) <= DEV_HIT3_TOL
    out["n_docs_total"] = int(load_inputs("dev")["n_docs"].sum())
    out["n_docs_total_ok"] = out["n_docs_total"] == TOTAL_DOCS_EXPECTED
    out["g0_passed"] = bool(
        out["dev"]["all_match"]
        and out["holdout3"]["all_match"]
        and out["dev"]["hit3_ok"]
        and out["n_docs_total_ok"]
    )
    (OUT / "g0.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def swap_counts(hit: F64Array, base: F64Array) -> dict[str, int]:
    """基準に対して hit@3 が上がった・下がった問の数."""
    diff = hit - base
    return {"gain": int((diff > 0).sum()), "loss": int((diff < 0).sum())}


def cmd_dev_select(_args: argparse.Namespace) -> int:
    """G-X：8 通りの dev の hit@3・hit@1・4 分位・入れ替わり・選ばれた受信箱の通数の中央値，θ*，受信箱で束ねた 5 分割の CV-hit."""
    inp = load_inputs("dev")
    n_docs = inp["n_docs"]
    hits: dict[str, F64Array] = {}
    table: dict[str, Any] = {}
    for theta in THETAS:
        selection, hit3, hit1, _ = select_all(inp, theta)
        hits[label_of(theta)] = hit3
        index = {n: i for i, n in enumerate(inp["names"])}
        chosen_n = [int(n_docs[index[n]]) for sel in selection for n in sel]
        table[label_of(theta)] = {
            "hit3": float(hit3.mean()),
            "hit1": float(hit1.mean()),
            "quartiles": quartile_hits(inp, hit3),
            "median_selected_n_docs": float(statistics.median(chosen_n)),
        }
    base_hit = hits[BASE_LABEL]
    for theta in THETAS:
        table[label_of(theta)] |= swap_counts(hits[label_of(theta)], base_hit)
    candidates = tuple(t for t in THETAS if t != ("lin", 0.0))
    all_rows = np.arange(len(inp["qids"]))
    theta_star = pick_theta(hits, all_rows, candidates)
    # 受信箱で束ねた 5 分割（150 受信箱を種 68 で並べ替えて 30 個ずつ．質問の持ち主だけを分け，競う受信箱は全 150）
    perm = np.random.default_rng(SEED).permutation(len(inp["names"]))
    fold_of_inbox = np.empty(len(perm), dtype=np.int64)
    for f, chunk in enumerate(np.array_split(perm, N_FOLDS)):
        fold_of_inbox[chunk] = f
    fold_of_question = fold_of_inbox[inp["gold"]]
    cv_hit = np.zeros(len(all_rows), dtype=np.float64)
    folds: list[dict[str, Any]] = []
    for f in range(N_FOLDS):
        test = fold_of_question == f
        chosen = pick_theta(hits, np.flatnonzero(~test), THETAS)
        cv_hit[test] = hits[label_of(chosen)][test]
        folds.append(
            {
                "fold": f,
                "n_test": int(test.sum()),
                "chosen": label_of(chosen),
                "chosen_theta": list(chosen),
            }
        )
    rounded_theta_hit = select_all(inp, theta_star, rounded=True)[1]
    result = {
        "table": table,
        "theta_star": list(theta_star),
        "theta_star_label": label_of(theta_star),
        "theta_star_rule": "max dev hit3 among the 7 non-base thetas; within 0.002 of the max -> lin before resid, smaller weight first",
        "cv": {
            "seed": SEED,
            "n_folds": N_FOLDS,
            "folds": folds,
            "cv_hit3": float(cv_hit.mean()),
            "base_hit3": float(base_hit.mean()),
            "diff": float(cv_hit.mean() - base_hit.mean()),
            "selection_set": "8 thetas incl. base (base first in tie order)",
        },
        "rounded_log2_arm_dev": {
            "hit3": float(rounded_theta_hit.mean()),
            "drop_vs_theta_star": float(
                rounded_theta_hit.mean() - hits[label_of(theta_star)].mean()
            ),
        },
    }
    np.savez_compressed(
        OFFLINE / "dev_hits.npz",
        labels=np.asarray([label_of(t) for t in THETAS]),
        hits=np.stack([hits[label_of(t)] for t in THETAS]),
        cv_hit=cv_hit,
        rounded_hit=rounded_theta_hit,
    )
    (OUT / "dev_selection.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


def bootstrap_pair(hit_t: F64Array, hit_b: F64Array, owners: list[str]) -> dict[str, Any]:
    """問の単位（対応あり）と受信箱で束ねた 2 つの 95% 区間（10,000 回・種 68）."""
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
    """G-D：CV-hit − 基準 ≥ ＋0.005 かつ 問の単位・受信箱で束ねた 95% 区間の下端 > 0."""
    inp = load_inputs("dev")
    sel = json.loads((OUT / "dev_selection.json").read_text(encoding="utf-8"))
    stored = np.load(OFFLINE / "dev_hits.npz")
    labels = [str(x) for x in stored["labels"]]
    base_hit = stored["hits"][labels.index(BASE_LABEL)]
    gate = bootstrap_pair(stored["cv_hit"], base_hit, owners_of(inp))
    star = sel["theta_star_label"]
    star_hit = stored["hits"][labels.index(star)]
    g_d = {
        "cv_hit3": sel["cv"]["cv_hit3"],
        "base_hit3": sel["cv"]["base_hit3"],
        "fold_choices": [f["chosen"] for f in sel["cv"]["folds"]],
        **gate,
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "min_diff": GATE_MIN_DIFF,
        "theta_star": star,
        "theta_star_dev_diff_descriptive": bootstrap_pair(star_hit, base_hit, owners_of(inp)),
        "n_questions": len(inp["qids"]),
    }
    (OUT / "g_d.json").write_text(json.dumps(g_d, indent=1), encoding="utf-8")
    print(json.dumps(g_d, indent=1))
    return 0


def cmd_h3_offline(_args: argparse.Namespace) -> int:
    """G-H：θ* の H3 の hit@3 − 基準 ≥ ＋0.005 かつ 両方の区間の下端 > 0．G-D を通っていなければ計算しない."""
    g_d = json.loads((OUT / "g_d.json").read_text(encoding="utf-8"))
    if not g_d["passed"]:
        raise SystemExit("G-D not passed: H3 must not be computed")
    sel = json.loads((OUT / "dev_selection.json").read_text(encoding="utf-8"))
    theta = (str(sel["theta_star"][0]), float(sel["theta_star"][1]))
    inp = load_inputs("holdout3")
    base_sel, base_hit, _, _ = select_all(inp, ("lin", 0.0))
    star_sel, star_hit, _, _ = select_all(inp, theta)
    _, rounded_hit, _, _ = select_all(inp, theta, rounded=True)
    gate = bootstrap_pair(star_hit, base_hit, owners_of(inp))
    result = {
        "theta_star": list(theta),
        "n_questions": len(inp["qids"]),
        "base_hit3": float(base_hit.mean()),
        "theta_star_hit3": float(star_hit.mean()),
        **gate,
        "min_diff": GATE_MIN_DIFF,
        **swap_counts(star_hit, base_hit),
        "quartiles_base": quartile_hits(inp, base_hit),
        "quartiles_theta_star": quartile_hits(inp, star_hit),
        "rounded_log2_arm": {
            "hit3": float(rounded_hit.mean()),
            "drop_vs_theta_star": float(rounded_hit.mean() - star_hit.mean()),
        },
    }
    (OUT / "h3_offline.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    selection = {q: s for q, s in zip(inp["qids"], star_sel, strict=True)}
    (OFFLINE / "holdout3_theta_star_selection.json").write_text(
        json.dumps(selection, ensure_ascii=False), encoding="utf-8"
    )
    (OFFLINE / "holdout3_base_selection.json").write_text(
        json.dumps(dict(zip(inp["qids"], base_sel, strict=True)), ensure_ascii=False),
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
    args = parser.parse_args()
    OFFLINE.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
