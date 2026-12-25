"""Iteration 73 追加（B204）：E3 の H3 の主の比較（P-rrf の V2 3 回 対 C* 3 回）を，新しい採点（results/rj73_h3_rejudge/）で計算し直す（CPU のみ）．

使い方（リポジトリの直下．rj73_h3_judge.sh の採点が済んでから）:
    uv run python scripts/judge_provenance/rj73_h3_eval.py     # results/judge_provenance/rj73_h3_summary.json
d0010 E3 の scripts/d0010/e3_verdict.py の関数（derive・decide・majority_mcnemar）と atrium.rerun_variance.evaluate を，
実行の置き場所だけ新しい採点のものに差し替えて呼ぶ（規則・種・区間は元のまま）．元の判定（−0.0125）の再現も同じ経路で行う．
G-NEW（行数・写し 0・失敗・取り出せない率・版と digest・24 時間）と，新しい 6 つの腕への G-JC も出す．
判定（非劣性 δ=0.02 を示せない）が元と変われば exit code 2．
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.data_enronqa import read_gold
from atrium.judge_agreement import build_arm, estimate_psi0, gate_jc, read_progress_rows
from atrium.paths import dataset_paths

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "d0010"))
import e3_verdict as e3  # noqa: E402  元の判定の関数
import judge_agreement_eval as jae  # noqa: E402  env の読み取り・進捗の場所

OUT_DIR = Path("results/rj73_h3_rejudge")
SUMMARY = Path("results/judge_provenance/rj73_h3_summary.json")
P_SPECS = {
    "rj73h3_p_rrf_r1": "e3rj_p_rrf_r1",
    "rj73h3_p_rrf_r2": "d0010_e3_h3_p_rrf_r2",
    "rj73h3_p_rrf_r3": "d0010_e3_h3_p_rrf_r3",
}
C_SPECS = {f"rj73h3_cstar_r{i}": f"d0010_e3_h3_cstar_r{i}" for i in (1, 2, 3)}
MAX_UNPARSED_RATE = 0.005
MAX_DURATION_S = 24 * 3600


def main_comparison(
    p_dirs: list[Path], c_dirs: list[Path], inbox_of_qid: dict[str, str]
) -> dict[str, Any]:
    """主（P-rrf の V2 3 回 対 C* 3 回）：差・2 段の bootstrap の区間・解析的な区間・多数決の McNemar・判定（元の規則・種）．"""
    p_v2 = [e3.derived_dir(d, "V2") for d in p_dirs]
    main = rv.evaluate({"P": p_v2, "C": c_dirs}, inbox_of_qid)
    _, y, _ = rv.build_matrices({"P": p_v2, "C": c_dirs})
    majority = e3.majority_mcnemar(y["P"], y["C"])
    return {
        "delta": main["delta"],
        "main": main,
        "majority_mcnemar": majority,
        "decision": e3.decide(main, majority),
    }


def g_new() -> dict[str, Any]:
    """G-NEW：進捗の行数 ＝ 一意の入力の数（写し 0），判定の失敗 0・取り出せない率，版と digest，24 時間以内．"""
    runs: dict[str, Any] = {}
    ok = True
    for name in [*P_SPECS, *C_SPECS]:
        run_dir = OUT_DIR / name
        rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
        items = {(r["qid"], str(r["final_answer"])) for r in rows if "final_answer" in r}
        if name in P_SPECS:
            for r in rows:
                for c in (r.get("owner_answer") or {}).get("candidates") or []:
                    items.add((r["qid"], str(c.get("answer", ""))))
        prog = read_progress_rows(jae.progress(name))
        shas = [r.prompt_sha256 for r in prog.values()]
        judgements = [
            json.loads(line)
            for line in (run_dir / "judgements.jsonl").read_text("utf-8").splitlines()
        ]
        unparsed = sum(j["correct"] is None for j in judgements)
        passed = bool(
            len(prog) == len(items)
            and len(set(shas)) == len(shas)
            and unparsed / len(judgements) <= MAX_UNPARSED_RATE
        )
        ok &= passed
        runs[name] = {
            "n_progress_rows": len(prog),
            "n_unique_inputs": len(items),
            "n_duplicate_sha": len(shas) - len(set(shas)),
            "n_judgements": len(judgements),
            "n_unparsed": unparsed,
            "unparsed_rate": unparsed / len(judgements),
            "passed": passed,
        }
    start = int((OUT_DIR / "start_epoch.txt").read_text().strip())
    end = int((OUT_DIR / "end_epoch.txt").read_text().strip())
    env_s, env_e = (
        jae.parse_env_start(OUT_DIR / "env_start.txt"),
        jae.parse_env_start(OUT_DIR / "env_end.txt"),
    )
    same = (env_s.ollama_version, env_s.model_digest) == (env_e.ollama_version, env_e.model_digest)
    single = "/" not in (env_s.ollama_version or "/") + (env_s.model_digest or "/")
    return {
        "runs": runs,
        "total_progress_rows": sum(r["n_progress_rows"] for r in runs.values()),
        "duration_s": end - start,
        "within_24h": end - start <= MAX_DURATION_S,
        "env_start": env_s.__dict__,
        "env_end": env_e.__dict__,
        "env_same_across_hosts_and_start_end": bool(same and single),
        "passed": bool(ok and end - start <= MAX_DURATION_S and same and single),
    }


def old_vs_new_labels() -> dict[str, Any]:
    """元の H3 の採点（12-20）と新しい採点で，同じ入力（SHA-256）の正誤の食い違い（記述）．腕ごと．"""
    out: dict[str, Any] = {}
    for new_name, old_name in {**P_SPECS, **C_SPECS}.items():
        old = {
            r.prompt_sha256: r.correct is True
            for r in read_progress_rows(jae.progress(old_name)).values()
        }
        new = {
            r.prompt_sha256: r.correct is True
            for r in read_progress_rows(jae.progress(new_name)).values()
        }
        shared = old.keys() & new.keys()
        b = sum(old[s] and not new[s] for s in shared)
        c = sum(new[s] and not old[s] for s in shared)
        out[new_name] = {
            "n_pairs": len(shared),
            "old_only_correct": b,
            "new_only_correct": c,
            "disagreement_rate": (b + c) / len(shared),
            "direction_new_minus_old": (c - b) / len(shared),
        }
    return out


def main() -> int:
    """元の再現・新しい採点での主の比較・G-NEW・G-JC を計算して書く．判定が変われば exit code 2．"""
    gold = read_gold(dataset_paths(Path("artifacts"), "enronqa"))
    inbox_of_qid = {q: g["inbox"] for q, g in gold.items()}
    original = main_comparison(e3.P_RUNS["rrf"], e3.C_STAR_RUNS, inbox_of_qid)

    # 新しい採点：実行の置き場所を差し替えて derive（V2 の選択は元と同じ特徴量．正誤だけ新しい候補の判定）
    p_dirs = [OUT_DIR / n for n in P_SPECS]
    c_dirs = [OUT_DIR / n for n in C_SPECS]
    e3.DERIVED = OUT_DIR / "derived"
    e3.P_RUNS = {"rrf": p_dirs}
    derived_counts = e3.derive()
    new = main_comparison(p_dirs, c_dirs, inbox_of_qid)

    arms = [
        build_arm(n, jae.progress(n), [], jae.parse_env_start(OUT_DIR / "env_start.txt"))
        for n in [*P_SPECS, *C_SPECS]
    ]
    psi0 = estimate_psi0(arms)
    gate = gate_jc(arms, psi0["psi0"])
    verdict_old = original["decision"]["non_inferiority"]["verdict"]
    verdict_new = new["decision"]["non_inferiority"]["verdict"]
    doc = {
        "original_recomputed": original,
        "original_reference": json.loads(
            Path("results/d0010_e3_fair_central/verdict.json").read_text("utf-8")
        ),
        "new": new,
        "verdict_original": verdict_old,
        "verdict_new": verdict_new,
        "decision_changed": bool(original["decision"] != new["decision"]),
        "G_NEW": g_new(),
        "psi0": psi0,
        "G_JC_new_arms": gate,
        "old_vs_new_same_input": old_vs_new_labels(),
        "derived_counts": derived_counts,
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(doc, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(
        json.dumps(
            {k: doc[k] for k in ("verdict_original", "verdict_new", "decision_changed")},
            ensure_ascii=False,
        )
    )
    return 2 if doc["decision_changed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
