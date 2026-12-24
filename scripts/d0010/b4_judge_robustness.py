"""d0010 B4（Iteration 65）：判定モデルを qwen3:8b から別の系統（Ministral 3 8B）に替えて，E3 の 6 実行の最終回答を再採点し，P2P と中央の差が保たれるかを集計する．

事前登録は .claude/research/journal.md の「Iteration 65」と backlog B185．判定の語は書かず，数値と事前登録の規則の真偽だけを出す．
既存の run dir には何も書かない（`judge.judge_run` は judgements.jsonl を上書きするので使わず，`judge.judge_items` を直接呼ぶ）．

使い方（リポジトリの直下．Ollama は scripts/d0010/b4_judge.sh で立てる）:
    uv run python scripts/d0010/b4_judge_robustness.py prepare                 # 一意の項目 items.jsonl（既存の判定を付ける）
    uv run python scripts/d0010/b4_judge_robustness.py smoke --ollama-url ...  # 50 件（種 65）．G-J1
    uv run python scripts/d0010/b4_judge_robustness.py judge --ollama-url ...  # 全件．--resume で再開．未判定が残れば終了コード 3
    uv run python scripts/d0010/b4_judge_robustness.py verdict                 # agreement.json・delta.json・gates.json
    uv run python scripts/d0010/b4_judge_robustness.py manual-sample           # agent の確かめ（manual_check/sample_table.jsonl・sample_key.json）
    uv run python scripts/d0010/b4_judge_robustness.py report                  # analysis_report.md（manual_check/agent_labels.jsonl があれば H-J5 も）
統計は既存の実装を使う：`atrium.rerun_variance`（2 段のブートストラップ・分散の分解）・`e3_verdict.decide`（非劣性・優越の規則）・
`atrium.judge.cohen_kappa`（κ．区間の再標本は `judge_robustness_eval.kappa_from_counts` が同じ式を一括で計算する）・`atrium.verdict.paired_bootstrap_ci`．
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import judge
from atrium import judge_robustness_eval as jr
from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array
from atrium.config import load_config
from atrium.data_enronqa import read_gold
from atrium.paths import dataset_paths
from atrium.verdict import BOOTSTRAP_SAMPLES, paired_bootstrap_ci

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e3_verdict as e3  # noqa: E402  E3 の入力の実行・判定の規則（Iteration 48）

OUT = Path("results/d0010_b4_judge_robustness")
LABELS = OUT / "labels"
MANUAL = OUT / "manual_check"
RUNS_M = OUT / "runs_m"
ITEMS = OUT / "items.jsonl"
LABEL_FILE = LABELS / "judge_m.jsonl"
PROGRESS_FILE = LABELS / "judge_m.progress.jsonl"
SEED = jr.B4_SEED
SMOKE_N = 50
MANUAL_PER_STRATUM = 25
MODEL_DEFAULT = "ministral3-judge:8b-q4km"
# G0（既存の値の再現．journal の Iteration 65 の成功条件 1）
G0_N, G0_DELTA, G0_CI = 2683, -0.0125, (-0.0281, 0.0029)
G0_TOLERANCE = 0.0005
# G-J1：取り出せない率の上限
UNPARSED_LIMIT = 0.02
# H-J1〜H-J4 の事前登録の値
HJ1_AGREE, HJ1_KAPPA, HJ1_KAPPA_GAP = 0.88, 0.60, 0.05
HJ2_LEVEL_GAP = 0.02
HJ3_BAND = 0.02
HJ4_BAND = 0.01
HJ5_RATE = 0.5
KAPPA_CHUNK = 250
# 判定の出力が Ollama の文脈の溢れ・繰り返しで取れなかった件は output が空文字で記録される（judge.judge_items）
STRATA = (
    ("P", "old_wrong_new_correct"),
    ("P", "old_correct_new_wrong"),
    ("C", "old_wrong_new_correct"),
    ("C", "old_correct_new_wrong"),
)


def p_run_dirs() -> list[Path]:
    """P-rrf の V2（3 回）の派生の実行の dir（E3 の主の入力）．"""
    return [e3.derived_dir(d, "V2") for d in e3.P_RUNS["rrf"]]


def arm_runs() -> dict[str, list[Path]]:
    """腕 → 実行の dir（P は derived の V2，C は C* の実行そのもの）．"""
    return {"P": p_run_dirs(), "C": list(e3.C_STAR_RUNS)}


def existing_verdicts(run_dir: Path) -> dict[str, bool | None]:
    """実行の既存の判定（qid → correct．判定の無い行は含めない）．"""
    path = run_dir / "judgements.jsonl"
    if not path.exists():
        return {}
    return {
        j["qid"]: j["correct"] for j in map(json.loads, path.read_text("utf-8").splitlines()) if j
    }


def run_rows(run_dir: Path) -> list[tuple[str, str]]:
    """実行の（qid，最終回答）．成功した行（error が無い）だけ．"""
    return [
        (r["qid"], str(r.get("final_answer") or ""))
        for r in read_results(run_dir / "results.jsonl")
        if r.get("error") is None
    ]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """jsonl を読む（空行は飛ばす）．"""
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """jsonl を書く（親 dir を作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


