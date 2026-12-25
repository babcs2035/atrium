"""Iteration 73 手順 E：G-JC（採点の一致のゲート）を，新しい採点の腕・記述の当てはめ・E3 の H3 の主の比較へ当てる（CPU のみ）．

使い方（リポジトリの直下．rj73_judge.sh の採点が済んでから）:
    uv run python scripts/judge_provenance/judge_agreement_eval.py
出力:
    results/rj73_dev_rejudge/judge_agreement.json         ψ0・新しい 4 つの腕・記述の当てはめ（判定に使わない）
    results/d0010_e3_fair_central/judge_agreement.json    E3 の H3 の主の比較（P-rrf の 3 回 対 C* の 3 回）
H3 の主の比較が G-JC を通らなければ exit code 2．実装は src/atrium/judge_agreement.py．
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from atrium.judge_agreement import (
    Arm,
    EnvRecord,
    build_arm,
    estimate_psi0,
    gate_jc,
)

RAW = Path("artifacts/enronqa/judge_raw")
REJUDGE = Path("results/rj73_dev_rejudge")
H3_OUT = Path("results/d0010_e3_fair_central/judge_agreement.json")
SUFFIX = "qwen3_8b.progress.jsonl"
RJ_NAMES = ["rj73_dev_cstar", "rj73_dev_p_rrf", "rj73_dev_pool", "rj73_dev_v2oof"]
# rt_post.sh が p2p_rt_dev_p_rrf の採点に渡した進捗
RT_SHARE = [
    "e3rj_p_rrf_r1",
    "d0010_e3_h3_p_rrf_r2",
    "d0010_e3_h3_p_rrf_r3",
    "p2p_sd_h3_p_r1",
    "p2p_sd_h3_p_r2",
    "p2p_sd_h3_p_r3",
    "d0009_b3s_dev",
]
# e3_post.sh judge-h3 が採点した順（P の r1 の複製 → P の新しい回 → C*）．各回の share はこの順で先に済んだ進捗 ＋ 既存の e3rj_* の補助の進捗
H3_ORDER = [
    "e3rj_p_rrf_r1",
    "e3rj_p_bm25_r1",
    "d0010_e3_h3_p_rrf_r2",
    "d0010_e3_h3_p_rrf_r3",
    "d0010_e3_h3_p_bm25_r2",
    "d0010_e3_h3_p_bm25_r3",
    "d0010_e3_h3_cstar_r1",
    "d0010_e3_h3_cstar_r2",
    "d0010_e3_h3_cstar_r3",
]
H3_P_ARMS = ["e3rj_p_rrf_r1", "d0010_e3_h3_p_rrf_r2", "d0010_e3_h3_p_rrf_r3"]
H3_C_ARMS = ["d0010_e3_h3_cstar_r1", "d0010_e3_h3_cstar_r2", "d0010_e3_h3_cstar_r3"]
H3_AUX = ["e3rj_p_rrf_r1_200", "e3rj_smoke_dev_r3"]


def progress(name: str) -> Path:
    """進捗のファイルの場所．"""
    return RAW / f"{name}.{SUFFIX}"


def parse_env_start(path: Path) -> EnvRecord:
    """env_start.txt（台ごとの ollama --version と ollama list）から，全台で同じ版・qwen3:8b の ID（digest の先頭 12 桁）を取り出す．台で違えば不一致を記す．"""
    versions: set[str] = set()
    digests: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"ollama version is (\S+)", line)
        if m:
            versions.add(m.group(1))
        m = re.match(r"qwen3:8b\s+([0-9a-f]{12})\s", line)
        if m:
            digests.add(m.group(1))
    return EnvRecord(
        "rj73_judge.sh（2026-12-25．wafl500〜509）",
        "/".join(sorted(versions)),
        "/".join(sorted(digests)),
    )


def main() -> int:
    """G-JC を当てはめて 2 つの judge_agreement.json を書く．H3 の主が通らなければ 2．"""
    env_new = parse_env_start(REJUDGE / "env_start.txt")
    env_end = parse_env_start(REJUDGE / "env_end.txt")
    rj_arms: list[Arm] = [build_arm(n, progress(n), [], env_new) for n in RJ_NAMES]
    psi0 = estimate_psi0(rj_arms)
    gate_new = gate_jc(rj_arms, psi0["psi0"])

    # 記述の当てはめ（判定に使わない）
    env_old_gpu4 = EnvRecord("d0009 b3s_score_all.sh（2026-11-08．gpu4 の container）")
    env_dec20 = EnvRecord("e3_post.sh judge-dev（2026-12-20．wafl500〜509）")
    env_dec24 = EnvRecord("rt_post.sh judge（2026-12-24．wafl500〜509）")
    old_b3s = build_arm("d0009_b3s_dev", progress("d0009_b3s_dev"), [], env_old_gpu4)
    rb = build_arm("d0010_e3_dev_rb", progress("d0010_e3_dev_rb"), [], env_dec20)
    rj_cstar = next(a for a in rj_arms if a.name == "rj73_dev_cstar")
    rj_prrf = next(a for a in rj_arms if a.name == "rj73_dev_p_rrf")
    rt = build_arm(
        "p2p_rt_dev_p_rrf（12-24 の新規の行）",
        progress("p2p_rt_dev_p_rrf"),
        [progress(n) for n in RT_SHARE],
        env_dec24,
    )
    descriptive = {
        "d0009_b3s_dev 対 d0010_e3_dev_rb（見込み：不通過）": gate_jc([old_b3s, rb], psi0["psi0"]),
        "d0010_e3_dev_rb 対 rj73_dev_cstar（見込み：通過）": gate_jc([rb, rj_cstar], psi0["psi0"]),
        "p2p_rt_dev_p_rrf の 12-24 の新規の行 対 rj73_dev_p_rrf（見込み：通過）": gate_jc(
            [rt, rj_prrf], psi0["psi0"]
        ),
    }
    out_new: dict[str, Any] = {
        "psi0": psi0,
        "env_start": env_new.__dict__,
        "env_end": env_end.__dict__,
        "env_same_start_end": bool(
            env_new.ollama_version == env_end.ollama_version
            and env_new.model_digest == env_end.model_digest
        ),
        "new_arms_gate": gate_new,
        "descriptive_applications": descriptive,
    }
    (REJUDGE / "judge_agreement.json").write_text(
        json.dumps(out_new, indent=1, ensure_ascii=False), encoding="utf-8"
    )

    # E3 の H3 の主の比較：e3_post.sh judge-h3 の 1 つの段（版・digest は記録が無い）
    env_h3 = EnvRecord("e3_post.sh judge-h3（2026-12-20．wafl500〜509．post_judge_h3.log）")
    arms: dict[str, Arm] = {}
    for i, name in enumerate(H3_ORDER):
        share = [progress(n) for n in H3_ORDER[:i] + H3_AUX]
        arms[name] = build_arm(name, progress(name), share, env_h3)
    main_arms = [arms[n] for n in H3_P_ARMS + H3_C_ARMS]
    h3_gate = gate_jc(main_arms, psi0["psi0"])
    # 腕の組のうち P 対 C* だけを主の比較の判定に使う（P どうし・C* どうしは併記）
    cross = [
        p for p in h3_gate["pairs"] if (p["arms"][0] in H3_P_ARMS) != (p["arms"][1] in H3_P_ARMS)
    ]
    h3_doc = {
        "comparison": "E3 の H3 の主の比較（P-rrf の 3 回 対 C* の 3 回）",
        "share_reconstruction": "各回の share は e3_post.sh judge-h3 の順で先に済んだ進捗 ＋ 補助の進捗（再構成．実行時の引数は保存されていない）",
        "gate": h3_gate,
        "cross_pairs_P_vs_Cstar_passed": bool(all(p["passed"] for p in cross)),
        "n_cross_pairs": len(cross),
        "all_pairs_passed": h3_gate["passed"],
    }
    H3_OUT.write_text(json.dumps(h3_doc, indent=1, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {"new": out_new["psi0"], "h3": {k: v for k, v in h3_doc.items() if k != "gate"}},
            indent=1,
            ensure_ascii=False,
        )
    )
    return 0 if h3_doc["cross_pairs_P_vs_Cstar_passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
