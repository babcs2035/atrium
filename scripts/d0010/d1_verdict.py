"""d0010 D1（Iteration 61・62・63）：デバイスの数 N ∈ {30, 15}（Iteration 62 は {30, 60}．`--other 60`．Iteration 63 は {30, 150}．`--other 150`）の測定（R30・P30・P1 × 3 ラウンド）のゲート・数値・差・処理量の判定の言葉を出す（記述．構成の採否は無い）．

使い方（リポジトリの直下．実機の後に）:
    uv run python scripts/d0010/d1_verdict.py [--other {15,60,150}] [--out-dir results/d0010_d1_scale]
        --other 60（Iteration 62）は 30 と 60 の比較で，出力は results/d0010_d1_scale60/・実行名は d0010_d1e_n{30,60}_…・オフラインの選択は d0010_d1_offline60/．
        --other 150（Iteration 63）は出力が results/d0010_d1_scale150/・実行名が d0010_d1f_n{30,150}_…・オフラインの選択が d0010_d1_offline150/・種 63．
        60・150 台の追加のゲート：G-DELEG（CPU のデバイスの回答の委託先が同じスロットの番号の GPU のノード）・G-MEM（MemAvailable の最小）・G-PORT/G-DEPLOY（deploy_check.txt）．
        取得・要求数・処理量・待ち時間・負荷・ゲートを verdict.json・d1_summary.json・per_run.json・analysis_report.md に書く．
    uv run python scripts/d0010/d1_verdict.py derive
        P30 の r1（と，一致が下回るときの r2・r3）の V2・R3′ の派生の実行を results/d0010_d1_scale/acc/derived/ へ書く（ce・検証・採点の後．d1_post.sh）．
    uv run python scripts/d0010/d1_verdict.py accuracy [--out-dir ...]
        派生の実行から V2・R3′ の N ごとの正答率と対応のある差（15 − 30）の 95% 区間・McNemar を acc_summary.json へ書き，analysis_report.md に足す．
入力は results/d0010_d1_n{30,15}_{r30,p30,p1}_r{1,2,3}[x]/（results.jsonl・load/・access/・runner_*.txt）．`x` は流し直した実行．
統計量は既存の実装を使う：処理量・負荷・G-REQ は d3_verdict.analyze_run（f2_verdict の 15 列の読み込みと R の要求の見込みに差し替えて呼ぶ），
McNemar は atrium.analysis.mcnemar_exact，対応のあるブートストラップは atrium.verdict.paired_bootstrap_ci（10,000 回・種は verdict の既定），
問ごとの差の中央値の区間は f2_verdict.bootstrap_median_ci（種 61）．
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d3_verdict as d3  # noqa: E402  (ホストごとの負荷・G-REQ の部品)
import f2_verdict as f2  # noqa: E402  (15 列の読み込み・R の要求の見込み・差の中央値の区間)
from atrium.analysis import mcnemar_exact  # noqa: E402
from atrium.verdict import paired_bootstrap_ci  # noqa: E402

# d3 の analyze_run は 13 列の CSV と P・C の要求の見込みしか知らないので，F2 の同名の関数に差し替える（F2 の verdict と同じ使い方）
d3.read_series = f2.read_series  # type: ignore[assignment]
d3.expected_counts = f2.expected_counts  # type: ignore[assignment]
# 事前登録の G-SAMP は「各実行の区間の 95% 以上の秒を覆う」（D3・F2 の 0.99 より緩い）
d3.SAMP_COVERAGE_MIN = 0.95

RESULTS = Path("results")
OUT_DEFAULT = RESULTS / "d0010_d1_scale"
PREFIX = "d0010_d1_"  # --prefix で差し替えられる（smoke の確かめ用）
OTHER = 15  # 30 台と比べる台数（--other．60 は Iteration 62）
NS = (30, OTHER)
CELLS = {"r30": ("r", 30), "p30": ("p", 30), "p1": ("p", 1)}
ROUNDS = (1, 2, 3)
BOOTSTRAP_SEED = 61  # --other 60 は 62，150 は 63
BOOTSTRAP_SAMPLES = 10_000
Q_BAND = (0.95, 1.05)
G_AGREE_MIN = 0.999
G_OFF_MIN = 0.99
F2_R_PREFIX = "d0010_f2_plain_r30_r"  # --other 60 は Iteration 61 の 30 台の R30（d0010_d1_n30_r30_r），150 は Iteration 62 の（d0010_d1e_n30_r30_r）
SCALE_DIR_N30 = RESULTS / "d0010_d1_scale"  # 30 台の配置は Iteration 61 の commit 済みのものを使う
MEM_MIN_MIB = 512  # G-MEM：MemAvailable がこれを下回ったら無効
OFFLINE_DIR = (
    RESULTS / "d0010_d1_offline"
)  # d1_offline_h4.py の出力（H4 のオフラインの選択．実機の後に流す）
IDLE_HOST_CPU_MAX = 0.3
ACC_DIR = "acc"
ADVERT_TOP_M = 3
N_INBOXES = 150
TIE_TOL = 1e-5
REQUESTER = d3.REQUESTER
ALL_EXPERTS = [f"192.168.{s}.10{n}" for s in (13, 14, 15) for n in range(10)]


def select_other(other: int) -> None:
    """30 台と比べる台数を決め，台数・実行名・出力先・種を差し替える（既定は 15．60 は Iteration 62，150 は Iteration 63）．"""
    global OTHER, NS, OUT_DEFAULT, PREFIX, OFFLINE_DIR, BOOTSTRAP_SEED, F2_R_PREFIX
    OTHER = other
    NS = (30, other)
    if other == 60:
        OUT_DEFAULT = RESULTS / "d0010_d1_scale60"
        PREFIX = "d0010_d1e_"
        OFFLINE_DIR = RESULTS / "d0010_d1_offline60"
        BOOTSTRAP_SEED = 62
        F2_R_PREFIX = "d0010_d1_n30_r30_r"
    if other == 150:
        OUT_DEFAULT = RESULTS / "d0010_d1_scale150"
        PREFIX = "d0010_d1f_"
        OFFLINE_DIR = RESULTS / "d0010_d1_offline150"
        BOOTSTRAP_SEED = 63
        F2_R_PREFIX = "d0010_d1e_n30_r30_r"


def read_rows(run_dir: Path) -> list[dict[str, Any]]:
    """results.jsonl の全行（失敗した行を含む）．"""
    return [json.loads(line) for line in (run_dir / "results.jsonl").open(encoding="utf-8")]


def last_by_qid(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """qid ごとに最後の行（G-QID．重複した行は最後を採る）．"""
    return {r["qid"]: r for r in rows}


def candidates_of(row: dict[str, Any]) -> list[str]:
    """問の候補の受信箱（P は owner_answer.candidate_sources，R は selected_sources）．"""
    owner = row.get("owner_answer")
    if owner and owner.get("candidate_sources") is not None:
        return [str(s) for s in owner["candidate_sources"]]
    return [str(s) for s in row.get("selected_sources") or []]


def is_valid(run_dir: Path) -> bool:
    """実行が有効か（完走・失敗率 <= 1%・熱で止めていない）．"""
    if not (run_dir / "results.jsonl").exists() or (run_dir / "hot_abort.txt").exists():
        return False
    if not (run_dir / "run_meta.json").exists() or not (run_dir / "load" / "markers.json").exists():
        return False
    rows = read_rows(run_dir)
    failed = sum(r.get("error") is not None for r in rows)
    return bool(rows) and failed / len(rows) <= d3.FAIL_RATE_MAX


def pick_run(n: int, cell: str, rnd: int) -> Path | None:
    """（N，セル，ラウンド）の有効な実行（元の実行が無効なら流し直し `x`）．どちらも無ければ None．"""
    base = RESULTS / f"{PREFIX}n{n}_{cell}_r{rnd}"
    for d in (base, base.with_name(base.name + "x")):
        if is_valid(d):
            return d
    return None


def active_hosts(n: int) -> list[str]:
    """N のときに専門家のノードが動くホスト（質問者を先頭に足す）．60・150 台も同じ 30 ホスト．15 台は commit 済みの配置から読む．"""
    if n in (30, 60, 150):
        return [REQUESTER, *ALL_EXPERTS]
    placement = json.loads((OUT_DEFAULT / f"placement_n{n}.json").read_text(encoding="utf-8"))
    return [REQUESTER, *sorted({node["host"] for node in placement["nodes"]})]


def idle_host_cpu(run_dir: Path, hosts: list[str]) -> dict[str, float | None]:
    """外した台の実行中の平均の使用コア数（止めた 15 台が空いていることの確かめ）．"""
    rows = read_rows(run_dir)
    t0 = min(r["t_start"] for r in rows)
    t1 = max(r["t_end"] for r in rows)
    return {
        h: d3.cpu_cores(f2.read_series(run_dir / "load" / f"{h}.csv"), t0, t1)
        for h in hosts
        if (run_dir / "load" / f"{h}.csv").exists()
    }


def runner_summary(run_dir: Path) -> dict[str, Any]:
    """実行の前の runner の確かめ（G-RUNNER．動いて止めた台の数・止めた後の runner の数・前後の load）．"""
    out: dict[str, Any] = {}
    for tag in ("runner_pre", "runner_idle"):
        path = run_dir / f"{tag}.txt"
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if "load_before" in ln]
        out[tag] = {
            "n_hosts": len(lines),
            "n_killed": sum("killed=1" in ln for ln in lines),
            "n_runner_after": sum(
                1 for ln in lines if "runner_after=" in ln and "runner_after=0" not in ln
            ),
            "lines_killed": [ln for ln in lines if "killed=1" in ln],
        }
    return out


def per_run_numbers(run_dir: Path, cell: str, n: int) -> dict[str, Any]:
    """1 実行の処理量・待ち時間・要求数・負荷・ゲート（d3_verdict.analyze_run）と，持ち主の特定の値．"""
    kind, par = CELLS[cell]
    result = d3.analyze_run(run_dir, kind, par, active_hosts(n))
    rows = last_by_qid(read_rows(run_dir))
    ok = [r for r in rows.values() if r.get("error") is None]
    n_ok = max(len(ok), 1)
    totals = result["metrics"]["request_totals"]
    node_requests = sum(totals.get(p, 0) for p in d3.NODE_PATHS)
    metrics = {
        **result["metrics"],
        "hit3_label": float(np.mean([r["bank"] in candidates_of(r) for r in ok])),
        # 1 段目で probe が届いた受信箱の数の平均（150 なら全受信箱．届いた持ち主の割合は hit@3 以上になる．届いた受信箱の名前は記録に無い）
        "probe_shards_mean": statistics.fmean(int(r.get("probe_shards") or 0) for r in ok),
        "probe_covers_all_inboxes": float(
            np.mean([int(r.get("probe_shards") or 0) >= N_INBOXES for r in ok])
        ),
        "probe_recipients_mean": statistics.fmean(int(r.get("probe_recipients") or 0) for r in ok),
        "query_recipients_mean": statistics.fmean(int(r.get("query_recipients") or 0) for r in ok),
        "n_shards_queried_mean": statistics.fmean(int(r.get("n_shards_queried") or 0) for r in ok),
        "node_requests_per_question": node_requests / n_ok,
    }
    out: dict[str, Any] = {
        "run": run_dir.name,
        "metrics": metrics,
        "gates": result["gates"],
        "per_host": result["per_host"],
        "runner": runner_summary(run_dir),
    }
    if n == 15:
        idle = [h for h in ALL_EXPERTS if h not in active_hosts(n)]
        cpu = idle_host_cpu(run_dir, idle)
        out["idle_hosts_cpu_cores"] = {
            "max": max((v for v in cpu.values() if v is not None), default=None),
            "n_hosts": len(cpu),
        }
    return out


def q_word(qs: list[float]) -> str:
    """F2 と同じ言葉：3 ラウンドとも q > 1.05 なら「上がる」，< 0.95 なら「下がる」，[0.95, 1.05] なら「差を出さない」，それ以外は「決まらない」．"""
    if len(qs) < len(ROUNDS):
        return "決まらない（有効な組が揃わない）"
    if all(q > Q_BAND[1] for q in qs):
        return "上がる"
    if all(q < Q_BAND[0] for q in qs):
        return "下がる"
    if all(Q_BAND[0] <= q <= Q_BAND[1] for q in qs):
        return "差を出さない"
    return "決まらない"


def agreement(a: dict[str, dict[str, Any]], b: dict[str, dict[str, Any]]) -> float:
    """共通の問のうち候補の受信箱の集合が同じ問の割合．"""
    common = sorted(set(a) & set(b))
    same = sum(set(candidates_of(a[q])) == set(candidates_of(b[q])) for q in common)
    return same / max(len(common), 1)


def offline_agreement(run_dir: Path) -> dict[str, Any]:
    """G-OFF：N（15 または 60）台の R30 の候補が，build-summary と同じ関数で H4 に当てたオフラインの選択と一致する割合（同点の入れ替えは一致）．"""
    sel = json.loads((OFFLINE_DIR / f"selection_n{OTHER}_D24.json").read_text(encoding="utf-8"))
    fused_npz = OFFLINE_DIR / f"fused_n{OTHER}_D24.npz"
    fused = np.load(fused_npz) if fused_npz.exists() else None
    index = {q: i for i, q in enumerate(fused["qids"].tolist())} if fused is not None else {}
    names = fused["names"].tolist() if fused is not None else []
    rows = last_by_qid(read_rows(run_dir))
    compared = same = same_set = 0
    for qid, row in rows.items():
        if row.get("error") is not None or qid not in sel:
            continue
        compared += 1
        got = set(candidates_of(row))
        if got == set(sel[qid]):
            same += 1
            same_set += 1
        elif fused is not None and qid in index:
            scores = fused["fused"][index[qid]]
            by_name = dict(zip(names, scores.tolist(), strict=True))
            top = sorted(scores.tolist(), reverse=True)[:ADVERT_TOP_M]
            if np.allclose(sorted((by_name[s] for s in got), reverse=True), top, atol=TIE_TOL):
                same += 1
    return {
        "compared": compared,
        "same_set": same_set / max(compared, 1),
        "same_with_ties": same / max(compared, 1),
        "tie_aware": fused is not None,
    }


def paired_hit(
    rows30: dict[int, dict[str, dict[str, Any]]], rows15: dict[int, dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    """R30 の hit@3 の（OTHER − 30）の差（変数名の 15 は比べる相手の台数 OTHER．キーは hit3_n{OTHER}・diff_{OTHER}_minus_30）：r1 の McNemar と，3 ラウンドの平均の問ごとの差のブートストラップ（対応のある）．"""
    common = sorted(set.intersection(*(set(r) for r in (*rows30.values(), *rows15.values()))))
    y30 = np.array(
        [
            [float(rows30[k][q]["bank"] in candidates_of(rows30[k][q])) for q in common]
            for k in sorted(rows30)
        ]
    )
    y15 = np.array(
        [
            [float(rows15[k][q]["bank"] in candidates_of(rows15[k][q])) for q in common]
            for k in sorted(rows15)
        ]
    )
    diff = y15.mean(axis=0) - y30.mean(axis=0)
    lo, hi = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES)
    first = sorted(rows30)[0]
    a, b = y15[0].astype(bool), y30[0].astype(bool)
    only15, only30 = int((a & ~b).sum()), int((~a & b).sum())
    return {
        "n_questions": len(common),
        "hit3_n30": float(y30.mean()),
        f"hit3_n{OTHER}": float(y15.mean()),
        f"diff_{OTHER}_minus_30": float(diff.mean()),
        "ci95": [lo, hi],
        "mcnemar_first_round": {
            "round": first,
            f"only_n{OTHER}": only15,
            "only_n30": only30,
            "p": mcnemar_exact(only15, only30),
        },
        "ci_contains_zero": lo <= 0.0 <= hi,
    }


def latency_pairs(
    p1: dict[int, dict[str, dict[str, Any]]], p15: dict[int, dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    """P1 の同じ問の e2e の差（OTHER − 30）の中央値と 95% 区間（ラウンドを層に，問を単位にブートストラップ）．"""
    diffs: dict[int, list[float]] = {}
    for k in sorted(set(p1) & set(p15)):
        common = sorted(set(p1[k]) & set(p15[k]))
        diffs[k] = [
            p15[k][q]["timings"]["e2e_s"] - p1[k][q]["timings"]["e2e_s"]
            for q in common
            if p1[k][q].get("error") is None and p15[k][q].get("error") is None
        ]
    return f2.bootstrap_median_ci(diffs, seed=BOOTSTRAP_SEED, n=BOOTSTRAP_SAMPLES) if diffs else {}


def host_series_memory(run_dir: Path, host: str) -> list[float]:
    """load/<host>.mem.csv の MemAvailable（MiB）の時系列（無ければ空）．"""
    path = run_dir / "load" / f"{host}.mem.csv"
    if not path.exists():
        return []
    values: list[float] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split(",")
        if len(parts) == 2:
            try:
                values.append(int(parts[1]) / 1024)
            except ValueError:
                continue
    return values


def delegation_check(run_dir: Path, placement_path: Path) -> dict[str, Any]:
    """G-DELEG：CPU のデバイスの回答の委託先が，delegate_of の GPU のホストの同じスロットの番号のノード（node_id は j ＝ 0 なら host，以降は host#j）か．

    CPU のデバイス（delegate_of に載るホストの node_id）の回答で delegated_to が期待と違う行を外れとして数える．GPU のデバイスは自分で答える（delegated_to が無い）．
    """
    placement = json.loads(placement_path.read_text(encoding="utf-8"))
    delegate_of: dict[str, str] = placement["delegate_of"]
    checked = bad = gpu_checked = gpu_bad = 0
    for row in last_by_qid(read_rows(run_dir)).values():
        for answer in row.get("node_answers") or []:
            node_id = str(answer["node_id"])
            host, _, slot = node_id.partition("#")
            if host in delegate_of:
                expected = delegate_of[host] + (f"#{slot}" if slot else "")
                checked += 1
                bad += answer.get("delegated_to") != expected
            else:
                gpu_checked += 1
                gpu_bad += answer.get("delegated_to") is not None
    return {
        "cpu_answers_checked": checked,
        "cpu_answers_wrong_target": bad,
        "gpu_answers_checked": gpu_checked,
        "gpu_answers_delegated": gpu_bad,
        "pass": checked > 0 and bad == 0 and gpu_bad == 0,
    }


def multiplexed_gates(
    runs: dict[str, dict[str, Any]],
    rr: Any,
) -> dict[str, Any]:
    """60・150 台（1 台に複数のノードのプロセス）の追加のゲート：G-DELEG（P30 の r1）・G-MEM（60 台の全実行の MemAvailable の最小）・G-PORT/G-DEPLOY（deploy_check.txt）．"""
    out: dict[str, Any] = {}
    d = pick_run(OTHER, "p30", 1)
    if d is not None:
        out["G-DELEG"] = delegation_check(d, OUT_DEFAULT / f"placement_n{OTHER}.json")
    mem: dict[str, Any] = {}
    for key, v in runs.items():
        if not key.startswith(f"n{OTHER}_"):
            continue
        run_dir = RESULTS / v["dir"]
        mins = {h: min(series) for h in ALL_EXPERTS if (series := host_series_memory(run_dir, h))}
        mem[key] = {
            "min_mem_available_mib": min(mins.values(), default=None),
            "argmin_host": min(mins, key=lambda h: mins[h], default=None),
            "n_hosts_with_record": len(mins),
        }
    out["G-MEM"] = {
        "runs": mem,
        "pass": bool(mem)
        and all(
            m["min_mem_available_mib"] is not None and m["min_mem_available_mib"] >= MEM_MIN_MIB
            for m in mem.values()
        ),
    }
    deploy: dict[str, Any] = {}
    for key, v in runs.items():
        check = RESULTS / v["dir"] / "deploy_check.txt"
        if check.exists():
            text = check.read_text(encoding="utf-8")
            deploy[key] = {
                "fail_lines": text.count("FAIL"),
                "hosts_all_healthz_200": sum(
                    1
                    for ln in text.splitlines()
                    if ln.startswith("host=")
                    and "healthz=" in ln
                    and " 000" not in ln
                    and all(c == "200" for c in ln.split("healthz=")[1].split())
                ),
            }
    out["G-PORT-DEPLOY"] = {
        "runs": deploy,
        "pass": bool(deploy) and all(x["fail_lines"] == 0 for x in deploy.values()),
    }
    return out


def build(out_dir: Path) -> dict[str, Any]:
    """全実行を集計してゲート・数値・差を作る．"""
    runs: dict[str, dict[str, Any]] = {}
    rows_of: dict[tuple[int, str, int], dict[str, dict[str, Any]]] = {}
    for n in NS:
        for cell in CELLS:
            for rnd in ROUNDS:
                d = pick_run(n, cell, rnd)
                if d is None:
                    continue
                runs[f"n{n}_{cell}_r{rnd}"] = per_run_numbers(d, cell, n)
                runs[f"n{n}_{cell}_r{rnd}"]["dir"] = d.name
                rows_of[(n, cell, rnd)] = last_by_qid(read_rows(d))

    def rr(n: int, cell: str) -> dict[int, dict[str, dict[str, Any]]]:
        return {k: rows_of[(n, cell, k)] for k in ROUNDS if (n, cell, k) in rows_of}

    gates: dict[str, Any] = {}
    # G-REG：30 台の R30 の r1 の候補が F2 の R（H4）の候補と一致
    f2_r1 = RESULTS / f"{F2_R_PREFIX}1"
    if (30, "r30", 1) in rows_of and (f2_r1 / "results.jsonl").exists():
        a = agreement(rows_of[(30, "r30", 1)], last_by_qid(read_rows(f2_r1)))
        gates["G-REG"] = {"agreement": a, "pass": a >= G_AGREE_MIN}
    # G-OFF：OTHER 台の R30 の r1 の候補がオフラインの選択と一致
    d15 = pick_run(OTHER, "r30", 1)
    if d15 is not None and (OFFLINE_DIR / f"selection_n{OTHER}_D24.json").exists():
        off = offline_agreement(d15)
        gates["G-OFF"] = {**off, "pass": off["same_with_ties"] >= G_OFF_MIN}
    # G0：各 N の R30・P30 の 3 ラウンドの候補の集合の一致（r1 と r2・r3）
    g0: dict[str, Any] = {}
    for n in NS:
        for cell in ("r30", "p30"):
            by_round = rr(n, cell)
            if 1 in by_round:
                vals = {f"r{k}": agreement(by_round[1], by_round[k]) for k in by_round if k != 1}
                g0[f"n{n}_{cell}"] = {
                    "agreement_with_r1": vals,
                    "pass": len(by_round) == len(ROUNDS)
                    and all(v >= G_AGREE_MIN for v in vals.values()),
                }
    gates["G0"] = {"cells": g0, "pass": bool(g0) and all(v["pass"] for v in g0.values())}
    # G-PLACE：各実行の placement.json（deploy が作った配置）が commit 済みの配置と同じ（ノードの URL → 受信箱の集合．60 台は 1 ホストに 2 つ）
    place: dict[str, bool] = {}
    for key, v in runs.items():
        n = int(key[1:].split("_")[0])
        planned_dir = SCALE_DIR_N30 if n == 30 else OUT_DEFAULT
        planned = json.loads((planned_dir / f"placement_n{n}.json").read_text(encoding="utf-8"))
        actual = json.loads((RESULTS / v["dir"] / "placement.json").read_text(encoding="utf-8"))
        place[key] = {nd["url"]: sorted(nd["shard_ids"]) for nd in planned["nodes"]} == {
            nd["url"]: sorted(nd["shard_ids"]) for nd in actual["nodes"]
        }
    gates["G-PLACE"] = {"runs": place, "pass": bool(place) and all(place.values())}
    # G3・G-QID：失敗の割合と qid の重複
    g3 = {k: v["gates"]["G-F"] for k, v in runs.items()}
    gates["G3"] = {"runs": g3, "pass": all(v["ok"] for v in g3.values())}
    dup = {
        k: len(read_rows(RESULTS / v["dir"]))
        - len(rows_of[(int(k[1:].split("_")[0]), k.split("_")[1], int(k.split("_r")[-1]))])
        for k, v in runs.items()
    }
    gates["G-QID"] = {"duplicate_rows": dup, "pass": True}
    gates["G-REQ"] = {k: v["gates"]["G-REQ"]["ok"] for k, v in runs.items()}
    gates["G-SAMP"] = {k: v["gates"]["G-SAMP"]["ok"] for k, v in runs.items()}
    gates["G-RUNNER"] = {
        k: {
            t: {"n_killed": s["n_killed"], "n_runner_after": s["n_runner_after"]}
            for t, s in v["runner"].items()
        }
        for k, v in runs.items()
    }
    if OTHER == 15:
        gates["G-IDLE15"] = {
            k: v["idle_hosts_cpu_cores"] for k, v in runs.items() if "idle_hosts_cpu_cores" in v
        }
    if OTHER in (60, 150):
        gates.update(multiplexed_gates(runs, rr))

    # 1. 持ち主の特定
    identification = {}
    if rr(30, "r30") and rr(OTHER, "r30") and set(rr(30, "r30")) == set(rr(OTHER, "r30")):
        identification["R30"] = paired_hit(rr(30, "r30"), rr(OTHER, "r30"))
    for n in NS:
        identification[f"probe_shards_mean_n{n}"] = {
            k: v["metrics"]["probe_shards_mean"]
            for k, v in runs.items()
            if k.startswith(f"n{n}_r30")
        }
    # 3. 処理量の比 q（同じラウンドの組）
    throughput: dict[str, Any] = {}
    for cell in CELLS:
        qs = [
            runs[f"n{OTHER}_{cell}_r{k}"]["metrics"]["X"] / runs[f"n30_{cell}_r{k}"]["metrics"]["X"]
            for k in ROUNDS
            if f"n{OTHER}_{cell}_r{k}" in runs and f"n30_{cell}_r{k}" in runs
        ]
        throughput[cell] = {"q_by_round": qs, "word": q_word(qs)}
    # 4. 待ち時間（P1 の同じ問の差）
    latency = {f"P1_pair_diff_{OTHER}_minus_30": latency_pairs(rr(30, "p1"), rr(OTHER, "p1"))}
    summary = {
        "gates": gates,
        "identification": identification,
        "throughput": throughput,
        "latency": latency,
        "cells": {
            f"n{n}_{cell}": {
                "X": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["X"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "e2e_p50": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["e2e_s"]["p50"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "e2e_p95": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["e2e_s"]["p95"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "stage_median_s": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["stage_median_s"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "probe_recipients_mean": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["probe_recipients_mean"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "query_recipients_mean": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["query_recipients_mean"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "node_requests_per_question": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["node_requests_per_question"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "I_cpu": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["I"]["cpu"]["I"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
                "I_gpu": [
                    runs[f"n{n}_{cell}_r{k}"]["metrics"]["I"]["gpu"]["I"]
                    for k in ROUNDS
                    if f"n{n}_{cell}_r{k}" in runs
                ],
            }
            for n in NS
            for cell in CELLS
        },
    }
    sens = OFFLINE_DIR / "offline_sensitivity.json"
    if sens.exists():
        summary["offline_sensitivity"] = json.loads(sens.read_text(encoding="utf-8"))
    acc = out_dir / "acc_summary.json"
    if acc.exists():
        summary["accuracy"] = json.loads(acc.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "per_run.json").write_text(
        json.dumps(runs, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    (out_dir / "d1_summary.json").write_text(
        json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    verdict = {
        "gates": {
            k: v.get("pass") if isinstance(v, dict) and "pass" in v else None
            for k, v in gates.items()
        },
        "throughput_words": {c: v["word"] for c, v in throughput.items()},
        "hit3_diff": identification.get("R30"),
        "note": "記述（構成の採否は無い）．処理量の言葉は F2 の規則",
    }
    (out_dir / "verdict.json").write_text(
        json.dumps(verdict, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    (out_dir / "analysis_report.md").write_text(render_report(summary), encoding="utf-8")
    return summary


def render_report(s: dict[str, Any]) -> str:
    """analysis_report.md（数値の表）．解釈は journal に書く．"""
    lines = [f"# d0010 D1: 専門家のデバイスの数 30 と {OTHER} の比較（記述）", ""]
    lines += ["## ゲート", ""]
    for k, v in s["gates"].items():
        lines.append(f"- {k}: {json.dumps(v, ensure_ascii=False, default=str)[:600]}")
    lines += [
        "",
        "## 持ち主の特定（R30）",
        "",
        "```json",
        json.dumps(s["identification"], indent=1, ensure_ascii=False, default=str),
        "```",
        "",
    ]
    lines += [f"## 処理量の比 q = X({OTHER}) ÷ X(30)", ""]
    for c, v in s["throughput"].items():
        lines.append(f"- {c}: q = {[round(x, 3) for x in v['q_by_round']]} → {v['word']}")
    lines += [
        "",
        f"## 待ち時間（P1 の同じ問の e2e の差 {OTHER} − 30）",
        "",
        "```json",
        json.dumps(s["latency"], indent=1, default=str),
        "```",
        "",
    ]
    lines += [
        "## セルごとの値（3 ラウンドの並び）",
        "",
        "```json",
        json.dumps(s["cells"], indent=1, ensure_ascii=False, default=str),
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """引数に応じて集計・派生・正答率の集計を呼ぶ．"""
    global PREFIX
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", nargs="?", default="aggregate", choices=["aggregate", "derive", "accuracy"]
    )
    parser.add_argument("--other", type=int, choices=[15, 60, 150], default=15)
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--prefix", default=None)
    args = parser.parse_args()
    select_other(args.other)
    out_dir = Path(args.out_dir) if args.out_dir else OUT_DEFAULT
    if args.prefix:
        PREFIX = args.prefix
    if args.command == "aggregate":
        s = build(out_dir)
        print(
            json.dumps(
                {
                    "gates": {
                        k: v.get("pass") if isinstance(v, dict) else None
                        for k, v in s["gates"].items()
                    },
                    "throughput": {c: v["word"] for c, v in s["throughput"].items()},
                },
                ensure_ascii=False,
                default=str,
            )
        )
        return 0
    from d1_accuracy import accuracy_main, derive_main  # 正答率の段は ce・採点の後に使う

    return (
        derive_main(out_dir, OTHER, PREFIX)
        if args.command == "derive"
        else accuracy_main(out_dir, OTHER, PREFIX)
    )


if __name__ == "__main__":
    sys.exit(main())
