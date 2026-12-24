"""Iteration 70（p2p.answer_selector_retrain_current_prompt）：最終回答の選択器 V2 を，いまの主構成の dev の候補で学び直す（V2c）評価（CPU のみ）．

使い方（リポジトリの直下．運用ルール 8・14．GPU は使わない．dev の実機の実行と rt_post.sh の後処理が済んでから）:
    uv run python scripts/p2p_selector_retrain/rt_eval.py g-c          # G-C（新しい dev の config が d0010_e3_h3_p_rrf_r2 と question_split だけ違う・全問に回答）
    uv run python scripts/p2p_selector_retrain/rt_eval.py g0           # G0（古い dev の v2_oof の再現・固定の V2 の H3 での選択の一致）
    uv run python scripts/p2p_selector_retrain/rt_eval.py fit          # V2c の学習・G-S（dev_shift.json）・answer_verifier_selector_v2c.json
    uv run python scripts/p2p_selector_retrain/rt_eval.py gate-dev     # G-D（g_d.json）
    # ここで G-D の結果を commit・push してから（事前登録．それまで H3 は計算しない）
    uv run python scripts/p2p_selector_retrain/rt_eval.py h3-offline   # 主・Δ_V2c・記述の腕・CRAG 式の得点（G-D を通ったときだけ）
    uv run python scripts/p2p_selector_retrain/rt_eval.py verdict      # verdict.json・analysis_report.md
出力は results/p2p_selector_retrain/ の下だけ．`answer_verifier_selector.json`・既存の run・E3 の派生の実行は書き換えない．
統計・当てはめ・派生の実行は Iteration 69 の scripts/p2p_choice_selector/choice_eval.py の実装をそのまま使う（出力先・種・選択器の読み込みだけを
モジュールの変数の差し替えで替える．choice_eval の関数名の F は V2c を指す）．
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium.analysis import read_results
from atrium.select_eval import segment_table
from atrium.verdict import paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "p2p_choice_selector"))
import choice_eval as ce  # noqa: E402  Iteration 69 の評価（統計・派生・分解・CRAG 式の得点）

RESULTS = Path("results")
OUT = RESULTS / "p2p_selector_retrain"
NEW_DEV = RESULTS / "p2p_rt_dev_p_rrf"
REFERENCE_RUN = RESULTS / "d0010_e3_h3_p_rrf_r2"
V2C_SELECTOR = OUT / "answer_verifier_selector_v2c.json"
SEED = 70
BOOTSTRAP_SAMPLES = 10_000
GATE_MIN_DIFF = 0.004
DEV_N_EXPECTED = 2948
# G-C：P-rrf の r2 と違ってよい（違うべき）設定のキー
EXPECTED_CONFIG_DIFF = frozenset({"experiment.question_split"})
# G-C：E3 の後に足したキーは src/atrium/config.py の既定の値（no-op）なら許す（事前登録．B192 (3) と同じ扱い）
POST_E3_DEFAULT_KEYS: dict[str, Any] = {
    "routing.owner_size_family": "lin",
    "routing.owner_size_weight": 0.0,
    "cluster.logical_devices": None,
    "cluster.slot_placement": "slot_lpt",
    "experiment.acl_filter": "none",
    "experiment.acl_roles_path": None,
    "experiment.transport": "plain",
    "experiment.question_ids_path": None,
}
# 運用ルール 11：オフラインの当てはめと実機の選択の一致を確かめた範囲
AGREEMENT_NOTE = "実機の選択との一致を確かめた範囲は p0007_f6_agree の 300 問だけ（V2 と同じ扱い．運用ルール 11）"


def flatten(doc: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """入れ子の dict を `a.b.c` のキーの平らな dict にする（リストは値のまま）．"""
    flat: dict[str, Any] = {}
    for key, value in doc.items():
        name = f"{prefix}{key}"
        if isinstance(value, Mapping):
            flat.update(flatten(value, f"{name}."))
        else:
            flat[name] = value
    return flat


def use_retrain_settings() -> None:
    """choice_eval の出力先・種・選択器の読み込みを Iteration 70 のものへ差し替える（V2 の統計・派生の実装を再利用するため）．"""
    ce.OUT = OUT
    ce.DERIVED = OUT / "derived"
    ce.SEED = SEED
    ce.BOOTSTRAP_SAMPLES = BOOTSTRAP_SAMPLES
    ce.load_choice_selector = load_v2c_selector


def load_v2c_selector() -> ase.LinearSelector:
    """固定した V2c の重み（answer_verifier_selector_v2c.json）．"""
    _, selector = ase.load_selector(V2C_SELECTOR)
    assert selector is not None
    return selector


def new_dev_questions() -> list[ase.QuestionCandidates]:
    """新しい dev（results/p2p_rt_dev_p_rrf）の全問の候補の特徴量（検証の得点 v を含む）．"""
    return ce.load_run_questions(NEW_DEV)


# ── G-C ───────────────────────────────────────────────────────────────────────


def cmd_g_c(_args: argparse.Namespace) -> int:
    """G-C：config を平らにして比べ，違うのが question_split だけ．2,948 問の全てに回答があり failures が 0．"""
    meta_new = ce.read_json(NEW_DEV / "run_meta.json")
    meta_ref = ce.read_json(REFERENCE_RUN / "run_meta.json")
    new, ref = flatten(meta_new["config"]), flatten(meta_ref["config"])
    differing = {k: [ref[k], new[k]] for k in new.keys() & ref.keys() if new[k] != ref[k]}
    only_new = {k: new[k] for k in new.keys() - ref.keys()}
    only_ref = {k: ref[k] for k in ref.keys() - new.keys()}
    non_default_new = {
        k: v
        for k, v in only_new.items()
        if k not in POST_E3_DEFAULT_KEYS or POST_E3_DEFAULT_KEYS[k] != v
    }
    rows = read_results(NEW_DEV / "results.jsonl")
    no_answer = [
        r["qid"]
        for r in rows
        if r.get("error") or not (r.get("owner_answer") or {}).get("candidates")
    ]
    old_qids = {q.qid for q in ce.b2.dev_questions()}
    new_qids = {r["qid"] for r in rows}
    result = {
        "run_id": meta_new["run_id"],
        "differing_config_keys": differing,
        "keys_only_in_new": only_new,
        "keys_only_in_new_not_at_default": non_default_new,
        "keys_only_in_reference": only_ref,
        "n_rows": len(rows),
        "n_unique_qids": len(new_qids),
        "same_questions_as_old_dev": new_qids == old_qids,
        "n_rows_without_candidates_or_with_error": len(no_answer),
        "qids_without_answer": no_answer,
        "failures": meta_new.get("failures"),
        "question_split": meta_new.get("question_split"),
        "started_at": meta_new.get("started_at"),
        "finished_at": meta_new.get("finished_at"),
    }
    result["passed"] = bool(
        set(differing) == EXPECTED_CONFIG_DIFF
        and not non_default_new
        and not only_ref
        and len(rows) == DEV_N_EXPECTED
        and new_qids == old_qids
        and not no_answer
        and meta_new.get("failures") == 0
    )
    ce.write_json(OUT / "g_c.json", result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ── G0 ────────────────────────────────────────────────────────────────────────


def cmd_g0(args: argparse.Namespace) -> int:
    """G0：古い dev の v2_oof が 2,153/2,948 を再現し，固定の V2 を P-rrf の 3 回に当てた選択が既存の derived と全問一致（choice_eval.cmd_g0）．"""
    use_retrain_settings()
    return ce.cmd_g0(args)


# ── fit・G-S ──────────────────────────────────────────────────────────────────


def feature_column_stats(
    questions: list[ase.QuestionCandidates], name: str
) -> dict[str, float | None]:
    """候補の行の 1 特徴量（生の値）の平均・標準偏差・単変量の AUC（正解の候補か）．欠損は除く．"""
    from sklearn.metrics import roc_auc_score

    j = ase.FEATURE_NAMES.index(name)
    x = np.concatenate([q.raw[:, j] for q in questions if q.sources])
    y = np.asarray([float(c) for q in questions if q.sources for c in q.correct])
    ok = np.isfinite(x)
    auc = None
    if ok.sum() and 0 < y[ok].sum() < ok.sum():
        auc = float(roc_auc_score(y[ok], x[ok]))
    return {
        "n_candidates": int(ok.sum()),
        "mean": float(x[ok].mean()) if ok.sum() else None,
        "std": float(x[ok].std()) if ok.sum() else None,
        "auc_vs_correct": auc,
    }


def dev_description(
    name: str, questions: list[ase.QuestionCandidates], v2: ase.LinearSelector
) -> dict[str, Any]:
    """G-S の 1 つの dev の記述：hit@3・候補の天井・固定の V2 の正答率・11 特徴量の平均・標準偏差・AUC．"""
    n = len(questions)
    ceiling = sum(any(q.correct) for q in questions) / n
    hit3 = sum(q.bank in q.sources for q in questions) / n
    outcomes = ase.outcomes_of(questions, ase.choose_for("V2", questions, v2))
    return {
        "name": name,
        "n": n,
        "hit_at_3": hit3,
        "candidate_ceiling": ceiling,
        "fixed_V2_accuracy": sum(o.correct for o in outcomes) / n,
        "fixed_V2_gap_to_ceiling": ceiling - sum(o.correct for o in outcomes) / n,
        "features": {f: feature_column_stats(questions, f) for f in ase.V2_FEATURES},
    }


def live_max_score_accuracy(run_dir: Path) -> dict[str, Any]:
    """実機の最終回答（aggregate: max_score）の判定（judgements.jsonl の correct）の正答率．"""
    rows = read_results(run_dir / "judgements.jsonl")
    k = sum(r.get("correct") is True for r in rows)
    return {"n": len(rows), "correct": k, "accuracy": k / len(rows) if rows else 0.0}


def cmd_fit(_args: argparse.Namespace) -> int:
    """V2c を新しい dev の全問で学習して固定し，G-S（dev_shift.json）を出す．"""
    dev_new = new_dev_questions()
    dev_old = ce.b2.dev_questions()
    v2 = ce.load_v2_selector()
    v2c = ase.fit_selector("V2", dev_new)
    doc: dict[str, Any] = {
        "chosen": "V2",
        "trained_on": f"new dev ({len(dev_new)} questions; {NEW_DEV}; verify {NEW_DEV / 'verify_features.jsonl'})",
        "model": f"LogisticRegression(C={ase.LR_C}, random_state={ase.LR_SEED}, penalty=l2)",
        "not_written_pattern": ase.NOT_WRITTEN_PATTERN,
        "weights": {"V2": v2c.to_json()},
    }
    doc["chosen_sha256"] = hashlib.sha256(
        json.dumps(doc["weights"]["V2"], sort_keys=True).encode()
    ).hexdigest()
    ce.write_json(V2C_SELECTOR, doc)
    shift = {
        "old_dev": dev_description("d0009_b3s_dev", dev_old, v2),
        "new_dev": dev_description(NEW_DEV.name, dev_new, v2),
        "new_dev_live_max_score": live_max_score_accuracy(NEW_DEV),
        "coef": {
            "features": list(ase.V2_FEATURES),
            "V2_fixed": list(v2.coef),
            "V2c_full_new_dev": list(v2c.coef),
            "V2_intercept": v2.intercept,
            "V2c_intercept": v2c.intercept,
        },
        "note": "判定に使わない記述（G-S）",
    }
    ce.write_json(OUT / "dev_shift.json", shift)
    print(json.dumps(shift, indent=1, ensure_ascii=False))
    return 0


# ── G-D ───────────────────────────────────────────────────────────────────────


def cmd_gate_dev(_args: argparse.Namespace) -> int:
    """G-D：新しい dev で V2c の 5 分割の外側の正答率 − 固定の V2 の当てはめ ≥ ＋0.004 かつ 問の対応ありのブートストラップ（10,000 回・種 70）の下端 > 0."""
    dev = new_dev_questions()
    v2 = ce.load_v2_selector()
    oof = ase.cross_validated_choices("V2", dev)
    fixed = ase.choose_for("V2", dev, v2)
    out_oof, out_fixed = ase.outcomes_of(dev, oof), ase.outcomes_of(dev, fixed)
    c_oof = np.asarray([o.correct for o in out_oof], dtype=np.float64)
    c_fixed = np.asarray([o.correct for o in out_fixed], dtype=np.float64)
    diff = c_oof - c_fixed
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    changed = int(sum(a != b for a, b in zip(oof, fixed, strict=True)))
    g_d: dict[str, Any] = {
        "F_star": "V2c",
        "dev_accuracy_V2c_oof": float(c_oof.mean()),
        "dev_accuracy_V2_fixed": float(c_fixed.mean()),
        "n_correct_V2c_oof": int(c_oof.sum()),
        "n_correct_V2_fixed": int(c_fixed.sum()),
        "diff": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "min_diff": GATE_MIN_DIFF,
        "gain": int((diff > 0).sum()),
        "loss": int((diff < 0).sum()),
        "n_chosen_changed": changed,
        "segment_c_V2c_oof": ce.segment_c_count(out_oof),
        "segment_c_V2_fixed": ce.segment_c_count(out_fixed),
        "segments_V2c_oof": segment_table(out_oof),
        "segments_V2_fixed": segment_table(out_fixed),
        "n": len(diff),
        "cross_validation": f"GroupKFold({ase.CV_FOLDS}) by the gold inbox",
    }
    g_d["passed"] = bool(g_d["diff"] >= GATE_MIN_DIFF and low > 0)
    ce.write_json(OUT / "g_d.json", g_d)
    print(json.dumps(g_d, indent=1, ensure_ascii=False))
    return 0


# ── H3 のオフライン ─────────────────────────────────────────────────────────────


def cmd_h3_offline(args: argparse.Namespace) -> int:
    """主・Δ_V2c・DiD・記述の腕・E_any・CRAG 式の得点（choice_eval.cmd_h3_offline．G-D を通っていなければ計算しない）．"""
    use_retrain_settings()
    status = ce.cmd_h3_offline(args)
    path = OUT / "h3_offline.json"
    doc = ce.read_json(path)
    doc["key_note"] = (
        "キーの F・F_star は V2c（全 new dev で学習）．main_F_minus_V2 は V2c − 固定の V2．"
        + AGREEMENT_NOTE
    )
    ce.write_json(path, doc)
    return status


# ── 判定 ──────────────────────────────────────────────────────────────────────


def cmd_verdict(_args: argparse.Namespace) -> int:
    """verdict.json と analysis_report.md：G-C・G0 を通らなければ無効．G-D を通らなければ棄却（dev）．通れば H3 の区間で採用・棄却・決まらない."""
    docs = {
        n: ce.read_json(OUT / f"{n}.json")
        for n in ("g_c", "g0", "dev_shift", "g_d", "h3_offline")
        if (OUT / f"{n}.json").exists()
    }
    g_d = docs["g_d"]
    h3 = docs.get("h3_offline")
    if not g_d["passed"]:
        decision, label = "rejected_dev", "棄却（dev）"
    elif h3 is None:
        decision, label = "pending_h3", "H3 のオフラインが未実行"
    else:
        decision, label = h3["decision"], h3["label"]
    verdict = {
        "hypothesis": "H-RT3（V2c − V2 の H3 のオフライン）",
        "decision": decision,
        "label": label,
        "g_c_passed": docs.get("g_c", {}).get("passed"),
        "g0_passed": docs.get("g0", {}).get("passed"),
        "g_d": g_d,
        "h3": None
        if h3 is None
        else {
            "diff": h3["main_F_minus_V2"]["diff"],
            "bootstrap_two_stage_ci95": h3["main_F_minus_V2"]["bootstrap_two_stage_ci95"],
            "delta_V2c": h3["research_delta_F_minus_C_star"]["diff"],
            "delta_V2c_decision": h3["research_delta_F_minus_C_star"]["decision_rule_E3"],
        },
        "note": "採用でも config.yaml・実機の経路・answer_verifier_selector.json は変えない（主構成の選択器を替えるかは人間の判断）．"
        + AGREEMENT_NOTE,
    }
    ce.write_json(OUT / "verdict.json", verdict)
    lines = [
        "# Iteration 70（p2p.answer_selector_retrain_current_prompt）：回答の選択器を新しい dev で学び直す",
        "",
        f"- 判定：{label}",
        "",
        "## 全ての数値",
        "",
        f"```\n{json.dumps({'verdict': verdict, **docs}, indent=1, ensure_ascii=False)}\n```",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドを振り分ける．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    commands: dict[str, Callable[[argparse.Namespace], int]] = {
        "g-c": cmd_g_c,
        "g0": cmd_g0,
        "fit": cmd_fit,
        "gate-dev": cmd_gate_dev,
        "h3-offline": cmd_h3_offline,
        "verdict": cmd_verdict,
    }
    for name, fn in commands.items():
        sub.add_parser(name).set_defaults(fn=fn)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
