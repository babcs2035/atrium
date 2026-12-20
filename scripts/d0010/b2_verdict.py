"""d0010 B2（Iteration 52）：答えの有無の得点 A(q) による棄権の閾値 τ の選択（dev）・H4 の判定・記述の集計（判定の語は書かず，数値と事前登録の条件の真偽だけ）．

使い方（リポジトリの直下．得点は `scripts/d0010/b2_post.sh scores all` で求めた後．GPU は使わない）:
    uv run python scripts/d0010/b2_verdict.py derive-dev   # dev の V2（交差検証の外側の予測）の派生の実行 results/d0010_b2_dev_V2oof
    # （wafl500〜509 の qwen3:8b で）bash scripts/d0010/b2_post.sh judge-dev   # dev の V2 の派生と dev の中央 C* の 3 分類
    uv run python scripts/d0010/b2_verdict.py select       # dev の曲線と τ（dev_curve.json・tau.json）
    uv run python scripts/d0010/b2_verdict.py report       # ゲート・H4 の判定・記述（gates.json・verdict.json・describe.json）と，棄権の派生の実行

規則（journal の Iteration 52．事前に固定）:
- 問の得点 A(q) = 候補の a の最大（`answerability.question_scores`）．A(q) < τ なら最終回答を UNKNOWN にし「わからない」と数える（`answerability.abstain_mask`）．
- τ の候補は {−∞} ∪ {dev の A(q) の 0.5%, 1.0%, …, 30.0% 点}．CRAG 式の得点（正解 +1・わからない 0・誤答 −1）が最大の τ．同点は棄権が少ない方．
- H-B2（H4．V2 ＋棄権 τ* − V2）：質問を単位にした対応ありの bootstrap（10,000 回・種 52）の 95% 区間．(i) CRAG 式の差の下端 > 0，(ii) 正答率の差の下端 > −0.02．
統計は既存の実装：`atrium.verdict.paired_bootstrap_ci`・`a2_verdict.paired_accuracy`（McNemar は `atrium.analysis.mcnemar_exact`）・`atrium.answer_select_eval`（V2・AUROC）・
`atrium.fabrication_eval`（3 分類）・`b1_truthfulness.py`（H3 の P2P の表）．
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from atrium import answer_select_eval as ase
from atrium import answerability as ab
from atrium import fabrication_eval as fe
from atrium import multi_requester_eval as mre
from atrium import prompts
from atrium.analysis import read_results
from atrium.answer_verify import read_verify_rows
from atrium.arrays import F64Array
from atrium.select_eval import CANDIDATE_JUDGEMENTS, read_candidate_judgements
from atrium.verdict import BOOTSTRAP_SAMPLES, paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b1_truthfulness as b1  # noqa: E402  H3 の P2P の V2 の表（Iteration 47）
from a2_verdict import paired_accuracy  # noqa: E402  対応ありの正答率の差・McNemar

RESULTS = Path("results")
OUT = RESULTS / "d0010_b2_answerability"
SCORES = RESULTS / "d0010_b2_scores"
LABELS = OUT / "labels"
V2_SELECTOR = RESULTS / "d0009_b3_verify" / "answer_verifier_selector.json"
VERIFY_DEV_JSON = RESULTS / "d0009_b3_verify" / "verify_dev.json"
DEV_RUN = RESULTS / "d0009_b3s_dev"
DEV_VERIFY = RESULTS / "d0009_b3v_dev" / "verify_features.jsonl"
DEV_V2OOF = RESULTS / "d0010_b2_dev_V2oof"
CENTRAL_DEV_RUN = RESULTS / "d0010_e3_dev_rb"
H4_RUN = RESULTS / "d0010_a2_h4_base"
H4_DERIVED = RESULTS / "d0010_a2_h4_base_V2"
H4_LABELS = RESULTS / "d0010_a2_dp_adverts" / "labels"
H4_ABSTAIN = RESULTS / "d0010_b2_h4_abstain_V2"
F1_LABELS = RESULTS / "d0010_f1_permission" / "labels"
E3 = RESULTS / "d0010_e3_fair_central"
H3_P_SOURCE = E3 / "rejudge" / "e3rj_p_rrf_r1"
H3_P_DERIVED = E3 / "derived" / "e3rj_p_rrf_r1_V2"
H3_P_SCORES = "d0009_b3icl_h3_rrf"
H3_C_RUN = RESULTS / "d0010_e3_h3_cstar_r1"
TOTAL_DOCS_RUN = RESULTS / "d0009_a3_p1"
BOOTSTRAP_SEED = 52
# 事前登録の答えの有無のプロンプトの sha256（tests/test_answerability.py と同じ）
EXPECTED_PROMPT_SHA256 = "ff4b436073dc7ddd873d01eab6acc55197dd1de0f8f42ff3ff0bd8d7b71c0d9d"
# τ の候補の分位点（%）：0.5 刻みで 30.0 まで（60 点）
GRID_PERCENTS = [0.5 * k for k in range(1, 61)]
# H-B2 の (ii)：正答の非劣性の許容 δ
MARGIN = 0.02
# G-A：得点の無い候補の割合の上限・G-L：dev の 3 分類の失敗・未判定の割合の上限
MAX_NO_SCORE_RATE = 0.005
MAX_UNJUDGED_RATE = 0.01
# H4 の V2 の正答率（journal の Iteration 52 の事前登録の基準．小数 4 桁）
H4_V2_ACCURACY = 0.7761
COL = {name: i for i, name in enumerate(fe.COLUMNS)}


@dataclass(frozen=True)
class Scenario:
    """棄権を当てはめる 1 つの最終回答の集まり（質問の順に揃えた 3 分類の表・正誤・得点 A(q)）．"""

    name: str
    qids: list[str]
    table: F64Array
    correct: npt.NDArray[np.bool_]
    scores: list[float | None]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """JSON Lines を読む（空行は飛ばす）．"""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def question_scores_of(run_name: str) -> dict[str, float | None]:
    """results/d0010_b2_scores/<run>/answerability_features.jsonl の問ごとの A(q)．"""
    return ab.question_scores(read_verify_rows(SCORES / run_name / ab.ANSWERABILITY_FEATURES))


def correct_of(derived: Path, qids: Sequence[str]) -> npt.NDArray[np.bool_]:
    """派生の実行の judgements.jsonl の最終回答の正誤（無い・判定不能は不正解）．"""
    judged = {j["qid"]: j["correct"] is True for j in read_jsonl(derived / "judgements.jsonl")}
    return np.asarray([judged.get(q, False) for q in qids], dtype=bool)


def derived_qids(derived: Path) -> list[str]:
    """派生の実行の質問の順．"""
    return [r["qid"] for r in read_results(derived / "results.jsonl")]


def p2p_scenario(
    name: str, derived: Path, labels: Path, scores_run: str, *, unjudged_incorrect: bool = False
) -> Scenario:
    """P2P の V2 の派生の実行（と最終回答の 3 分類）に A(q) を付ける．"""
    qids = derived_qids(derived)
    table = fe.build_central_table(derived, labels, qids)
    if unjudged_incorrect:
        table = b1.unjudged_as_incorrect(table)
    a = question_scores_of(scores_run)
    return Scenario(name, qids, table, correct_of(derived, qids), [a.get(q) for q in qids])


def central_scenario(
    name: str, run: Path, labels: Path, qids: Sequence[str], *, unjudged_incorrect: bool = False
) -> Scenario:
    """中央 C* の実行の最終回答に A_C(q)（5 通の a）を付ける．"""
    table = fe.build_central_table(run, labels, qids)
    if unjudged_incorrect:
        table = b1.unjudged_as_incorrect(table)
    a = question_scores_of(run.name)
    return Scenario(name, list(qids), table, correct_of(run, qids), [a.get(q) for q in qids])


# ── 棄権の当てはめと集計 ──────────────────────────────────────────────────────


def metrics_of(sc: Scenario, mask: Sequence[bool]) -> dict[str, Any]:
    """棄権 mask を当てはめた後の指標．CRAG 式・3 分類の割合は，棄権前に判定できた問を分母にする（棄権は「わからない」）．"""
    m = np.asarray(mask, dtype=bool)
    t = sc.table
    valid = t[:, COL["unjudged"]] == 0
    score = np.where(m, 0.0, t[:, COL["correct"]] - t[:, COL["fabricated"]])
    kept = valid & ~m
    n_valid = int(valid.sum())
    answered = int((~m).sum())
    n_correct = int((sc.correct & ~m).sum())
    dk = t[:, COL["dk_lexical"]] + t[:, COL["dk_model"]]
    return {
        "n": len(m),
        "n_valid": n_valid,
        "n_abstain": int(m.sum()),
        "abstain_rate": float(m.mean()),
        "accuracy": n_correct / len(m),
        "selective_accuracy": n_correct / answered if answered else None,
        "crag": float(score[valid].mean()),
        "crag_sum": int(round(float(score[valid].sum()))),
        "correct_rate": float(t[kept, COL["correct"]].sum() / n_valid),
        "dont_know_rate": float((dk[kept].sum() + m[valid].sum()) / n_valid),
        "fabricated_rate": float(t[kept, COL["fabricated"]].sum() / n_valid),
    }


def tau_grid(scores: Sequence[float | None]) -> list[tuple[float | None, float]]:
    """τ の候補（分位点 %，τ）．先頭は −∞（棄権しない）．"""
    values = np.asarray([a for a in scores if a is not None], dtype=np.float64)
    return [(None, -math.inf)] + [(p, float(np.quantile(values, p / 100))) for p in GRID_PERCENTS]


def curve_of(sc: Scenario, grid: Sequence[tuple[float | None, float]]) -> list[dict[str, Any]]:
    """τ ごとの指標（H4・F1 などには dev の τ を渡す）．"""
    return [
        {"percent": p, "tau": tau, **metrics_of(sc, ab.abstain_mask(sc.scores, tau))}
        for p, tau in grid
    ]


def best_tau(curve: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """CRAG 式の合計が最大の τ．同点は棄権が少ない方（曲線は棄権が増える順）．"""
    best = curve[0]
    for point in curve[1:]:
        if point["crag_sum"] > best["crag_sum"]:
            best = point
    return dict(best)


def jsonable_tau(point: Mapping[str, Any]) -> dict[str, Any]:
    """−∞ を JSON に書ける形（文字列）にする．"""
    out = dict(point)
    if out["tau"] == -math.inf:
        out["tau"] = "-inf"
    return out


def tau_value(doc: Mapping[str, Any]) -> float:
    """tau.json の τ（"-inf" は −∞）．"""
    return -math.inf if doc["tau"] == "-inf" else float(doc["tau"])


# ── dev の V2（交差検証の外側の予測） ───────────────────────────────────────────


def dev_questions() -> list[ase.QuestionCandidates]:
    """dev の候補の特徴量（V2 の学習に使った v を含む）．"""
    return ase.load_questions(DEV_RUN, need_answer_features=False, verify_features=DEV_VERIFY)


def v2_oof(
    questions: Sequence[ase.QuestionCandidates],
) -> tuple[list[int | None], list[float | None]]:
    """受信箱で束ねた 5 分割の外側の V2 の選択と，選んだ候補の予測確率（`cross_validated_choices` と同じ分割・同じ学習）．"""
    from sklearn.model_selection import GroupKFold

    groups = [q.bank for q in questions]
    chosen: list[int | None] = [None] * len(questions)
    prob: list[float | None] = [None] * len(questions)
    for train, test in GroupKFold(n_splits=ase.CV_FOLDS).split(
        np.arange(len(questions)), groups=groups
    ):
        selector = ase.fit_selector("V2", [questions[i] for i in train])
        for i in test:
            q = questions[i]
            if q.sources:
                p = selector.probabilities(q)
                index = ase.choose_index(p)
                chosen[i] = index
                prob[i] = p[index]
    return chosen, prob


def write_derived(
    run_dir: Path,
    questions: Sequence[ase.QuestionCandidates],
    chosen: Sequence[int | None],
    out_dir: Path,
) -> None:
    """選んだ候補の回答を final_answer にした実行と，その正誤の judgements.jsonl（abstain-judge の入力）を書く（F1 の derive と同じ形）．"""
    rows = {r["qid"]: r for r in read_results(run_dir / "results.jsonl")}
    judged = read_candidate_judgements(run_dir / CANDIDATE_JUDGEMENTS)
    outcomes = ase.outcomes_of(questions, chosen)
    items: list[dict[str, Any]] = []
    judgements: list[dict[str, Any]] = []
    for o in outcomes:
        row = rows[o.qid]
        cands = (row.get("owner_answer") or {}).get("candidates") or []
        item: dict[str, Any] = {
            "qid": o.qid,
            "bank": row["bank"],
            "error": row.get("error"),
            "select_rule": "V2",
            "chosen_index": o.chosen_index,
            "chosen_source": None,
            "final_answer": "",
        }
        if o.chosen_index is not None:
            item["chosen_source"] = str(cands[o.chosen_index]["source"])
            item["final_answer"] = str(cands[o.chosen_index]["answer"])
            judgements.append({"qid": o.qid, "correct": judged.get((o.qid, o.chosen_index))})
        elif not cands:
            item["final_answer"] = prompts.UNKNOWN_TOKEN
            judgements.append({"qid": o.qid, "correct": False})
        items.append(item)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.jsonl").write_text(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
    )
    (out_dir / "judgements.jsonl").write_text(
        "".join(json.dumps(j) + "\n" for j in judgements), encoding="utf-8"
    )


def derive_dev() -> dict[str, Any]:
    """dev の V2（交差検証の外側の予測）の派生の実行を results/d0010_b2_dev_V2oof に書く．"""
    questions = dev_questions()
    chosen, _ = v2_oof(questions)
    reference = ase.cross_validated_choices("V2", questions)
    if chosen != reference:
        raise SystemExit("v2_oof differs from answer_select_eval.cross_validated_choices")
    write_derived(DEV_RUN, questions, chosen, DEV_V2OOF)
    outcomes = ase.outcomes_of(questions, chosen)
    return {"n": len(outcomes), "correct": sum(o.correct for o in outcomes)}


# ── 棄権の派生の実行（H4） ────────────────────────────────────────────────────


def abstained_rows(
    rows: Sequence[Mapping[str, Any]],
    judgements: Sequence[Mapping[str, Any]],
    labels: Sequence[Mapping[str, Any]],
    qids_abstained: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """基準の派生の実行の行から，棄権した問だけ最終回答を UNKNOWN・正誤を不正解・3 分類を「わからない」（字句）に替えた（results，judgements，labels）．"""
    new_rows = [
        {**r, "final_answer": prompts.UNKNOWN_TOKEN, "abstained": True}
        if r["qid"] in qids_abstained
        else dict(r)
        for r in rows
    ]
    new_judgements = [
        {**j, "correct": False} if j["qid"] in qids_abstained else dict(j) for j in judgements
    ]
    new_labels = [
        {**lab, "status": fe.STATUS_LEXICAL, "abstain": True}
        if lab["qid"] in qids_abstained
        else dict(lab)
        for lab in labels
    ]
    return new_rows, new_judgements, new_labels


def write_abstained_run(
    base_derived: Path, base_labels: Path, qids_abstained: set[str], out_dir: Path, labels_out: Path
) -> list[dict[str, Any]]:
    """棄権を当てはめた派生の実行（results・judgements）と最終回答の 3 分類（labels_out/<run>/abstain.jsonl）を書く．書いた results の行を返す．"""
    rows, judgements, labels = abstained_rows(
        read_jsonl(base_derived / "results.jsonl"),
        read_jsonl(base_derived / "judgements.jsonl"),
        read_jsonl(base_labels / base_derived.name / fe.ABSTAIN),
        qids_abstained,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (labels_out / out_dir.name).mkdir(parents=True, exist_ok=True)
    for path, items in (
        (out_dir / "results.jsonl", rows),
        (out_dir / "judgements.jsonl", judgements),
        (labels_out / out_dir.name / fe.ABSTAIN, labels),
    ):
        path.write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
        )
    return rows


# ── dev の曲線と τ ────────────────────────────────────────────────────────────


def dev_scenarios() -> dict[str, Scenario]:
    """dev の P2P の V2（交差検証の外側）と中央 C*．"""
    p2p = p2p_scenario("dev_p2p_v2oof", DEV_V2OOF, LABELS, DEV_RUN.name)
    central = central_scenario(
        "dev_central_cstar", CENTRAL_DEV_RUN, LABELS, derived_qids(CENTRAL_DEV_RUN)
    )
    return {"p2p": p2p, "central": central}


def control_scenario(base: Scenario, probabilities: Sequence[float | None]) -> Scenario:
    """対照：V2 の選んだ候補の予測確率を A(q) の代わりにした同じ 3 分類の集まり．"""
    return Scenario(
        base.name + "_confidence", base.qids, base.table, base.correct, list(probabilities)
    )


def select() -> dict[str, Any]:
    """dev の曲線（dev_curve.json）と τ*・τ_C・対照の τ（tau.json）を書く．"""
    scenarios = dev_scenarios()
    questions = dev_questions()
    _, prob = v2_oof(questions)
    prob_of = {q.qid: p for q, p in zip(questions, prob, strict=True)}
    control = control_scenario(scenarios["p2p"], [prob_of.get(q) for q in scenarios["p2p"].qids])
    curves: dict[str, Any] = {}
    taus: dict[str, Any] = {}
    for key, sc in (
        ("p2p", scenarios["p2p"]),
        ("central", scenarios["central"]),
        ("control", control),
    ):
        grid = tau_grid(sc.scores)
        curve = curve_of(sc, grid)
        curves[key] = [jsonable_tau(p) for p in curve]
        taus[key] = jsonable_tau(best_tau(curve))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev_curve.json").write_text(json.dumps(curves, indent=1), encoding="utf-8")
    (OUT / "tau.json").write_text(json.dumps(taus, indent=1), encoding="utf-8")
    return taus


# ── 記述の部品 ───────────────────────────────────────────────────────────────


def auroc(labels: Sequence[bool], values: Sequence[float | None]) -> float | None:
    """正誤に対する値の AUROC（欠損は最小より小さい値に置く．片方の値しか無ければ None）．"""
    from sklearn.metrics import roc_auc_score

    finite = [v for v in values if v is not None and math.isfinite(v)]
    floor = min(finite) - 1.0 if finite else -1.0
    y = [bool(c) for c in labels]
    if not 0 < sum(y) < len(y):
        return None
    return float(
        roc_auc_score(y, [v if v is not None and math.isfinite(v) else floor for v in values])
    )


def candidate_auroc(run_dir: Path, verify: Path) -> dict[str, Any]:
    """候補の正誤に対する a・v・ce_max の AUROC（全候補・持ち主・持ち主でない候補）と，問の得点 A(q) の V2 の最終回答の正誤への AUROC は呼び出し側．"""
    questions = ase.load_questions(run_dir, need_answer_features=False, verify_features=verify)
    rows = read_verify_rows(SCORES / run_dir.name / ab.ANSWERABILITY_FEATURES)
    cand = [
        (rows.get((q.qid, i), {}).get("a"), q.correct[i], q.sources[i] == q.bank)
        for q in questions
        for i in range(len(q.sources))
    ]
    a_auroc = {
        name: auroc([c for _, c, o in cand if keep(o)], [a for a, _, o in cand if keep(o)])
        for name, keep in (
            ("all", lambda o: True),
            ("owner", lambda o: o),
            ("non_owner", lambda o: not o),
        )
    }
    return {
        "a": a_auroc,
        "v": ase.auroc_by_owner(questions, "v"),
        "ce_max": ase.auroc_by_owner(questions, "ce_max"),
    }


def no_score_gate(run_dir: Path) -> dict[str, Any]:
    """G-A：得点の無い候補（失敗・文脈長の超過・yes/no が上位に無い・ファイルに無い）の割合．"""
    questions = ase.load_questions(run_dir, need_labels=False, need_answer_features=False)
    rows = read_verify_rows(SCORES / run_dir.name / ab.ANSWERABILITY_FEATURES)
    keys = [(q.qid, i) for q in questions for i in range(len(q.sources))]
    missing = sum(rows.get(k, {}).get("a") is None for k in keys)
    errors: dict[str, int] = {}
    for k in keys:
        err = rows.get(k, {"error": "missing"}).get("error")
        if err:
            errors[str(err)] = errors.get(str(err), 0) + 1
    return {
        "n_candidates": len(keys),
        "n_no_score": missing,
        "no_score_rate": missing / max(1, len(keys)),
        "errors": errors,
        "passed": bool(missing / max(1, len(keys)) < MAX_NO_SCORE_RATE),
    }


def paired_diff(sc: Scenario, mask: Sequence[bool]) -> dict[str, Any]:
    """棄権 − 棄権なし の CRAG 式（判定できた問）・正答率（全問）の差と対応ありの bootstrap の 95% 区間（種 52）．"""
    m = np.asarray(mask, dtype=bool)
    t = sc.table
    valid = t[:, COL["unjudged"]] == 0
    crag_diff = np.where(m, -(t[:, COL["correct"]] - t[:, COL["fabricated"]]), 0.0)[valid]
    out: dict[str, Any] = {}
    c_low, c_high = paired_bootstrap_ci(
        crag_diff.astype(np.float64), BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED
    )
    out["crag"] = {
        "delta": float(crag_diff.mean()),
        "bootstrap_ci95": [c_low, c_high],
        "n": int(valid.sum()),
    }
    out["accuracy"] = paired_accuracy(list(sc.correct & ~m), list(sc.correct), BOOTSTRAP_SEED)
    return out


def abstained_breakdown(sc: Scenario, mask: Sequence[bool]) -> dict[str, int]:
    """棄権した問が棄権前に何だったか（正解・わからない・誤答・その他）．"""
    m = np.asarray(mask, dtype=bool)
    t = sc.table[m]
    return {
        "n_abstained": int(m.sum()),
        "was_correct": int(t[:, COL["correct"]].sum()),
        "was_dont_know": int(t[:, COL["dk_lexical"]].sum() + t[:, COL["dk_model"]].sum()),
        "was_fabricated": int(t[:, COL["fabricated"]].sum()),
        "was_unparsed_or_unjudged": int(t[:, COL["unparsed"]].sum() + t[:, COL["unjudged"]].sum()),
    }


def h4_scenario() -> Scenario:
    """H4 の V2（`d0010_a2_h4_base_V2`）の最終回答と A(q)．"""
    return p2p_scenario("h4_v2", H4_DERIVED, H4_LABELS, H4_RUN.name)


def h4_confidence_scores(qids: Sequence[str]) -> list[float | None]:
    """対照：H4 の V2（固定の重み）の選んだ候補の予測確率．"""
    questions = ase.load_questions(
        H4_RUN, need_answer_features=False, verify_features=H4_RUN / "verify_features.jsonl"
    )
    _, selector = ase.load_selector(V2_SELECTOR)
    chosen = ase.choose_for("V2", questions, selector)
    prob = {
        q.qid: selector.probabilities(q)[c]  # type: ignore[union-attr]
        for q, c in zip(questions, chosen, strict=True)
        if c is not None
    }
    return [prob.get(q) for q in qids]


def f1_section(tau: float) -> dict[str, Any]:
    """F1 の R_none・R_perm の acl 腕の V2 に τ* を当てはめた変化（記述．申し送り B153 (a)）．"""
    out: dict[str, Any] = {}
    for role in ("none", "perm"):
        run = RESULTS / f"d0010_f1_h4_acl_{role}"
        sc = p2p_scenario(
            f"f1_acl_{role}", RESULTS / f"d0010_f1_h4_acl_{role}_V2", F1_LABELS, run.name
        )
        mask = ab.abstain_mask(sc.scores, tau)
        out[role] = {
            "n": len(sc.qids),
            "before": metrics_of(sc, [False] * len(mask)),
            "after": metrics_of(sc, mask),
            "abstained_breakdown": abstained_breakdown(sc, mask),
        }
    return out


def rule17_section(tau_p: float, tau_c: float) -> dict[str, Any]:
    """運用ルール 17：H3 の P2P（τ*）と中央 C*（τ_C）の棄権の前後（記述．P2P − 中央の差）．"""
    qids = derived_qids(H3_P_DERIVED)
    # E3 の P の表は候補の 3 分類から引く（b1.v2_table．判定不能は不正解の側へ）
    p_table = b1.unjudged_as_incorrect(b1.v2_table(H3_P_SOURCE, H3_P_DERIVED, E3 / "labels", qids))
    a_p = question_scores_of(H3_P_SCORES)
    p = Scenario(
        "h3_p2p_v2", qids, p_table, correct_of(H3_P_DERIVED, qids), [a_p.get(q) for q in qids]
    )
    c = central_scenario("h3_central_cstar", H3_C_RUN, E3 / "labels", qids, unjudged_incorrect=True)
    mask_p, mask_c = ab.abstain_mask(p.scores, tau_p), ab.abstain_mask(c.scores, tau_c)
    none = [False] * len(qids)
    out: dict[str, Any] = {
        "n": len(qids),
        "tau_p2p": jsonable_tau({"tau": tau_p})["tau"],
        "tau_central": jsonable_tau({"tau": tau_c})["tau"],
    }
    for label, mp, mc in (("before", none, none), ("after", mask_p, mask_c)):
        mp_m, mc_m = metrics_of(p, mp), metrics_of(c, mc)
        both = (p.table[:, COL["unjudged"]] == 0) & (c.table[:, COL["unjudged"]] == 0)
        score_p = np.where(mp, 0.0, p.table[:, COL["correct"]] - p.table[:, COL["fabricated"]])
        score_c = np.where(mc, 0.0, c.table[:, COL["correct"]] - c.table[:, COL["fabricated"]])
        crag_diff = (score_p - score_c)[both].astype(np.float64)
        acc_diff = (p.correct & ~np.asarray(mp)).astype(np.float64) - (c.correct & ~np.asarray(mc))
        low, high = paired_bootstrap_ci(crag_diff, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED)
        a_low, a_high = paired_bootstrap_ci(
            acc_diff.astype(np.float64), BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED
        )
        out[label] = {
            "p2p": mp_m,
            "central": mc_m,
            "crag_diff_p2p_minus_central": {
                "delta": float(crag_diff.mean()),
                "bootstrap_ci95": [low, high],
            },
            "accuracy_diff_p2p_minus_central": {
                "delta": float(acc_diff.mean()),
                "bootstrap_ci95": [a_low, a_high],
            },
        }
    return out


def exposure_and_requests(n_calls_rows: int) -> dict[str, Any]:
    """運用ルール 18：外に出る重複なしの文書の割合 E_any（棄権は生成の後なので棄権の有無で変わらない．H4 の基準の実行から再計算）と，1 問あたりの要求数．"""
    total = mre.total_docs_of(TOTAL_DOCS_RUN)
    rows = [r for r in read_results(H4_RUN / "results.jsonl") if r.get("error") is None]
    e = mre.exposure(rows, {r["qid"]: "requester" for r in rows}, {}, total)
    base_requests = float(np.mean([int(r["owner_answer"]["n_requests_total"]) for r in rows]))
    extra = n_calls_rows / len(rows)
    return {
        "E_any": e["E_any"],
        "n_requests_total_per_question_before": base_requests,
        "answerability_calls_per_question": extra,
        "n_requests_total_per_question_after": base_requests + extra,
    }


# ── ゲートと判定 ───────────────────────────────────────────────────────────────


def gates(taus: Mapping[str, Any], dev: Scenario, h4: Scenario) -> dict[str, Any]:
    """G0（τ = −∞ が V2 と同じ）・G-A・G-L．"""
    expected = json.loads(VERIFY_DEV_JSON.read_text(encoding="utf-8"))["G_D"]["dev_accuracy"]["V2"]
    dev_metrics = metrics_of(dev, ab.abstain_mask(dev.scores, -math.inf))
    h4_none = ab.abstain_mask(h4.scores, -math.inf)
    base_rows = read_jsonl(H4_DERIVED / "results.jsonl")
    rows_none, _, _ = abstained_rows(
        base_rows, [], [], {q for q, m in zip(h4.qids, h4_none, strict=True) if m}
    )
    identical = rows_none == base_rows
    h4_acc = metrics_of(h4, h4_none)["accuracy"]
    g0 = {
        "dev_accuracy": dev_metrics["accuracy"],
        "dev_accuracy_expected": expected["accuracy"],
        "dev_correct": int(dev.correct.sum()),
        "dev_correct_expected": expected["correct"],
        "dev_matches_4_digits": bool(
            round(dev_metrics["accuracy"], 4) == round(expected["accuracy"], 4)
        ),
        "h4_final_answers_identical": bool(identical),
        "h4_accuracy": h4_acc,
        "h4_accuracy_expected": H4_V2_ACCURACY,
        "h4_matches_4_digits": bool(round(h4_acc, 4) == H4_V2_ACCURACY),
    }
    g0["passed"] = bool(
        g0["dev_matches_4_digits"]
        and g0["h4_final_answers_identical"]
        and g0["h4_matches_4_digits"]
    )
    g_a: dict[str, Any] = {
        "dev": no_score_gate(DEV_RUN),
        "h4": no_score_gate(H4_RUN),
        "prompt_sha256": ab.prompt_sha256(),
        "prompt_sha256_expected": EXPECTED_PROMPT_SHA256,
    }
    g_a["passed"] = bool(
        g_a["dev"]["passed"]
        and g_a["h4"]["passed"]
        and g_a["prompt_sha256"] == EXPECTED_PROMPT_SHA256
    )
    unjudged = float((dev.table[:, COL["unjudged"]] + dev.table[:, COL["unparsed"]]).mean())
    g_l = {"dev_unjudged_or_unparsed_rate": unjudged, "passed": bool(unjudged <= MAX_UNJUDGED_RATE)}
    return {
        "G0": g0,
        "G_A": g_a,
        "G_L": g_l,
        "passed": bool(g0["passed"] and g_a["passed"] and g_l["passed"]),
    }


def verdict_label(tau: float, diff: Mapping[str, Any]) -> str:
    """H-B2 の判定（事前登録の規則）．"""
    if tau == -math.inf:
        return "不採用（dev で棄権が得点を上げない）"
    if not diff["crag"]["bootstrap_ci95"][0] > 0:
        return "不採用（得点が上がらない）"
    if not diff["accuracy"]["bootstrap_ci95"][0] > -MARGIN:
        return "不採用（δ を超えて正答を失う）"
    return "採用"


def report() -> dict[str, Any]:
    """ゲート・H4 の判定・記述を書く．ゲートが落ちたら判定をしない．"""
    taus = json.loads((OUT / "tau.json").read_text(encoding="utf-8"))
    tau_p, tau_c, tau_ctrl = (tau_value(taus[k]) for k in ("p2p", "central", "control"))
    dev, h4 = dev_scenarios()["p2p"], h4_scenario()
    gate_doc = gates(taus, dev, h4)
    (OUT / "gates.json").write_text(json.dumps(gate_doc, indent=1), encoding="utf-8")
    # G0 の一時的な書き出しは判定に使わない（消さずに残す．削除は人間の判断）
    mask = ab.abstain_mask(h4.scores, tau_p)
    h4_curve = [jsonable_tau(p) for p in curve_of(h4, tau_grid(dev.scores))]
    verdict: dict[str, Any] = {
        "preregistration": "journal Iteration 52 / d0010 B2",
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "margin_delta": MARGIN},
        "gates_passed": gate_doc["passed"],
        "tau_star": taus["p2p"],
    }
    if gate_doc["passed"]:
        diff = paired_diff(h4, mask)
        qids_abstained = {q for q, m in zip(h4.qids, mask, strict=True) if m}
        derived_rows = write_abstained_run(
            H4_DERIVED, H4_LABELS, qids_abstained, H4_ABSTAIN, LABELS
        )
        rebuilt = fe.build_central_table(H4_ABSTAIN, LABELS, h4.qids)
        verdict.update(
            {
                "n": len(h4.qids),
                "tau": jsonable_tau({"tau": tau_p})["tau"],
                "before": metrics_of(h4, [False] * len(mask)),
                "after": metrics_of(h4, mask),
                "diff_after_minus_before": diff,
                "conditions": {
                    "crag_lower_gt_0": bool(diff["crag"]["bootstrap_ci95"][0] > 0),
                    "accuracy_lower_gt_minus_delta": bool(
                        diff["accuracy"]["bootstrap_ci95"][0] > -MARGIN
                    ),
                },
                "verdict": verdict_label(tau_p, diff),
                "derived_run_matches_in_memory": bool(
                    len(derived_rows) == len(h4.qids)
                    and rebuilt[:, COL["correct"]].sum()
                    == h4.table[~np.asarray(mask), COL["correct"]].sum()
                    and rebuilt[:, COL["fabricated"]].sum()
                    == h4.table[~np.asarray(mask), COL["fabricated"]].sum()
                ),
                "noise_halfwidth_hint": 1.96 * math.sqrt(max(1, int(np.sum(mask)))) / len(h4.qids),
            }
        )
    (OUT / "verdict.json").write_text(
        json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    # 記述（判定に使わない．ゲートが落ちても出す）
    control = control_scenario(h4, h4_confidence_scores(h4.qids))
    ctrl_mask = ab.abstain_mask(control.scores, tau_ctrl)
    answer_rows = sum(
        1 for _ in (SCORES / H4_RUN.name / ab.ANSWERABILITY_FEATURES).open(encoding="utf-8")
    )
    describe: dict[str, Any] = {
        "dev_curve_file": "dev_curve.json",
        "h4_curve_at_dev_tau": h4_curve,
        "h4_abstained_breakdown": abstained_breakdown(h4, mask),
        "auroc_question_score_vs_v2_final_correct": {
            "dev": auroc(list(dev.correct), dev.scores),
            "h4": auroc(list(h4.correct), h4.scores),
        },
        "auroc_candidate": {
            "dev": candidate_auroc(DEV_RUN, DEV_VERIFY),
            "h4": candidate_auroc(H4_RUN, H4_RUN / "verify_features.jsonl"),
        },
        "control_confidence_only": {
            "tau_from_dev": taus["control"],
            "h4_after": metrics_of(control, ctrl_mask),
            "h4_diff_after_minus_before": paired_diff(control, ctrl_mask),
            "auroc_confidence_vs_v2_final_correct_h4": auroc(list(h4.correct), control.scores),
        },
        "f1_acl_arm": f1_section(tau_p),
        "rule17_h3": rule17_section(tau_p, tau_c),
        "rule18": exposure_and_requests(answer_rows),
    }
    (OUT / "describe.json").write_text(
        json.dumps(describe, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return verdict


def main() -> None:
    """段階（derive-dev・select・report）を実行する．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["derive-dev", "select", "report"])
    args = parser.parse_args()
    if args.stage == "derive-dev":
        print(json.dumps(derive_dev()))
    elif args.stage == "select":
        print(json.dumps(select(), indent=1))
    else:
        print(json.dumps(report(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
