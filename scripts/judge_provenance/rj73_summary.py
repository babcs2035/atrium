"""Iteration 73 手順 B の出す量：新しい採点（results/rj73_dev_rejudge/）での dev の P-rrf V2 − C* と，旧い採点との対比（CPU のみ）．

使い方（リポジトリの直下．rj73_judge.sh の採点と G-NEW の確かめが済んでから）:
    uv run python scripts/judge_provenance/rj73_summary.py       # results/judge_provenance/rj73_summary.json
出す量：G-NEW（行数・写し 0・判定の失敗・取り出せない率・Ollama の版と digest の始め／終わり・所要時間），新しい dev の P-rrf V2 − C*
（問の単位のブートストラップ 10,000 回・種 73，McNemar の正確検定），候補の天井・max_score の正答率・hit@3 の層ごとの正答率，
旧い採点（候補の判定）との対比（A1 の出どころ：11 月の写し／12-24 の新規）．統計は既存の実装を呼ぶ．
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from atrium import answer_select_eval as ase
from atrium.analysis import mcnemar_exact, read_results
from atrium.select_eval import read_candidate_judgements, segment_table
from atrium.verdict import paired_bootstrap_ci

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dev_mix_check as mix  # noqa: E402  A1 の出どころの規則
import judge_agreement_eval as jae  # noqa: E402  env_start.txt の読み取り

RESULTS = Path("results")
REJUDGE = RESULTS / "rj73_dev_rejudge"
OUT = RESULTS / "judge_provenance" / "rj73_summary.json"
SEED = 73
BOOTSTRAP_SAMPLES = 10_000
MAX_UNPARSED_RATE = 0.005
MAX_DURATION_S = 24 * 3600


def g_new() -> dict[str, Any]:
    """G-NEW：(i) 進捗の行数 ＝ 一意の入力の数・写し 0，(ii) 判定の失敗 0・取り出せない率，(iii) 版と digest，(iv) 24 時間以内．"""
    runs: dict[str, Any] = {}
    all_ok = True
    for name in jae.RJ_NAMES:
        run_dir = REJUDGE / name
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        finals = [(r["qid"], str(r["final_answer"])) for r in rows if "final_answer" in r]
        items = set(finals)
        if name == "rj73_dev_p_rrf":
            for r in rows:
                for c in (r.get("owner_answer") or {}).get("candidates") or []:
                    items.add((r["qid"], str(c.get("answer", ""))))
        prog = mix.read_progress(name)
        judgements = [
            json.loads(line)
            for line in (run_dir / "judgements.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        unparsed = sum(j["correct"] is None for j in judgements)
        # 写しの確認：進捗の行の output が他の rj73 の進捗に無い（share を渡していないので，同じ入力は 1 つの進捗の中で重複しない）
        shas = [r["prompt_sha256"] for r in prog.values()]
        ok = bool(
            len(prog) == len(items)
            and len(set(shas)) == len(shas)
            and unparsed / len(judgements) <= MAX_UNPARSED_RATE
        )
        all_ok &= ok
        runs[name] = {
            "n_progress_rows": len(prog),
            "n_unique_inputs": len(items),
            "n_duplicate_sha_in_progress": len(shas) - len(set(shas)),
            "n_judgement_rows": len(judgements),
            "n_unparsed": unparsed,
            "unparsed_rate": unparsed / len(judgements),
            "passed": ok,
        }
    start = int((REJUDGE / "start_epoch.txt").read_text().strip())
    end = int((REJUDGE / "end_epoch.txt").read_text().strip())
    env_start = jae.parse_env_start(REJUDGE / "env_start.txt")
    env_end = jae.parse_env_start(REJUDGE / "env_end.txt")
    same_env = (env_start.ollama_version, env_start.model_digest) == (
        env_end.ollama_version,
        env_end.model_digest,
    ) and "/" not in (env_start.ollama_version or "/") + (env_start.model_digest or "/")
    return {
        "runs": runs,
        "total_progress_rows": sum(r["n_progress_rows"] for r in runs.values()),
        "duration_s": end - start,
        "within_24h": bool(end - start <= MAX_DURATION_S),
        "env_start": env_start.__dict__,
        "env_end": env_end.__dict__,
        "env_same_across_hosts_and_start_end": bool(same_env),
        "passed": bool(all_ok and end - start <= MAX_DURATION_S and same_env),
    }


def new_dev_comparison() -> dict[str, Any]:
    """新しい採点での dev の P-rrf V2 − C*・天井・max_score・層ごとの正答率・旧い採点との対比．"""
    dev_old = mix.ce.load_run_questions(mix.NEW_DEV)
    labels_new = read_candidate_judgements(
        REJUDGE / "rj73_dev_p_rrf" / "candidate_judgements.jsonl"
    )
    labels_old = read_candidate_judgements(mix.NEW_DEV / "candidate_judgements.jsonl")
    import dataclasses

    dev = [
        dataclasses.replace(
            q, correct=tuple(labels_new.get((q.qid, i)) is True for i in range(len(q.sources)))
        )
        for q in dev_old
    ]
    chosen = ase.choose_for("V2", dev, mix.ce.load_v2_selector())
    outcomes = ase.outcomes_of(dev, chosen)
    cstar = {
        j["qid"]: j["correct"] is True
        for j in map(
            json.loads,
            (REJUDGE / "rj73_dev_cstar" / "judgements.jsonl").read_text("utf-8").splitlines(),
        )
    }
    y_v2 = np.asarray([o.correct for o in outcomes], dtype=np.float64)
    y_c = np.asarray([cstar[q.qid] for q in dev], dtype=np.float64)
    diff = y_v2 - y_c
    low, high = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    b, c = int(((y_v2 == 1) & (y_c == 0)).sum()), int(((y_v2 == 0) & (y_c == 1)).sum())
    final = {
        j["qid"]: j["correct"] is True
        for j in map(
            json.loads,
            (REJUDGE / "rj73_dev_p_rrf" / "judgements.jsonl").read_text("utf-8").splitlines(),
        )
    }
    ceiling_new = float(np.mean([any(q.correct) for q in dev]))
    ceiling_old = float(np.mean([any(q.correct) for q in dev_old]))
    # 旧い採点との対比：候補の単位．A1 の出どころ（11 月の写し／12-24 の新規）で分ける
    progress = mix.read_progress("p2p_rt_dev_p_rrf")
    _, resolved, copied_keys = mix.stage_a1(progress)
    groups: dict[str, dict[str, int]] = {
        "copied_from_2026-11_gpu4": {
            "n": 0,
            "agree": 0,
            "old_only_correct": 0,
            "new_only_correct": 0,
        },
        "new_2026-12-24_wafl": {"n": 0, "agree": 0, "old_only_correct": 0, "new_only_correct": 0},
    }
    for (qid, i), key in resolved.items():
        old, new = labels_old.get((qid, i)) is True, labels_new.get((qid, i)) is True
        g = groups["copied_from_2026-11_gpu4" if key in copied_keys else "new_2026-12-24_wafl"]
        g["n"] += 1
        g["agree"] += old == new
        g["old_only_correct"] += old and not new
        g["new_only_correct"] += new and not old
    for g in groups.values():
        g["agreement_rate"] = g["agree"] / g["n"]  # type: ignore[assignment]
        g["mcnemar_exact_p"] = mcnemar_exact(g["old_only_correct"], g["new_only_correct"])  # type: ignore[assignment]
    return {
        "n": len(dev),
        "accuracy_p_rrf_v2_new": float(y_v2.mean()),
        "accuracy_cstar_new": float(y_c.mean()),
        "delta_p_rrf_v2_minus_cstar_new": float(diff.mean()),
        "bootstrap_ci95": [low, high],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "mcnemar": {"b_only_p_rrf": b, "c_only_cstar": c, "p": mcnemar_exact(b, c)},
        "candidate_ceiling_new": ceiling_new,
        "candidate_ceiling_old_mixed": ceiling_old,
        "max_score_live_final_answer_accuracy_new": float(np.mean([final[q.qid] for q in dev])),
        "segments_v2_new": segment_table(outcomes),
        "old_vs_new_candidate_labels_by_provenance": groups,
        "old_original_delta_mixed": mix.EXTERNAL_DELTA_MIXED,
    }


def main() -> int:
    """G-NEW と dev の比較を計算して rj73_summary.json に書く．G-NEW が通らなければ exit code 2．"""
    doc = {"G_NEW": g_new(), "dev_comparison": new_dev_comparison()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 0 if doc["G_NEW"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