def write_json(path: Path, obj: Any) -> None:
    """json を書く（親 dir を作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ── prepare ───────────────────────────────────────────────────────────────────


def prepare() -> int:
    """6 実行の一意の（qid，最終回答）を items.jsonl に書く（どの実行に出るか・既存の判定つき）．"""
    runs: dict[str, dict[str, list[tuple[str, str, bool | None]]]] = {}
    for arm, dirs in arm_runs().items():
        runs[arm] = {}
        for d in dirs:
            verdicts = existing_verdicts(d)
            runs[arm][d.name] = [(q, a, verdicts.get(q)) for q, a in run_rows(d)]
    items = jr.collect_unique_items(runs)
    rows = [
        {
            "key": i.key,
            "qid": i.qid,
            "answer": i.answer,
            "appearances": i.appearances,
            "existing": i.existing,
        }
        for i in sorted(items, key=lambda x: x.key)
    ]
    write_jsonl(ITEMS, rows)
    n_p = sum(any(a == "P" for a, _ in i.appearances) for i in items)
    n_c = sum(any(a == "C" for a, _ in i.appearances) for i in items)
    n_both = sum({a for a, _ in i.appearances} == {"P", "C"} for i in items)
    summary = {"n_unique": len(items), "n_p": n_p, "n_c": n_c, "n_in_both_arms": n_both}
    write_json(OUT / "items_summary.json", summary)
    print(json.dumps(summary))
    return 0


# ── judge / smoke ─────────────────────────────────────────────────────────────


def judge_inputs(rows: Sequence[Mapping[str, Any]]) -> list[judge.JudgeItem]:
    """items の行から，判定モデルへ渡す項目（既存と同じプロンプトの材料）を作る．"""
    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(Path("artifacts"), "enronqa")
    gold, emails, questions = (
        read_gold(paths),
        judge.email_lookup(cfg, paths),
        judge.question_texts(paths),
    )
    return [
        judge.JudgeItem(
            r["key"],
            emails[gold[r["qid"]]["path"]],
            questions[r["qid"]],
            gold[r["qid"]]["gold_answer"],
            r["answer"],
        )
        for r in rows
    ]


def smoke(args: argparse.Namespace) -> int:
    """一意の項目から種 65 で 50 件を判定モデルで採点し，取り出せない率・出力の長さ・1 件の時間を記録する（正誤は集計しない）．"""
    rows = read_jsonl(ITEMS)
    sample = random.Random(SEED).sample(sorted(rows, key=lambda r: r["key"]), SMOKE_N)
    cfg = load_config(Path("config.yaml"))
    items = judge_inputs(sample)
    start = time.monotonic()
    out = asyncio.run(judge.judge_items(items, args.ollama_url, args.model, cfg))
    elapsed = time.monotonic() - start
    lengths = [len(text) for _, text in out.values()]
    unparsed = sum(v is None for v, _ in out.values())
    result = {
        "model": args.model,
        "n": len(items),
        "unparsed": unparsed,
        "unparsed_rate": unparsed / len(items),
        "mean_output_chars": sum(lengths) / len(lengths),
        "seconds_total": elapsed,
        "seconds_per_item": elapsed / len(items),
        "urls": len(args.ollama_url),
    }
    write_json(OUT / "smoke.json", result)
    write_jsonl(
        OUT / "smoke_outputs.jsonl",
        [{"key": k, "correct": v, "output": t} for k, (v, t) in out.items()],
    )
    print(json.dumps(result))
    return 0


def run_judge(args: argparse.Namespace) -> int:
    """全件を採点し labels/judge_m.jsonl に書く（進捗は labels/judge_m.progress.jsonl．未判定が残れば書かず終了コード 3）．"""
    rows = read_jsonl(ITEMS)
    cfg = load_config(Path("config.yaml"))
    items = judge_inputs(rows)
    resume = judge.JudgeResume.open(PROGRESS_FILE)
    out = asyncio.run(
        judge.judge_items(
            items,
            args.ollama_url,
            args.model,
            cfg,
            resume=resume,
            request_timeout_s=args.request_timeout_s,
        )
    )
    n_unjudged = sum(i.key not in out for i in items)
    print(json.dumps({"n": len(items), "n_unjudged": n_unjudged}))
    if n_unjudged:
        return judge.INCOMPLETE_EXIT_CODE
    write_jsonl(
        LABEL_FILE,
        [
            {
                "key": i.key,
                "correct": out[i.key][0],
                "output": out[i.key][1],
                "prompt_sha256": resume.done[i.key][0],
                "judge_model": args.model,
            }
            for i in items
        ],
    )
    return 0


# ── verdict ───────────────────────────────────────────────────────────────────


def build_new_runs(labels: Mapping[str, bool | None], qids: Sequence[str]) -> dict[str, list[Path]]:
    """J_M の判定から，E3 と同じ形の実行 dir（results.jsonl・judgements.jsonl）を runs_m/ の下に作る（既存の dir は触らない）．

    問の集合は E3 と同じ（J_Q の判定の付いた 2,683 問）に揃える（それ以外の問の行は judgements に書かず，除かれる）．
    未判定（None）は不正解として judgements に書く（既存の判定の扱いと同じ．数は agreement.json に別に出す）．
    """
    keep = set(qids)
    new: dict[str, list[Path]] = {}
    for arm, dirs in arm_runs().items():
        new[arm] = []
        for d in dirs:
            out = RUNS_M / d.name
            results = read_results(d / "results.jsonl")
            write_jsonl(
                out / "results.jsonl", [{"qid": r["qid"], "error": r.get("error")} for r in results]
            )
            write_jsonl(
                out / "judgements.jsonl",
                [
                    {
                        "qid": q,
                        "correct": bool(labels.get(jr.item_key(q, a))),
                        "answer_overlap_lcs": None,
                    }
                    for q, a in run_rows(d)
                    if q in keep
                ],
            )
            new[arm].append(out)
    return new


def bootstrap_kappa(old: F64Array, new: F64Array) -> list[float]:
    """問を単位に再標本した κ の 95% 区間（10,000 回・種 65）．old・new は（実行 × 問）の 0/1．"""
    cells = np.stack(
        [
            ((old == 1) & (new == 1)).sum(axis=0),
            ((old == 1) & (new == 0)).sum(axis=0),
            ((old == 0) & (new == 1)).sum(axis=0),
            ((old == 0) & (new == 0)).sum(axis=0),
        ],
        axis=1,
    ).astype(np.float64)
    rng = np.random.default_rng(SEED)
    values: list[F64Array] = []
    for start in range(0, BOOTSTRAP_SAMPLES, KAPPA_CHUNK):
        size = min(KAPPA_CHUNK, BOOTSTRAP_SAMPLES - start)
        idx = rng.integers(0, cells.shape[0], size=(size, cells.shape[0]))
        totals = cells[idx].sum(axis=1)
        values.append(jr.kappa_from_counts(totals[:, 0], totals[:, 1], totals[:, 2], totals[:, 3]))
    all_values = np.concatenate(values)
    return [float(np.percentile(all_values, 2.5)), float(np.percentile(all_values, 97.5))]


def agreement_block(old: F64Array, new: F64Array) -> dict[str, Any]:
    """問 × 実行の単位の一致（率・κ・2 × 2 の表・κ の区間）．"""
    a = jr.agreement([bool(v) for v in old.ravel()], [bool(v) for v in new.ravel()])
    return {**a, "kappa_ci95": bootstrap_kappa(old, new)}


def verdict() -> int:
    """agreement.json・delta.json・gates.json を書く（J_Q は既存の判定，J_M は labels/judge_m.jsonl）．"""
    labels_rows = read_jsonl(LABEL_FILE)
    labels = {r["key"]: r["correct"] for r in labels_rows}
    items = read_jsonl(ITEMS)
    gold = read_gold(dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of_qid = {q: g["inbox"] for q, g in gold.items()}

    old_runs = arm_runs()
    qids, y_old, _ = rv.build_matrices(old_runs)
    new_runs = build_new_runs(labels, qids)
    qids_new, y_new, info_new = rv.build_matrices(new_runs)
    if qids != qids_new:
        raise RuntimeError("question sets differ between the two judges")
    main_old = rv.evaluate(old_runs, inbox_of_qid)
    main_new = rv.evaluate(new_runs, inbox_of_qid)
    majority_old = e3.majority_mcnemar(y_old["P"], y_old["C"])
    majority_new = e3.majority_mcnemar(y_new["P"], y_new["C"])
    did_ci = jr.did_bootstrap(y_old["P"], y_old["C"], y_new["P"], y_new["C"])
    did = main_new["delta"] - main_old["delta"]

    # 一致（問 × 実行の単位．全体・P・C）
    both_old, both_new = (np.vstack([y_old["P"], y_old["C"]]), np.vstack([y_new["P"], y_new["C"]]))
    agree = {
        "all": agreement_block(both_old, both_new),
        "P": agreement_block(y_old["P"], y_new["P"]),
        "C": agreement_block(y_old["C"], y_new["C"]),
    }
    # 一意の項目の単位（既存の判定のある項目だけ．J_M の None は不正解）
    pairs = [
        (next(v for v in i["existing"].values() if v is not None), i)
        for i in items
        if any(v is not None for v in i["existing"].values())
    ]
    old_item = [bool(o) for o, _ in pairs]
    new_item = [labels.get(i["key"]) is True for _, i in pairs]
    agree["unique_items"] = jr.agreement(old_item, new_item)
    conflicts = sum(len({v for v in i["existing"].values() if v is not None}) > 1 for i in items)

    # 未判定（None）・水準
    n_none = sum(r["correct"] is None for r in labels_rows)
    n_empty_output = sum(r["correct"] is None and not r["output"] for r in labels_rows)
    level = {
        "old_acc_by_run": main_old["accuracy_by_run"],
        "new_acc_by_run": main_new["accuracy_by_run"],
        "mean_old": float(np.vstack([y_old["P"], y_old["C"]]).mean()),
        "mean_new": float(both_new.mean()),
    }
    level["mean_gap_new_minus_old"] = level["mean_new"] - level["mean_old"]

    # 不一致の向き（H-J4）．割合は（実行 × 問）の全要素に対する割合，P − C の差は問ごとの平均の差の問の bootstrap
    disc: dict[str, Any] = {}
    per_q: dict[str, F64Array] = {}
    for arm in ("P", "C"):
        wrong_to_right, right_to_wrong = jr.discordance_rates(y_old[arm], y_new[arm])
        disc[arm] = {
            "old_wrong_new_correct": wrong_to_right,
            "old_correct_new_wrong": right_to_wrong,
        }
        per_q[arm + "_up"] = ((y_old[arm] == 0) & (y_new[arm] == 1)).mean(axis=0)
        per_q[arm + "_down"] = ((y_old[arm] == 1) & (y_new[arm] == 0)).mean(axis=0)
    for name in ("up", "down"):
        diff = per_q["P_" + name] - per_q["C_" + name]
        low, high = paired_bootstrap_ci(diff, seed=SEED)
        disc[f"P_minus_C_{name}"] = {"diff": float(diff.mean()), "ci95": [low, high]}

    delta: dict[str, Any] = {
        "n_questions": len(qids),
        "J_Q": {
            "delta": main_old["delta"],
            "bootstrap_two_stage_ci95": main_old["bootstrap_two_stage"]["ci95"],
            "analytic_ci95": main_old["analytic"]["ci95"],
            "decision": e3.decide(main_old, majority_old),
            "majority_mcnemar": majority_old,
        },
        "J_M": {
            "delta": main_new["delta"],
            "bootstrap_two_stage_ci95": main_new["bootstrap_two_stage"]["ci95"],
            "analytic_ci95": main_new["analytic"]["ci95"],
            "decision": e3.decide(main_new, majority_new),
            "majority_mcnemar": majority_new,
            "accuracy_by_run": main_new["accuracy_by_run"],
            "inputs": info_new,
        },
        "DiD": {
            "value": did,
            "ci95_two_stage": list(did_ci),
            "samples": BOOTSTRAP_SAMPLES,
            "seed": SEED,
        },
        "level": level,
        "discordance_direction": disc,
    }
    reading = (
        "within_delta_band"
        if did_ci[0] >= -HJ3_BAND and did_ci[1] <= HJ3_BAND
        else ("moves" if did_ci[0] > 0 or did_ci[1] < 0 else "undetermined")
    )
    delta["reading_rule5"] = {
        "did_ci_inside_band": reading == "within_delta_band",
        "did_ci_excludes_zero": did_ci[0] > 0 or did_ci[1] < 0,
        "class": reading,
        "same_non_inferiority_verdict_as_J_Q": delta["J_M"]["decision"]["non_inferiority"][
            "verdict"
        ]
        == delta["J_Q"]["decision"]["non_inferiority"]["verdict"],
    }
    agree["unparsed"] = {
        "n_items": len(labels_rows),
        "none": n_none,
        "none_rate": n_none / len(labels_rows),
        "none_with_empty_output": n_empty_output,
        "existing_verdict_conflicts_across_runs": conflicts,
    }
    write_json(OUT / "agreement.json", agree)
    write_json(OUT / "delta.json", delta)

    smoke_result = (
        json.loads((OUT / "smoke.json").read_text("utf-8"))
        if (OUT / "smoke.json").exists()
        else None
    )
    ci_old = main_old["bootstrap_two_stage"]["ci95"]
    gates = {
        "G0": {
            "n_questions": len(qids),
            "delta_Q": main_old["delta"],
            "ci_Q": ci_old,
            "pass": len(qids) == G0_N
            and abs(main_old["delta"] - G0_DELTA) <= G0_TOLERANCE
            and all(abs(a - b) <= G0_TOLERANCE for a, b in zip(ci_old, G0_CI, strict=True)),
        },
        "G_J1": {
            "smoke": smoke_result,
            "smoke_pass_unparsed": smoke_result is not None
            and smoke_result["unparsed_rate"] <= UNPARSED_LIMIT,
            "full_unparsed_rate": n_none / len(labels_rows),
            "full_pass_unparsed": n_none / len(labels_rows) <= UNPARSED_LIMIT,
            "gpu_residency_check": "see gpu_ps.log (ollama ps; size_vram == size)",
        },
    }
    write_json(OUT / "gates.json", gates)
    print(json.dumps(gates, ensure_ascii=False))
    return 0


# ── manual-sample / report ───────────────────────────────────────────────────


def stratum_candidates(labels: Mapping[str, bool | None]) -> dict[tuple[str, str], list[str]]:
    """層（腕 × 不一致の向き）→ 項目の key．既存の判定が分かる実行の出現ごとに数え，P と C の両方に出る項目は両方の層に入れる．"""
    pools: dict[tuple[str, str], list[str]] = {s: [] for s in STRATA}
    for row in read_jsonl(ITEMS):
        new = labels.get(row["key"]) is True
        for arm, run in row["appearances"]:
            old = row["existing"].get(run)
            if old is None or old == new:
                continue
            stratum = (arm, "old_wrong_new_correct" if new else "old_correct_new_wrong")
            if row["key"] not in pools[stratum]:
                pools[stratum].append(row["key"])
    return pools


def manual_sample() -> int:
    """4 層から 25 件ずつ（種 65．足りない層は全件）．重複して引いた項目は 1 件にする．判定は key にだけ書く．"""
    labels = {r["key"]: r["correct"] for r in read_jsonl(LABEL_FILE)}
    pools = stratum_candidates(labels)
    rng = random.Random(SEED)
    chosen: dict[str, list[tuple[str, str]]] = {}
    for stratum in STRATA:
        pool = sorted(pools[stratum])
        rng.shuffle(pool)
        for key in pool[:MANUAL_PER_STRATUM]:
            chosen.setdefault(key, []).append(stratum)
    by_key = {r["key"]: r for r in read_jsonl(ITEMS)}
    ordered = sorted(chosen)
    rng.shuffle(ordered)
    inputs = {i.key: i for i in judge_inputs([by_key[k] for k in ordered])}
    table = [
        {
            "id": n,
            "email": inputs[k].email,
            "question": inputs[k].question,
            "gold": inputs[k].gold,
            "answer": inputs[k].answer,
        }
        for n, k in enumerate(ordered)
    ]
    key_rows = [
        {"id": n, "key": k, "strata": [list(s) for s in chosen[k]], "judge_m": labels[k]}
        for n, k in enumerate(ordered)
    ]
    write_jsonl(MANUAL / "sample_table.jsonl", table)
    write_json(
        MANUAL / "sample_key.json",
        {
            "seed": SEED,
            "per_stratum": MANUAL_PER_STRATUM,
            "pool_sizes": {"|".join(s): len(v) for s, v in pools.items()},
            "items": key_rows,
        },
    )
    print(
        json.dumps(
            {"n_items": len(table), "pool_sizes": {"|".join(s): len(v) for s, v in pools.items()}}
        )
    )
    return 0


def agent_summary() -> dict[str, Any] | None:
    """manual_check/agent_labels.jsonl（id・correct）があれば，層ごとに agent が J_M に付く割合と，agent で補った Δ（推測）を返す．"""
    path = MANUAL / "agent_labels.jsonl"
    if not path.exists():
        return None
    agent = {r["id"]: bool(r["correct"]) for r in read_jsonl(path)}
    key = json.loads((MANUAL / "sample_key.json").read_text("utf-8"))
    rates: dict[str, dict[str, Any]] = {}
    for stratum in STRATA:
        members = [i for i in key["items"] if list(stratum) in i["strata"] and i["id"] in agent]
        agree_m = [agent[i["id"]] == bool(i["judge_m"]) for i in members]
        rates["|".join(stratum)] = {
            "n": len(members),
            "agent_agrees_with_J_M": sum(agree_m) / len(members) if members else None,
            "agent_correct_rate": sum(agent[i["id"]] for i in members) / len(members)
            if members
            else None,
        }
    return {"strata": rates, "note": "agent は人手ではない．層化の標本"}


def fmt(x: float | None, digits: int = 4) -> str:
    """数値を桁数をそろえて文字列にする（None は —）．"""
    return "—" if x is None else f"{x:.{digits}f}"


def report() -> int:
    """agreement.json・delta.json・gates.json から analysis_report.md を書く（数値と事前登録の規則の真偽だけ）．"""
    agree = json.loads((OUT / "agreement.json").read_text("utf-8"))
    delta = json.loads((OUT / "delta.json").read_text("utf-8"))
    gates = json.loads((OUT / "gates.json").read_text("utf-8"))
    agent = agent_summary()
    kp, kc = agree["P"]["kappa"], agree["C"]["kappa"]
    flags = {
        "H-J1": agree["all"]["agree"] >= HJ1_AGREE
        and agree["all"]["kappa"] >= HJ1_KAPPA
        and abs(kp - kc) <= HJ1_KAPPA_GAP,
        "H-J2": abs(delta["level"]["mean_gap_new_minus_old"]) >= HJ2_LEVEL_GAP,
        "H-J3": delta["reading_rule5"]["did_ci_inside_band"] and delta["J_M"]["delta"] < 0,
        "H-J4": all(
            abs(delta["discordance_direction"][f"P_minus_C_{n}"]["diff"]) <= HJ4_BAND
            for n in ("up", "down")
        ),
    }
    lines = [
        "# d0010 B4（Iteration 65）：判定モデルを替えた再採点（記述）",
        "",
        f"- 判定モデル J_M：{json.loads((OUT / 'smoke.json').read_text('utf-8'))['model'] if (OUT / 'smoke.json').exists() else '—'}",
        f"- 問の数：{delta['n_questions']}",
        f"- G0：{json.dumps(gates['G0'], ensure_ascii=False)}",
        f"- G-J1：{json.dumps(gates['G_J1'], ensure_ascii=False)}",
        "",
        "## 一致（問 × 実行の単位）",
        "```",
        json.dumps(
            {k: agree[k] for k in ("all", "P", "C", "unique_items", "unparsed")},
            ensure_ascii=False,
            indent=1,
        ),
        "```",
        "",
        "## Δ と DiD",
        f"- Δ_Q = {fmt(delta['J_Q']['delta'])}，2 段の区間 {[round(v, 4) for v in delta['J_Q']['bootstrap_two_stage_ci95']]}，判定 {delta['J_Q']['decision']['non_inferiority']['verdict']}",
        f"- Δ_M = {fmt(delta['J_M']['delta'])}，2 段の区間 {[round(v, 4) for v in delta['J_M']['bootstrap_two_stage_ci95']]}，分散の分解 {[round(v, 4) for v in delta['J_M']['analytic_ci95']]}，判定 {delta['J_M']['decision']['non_inferiority']['verdict']}，優越 {delta['J_M']['decision']['superior']}",
        f"- 3 回の多数決の McNemar（J_M）：{json.dumps(delta['J_M']['majority_mcnemar'])}",
        f"- DiD = {fmt(delta['DiD']['value'])}，区間 {[round(v, 4) for v in delta['DiD']['ci95_two_stage']]}",
        f"- 読み方の規則（成功条件 5）：{json.dumps(delta['reading_rule5'])}",
        f"- 水準：{json.dumps(delta['level'])}",
        f"- 不一致の向き：{json.dumps(delta['discordance_direction'])}",
        "",
        "## 事前登録の予測の真偽（記述）",
        json.dumps(flags),
        "",
        "## agent の確かめ（H-J5）",
        json.dumps(agent, ensure_ascii=False) if agent else "agent_labels.jsonl は未作成",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))
    return 0


def main() -> int:
    """サブコマンドの振り分け．"""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("smoke", "judge"):
        p = sub.add_parser(name)
        p.add_argument("--ollama-url", action="append", required=True)
        p.add_argument("--model", default=MODEL_DEFAULT)
        p.add_argument("--request-timeout-s", type=float, default=None)
    for name in ("prepare", "verdict", "manual-sample", "report"):
        sub.add_parser(name)
    args = parser.parse_args()
    handlers = {
        "prepare": lambda: prepare(),
        "smoke": lambda: smoke(args),
        "judge": lambda: run_judge(args),
        "verdict": lambda: verdict(),
        "manual-sample": lambda: manual_sample(),
        "report": lambda: report(),
    }
    return handlers[args.cmd]()


if __name__ == "__main__":
    sys.exit(main())
