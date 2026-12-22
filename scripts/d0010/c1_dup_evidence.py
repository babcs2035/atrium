"""d0010 C1 の値 duplicated_evidence（Iteration 60）：根拠のメールが別の受信箱にもある問（質問集合 HD．question_split: dup_evidence）の準備と集計．

**この集合の問は「根拠のメールとほぼ同じメール（Jaccard >= 0.9）が別の受信箱にもある」問であり，複数の持ち主にまたがる情報の統合を要する質問ではない（根拠の重複である）．**
事前登録は journal の Iteration 60，設計の自動判断は backlog B174．

使い方（リポジトリの直下．CPU のみ．データは --data-dir の enronqa/ から読む）:
    uv run python scripts/d0010/c1_dup_evidence.py select
        HD の質問・gold（`atrium data enronqa dup-evidence` で作ったもの）から，ゲート G-DSET・G-HD-N・G-DISJ・G-HOLD を確かめ，
        results/d0010_c1_dup_evidence/dup_questions_summary.json（数だけ）と dup_holders.json（メールの path だけ．本文は入れない）を書く．
        実機の前に commit して push する（選び方を結果の前に固定するため）．
    uv run python scripts/d0010/c1_dup_evidence.py drift-prepare
        G-DRIFT 用：H3 の P-rrf r1 の最終回答から無作為の 200 問（種 12）の行を drift/e3rj_p_rrf_r1_200/ へ写す（採点は c1_dup_post.sh judge）．
    uv run python scripts/d0010/c1_dup_evidence.py derive
        P の 3 回の V2・R3′ の派生の実行（`e3_verdict.derive`．ce・検証・採点の後．e3 の置き場所を HD に差し替えて呼ぶ）．
    uv run python scripts/d0010/c1_dup_evidence.py aggregate
        ゲートを確かめて c1_dup_evidence.json・analysis_report.md を書く（abstain の labels/ の後）．
出力は results/d0010_c1_dup_evidence/ の下だけ．既存の run・質問ファイルは書き換えない．
部品は既存のものを使う：`e3_verdict`（derive・decomposition・exposure・score_section・majority_mcnemar．置き場所を HD に差し替える），
`c1_inbox_size`（interval_vs_checked・hit_and_chosen・run_stat），`e1_surname_split`（差の差の百分位ブートストラップ），`e3_gates`（same-p・same-top・failures），
`atrium.rerun_variance`（build_matrices・read_outcomes）．統計量を新しく導出していない（受信箱を単位にしたブートストラップだけが新規で，
受信箱を群として復元抽出し群の合計の比で平均を出す標準のクラスターブートストラップ．Efron・Tibshirani, An Introduction to the Bootstrap, 1993 の 8 章の「複数の単位をまとめて復元抽出する」考え方）．
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array
from atrium.benchmarks import load_questions
from atrium.config import load_config
from atrium.data_enronqa import (
    DUP_EVIDENCE_GOLD_FILE,
    DUP_EVIDENCE_PER_INBOX,
    EXTRA_SPLIT_GOLD_FILES,
    GOLD_FILE,
    QUESTION_FILES,
    SPLITS,
    _duplicate_email_paths,
    _read_split,
    dup_evidence_holders,
    read_emails,
)
from atrium.paths import dataset_paths
from atrium.verdict import ALPHA, BOOTSTRAP_CHUNK, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED

sys.path.insert(0, str(Path(__file__).parent))
import c1_inbox_size as c1s  # noqa: E402  区間・hit@3・実行の集計の部品（Iteration 59）
import e1_surname_split as e1  # noqa: E402  差の差の百分位ブートストラップ（Iteration 45）
import e3_gates as e3g  # noqa: E402  G0・G3 の部品（Iteration 48）
import e3_verdict as e3  # noqa: E402  P・C* の実行と集計の部品（Iteration 48）

RESULTS = Path("results")
OUT = RESULTS / "d0010_c1_dup_evidence"
SUMMARY_FILE = OUT / "dup_questions_summary.json"
HOLDERS_FILE = OUT / "dup_holders.json"
EQ0_DUPLICATE_PATHS = RESULTS / "20261009_eq0_data_check" / "v3_duplicate_paths.json"
# 事前登録のゲートの値（結果を見る前に固定）
G_DSET_MIN_JACCARD = 0.95
G_HD_N_RANGE = (800, 2820)
EXPECTED_SDUP_PATHS = 2250
EXPECTED_SDUP_TEST_QUESTIONS = 2722


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """JSON Lines を読む（gold の形）．"""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def select(data_dir: Path) -> int:
    """HD のゲートを確かめて，dup_questions_summary.json・dup_holders.json を書く．ゲートが 1 つでも落ちれば書かずに 1 を返す．"""
    cfg = load_config(Path("config.yaml"))
    e = cfg.data.require_enronqa()
    paths = dataset_paths(data_dir, "enronqa")
    bench = paths.questions.parent
    gates: dict[str, Any] = {}

    # G-DSET：除外の集合と EQ0 の集合の一致
    s_dup = _duplicate_email_paths(cfg, paths)
    eq0 = set(json.loads(EQ0_DUPLICATE_PATHS.read_text(encoding="utf-8")))
    jaccard = len(s_dup & eq0) / len(s_dup | eq0)
    gates["G-DSET"] = {
        "n_sdup_paths": len(s_dup),
        "n_eq0_paths": len(eq0),
        "n_intersection": len(s_dup & eq0),
        "jaccard": jaccard,
        "pass": jaccard >= G_DSET_MIN_JACCARD,
    }

    # G-HD-N：数
    test_rows = _read_split(paths, "test", ["path", "user", "questions"])
    n_sdup_questions = sum(len(r["questions"]) for r in test_rows if r["path"] in s_dup)
    hd_questions = load_questions(bench / QUESTION_FILES["dup_evidence"])
    hd_gold = read_jsonl(bench / DUP_EVIDENCE_GOLD_FILE)
    per_inbox = Counter(q.bank for q in hd_questions)
    gates["G-HD-N"] = {
        "n_sdup_test_questions": n_sdup_questions,
        "n_sdup_test_questions_eq0": EXPECTED_SDUP_TEST_QUESTIONS,
        "n_hd_questions": len(hd_questions),
        "n_hd_inboxes": len(per_inbox),
        "max_per_inbox": max(per_inbox.values()),
        "n_inboxes_at_cap": sum(n == DUP_EVIDENCE_PER_INBOX for n in per_inbox.values()),
        "pass": G_HD_N_RANGE[0] <= len(hd_questions) <= G_HD_N_RANGE[1]
        and max(per_inbox.values()) <= DUP_EVIDENCE_PER_INBOX,
    }

    # G-DISJ：既存の全ての質問・gold と qid・正解のメールの path が重ならない（既存の質問の正解のメールが S_dup に無いことの確かめ）
    other_qids: set[str] = set()
    for split in (*SPLITS, *EXTRA_SPLIT_GOLD_FILES):
        if split != "dup_evidence" and (bench / QUESTION_FILES[split]).exists():
            other_qids |= {q.qid for q in load_questions(bench / QUESTION_FILES[split])}
    other_gold = read_jsonl(bench / GOLD_FILE)
    for split, name in EXTRA_SPLIT_GOLD_FILES.items():
        if split != "dup_evidence" and (bench / name).exists():
            other_gold += read_jsonl(bench / name)
    hd_paths = {g["path"] for g in hd_gold}
    qid_overlap = {q.qid for q in hd_questions} & other_qids
    path_overlap = hd_paths & {g["path"] for g in other_gold}
    gates["G-DISJ"] = {
        "n_other_questions": len(other_qids),
        "n_other_gold": len(other_gold),
        "n_qid_overlap": len(qid_overlap),
        "n_path_overlap": len(path_overlap),
        "hd_paths_all_in_sdup": hd_paths <= s_dup,
        "pass": not qid_overlap and not path_overlap and hd_paths <= s_dup,
    }

    # G-HOLD：全ての問で |D(q)| >= 1
    holders = dup_evidence_holders(
        read_emails(paths), hd_gold, e.duplicate_jaccard, cfg.experiment.seed
    )
    sizes = Counter(min(len(h["holders"]), 3) for h in holders.values())
    gates["G-HOLD"] = {
        "n_questions": len(holders),
        "n_questions_without_holder": sum(not h["holders"] for h in holders.values()),
        "holder_count_distribution_capped_at_3": {str(k): sizes[k] for k in sorted(sizes)},
        "n_questions_with_same_inbox_copy": sum(
            bool(h["same_inbox_copies"]) for h in holders.values()
        ),
        "pass": all(h["holders"] for h in holders.values()) and len(holders) == len(hd_questions),
    }

    summary = {
        "split": "dup_evidence",
        "seed": cfg.experiment.seed,
        "per_inbox_cap": DUP_EVIDENCE_PER_INBOX,
        "duplicate_jaccard": e.duplicate_jaccard,
        "per_inbox_questions": dict(sorted(per_inbox.items())),
        "gates": gates,
        "all_pass": all(g["pass"] for g in gates.values()),
    }
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "per_inbox_questions"},
            ensure_ascii=False,
            indent=2,
        )
    )
    if not summary["all_pass"]:
        print("GATE FAILED: nothing written", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    HOLDERS_FILE.write_text(
        json.dumps(holders, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return 0


# ── 実行の置き場所（e3_verdict のモジュール変数を HD の run に差し替える） ─────────────────────────────

H3_P_RUNS = list(e3.P_RUNS["rrf"])
H3_C_RUNS = list(e3.C_STAR_RUNS)
H3_DERIVED = e3.DERIVED
P_RUN_DIRS = [RESULTS / f"d0010_c1_dup_p_rrf_r{i}" for i in (1, 2, 3)]
C_RUN_DIRS = [RESULTS / f"d0010_c1_dup_cstar_r{i}" for i in (1, 2, 3)]
DRIFT_DIR = OUT / "drift" / "e3rj_p_rrf_r1_200"
DRIFT_QUESTIONS = 200
DRIFT_SEED = 12
DRIFT_MIN_AGREEMENT = 0.97
# E3 の H3 の P-rrf r1 の採点し直し（2026-12-20）と，それが指す元の実行
E3_REJUDGE_P_R1 = e3.REJUDGE / "e3rj_p_rrf_r1"
H3_P_R1_SOURCE = RESULTS / "d0009_b3icl_h3_rrf"
G0_MIN_AGREEMENT = 0.999
G3_MAX_FAILURE_SHARE = 0.01
H3_REFERENCE_DELTA = -0.0125
H3_REFERENCE_HIT_LABEL = 0.9407
REFERENCE_TOLERANCE = 5e-4
# G-DRIFT の食い違いの向きが偏るかの記述の下限（片方向の数がこれ以上で「向きあり」と書く）
SELECTION_CATEGORIES = ("bank", "other_holder", "outside", "none")


def point_e3_at_hd() -> None:
    """e3_verdict の P・C*・出力先・採点の置き場所を HD の run に差し替える（H3 の値は H3_* に退避済み）．"""
    e3.OUT = OUT
    e3.DERIVED = OUT / "derived"
    e3.REJUDGE = OUT / "drift"
    e3.LABELS = OUT / "labels"
    e3.GATES = OUT / "gates"
    e3.P_RUNS = {"rrf": P_RUN_DIRS}
    e3.C_STAR_RUNS = C_RUN_DIRS


def drift_prepare() -> int:
    """G-DRIFT：H3 の P-rrf r1 の成功した問から無作為の 200 問（種 12）の行を写し，採点の入力の run のディレクトリを作る．"""
    rows = {q: r for q, r in c1s.read_rows_by_qid(H3_P_R1_SOURCE).items() if r.get("error") is None}
    qids = sorted(rows)
    rng = np.random.default_rng(DRIFT_SEED)
    chosen = sorted(
        qids[int(i)] for i in rng.choice(len(qids), size=DRIFT_QUESTIONS, replace=False)
    )
    DRIFT_DIR.mkdir(parents=True, exist_ok=True)
    (DRIFT_DIR / "results.jsonl").write_text(
        "".join(json.dumps(rows[q], ensure_ascii=False) + "\n" for q in chosen), encoding="utf-8"
    )
    shutil.copyfile(H3_P_R1_SOURCE / "run_meta.json", DRIFT_DIR / "run_meta.json")
    (DRIFT_DIR / "qids.json").write_text(json.dumps(chosen), encoding="utf-8")
    print(f"drift: {len(chosen)} questions from {H3_P_R1_SOURCE.name} (seed {DRIFT_SEED})")
    return 0


def drift_check() -> dict[str, Any]:
    """G-DRIFT（記述）：今回の採点の 200 問の最終回答の正誤と，E3（2026-12-20）の同じ問の正誤の一致率と食い違いの向き．"""
    new = e3g.read_final_judgements(DRIFT_DIR)
    old = e3g.read_final_judgements(E3_REJUDGE_P_R1)
    keys = [q for q in new if q in old]
    agree = sum(new[q] == old[q] for q in keys)
    flips = Counter(f"E3 {old[q]} -> 今回 {new[q]}" for q in keys if new[q] != old[q])
    share = agree / len(keys) if keys else None
    return {
        "n_questions": len(keys),
        "agreement": share,
        "min_agreement": DRIFT_MIN_AGREEMENT,
        "pass_descriptive": share is not None and share >= DRIFT_MIN_AGREEMENT,
        "disagreements": dict(flips),
        "note": "記述．通らなければ H3 と比べる値に「採点の時点の違いを含む」と添える（止めない）",
    }


# ── 持ち主の特定・選択・根拠の取得 ─────────────────────────────────────────────────────────────


def holder_sets(
    holders: Mapping[str, Mapping[str, Any]], qid: str
) -> tuple[str, set[str], set[str]]:
    """問の（bank，D(q)，E(q) の path の集合）．"""
    h = holders[qid]
    return str(h["bank"]), set(h["holders"]), set(h["evidence_paths"])


def p_run_vectors(
    source: Path, derived: Path, qids: Sequence[str], holders: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """P の 1 回の実行の問ごとの値（qids の順）：候補の中の持ち主の数・hit@3_label・選んだ候補の区分・文脈に入った根拠の写しの有無．"""
    src = c1s.read_rows_by_qid(source)
    der = c1s.read_rows_by_qid(derived)
    n_owner_in, hit_label, category, ctx_all, ctx_chosen = [], [], [], [], []
    for q in qids:
        bank, d_set, evidence = holder_sets(holders, q)
        owner = src[q].get("owner_answer") or {}
        cands = [str(c) for c in owner.get("candidate_sources") or []]
        n_owner_in.append(len({bank, *d_set} & set(cands)))
        hit_label.append(float(bank in cands))
        chosen = der[q].get("chosen_source")
        category.append(
            "none"
            if chosen is None
            else "bank"
            if chosen == bank
            else "other_holder"
            if chosen in d_set
            else "outside"
        )
        by_source = {
            str(c["source"]): set(c.get("context_doc_ids") or [])
            for c in owner.get("candidates") or []
        }
        ctx_all.append(
            float(bool(evidence & set().union(*by_source.values()))) if by_source else 0.0
        )
        ctx_chosen.append(
            float(chosen is not None and bool(evidence & by_source.get(str(chosen), set())))
        )
    return {
        "n_owner_in": np.array(n_owner_in),
        "hit_label": np.array(hit_label, dtype=np.float64),
        "category": np.array(category),
        "ctx_all": np.array(ctx_all, dtype=np.float64),
        "ctx_chosen": np.array(ctx_chosen, dtype=np.float64),
    }


def identification(
    vectors: Sequence[Mapping[str, Any]],
    qids: Sequence[str],
    holders: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """持ち主の特定（出すもの 1）：hit@3_any・hit@3_label・候補に入った根拠の持ち主の数の分布・|D(q)| 別の hit．各 3 回の平均と実行ごと．"""
    n_holders = np.array([len(holders[q]["holders"]) for q in qids])
    classes = {"1": n_holders == 1, "2": n_holders == 2, "3_or_more": n_holders >= 3}
    hit_any = np.stack([(v["n_owner_in"] >= 1).astype(np.float64) for v in vectors])
    hit_label = np.stack([v["hit_label"] for v in vectors])
    out: dict[str, Any] = {
        "hit_at_3_any": c1s.run_stat(hit_any),
        "hit_at_3_label": c1s.run_stat(hit_label),
        "owner_count_distribution": {
            str(k): c1s.run_stat(
                np.stack([(v["n_owner_in"] == k).astype(np.float64) for v in vectors])
            )
            for k in range(4)
        },
        "by_holder_count": {
            name: {
                "n_questions": int(mask.sum()),
                "hit_at_3_any": c1s.run_stat(hit_any[:, mask]),
                "hit_at_3_label": c1s.run_stat(hit_label[:, mask]),
            }
            for name, mask in classes.items()
        },
    }
    return out


def selection(vectors: Sequence[Mapping[str, Any]], y_p: F64Array) -> dict[str, Any]:
    """V2 が選んだ候補の受信箱の区分（bank・他の持ち主・それ以外）の割合と，区分ごとの正答率（出すもの 2）．実行ごとの値の平均．"""
    out: dict[str, Any] = {}
    for name in SELECTION_CATEGORIES:
        shares = [float((v["category"] == name).mean()) for v in vectors]
        accs = [
            float(y_p[i, v["category"] == name].mean()) if (v["category"] == name).any() else None
            for i, v in enumerate(vectors)
        ]
        valid = [a for a in accs if a is not None]
        out[name] = {
            "share": {"mean": float(np.mean(shares)), "by_run": shares},
            "accuracy": {"mean": float(np.mean(valid)) if valid else None, "by_run": accs},
            "n_questions_run1": int((vectors[0]["category"] == name).sum()),
        }
    return out


def central_retrieval(
    c_dirs: Sequence[Path], qids: Sequence[str], holders: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """C* の上位 5 通に根拠の写し E(q) の要素が入る割合と，入った数（0・1・2 以上）の分布（出すもの 3）．"""
    per_run: list[dict[str, float]] = []
    for d in c_dirs:
        rows = c1s.read_rows_by_qid(d)
        counts = np.array(
            [len(holder_sets(holders, q)[2] & set(rows[q].get("top_doc_ids") or [])) for q in qids]
        )
        per_run.append(
            {
                "any": float((counts >= 1).mean()),
                "count_0": float((counts == 0).mean()),
                "count_1": float((counts == 1).mean()),
                "count_2_or_more": float((counts >= 2).mean()),
            }
        )
    return {
        "by_run": per_run,
        "mean": {k: float(np.mean([r[k] for r in per_run])) for k in per_run[0]},
    }


# ── H3 との比べ方（記述） ───────────────────────────────────────────────────────────────────────


def cluster_difference_of_differences(
    s_a: F64Array,
    banks_a: Sequence[str],
    s_b: F64Array,
    banks_b: Sequence[str],
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """受信箱を単位にした差の差 mean(s_a) − mean(s_b) と百分位 95% 区間（参考．判定に使わない）．

    各集合の中で受信箱を独立に復元抽出し，抽出した受信箱の問の合計 / 問の数で平均を出す（集合の間は対応づけない）．
    """

    def per_inbox(s: F64Array, banks: Sequence[str]) -> tuple[F64Array, F64Array]:
        names = sorted(set(banks))
        sums = np.array([s[[b == n for b in banks]].sum() for n in names], dtype=np.float64)
        counts = np.array([sum(b == n for b in banks) for n in names], dtype=np.float64)
        return sums, counts

    rng = np.random.default_rng(seed)
    sums_a, counts_a = per_inbox(s_a, banks_a)
    sums_b, counts_b = per_inbox(s_b, banks_b)
    parts: list[F64Array] = []
    for start in range(0, samples, BOOTSTRAP_CHUNK):
        size = min(BOOTSTRAP_CHUNK, samples - start)
        ia = rng.integers(0, len(sums_a), size=(size, len(sums_a)))
        ib = rng.integers(0, len(sums_b), size=(size, len(sums_b)))
        parts.append(
            sums_a[ia].sum(axis=1) / counts_a[ia].sum(axis=1)
            - sums_b[ib].sum(axis=1) / counts_b[ib].sum(axis=1)
        )
    draws = np.concatenate(parts)
    low, high = (float(np.percentile(draws, 100 * q)) for q in (ALPHA / 2, 1 - ALPHA / 2))
    return {
        "difference": float(s_a.mean() - s_b.mean()),
        "ci95": [low, high],
        "contains_zero": bool(low <= 0.0 <= high),
        "n_inboxes_a": len(sums_a),
        "n_inboxes_b": len(sums_b),
        "bootstrap": {"samples": samples, "seed": seed, "unit": "inbox", "paired": False},
    }


def h3_reference(hd_inboxes: set[str]) -> dict[str, Any]:
    """H3（重複の無い問．E3 の P-rrf の V2 3 回 対 C* 3 回）の全体と，HD と同じ受信箱に絞った値・問ごとの値．"""
    p_v2 = [H3_DERIVED / f"{d.name}_V2" for d in H3_P_RUNS]
    qids, y, _ = rv.build_matrices({"P": p_v2, "C": H3_C_RUNS})
    hit = np.stack(
        [c1s.hit_and_chosen(s, d, qids)[0] for s, d in zip(H3_P_RUNS, p_v2, strict=True)]
    )
    bank_of = {q: str(r["bank"]) for q, r in c1s.read_rows_by_qid(H3_P_RUNS[0]).items()}
    banks = [bank_of[q] for q in qids]
    in_hd = np.array([b in hd_inboxes for b in banks])
    s_acc = y["P"].mean(axis=0) - y["C"].mean(axis=0)
    return {
        "n_questions": len(qids),
        "n_questions_same_inboxes": int(in_hd.sum()),
        "delta_all": float(s_acc.mean()),
        "hit_at_3_label_all": float(hit.mean()),
        "delta_same_inboxes": float(s_acc[in_hd].mean()),
        "hit_at_3_label_same_inboxes": float(hit[:, in_hd].mean()),
        "_s_acc": s_acc[in_hd],
        "_s_hit": hit.mean(axis=0)[in_hd],
        "_banks": [b for b, m in zip(banks, in_hd, strict=True) if m],
    }


# ── ゲート・集計 ───────────────────────────────────────────────────────────────────────────────


def gate_checks(p_dirs: Sequence[Path], c_dirs: Sequence[Path]) -> dict[str, Any]:
    """G0（3 回の取得の一致 >= 0.999）・G3（失敗 <= 1%）・G-QID（qid の重複の行を最後の 1 行にする）．"""
    same_p = e3g.same_p(list(p_dirs))
    same_c = e3g.same_top(list(c_dirs))
    fails = e3g.failures([*p_dirs, *c_dirs])
    qid_check = {}
    for d in (*p_dirs, *c_dirs):
        raw = sum(
            1 for line in (d / "results.jsonl").read_text("utf-8").splitlines() if line.strip()
        )
        qid_check[d.name] = {"rows": raw, "unique_qids": len(read_results(d / "results.jsonl"))}
    return {
        "G0_P": same_p | {"pass": all(x["pass"] for x in same_p["pairs"])},
        "G0_C": same_c | {"pass": all(x["pass"] for x in same_c["pairs"])},
        "G3": {"runs": fails, "pass": all(x["pass"] for x in fails.values())},
        "G-QID": {
            "runs": qid_check,
            "note": "rerun_variance.read_results は qid ごとの最後の行を採る．rows > unique_qids の run は再開で追記された行",
            "pass": True,
        },
    }


def read_summary_gates() -> dict[str, Any]:
    """select が書いた G-DSET・G-HD-N・G-DISJ・G-HOLD の結果．"""
    gates: dict[str, Any] = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))["gates"]
    return gates


def derive_main() -> int:
    """e3_verdict.derive を HD の run に向けて呼ぶ（V2・R3′ の派生の実行を OUT/derived/ へ）．"""
    point_e3_at_hd()
    print(json.dumps(e3.derive()))
    return 0


def aggregate_main() -> int:
    """ゲートを確かめて，P と C* の持ち主の特定・選択・取得・正答率・得点・露出と H3 との比べる値を c1_dup_evidence.json・analysis_report.md に書く．"""
    holders = json.loads(HOLDERS_FILE.read_text(encoding="utf-8"))
    summary = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
    hd_inboxes = set(summary["per_inbox_questions"])
    h3 = h3_reference(hd_inboxes)
    point_e3_at_hd()

    p_v2 = [e3.derived_dir(d, "V2") for d in P_RUN_DIRS]
    p_r3p = [e3.derived_dir(d, "R3p") for d in P_RUN_DIRS]
    qids, y, info = rv.build_matrices({"P": p_v2, "C": C_RUN_DIRS})
    vectors = [p_run_vectors(s, d, qids, holders) for s, d in zip(P_RUN_DIRS, p_v2, strict=True)]
    majority = e3.majority_mcnemar(y["P"], y["C"])
    accuracy = {
        "n_questions": len(qids),
        "build_info": info,
        "P_V2": c1s.run_stat(y["P"]),
        "C_star": c1s.run_stat(y["C"]),
        "P_V2_vs_C_star": c1s.interval_vs_checked(y["P"], y["C"]),
        "majority_mcnemar": majority,
    }
    qids_r, y_r, _ = rv.build_matrices({"P": p_r3p, "C": C_RUN_DIRS})
    accuracy["P_R3p_vs_C_star"] = {
        "n_questions": len(qids_r),
        **c1s.interval_vs_checked(y_r["P"], y_r["C"]),
    }

    s_acc = y["P"].mean(axis=0) - y["C"].mean(axis=0)
    hit_label_q = np.stack([v["hit_label"] for v in vectors]).mean(axis=0)
    banks = [str(holders[q]["bank"]) for q in qids]
    comparison = {
        "H3_reference": {k: v for k, v in h3.items() if not k.startswith("_")},
        "HD_minus_H3_same_inboxes": {
            "P_minus_C_star": {
                "question_unit": e1.difference_of_differences(s_acc, h3["_s_acc"]),
                "inbox_unit": cluster_difference_of_differences(
                    s_acc, banks, h3["_s_acc"], h3["_banks"]
                ),
            },
            "hit_at_3_label": {
                "question_unit": e1.difference_of_differences(hit_label_q, h3["_s_hit"]),
                "inbox_unit": cluster_difference_of_differences(
                    hit_label_q, banks, h3["_s_hit"], h3["_banks"]
                ),
            },
        },
        "note": "記述（判定しない）．質問集合・採点の時点が違う．区間が 0 を含むかだけを見る",
    }

    drift = drift_check() if (DRIFT_DIR / "judgements.jsonl").exists() else None
    gates = {
        **read_summary_gates(),
        **gate_checks(P_RUN_DIRS, C_RUN_DIRS),
        "H3_reference_values": {
            "delta_all": h3["delta_all"],
            "hit_at_3_label_all": h3["hit_at_3_label_all"],
            "pass": abs(h3["delta_all"] - H3_REFERENCE_DELTA) <= REFERENCE_TOLERANCE
            and abs(h3["hit_at_3_label_all"] - H3_REFERENCE_HIT_LABEL) <= REFERENCE_TOLERANCE,
        },
    }
    report: dict[str, Any] = {
        "iteration": 60,
        "split": "dup_evidence",
        "scope_note": "この集合の問は「根拠のメールとほぼ同じメール（Jaccard >= 0.9）が別の受信箱にもある」問であり，複数の持ち主にまたがる情報の統合を要する質問ではない（根拠の重複である）",
        "n_questions_hd": summary["gates"]["G-HD-N"]["n_hd_questions"],
        "identification_P_rrf": identification(vectors, qids, holders),
        "selection_V2": selection(vectors, y["P"]),
        "evidence_retrieval": {
            "P_all_candidates_context_has_evidence": c1s.run_stat(
                np.stack([v["ctx_all"] for v in vectors])
            ),
            "P_chosen_context_has_evidence": c1s.run_stat(
                np.stack([v["ctx_chosen"] for v in vectors])
            ),
            "C_star_top5": central_retrieval(C_RUN_DIRS, qids, holders),
        },
        "accuracy": accuracy,
        "truthfulness_score": e3.score_section(qids) if e3.LABELS.exists() else None,
        "exposure": {
            "P_rrf": e3.exposure(P_RUN_DIRS),
            "central_C_star": e3.central_exposure(C_RUN_DIRS[0]),
        },
        "comparison_with_H3": comparison,
        "gates": gates,
        "G_DRIFT": drift,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "c1_dup_evidence.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (OUT / "analysis_report.md").write_text(render_report(report), encoding="utf-8")
    passed = {k: bool(v.get("pass")) for k, v in gates.items()}
    print(json.dumps(passed, ensure_ascii=False))
    return 0 if all(passed.values()) else 2


def render_report(report: Mapping[str, Any]) -> str:
    """c1_dup_evidence.json の数値を Markdown にする（解釈は書かない）．"""
    f, ci = c1s.fmt, c1s.fmt_ci
    ident, sel, ev, acc = (
        report["identification_P_rrf"],
        report["selection_V2"],
        report["evidence_retrieval"],
        report["accuracy"],
    )
    vs, maj = acc["P_V2_vs_C_star"], acc["majority_mcnemar"]
    lines = [
        "# d0010 C1 duplicated_evidence（Iteration 60）：根拠が別の受信箱にもある問（HD）の記述",
        "",
        f"- **{report['scope_note']}**",
        f"- HD の問：{report['n_questions_hd']}．P-rrf の V2 と C* の全実行で成功し判定の付いた問：{acc['n_questions']}．判定は置かない（記述）．",
        f"- ゲート：{json.dumps({k: v.get('pass') for k, v in report['gates'].items()}, ensure_ascii=False)}",
        "",
        "## 1. 持ち主の特定（P-rrf．3 回の平均）",
        "",
        f"- hit@3_any（bank か D(q) の受信箱が候補に入る）：{f(ident['hit_at_3_any']['mean'])}（実行ごと {ident['hit_at_3_any']['by_run']}）",
        f"- hit@3_label（bank が候補に入る．H3 は {H3_REFERENCE_HIT_LABEL}）：{f(ident['hit_at_3_label']['mean'])}",
        "- 候補に入った根拠の持ち主の数の分布（0・1・2・3）："
        + "・".join(f(ident["owner_count_distribution"][str(k)]["mean"]) for k in range(4)),
        "",
        "| \\|D(q)\\| | 問 | hit@3_any | hit@3_label |",
        "|---|---|---|---|",
    ]
    for name, e in ident["by_holder_count"].items():
        lines.append(
            f"| {name} | {e['n_questions']} | {f(e['hit_at_3_any']['mean'])} | {f(e['hit_at_3_label']['mean'])} |"
        )
    lines += ["", "## 2. V2 が選んだ候補の区分", "", "| 区分 | 割合 | 正答率 |", "|---|---|---|"]
    for name, e in sel.items():
        lines.append(f"| {name} | {f(e['share']['mean'])} | {f(e['accuracy']['mean'])} |")
    p_all, p_ch, c5 = (
        ev["P_all_candidates_context_has_evidence"],
        ev["P_chosen_context_has_evidence"],
        ev["C_star_top5"]["mean"],
    )
    lines += [
        "",
        "## 3. 根拠の取得",
        "",
        f"- P：全候補の文脈（15 通）に E(q) の要素が入る割合 {f(p_all['mean'])}，選んだ候補の文脈（5 通）に入る割合 {f(p_ch['mean'])}",
        f"- C*：上位 5 通に E(q) の要素が入る割合 {f(c5['any'])}（入った数 0・1・2 以上：{f(c5['count_0'])}・{f(c5['count_1'])}・{f(c5['count_2_or_more'])}）",
        "",
        "## 4. 正答率",
        "",
        f"- P（V2）{f(acc['P_V2']['mean'])}，C* {f(acc['C_star']['mean'])}，差 {f(vs['delta'], signed=True)}",
        f"- 区間 1（2 段のブートストラップ）{ci(vs['bootstrap_two_stage_ci95'])}，区間 2（解析的）{ci(vs['analytic_ci95'])}"
        + (f"（{vs['analytic_note']}）" if vs.get("analytic_note") else ""),
        f"- 3 回の多数決の McNemar（b = P だけ正解，c = C* だけ正解）：{maj['b_only_p']}/{maj['c_only_central']}，p = {f(maj['p'], 4)}",
        f"- R3′ − C*：{f(acc['P_R3p_vs_C_star']['delta'], signed=True)} {ci(acc['P_R3p_vs_C_star']['bootstrap_two_stage_ci95'])}（問 {acc['P_R3p_vs_C_star']['n_questions']}）",
        "",
        "## 5. 併記（採用の判定ではない）",
        "",
        f"```\n{json.dumps({'truthfulness_score': report['truthfulness_score'], 'exposure': report['exposure']}, indent=1, ensure_ascii=False)}\n```",
        "",
        "## 6. H3 との比べる値（記述）",
        "",
        f"```\n{json.dumps(report['comparison_with_H3'], indent=1, ensure_ascii=False)}\n```",
        "",
        "## ゲートと G-DRIFT",
        "",
        f"```\n{json.dumps({'gates': report['gates'], 'G_DRIFT': report['G_DRIFT']}, indent=1, ensure_ascii=False)}\n```",
        "",
        "## 限界",
        "",
        "- P-bm25 腕と oracle は流していない．P の最終回答の選択 V2 はオフラインの当てはめ（実機の選択との一致を確かめた範囲は p0007_f6_agree の 300 問だけ）．",
        "- HD は受信箱あたり最大 20 問で，大きい受信箱の問を全ては含まない．質問集合・採点の時点が H3 と違うので，HD − H3 の差は記述だけである．",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    """サブコマンドを実行する．"""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["select", "drift-prepare", "derive", "aggregate"])
    parser.add_argument("--data-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    if args.command == "select":
        return select(args.data_dir)
    return {"drift-prepare": drift_prepare, "derive": derive_main, "aggregate": aggregate_main}[
        args.command
    ]()


if __name__ == "__main__":
    sys.exit(main())
