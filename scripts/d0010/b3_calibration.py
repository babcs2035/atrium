"""d0010 B3（Iteration 64）：V2 の得点の確信度の較正と，部分点（CRAG の 4 分類）の再集計．既存の results だけを読む（calib は GPU なし）．

事前登録は .claude/research/journal.md の「Iteration 64」と backlog B183．判定の語は書かず，数値と事前登録の規則の真偽だけを出す．

使い方（リポジトリの直下）:
    uv run python scripts/d0010/b3_calibration.py calib          # (A) 較正．G0 が外れたら止める（gates.json）．calibration.json・reliability_*.csv
    # （wafl500〜509 の qwen3:8b で）bash scripts/d0010/b3_judge.sh judge   # (B) H4 の V2 の最終回答の 4 分類 labels/<run>/crag4.jsonl
    uv run python scripts/d0010/b3_calibration.py manual-sample  # agent の確かめの 100 件（manual_check/sample_table.jsonl・sample_key.json）
    uv run python scripts/d0010/b3_calibration.py report         # 部分点の集計・agent の確かめ（manual_check/agent_labels.jsonl があれば）・analysis_report.md

確信度は c_V2（V2 が選んだ候補の予測確率．固定の重み．dev は v2_oof）と c_A（sigmoid(A(q))）．正誤は V2 の最終回答の既存の判定．
統計は既存の実装：`atrium.calibration_eval`（ECE 系）・`atrium.verdict.paired_bootstrap_ci`・`b2_verdict`（確信度・正誤・AUROC・CRAG 式）．
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium import calibration_eval as ce
from atrium import fabrication_eval as fe
from atrium import partial_credit_eval as pc
from atrium.verdict import BOOTSTRAP_SAMPLES, paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_verdict as b2  # noqa: E402  確信度・正誤・AUROC・CRAG 式の既存の実装

RESULTS = Path("results")
OUT = RESULTS / "d0010_b3_calibration"
LABELS = OUT / "labels"
MANUAL = OUT / "manual_check"
SEED = ce.CALIBRATION_SEED
CALIBRATORS = ("none", "platt", "isotonic")
CONFIDENCES = ("c_V2", "c_A")
# G0（既存の値の再現．journal の Iteration 64 の成功条件 1）
G0_H4_N, G0_H4_CORRECT = 2586, 2007
G0_H4_AUROC_V2, G0_H4_AUROC_A, G0_AUROC_TOLERANCE = 0.7639, 0.7645, 0.0005
G0_DEV_N, G0_DEV_CORRECT = 2948, 2153
# 較正の読み方の規則（成功条件 4）：ずれの下端がこの値を超えたら「ずれがある」
EXCESS_THRESHOLD = 0.02
# 流し直しの揺れの規則：9 実行の標準偏差がこの値を超えたら区間に併記する
JITTER_SD_LIMIT = 0.01
# G-CAL：合成の完全な較正の ECE の平均と帰無の平均の許容差・合成の回数
SYNTHETIC_TOLERANCE = 0.002
SYNTHETIC_DRAWS = 500
SYNTHETIC_SEED = 164
# 9 実行（H4 の P30．Iteration 61〜63）と H3 の P2P の流し直し
JITTER_RUNS = [f"d0010_{stem}_n30_p30_r{r}" for stem in ("d1", "d1e", "d1f") for r in (1, 2, 3)]
H3_P2P_RUNS = ["d0010_e3_h3_p_rrf_r2", "d0010_e3_h3_p_rrf_r3"]
# 部分点の「出せる」の規則（成功条件 6）
MAX_UNJUDGED_RATE, MIN_BINARY_AGREEMENT, MIN_ACCEPTABLE_AGREEMENT = 0.02, 0.90, 0.70
MANUAL_PER_CLASS = 25
EMAIL_EXCERPT_CHARS = 3000


@dataclass(frozen=True)
class QuestionSet:
    """質問の順に揃えた 1 つの集合（質問 ID・受信箱・V2 の最終回答の正誤・c_V2・A(q)）．"""

    name: str
    qids: list[str]
    banks: list[str]
    correct: list[bool]
    c_v2: list[float | None]
    a_score: list[float | None]


def banks_of(derived: Path, qids: Sequence[str]) -> list[str]:
    """派生の実行の results.jsonl の受信箱（質問の順）．"""
    bank = {r["qid"]: r["bank"] for r in b2.read_jsonl(derived / "results.jsonl")}
    return [bank[q] for q in qids]


def h4_set() -> QuestionSet:
    """H4 の V2（固定の重み）．"""
    sc = b2.h4_scenario()
    return QuestionSet(
        "h4",
        sc.qids,
        banks_of(b2.H4_DERIVED, sc.qids),
        [bool(c) for c in sc.correct],
        b2.h4_confidence_scores(sc.qids),
        sc.scores,
    )


def dev_set() -> QuestionSet:
    """dev の V2（交差検証の外側．`v2_oof` と同じ分割・同じ学習）．"""
    sc = b2.dev_scenarios()["p2p"]
    questions = b2.dev_questions()
    _, prob = b2.v2_oof(questions)
    by_qid = {q.qid: p for q, p in zip(questions, prob, strict=True)}
    return QuestionSet(
        "dev",
        sc.qids,
        banks_of(b2.DEV_V2OOF, sc.qids),
        [bool(c) for c in sc.correct],
        [by_qid.get(q) for q in sc.qids],
        sc.scores,
    )


def run_confidence(run_dir: Path) -> QuestionSet:
    """実行の V2（固定の重み）が選んだ候補の予測確率と，その候補の既存の判定（候補の無い問は確信度なし・不正解）．"""
    questions = ase.load_questions(
        run_dir, need_answer_features=False, verify_features=run_dir / "verify_features.jsonl"
    )
    _, selector = ase.load_selector(b2.V2_SELECTOR)
    if selector is None:
        raise SystemExit(f"{b2.V2_SELECTOR} has no learned weights")
    chosen = ase.choose_for("V2", questions, selector)
    conf: list[float | None] = []
    correct: list[bool] = []
    for q, c in zip(questions, chosen, strict=True):
        conf.append(None if c is None else float(selector.probabilities(q)[c]))
        correct.append(False if c is None else bool(q.correct[c]))
    return QuestionSet(
        run_dir.name,
        [q.qid for q in questions],
        [q.bank for q in questions],
        correct,
        conf,
        [None] * len(questions),
    )


def confidence_from_a(a: float | None) -> float | None:
    """c_A ＝ sigmoid(A(q))（A が無ければ確信度なし）．"""
    return None if a is None else float(ce.sigmoid([a])[0])


def confidence_of(qs: QuestionSet, name: str) -> list[float | None]:
    """確信度の名前（c_V2・c_A）から問ごとの値（c_A は sigmoid(A(q))）．"""
    if name == "c_V2":
        return qs.c_v2
    return [confidence_from_a(a) for a in qs.a_score]


def feature_of(qs: QuestionSet, name: str, keep: Sequence[int]) -> ce.F64:
    """Platt の入力：c_V2 は logit(c)，c_A は A(q) そのもの（sigmoid(A) の logit は A）．"""
    if name == "c_A":
        return np.asarray([qs.a_score[i] for i in keep], dtype=np.float64)
    return ce.logit([float(c) for i in keep if (c := qs.c_v2[i]) is not None])


# ── G0 ─────────────────────────────────────────────────────────────────────


def g0_gate(dev: QuestionSet, h4: QuestionSet) -> dict[str, Any]:
    """既存の値の再現（H4 の問の数・正解・AUROC，dev の正解）．"""
    auroc_v2 = b2.auroc(h4.correct, h4.c_v2)
    auroc_a = b2.auroc(h4.correct, h4.a_score)
    checks = {
        "h4_n": len(h4.qids) == G0_H4_N,
        "h4_correct": sum(h4.correct) == G0_H4_CORRECT,
        "h4_auroc_c_v2": auroc_v2 is not None
        and abs(auroc_v2 - G0_H4_AUROC_V2) <= G0_AUROC_TOLERANCE,
        "h4_auroc_a": auroc_a is not None and abs(auroc_a - G0_H4_AUROC_A) <= G0_AUROC_TOLERANCE,
        "dev_n": len(dev.qids) == G0_DEV_N,
        "dev_correct": sum(dev.correct) == G0_DEV_CORRECT,
    }
    return {
        "observed": {
            "h4_n": len(h4.qids),
            "h4_correct": sum(h4.correct),
            "h4_accuracy": sum(h4.correct) / len(h4.qids),
            "h4_auroc_c_v2": auroc_v2,
            "h4_auroc_a": auroc_a,
            "dev_n": len(dev.qids),
            "dev_correct": sum(dev.correct),
        },
        "checks": checks,
        "passed": all(checks.values()),
    }


def synthetic_gate(conf: ce.F64) -> dict[str, Any]:
    """G-CAL：H4 の c_V2 と同じ確信度で y を引いたときの ECE_15 の平均が，帰無の平均と一致する（区間の端の扱いの退行の確かめ）．"""
    rng = np.random.default_rng(SYNTHETIC_SEED)
    draws = [
        ce.ece_equal_width(conf, (rng.random(len(conf)) < conf).astype(np.float64))
        for _ in range(SYNTHETIC_DRAWS)
    ]
    null = ce.null_summary(conf, "width", ce.PRIMARY_BINS)["mean"]
    mean = float(np.mean(draws))
    return {
        "synthetic_mean": mean,
        "null_mean": null,
        "abs_diff": abs(mean - null),
        "passed": abs(mean - null) <= SYNTHETIC_TOLERANCE,
    }


# ── 較正の集計 ─────────────────────────────────────────────────────────────


def reading_of(summary: ce.CalibrationSummary, excess_ci: Sequence[float]) -> str:
    """較正の読み方の規則（成功条件 4）．"""
    if summary.ece_width_15 <= summary.null_width_15["p95"]:
        return "no_detectable_deviation"
    if excess_ci[0] > EXCESS_THRESHOLD:
        return "deviation_overconfident" if summary.gap > 0 else "deviation_underconfident"
    return "small_deviation"


def entry_of(conf: ce.F64, y: ce.F64, banks: Sequence[str], with_ci: bool = True) -> dict[str, Any]:
    """1 つの（確信度，集合，較正）の指標と ECE_15 の区間．"""
    summary = ce.summarize(conf, y)
    out: dict[str, Any] = asdict(summary)
    if with_ci:
        out["ece_width_15_ci"] = ce.bootstrap_interval(ce.ece_equal_width, conf, y, seed=SEED)
        out["ece_width_15_ci_grouped_by_inbox"] = ce.bootstrap_interval(
            ce.ece_equal_width, conf, y, seed=SEED, groups=banks
        )
        out["ece_mass_15_ci"] = ce.bootstrap_interval(ce.ece_equal_mass, conf, y, seed=SEED)
        out["excess_over_null_ci"] = ce.excess_over_null_interval(conf, y, seed=SEED)
        out["reading"] = reading_of(summary, out["excess_over_null_ci"])
    return out


def write_reliability_csv(name: str, conf: ce.F64, y: ce.F64) -> None:
    """信頼性図の表（等幅 15 区間）を reliability_<name>.csv に書く．"""
    rows = ce.reliability_table(conf, y)
    with (OUT / f"reliability_{name}.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def calibration_section(dev: QuestionSet, h4: QuestionSet) -> dict[str, Any]:
    """c_V2・c_A × dev・H4 × 較正なし・Platt・isotonic の指標．Platt・isotonic は dev で当てる（dev の値は当てはめ済みの集合の値）．"""
    out: dict[str, Any] = {}
    for cname in CONFIDENCES:
        kept = {}
        for qs in (dev, h4):
            conf_list = confidence_of(qs, cname)
            keep = ce.finite_index(conf_list)
            conf, y, dropped = ce.drop_missing(conf_list, qs.correct)
            kept[qs.name] = (keep, conf, y, dropped)
        _, dconf, dy, _ = kept["dev"]
        platt = ce.fit_platt(feature_of(dev, cname, kept["dev"][0]), dy)
        iso = ce.fit_isotonic(dconf, dy)
        for qs in (dev, h4):
            keep, conf, y, dropped = kept[qs.name]
            banks = [qs.banks[i] for i in keep]
            variants = {
                "none": conf,
                "platt": ce.apply_platt(feature_of(qs, cname, keep), platt),
                "isotonic": np.asarray(iso.predict(conf), dtype=np.float64),
            }
            for calibrator, c in variants.items():
                key = f"{cname}/{qs.name}/{calibrator}"
                out[key] = {
                    "n_missing_dropped": dropped,
                    "platt_coef": list(platt) if calibrator == "platt" else None,
                    **entry_of(c, y, banks),
                }
                write_reliability_csv(f"{cname}_{qs.name}_{calibrator}", c, y)
                print(f"{key}: ECE15={out[key]['ece_width_15']:.4f} reading={out[key]['reading']}")
    return out


def jitter_section() -> dict[str, Any]:
    """H4 の P30 の 9 実行の c_V2 の ECE_15（固定の重み）．平均・標準偏差・範囲．"""
    per_run: dict[str, Any] = {}
    values: list[float] = []
    for name in JITTER_RUNS:
        conf, y, dropped = ce.drop_missing(*_conf_correct(run_confidence(RESULTS / name)))
        s = ce.summarize(conf, y)
        per_run[name] = {
            "n": s.n,
            "n_missing_dropped": dropped,
            "accuracy": s.accuracy,
            "gap": s.gap,
            "auroc": s.auroc,
            "ece_width_15": s.ece_width_15,
            "null_width_15": s.null_width_15,
        }
        values.append(s.ece_width_15)
    sd = float(np.std(values, ddof=1))
    return {
        "per_run": per_run,
        "ece_width_15_mean": float(np.mean(values)),
        "ece_width_15_sd": sd,
        "ece_width_15_range": [min(values), max(values)],
        "sd_exceeds_limit": sd > JITTER_SD_LIMIT,
    }


def _conf_correct(qs: QuestionSet) -> tuple[list[float | None], list[bool]]:
    """（c_V2，正誤）の組（`drop_missing` に渡す）．"""
    return qs.c_v2, qs.correct


def h3_section() -> dict[str, Any]:
    """H3 の併記（記述だけ．運用ルール 17）．P2P は流し直し r2・r3 の c_V2 と P2P の c_A，中央は C* の A_C(q)．"""
    out: dict[str, Any] = {}
    for name in H3_P2P_RUNS:
        run = RESULTS / name
        if not (run / "verify_features.jsonl").exists():
            out[f"p2p_c_V2/{name}"] = "未出力"
            continue
        conf, y, dropped = ce.drop_missing(*_conf_correct(run_confidence(run)))
        out[f"p2p_c_V2/{name}"] = {"n_missing_dropped": dropped, **asdict(ce.summarize(conf, y))}
    qids = b2.derived_qids(b2.H3_P_DERIVED)
    scenarios = {
        "p2p_c_A": (b2.question_scores_of(b2.H3_P_SCORES), b2.correct_of(b2.H3_P_DERIVED, qids)),
        "central_c_A": (
            b2.question_scores_of(b2.H3_C_RUN.name),
            b2.correct_of(b2.H3_C_RUN, qids),
        ),
    }
    for label, (scores, correct) in scenarios.items():
        conf_list = [confidence_from_a(scores.get(q)) for q in qids]
        conf, y, dropped = ce.drop_missing(conf_list, [bool(c) for c in correct])
        out[label] = {"n_missing_dropped": dropped, **asdict(ce.summarize(conf, y))}
    return out


def calib() -> int:
    """(A) 較正（GPU なし）．G0 が外れたら止めて原因（観測値）を gates.json に残す．"""
    OUT.mkdir(parents=True, exist_ok=True)
    dev, h4 = dev_set(), h4_set()
    gate = {"G0": g0_gate(dev, h4)}
    # 参考：9 実行の候補の判定から引いた H4 の基準の実行の正答数が，最終回答の判定と一致するか
    base = run_confidence(b2.H4_RUN)
    gate["G0"]["h4_base_run_candidate_judgement_correct"] = sum(base.correct)
    (OUT / "gates.json").write_text(json.dumps(gate, indent=1), encoding="utf-8")
    if not gate["G0"]["passed"]:
        print("G0 failed; stop (see gates.json)", file=sys.stderr)
        return 1
    h4_conf, _, _ = ce.drop_missing(h4.c_v2, h4.correct)
    gate["G-CAL"] = synthetic_gate(h4_conf)
    (OUT / "gates.json").write_text(json.dumps(gate, indent=1), encoding="utf-8")
    doc: dict[str, Any] = {
        "preregistration": "journal Iteration 64 / backlog B183",
        "bootstrap": {"samples": ce.BOOTSTRAP_SAMPLES, "seed": SEED},
        "null": {"samples": ce.NULL_SAMPLES, "seed": SEED},
        "calibration": calibration_section(dev, h4),
        "jitter_h4_p30_9runs": jitter_section(),
        "h3_description": h3_section(),
    }
    (OUT / "calibration.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return 0


# ── (B) 部分点 ──────────────────────────────────────────────────────────────


def read_crag4() -> dict[str, dict[str, Any]]:
    """labels/<run>/crag4.jsonl（質問 ID → 記録）．"""
    path = LABELS / b2.H4_DERIVED.name / pc.CRAG4
    return {r["qid"]: r for r in b2.read_jsonl(path)}


def existing_three_class(qids: Sequence[str]) -> list[str]:
    """既存の 3 分類（correct・dont_know・fabricated・unjudged．`fabrication_eval` の表の列）．"""
    table = fe.build_central_table(b2.H4_DERIVED, b2.H4_LABELS, qids)
    names = []
    for row in table:
        col = int(np.argmax(row))
        name = fe.COLUMNS[col]
        names.append({"dk_lexical": "dont_know", "dk_model": "dont_know"}.get(name, name))
    return names


def manual_sample() -> int:
    """4 分類の各段から 25 件（種 64．足りない段は全件にして残りを他の段から等しく埋める）．判定モデルの分類は key にだけ書く．"""
    from atrium.config import load_config
    from atrium.data_enronqa import read_gold
    from atrium.judge import email_lookup, question_texts
    from atrium.paths import dataset_paths

    records = read_crag4()
    rows = {r["qid"]: r for r in b2.read_jsonl(b2.H4_DERIVED / "results.jsonl")}
    by_label: dict[str, list[str]] = {x: [] for x in pc.LABELS}
    for qid, r in records.items():
        if r["label"] is not None:
            by_label[r["label"]].append(qid)
    rng = random.Random(SEED)
    chosen: dict[str, list[str]] = {}
    for label in pc.LABELS:
        pool = sorted(by_label[label])
        rng.shuffle(pool)
        chosen[label] = pool[:MANUAL_PER_CLASS]
    shortage = sum(MANUAL_PER_CLASS - len(v) for v in chosen.values())
    while shortage > 0:
        # 余りのある段へ 1 件ずつ回す（段の順．余りが無ければ終わる）
        progressed = False
        for label in pc.LABELS:
            if shortage == 0:
                break
            extra = [q for q in sorted(by_label[label]) if q not in chosen[label]]
            if len(chosen[label]) >= MANUAL_PER_CLASS and extra:
                chosen[label].append(extra[rng.randrange(len(extra))])
                shortage -= 1
                progressed = True
        if not progressed:
            break
    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(Path("artifacts"), "enronqa")
    gold, emails, questions = read_gold(paths), email_lookup(cfg, paths), question_texts(paths)
    ordered = [q for label in pc.LABELS for q in chosen[label]]
    rng.shuffle(ordered)
    MANUAL.mkdir(parents=True, exist_ok=True)
    table = [
        {
            "id": f"m{n:03d}",
            "qid": q,
            "question": questions[q],
            "gold_answer": gold[q]["gold_answer"],
            "answer": str(rows[q].get("final_answer") or ""),
            "email_excerpt": emails[gold[q]["path"]][:EMAIL_EXCERPT_CHARS],
        }
        for n, q in enumerate(ordered)
    ]
    (MANUAL / "sample_table.jsonl").write_text(
        "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in table), encoding="utf-8"
    )
    key = {t["id"]: {"qid": t["qid"], "judge_label": records[t["qid"]]["label"]} for t in table}
    (MANUAL / "sample_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(json.dumps(Counter(k["judge_label"] for k in key.values())))
    return 0


def manual_check_section() -> dict[str, Any] | None:
    """agent の分類（manual_check/agent_labels.jsonl．id・label）と判定モデルの分類の一致・κ（4 分類）・段ごとの一致．"""
    from sklearn.metrics import cohen_kappa_score

    path = MANUAL / "agent_labels.jsonl"
    if not path.exists():
        return None
    key = json.loads((MANUAL / "sample_key.json").read_text(encoding="utf-8"))
    agent = {r["id"]: r["label"] for r in b2.read_jsonl(path)}
    ids = sorted(key)
    judge = [key[i]["judge_label"] for i in ids]
    human = [agent[i] for i in ids]
    per_class = {}
    for label in pc.LABELS:
        members = [i for i, j in zip(range(len(ids)), judge, strict=True) if j == label]
        per_class[label] = {
            "n_judge": len(members),
            "agree": sum(judge[i] == human[i] for i in members) / len(members) if members else None,
        }
    positive = {pc.LABEL_PERFECT, pc.LABEL_ACCEPTABLE}
    return {
        "n": len(ids),
        "agreement": sum(a == b for a, b in zip(judge, human, strict=True)) / len(ids),
        "kappa_4class": float(cohen_kappa_score(judge, human)),
        "binary_agreement": sum(
            (a in positive) == (b in positive) for a, b in zip(judge, human, strict=True)
        )
        / len(ids),
        "per_judge_class": per_class,
        "confusion": {
            f"{a}->{b}": n for (a, b), n in sorted(Counter(zip(judge, human, strict=True)).items())
        },
        "agent_distribution": dict(Counter(human)),
    }


def report() -> int:
    """部分点の集計（4 分類の分布・未判定・既存の 3 分類との分割表・得点の差・agent の確かめ・「出せる」の規則）と analysis_report.md．"""
    records = read_crag4()
    h4 = b2.h4_scenario()
    qids = h4.qids
    labels = [records[q]["label"] if q in records else None for q in qids]
    existing = existing_three_class(qids)
    n = len(qids)
    n_unjudged = sum(x is None for x in labels)
    contingency = Counter(zip(existing, [str(x) for x in labels], strict=True))
    # 2 値にまとめた一致：perfect ＋ acceptable ⇔ 既存の正解（既存が unjudged の問は除く）
    positive = {pc.LABEL_PERFECT, pc.LABEL_ACCEPTABLE}
    both = [
        (e, x) for e, x in zip(existing, labels, strict=True) if e != "unjudged" and x is not None
    ]
    binary_agreement = sum((e == "correct") == (x in positive) for e, x in both) / len(both)
    # 部分点の得点と既存の 3 値の CRAG 式（同じ問）：問ごとの差の対応ありのブートストラップ
    table = fe.build_central_table(b2.H4_DERIVED, b2.H4_LABELS, qids)
    crag_q = table[:, b2.COL["correct"]] - table[:, b2.COL["fabricated"]]
    valid = [i for i in range(n) if table[i, b2.COL["unjudged"]] == 0 and labels[i] is not None]
    h_q = np.asarray([pc.LABEL_SCORE[str(labels[i])] for i in valid], dtype=np.float64)
    c_q = np.asarray([crag_q[i] for i in valid], dtype=np.float64)
    diff = h_q - c_q
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    manual = manual_check_section()
    acceptable_agree = (
        manual["per_judge_class"][pc.LABEL_ACCEPTABLE]["agree"] if manual is not None else None
    )
    n_acceptable_checked = (
        manual["per_judge_class"][pc.LABEL_ACCEPTABLE]["n_judge"] if manual is not None else None
    )
    rule = {
        "unjudged_rate_le_0.02": n_unjudged / n <= MAX_UNJUDGED_RATE,
        "binary_agreement_ge_0.90": binary_agreement >= MIN_BINARY_AGREEMENT,
        "acceptable_agent_agreement_ge_0.70": None
        if acceptable_agree is None
        else acceptable_agree >= MIN_ACCEPTABLE_AGREEMENT,
    }
    doc: dict[str, Any] = {
        "preregistration": "journal Iteration 64 / backlog B183",
        "prompt_sha256": pc.crag4_prompt_sha256(),
        "n": n,
        "label_counts": dict(Counter(str(x) for x in labels)),
        "label_rates": {k: v / n for k, v in Counter(str(x) for x in labels).items()},
        "status_counts": dict(Counter(r["status"] for r in records.values())),
        "unjudged_rate": n_unjudged / n,
        "contingency_existing_vs_crag4": {
            f"{e}|{x}": c for (e, x), c in sorted(contingency.items())
        },
        "binary_agreement_with_existing_correct": binary_agreement,
        "n_binary_compared": len(both),
        "truthfulness_h": pc.truthfulness_h_score(labels),
        "crag_3value_same_questions": float(c_q.mean()),
        "n_paired": len(valid),
        "truthfulness_h_minus_crag_3value": {
            "delta": float(diff.mean()),
            "bootstrap_ci95": [low, high],
        },
        "existing_crag_h4": b2.metrics_of(h4, [False] * n)["crag"],
        "manual_check": manual,
        "can_produce_partial_credit_rule": rule | {"n_acceptable_checked": n_acceptable_checked},
        "can_produce_partial_credit": (
            all(v is True for v in rule.values()) if manual is not None else None
        ),
    }
    (OUT / "partial_credit.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    write_analysis_report(doc)
    return 0


def fmt(x: float | None, digits: int = 4) -> str:
    """数値の表示（None は「—」）．"""
    return "—" if x is None else f"{x:.{digits}f}"


def write_analysis_report(partial: Mapping[str, Any]) -> None:
    """analysis_report.md：数値だけの一覧（判定・評価は書かない）．calibration.json があれば較正の表も出す．"""
    lines = ["# d0010 B3（Iteration 64）数値の一覧（評価は含まない）", ""]
    cal_path = OUT / "calibration.json"
    if cal_path.exists():
        cal = json.loads(cal_path.read_text(encoding="utf-8"))
        lines += [
            "## 較正（ECE_15 等幅．帰無は y ~ Bernoulli(c) の 1,000 回）",
            "",
            "| 確信度/集合/較正 | n | 正答率 | 平均の確信度 | ECE_15 [95% 区間] | 帰無の平均 | 帰無の 95% 点 | ECE−帰無の区間 | 読み | Brier | AUROC |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for key, e in cal["calibration"].items():
            ci, ex = e["ece_width_15_ci"], e["excess_over_null_ci"]
            lines.append(
                f"| {key} | {e['n']} | {fmt(e['accuracy'])} | {fmt(e['mean_conf'])} | "
                f"{fmt(e['ece_width_15'])} [{fmt(ci[0])}, {fmt(ci[1])}] | {fmt(e['null_width_15']['mean'])} | "
                f"{fmt(e['null_width_15']['p95'])} | [{fmt(ex[0])}, {fmt(ex[1])}] | {e['reading']} | "
                f"{fmt(e['brier']['brier'])} | {fmt(e['auroc'])} |"
            )
        j = cal["jitter_h4_p30_9runs"]
        lines += [
            "",
            f"9 実行の c_V2 の ECE_15：平均 {fmt(j['ece_width_15_mean'])}・標準偏差 {fmt(j['ece_width_15_sd'])}・"
            f"範囲 [{fmt(j['ece_width_15_range'][0])}, {fmt(j['ece_width_15_range'][1])}]",
            "",
        ]
    lines += [
        "## 部分点（H4 の V2 の最終回答．qwen3:8b の 4 分類）",
        "",
        f"- n = {partial['n']}・分布 = {partial['label_counts']}・未判定 = {fmt(partial['unjudged_rate'])}",
        f"- truthfulness_h = {fmt(partial['truthfulness_h'])}・3 値の CRAG 式（同じ問）= {fmt(partial['crag_3value_same_questions'])}・"
        f"差 = {fmt(partial['truthfulness_h_minus_crag_3value']['delta'])} {partial['truthfulness_h_minus_crag_3value']['bootstrap_ci95']}",
        f"- 2 値にまとめた既存の正誤との一致 = {fmt(partial['binary_agreement_with_existing_correct'])}",
        f"- agent の確かめ = {partial['manual_check']}",
        f"- 「出せる」の規則 = {partial['can_produce_partial_credit_rule']}・結果 = {partial['can_produce_partial_credit']}",
        "",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    """段階（calib・manual-sample・report）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["calib", "manual-sample", "report"])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    stages = {"calib": calib, "manual-sample": manual_sample, "report": report}
    raise SystemExit(stages[args.stage]())


if __name__ == "__main__":
    main()
