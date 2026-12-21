"""d0010 F2（Iteration 57）：通信の暗号化（experiment.transport: plain | tls）の費用の測定のゲート・数値・判定（H-F2a〜d）・予測 F1〜F6 の照合を出す．

使い方（リポジトリの直下．sanitize_results.py を通した後に）:
    uv run python scripts/d0010/f2_verdict.py --out-dir results/d0010_f2_tls [--prefix d0010_f2_] [--rounds 1 2 3]
    事後の感度（事前登録の判定ではない）: --ignore-gates G-CNET --out-dir results/d0010_f2_tls/verdict_revised
入力は results/<prefix>{plain,tls}_{p1,p30,r30,c30}_r<k>[x]/（results.jsonl・load/<host>.csv・load/<host>.containers.csv・load/markers.json・access/<host>.tsv・gmode.txt）．
`x` は流し直した実行．出力は <out-dir>/{verdict.json,f2_summary.json,per_run.json,analysis_report.md}．定義は journal.md の Iteration 57 の「定義」「成功条件」のとおり．
ゲートごとに無効にする量を分ける（G-F・G-SAME・G-MODE：全て／G-SAMP・G-REQ：CPU と通信量／G-CNET：通信量だけ／G-LITTLE：処理量と回答時間）．
D3 の d3_verdict.py の関数（窓・CPU・百分位・G-SAME の比較）を再利用する．ホストの時計のずれは補正しない．
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from d3_verdict import (  # noqa: E402  (d3_verdict の定義を使う)
    FAIL_RATE_MAX,
    LITTLE_TOLERANCE,
    REQ_TOLERANCE,
    REQUESTER,
    SAME_C_MIN,
    SAME_P_MIN,
    SAMP_COVERAGE_MIN,
    SAMP_GAP_MAX_S,
    HostSeries,
    cpu_cores,
    net_bytes_rate,
    percentile,
    read_access,
    same_work_c,
    same_work_p,
    sampling_quality,
)

TRANSPORTS = ("plain", "tls")
CELLS = ("p1", "p30", "r30", "c30")
SAME_R_MIN = 0.999
QUANTITIES = ("X", "cpu", "net")
# ゲート → 無効にする量（journal の成功条件）
GATE_SCOPE: dict[str, tuple[str, ...]] = {
    "G-F": QUANTITIES,
    "G-SAME": QUANTITIES,
    "G-MODE": QUANTITIES,
    "G-SAMP": ("cpu", "net"),
    "G-REQ": ("cpu", "net"),
    "G-CNET": ("net",),
    "G-LITTLE": ("X",),
}
CNET_REL = 0.02
CNET_ABS_BYTES = 1_000_000
Q_BAND = (0.95, 1.05)
LATENCY_FRACTION = 0.05
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 57
RANGE_NOISY = 0.10
NODE_CONTAINER = "atrium-node-1"
OLLAMA_CONTAINER = "atrium-ollama-1"
REQUESTER_CONTAINER_PREFIX = "atrium-run-"
SERIES_COLUMNS = (13, 15)  # 15 列は d0010 F2 で足した tcp_active_opens・tcp_passive_opens つき


@dataclass
class F2Series(HostSeries):
    """HostSeries に，接続を開いた回数の累計（ActiveOpens・PassiveOpens）を足したもの．"""

    active_opens: list[int | None] = field(default_factory=list)
    passive_opens: list[int | None] = field(default_factory=list)


def read_series(path: Path) -> F2Series:
    """load_log.sh の CSV を読む（13 列も 15 列も受ける．途中で切れた行は捨てる）．"""
    s = F2Series()
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("# nics="):
                s.nics = line.strip().removeprefix("# nics=")
                continue
            parts = line.strip().split(",")
            if line.startswith("#") or len(parts) not in SERIES_COLUMNS:
                continue
            try:
                ts, busy, total, n_cpu = (
                    float(parts[0]),
                    int(parts[1]),
                    int(parts[2]),
                    int(parts[3]),
                )
                rx, tx = int(parts[5]), int(parts[6])
                opens = (
                    [int(x) if x else None for x in parts[13:15]]
                    if len(parts) == 15
                    else [None, None]
                )
            except ValueError:
                continue
            s.ts.append(ts)
            s.busy.append(busy)
            s.total.append(total)
            s.n_cpu = n_cpu
            s.rx.append(rx)
            s.tx.append(tx)
            gpu = [float(x) if x not in ("", "[N/A]") else None for x in parts[7:11]]
            s.gpu_util.append(gpu[0])
            s.gpu_mem.append(gpu[1])
            s.gpu_power.append(gpu[2])
            s.gpu_temp.append(gpu[3])
            s.slowdown.append(parts[11] == "Active" or parts[12] == "Active")
            s.active_opens.append(opens[0])
            s.passive_opens.append(opens[1])
    return s


# container の標本：(ts, cgroup の usage_usec, eth0 の rx, eth0 の tx, ActiveOpens, PassiveOpens)．最後の 2 つは古い 5 列の記録では 0
ContainerSample = tuple[float, int, int, int, int, int]
CONTAINER_COLUMNS = (5, 7, 9)


def read_containers(path: Path) -> dict[str, list[ContainerSample]]:
    """containers.csv（ts,name,cgroup_usage_usec,eth0_rx,eth0_tx[,tcp_active_opens,tcp_passive_opens]）を container の名前ごとの標本の列にする（欠けた列の行は捨てる）．"""
    out: dict[str, list[ContainerSample]] = defaultdict(list)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split(",")
            if len(parts) not in CONTAINER_COLUMNS or not all(parts[2:]):
                continue
            try:
                nums = [int(x) for x in parts[2:7]] + [0, 0]
                out[parts[1]].append((float(parts[0]), nums[0], nums[1], nums[2], nums[3], nums[4]))
            except ValueError:
                continue
    return dict(out)


def counter_delta(
    samples: list[ContainerSample], start: float, end: float
) -> tuple[float, float, float, float, float] | None:
    """container の累計（usec・rx・tx・ActiveOpens・PassiveOpens）の [start, end] での増分（基準の置き方は下のコメント）．"""
    if not samples:
        return None
    # 標本の区間は NIC・CPU の窓（HostSeries.span）と同じく，start 以後の最初の標本から end 以前の最後の標本まで．
    # start より前から居る container だけがその最初の標本を基準にし，start より後に作られた container は 0 から数える
    inside = [s for s in samples if start <= s[0] <= end]
    if not inside:
        return None
    existed_before = samples[0][0] < start
    base: ContainerSample = inside[0] if existed_before else (0.0, 0, 0, 0, 0, 0)
    last = inside[-1]
    return tuple(last[i] - base[i] for i in range(1, 6))  # type: ignore[return-value]


def expected_counts(rows: list[dict[str, Any]], kind: str) -> dict[str, int]:
    """結果の行から見込む道ごとの要求の数（G-REQ）．P：probe・answer・委託の生成，R：probe・retrieve，C：生成．"""
    if kind == "c":
        return {"/v1/generate": len(rows)}
    probe = sum(int(r.get("probe_recipients") or 0) for r in rows)
    if kind == "r":
        return {
            "/v1/probe": probe,
            "/v1/retrieve": sum(int(r.get("n_shards_queried") or 0) for r in rows),
        }
    answer = sum(int((r.get("owner_answer") or {}).get("n_requests") or 0) for r in rows)
    delegated = sum(
        1 for r in rows for na in (r.get("node_answers") or []) if na.get("delegated_to")
    )
    return {"/v1/probe": probe, "/v1/answer": answer, "/v1/generate": delegated}


def same_work_r(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """R の 1 問の top_doc_ids（取得して統合した文書の ID の列）が同じか．"""
    return list(a.get("top_doc_ids") or []) == list(b.get("top_doc_ids") or [])


def analyze_run(run_dir: Path, kind: str, par: int, hosts: list[str]) -> dict[str, Any]:
    """1 実行の数値（X・e2e・CPU の κ・接続・通信量）とゲートを出す．"""
    rows = [json.loads(line) for line in (run_dir / "results.jsonl").open(encoding="utf-8")]
    ok = sorted((r for r in rows if r.get("error") is None), key=lambda r: r["t_start"])
    n_ok = len(ok)
    markers = json.loads((run_dir / "load" / "markers.json").read_text(encoding="utf-8"))
    t_first = min(r["t_start"] for r in rows)
    t_last = max(r["t_end"] for r in rows)
    w0 = ok[par - 1]["t_start"] if n_ok >= par else t_first
    w1 = ok[n_ok - par]["t_start"] if n_ok >= par else t_last
    idle0, idle1 = markers["idle_start"], markers["idle_end"]
    series = {h: read_series(run_dir / "load" / f"{h}.csv") for h in hosts}
    containers = {h: read_containers(run_dir / "load" / f"{h}.containers.csv") for h in hosts}

    host_cpu = {
        h: max((cpu_cores(s, w0, w1) or 0.0) - (cpu_cores(s, idle0, idle1) or 0.0), 0.0)
        for h, s in series.items()
    }
    samp = {
        h: {"idle": sampling_quality(s, idle0, idle1), "run": sampling_quality(s, t_first, t_last)}
        for h, s in series.items()
    }

    # container の CPU（cgroup の usage_usec）と網（eth0）：全区間 [t_first, t_last] の増分
    # 物理 NIC の通信量（D3 の B_q の定義．全区間の tx の合計から空きの基準を引く．併記だけ．G-CNET が落ちる実行でも見られる）
    nic_tx = 0.0
    for s_h in series.values():
        idle_rate = net_bytes_rate(s_h, idle0, idle1)
        full_rate = net_bytes_rate(s_h, t_first, t_last)
        if idle_rate and full_rate:
            nic_tx += max((full_rate[1] - idle_rate[1]) * full_rate[2], 0.0)
    cpu_s = {"requester": 0.0, "node": 0.0, "ollama": 0.0}
    ctr_tx = ctr_rx = 0.0
    req_active_opens = node_passive_opens = 0.0
    n_ctr = 0
    ctr_tx_by_role: dict[str, float] = defaultdict(float)
    for by_name in containers.values():
        for name, samples in by_name.items():
            # 実験の container（質問者・ノード・Ollama）だけを数える（制御点の registry などは数えない）
            if not (
                name.startswith(REQUESTER_CONTAINER_PREFIX)
                or name in (NODE_CONTAINER, OLLAMA_CONTAINER)
            ):
                continue
            d = counter_delta(samples, t_first, t_last)
            if d is None:
                continue
            n_ctr += 1
            usec, rx, tx, active, passive = d
            ctr_tx += tx
            ctr_rx += rx
            if name.startswith(REQUESTER_CONTAINER_PREFIX):
                cpu_s["requester"] += usec / 1e6
                ctr_tx_by_role["requester"] += tx
                req_active_opens += active
            elif name == NODE_CONTAINER:
                cpu_s["node"] += usec / 1e6
                ctr_tx_by_role["node"] += tx
                node_passive_opens += passive
            elif name == OLLAMA_CONTAINER:
                cpu_s["ollama"] += usec / 1e6
                ctr_tx_by_role["ollama"] += tx
    kappa_ms = {k: v / max(n_ok, 1) * 1000.0 for k, v in cpu_s.items()}

    # 要求の数（G-REQ）
    access = {h: read_access(run_dir / "access" / f"{h}.tsv") for h in hosts if h != REQUESTER}
    path_totals: Counter[str] = Counter()
    for recs in access.values():
        path_totals.update(Counter(p for t, p, _ in recs if t_first - 1 <= t <= t_last + 1))
    req_check = {
        path: {
            "expected": exp,
            "observed": path_totals.get(path, 0),
            "ok": abs(path_totals.get(path, 0) - exp) <= REQ_TOLERANCE * max(exp, 1),
        }
        for path, exp in expected_counts(rows, kind).items()
    }

    e2e = [r["timings"]["e2e_s"] for r in ok]
    in_win = [r for r in ok if w0 <= r["t_start"] < w1]
    x_w = len(in_win) / max(w1 - w0, 1e-9)
    little = (
        x_w * statistics.fmean(r["timings"]["e2e_s"] for r in in_win) / par
        if in_win
        else float("nan")
    )
    errors = [r for r in rows if r.get("error") is not None]
    hot = (run_dir / "hot_abort.txt").exists()
    gmode_path = run_dir / "gmode.txt"
    gates: dict[str, dict[str, Any]] = {
        "G-F": {
            "ok": len(rows) > 0 and len(errors) / len(rows) <= FAIL_RATE_MAX and not hot,
            "fail_rate": len(errors) / max(len(rows), 1),
            "hot_abort": hot,
        },
        "G-SAMP": {
            "ok": all(
                q["coverage"] >= SAMP_COVERAGE_MIN and q["max_gap_s"] <= SAMP_GAP_MAX_S
                for v in samp.values()
                for q in v.values()
            )
            and len(series) == len(hosts),
            "worst_coverage": min(q["coverage"] for v in samp.values() for q in v.values()),
            "worst_gap_s": max(q["max_gap_s"] for v in samp.values() for q in v.values()),
        },
        "G-REQ": {"ok": all(c["ok"] for c in req_check.values()), "paths": req_check},
        "G-CNET": {
            "ok": n_ctr > 0
            and abs(ctr_tx - ctr_rx) <= CNET_REL * max(ctr_tx, ctr_rx) + CNET_ABS_BYTES,
            "sum_tx": ctr_tx,
            "sum_rx": ctr_rx,
            "n_container_series": n_ctr,
        },
    }
    if gmode_path.exists():
        gates["G-MODE"] = {"ok": "FAIL" not in gmode_path.read_text(encoding="utf-8")}
    if par >= 8:
        gates["G-LITTLE"] = {"ok": abs(little - 1) <= LITTLE_TOLERANCE, "ratio": little}
    stage = {
        k: statistics.median([r["timings"][k] for r in ok if k in r["timings"]])
        for k in ("probe_s", "route_s", "retrieve_s", "generate_s")
        if any(k in r["timings"] for r in ok)
    }
    metrics = {
        "kind": kind,
        "p": par,
        "n_rows": len(rows),
        "n_ok": n_ok,
        "wall_s": t_last - t_first,
        "window_s": w1 - w0,
        "X": n_ok / (t_last - t_first),
        "X_W": x_w,
        "e2e_s": {
            "p50": percentile(e2e, 0.5),
            "p95": percentile(e2e, 0.95),
            "mean": statistics.fmean(e2e),
        },
        "stage_median_s": stage,
        "kappa_ms_per_question": kappa_ms,
        "host_cpu_cores_net_requester": host_cpu.get(REQUESTER),
        # 接続を開いた回数は container の網の名前空間の Tcp の ActiveOpens・PassiveOpens の増分（質問者の container・ノード 30 台の container）
        "active_opens_requester_per_question": req_active_opens / max(n_ok, 1),
        "passive_opens_nodes_per_question": node_passive_opens / max(n_ok, 1),
        "B_ctr_bytes_per_question": ctr_tx / max(n_ok, 1),
        "B_nic_bytes_per_question": nic_tx / max(n_ok, 1),
        "ctr_tx_by_role_per_question": {k: v / max(n_ok, 1) for k, v in ctr_tx_by_role.items()},
    }
    return {"metrics": metrics, "gates": gates, "rows": ok}


def run_name(prefix: str, transport: str, cell: str, rnd: int, suffix: str = "") -> str:
    """実行名（results/ の下のディレクトリ名）．"""
    return f"{prefix}{transport}_{cell}_r{rnd}{suffix}"


def spread(values: list[float]) -> dict[str, Any]:
    """中央値・最小・最大・範囲（最大 − 最小）÷ 中央値と，揺れが大きいか．"""
    med = statistics.median(values)
    rng = (max(values) - min(values)) / med if med else float("nan")
    return {
        "median": med,
        "min": min(values),
        "max": max(values),
        "range_ratio": rng,
        "noisy": rng > RANGE_NOISY,
    }


def bootstrap_median_ci(
    diffs_by_round: dict[int, list[float]], seed: int = BOOTSTRAP_SEED, n: int = BOOTSTRAP_SAMPLES
) -> dict[str, float]:
    """問ごとの差の中央値の 95% 区間（ラウンドを層にして，問を単位に復元抽出．全体の中央値を数える）．"""
    rng = random.Random(seed)
    pooled = [d for ds in diffs_by_round.values() for d in ds]
    meds = []
    for _ in range(n):
        sample: list[float] = []
        for ds in diffs_by_round.values():
            sample += rng.choices(ds, k=len(ds))
        meds.append(statistics.median(sample))
    meds.sort()
    return {
        "median": statistics.median(pooled),
        "lo": meds[int(0.025 * n)],
        "hi": meds[int(0.975 * n) - 1],
        "n_pairs": len(pooled),
    }


def band_verdict(qs: list[float], below: str, inside: str) -> str:
    """比 q の全てが [0.95, 1.05] なら inside，全てが 0.95 未満なら below，それ以外は「決まらない」．"""
    if not qs:
        return "決まらない（有効な組なし）"
    if all(Q_BAND[0] <= q <= Q_BAND[1] for q in qs):
        return inside
    if all(q < Q_BAND[0] for q in qs):
        return below
    return "決まらない"


def main() -> None:
    """全ての実行を読み，ゲート・セルごとの数値・判定 H-F2a〜d・予測 F1〜F6 を書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--prefix", default="d0010_f2_")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--rounds", type=int, nargs="+", default=[1, 2, 3])
    # 事後の感度（verdict_revised）用．指定したゲートは記録に残すが有効性の判定に使わない．事前登録の判定は指定なしで別の --out-dir に書く
    parser.add_argument("--ignore-gates", nargs="*", default=[])
    args = parser.parse_args()
    results = Path(args.results_dir)
    hosts = [REQUESTER] + [f"192.168.1{s}.10{n}" for n in range(10) for s in (3, 4, 5)]
    runs: dict[str, dict[str, Any]] = {}
    for transport in TRANSPORTS:
        for cell in CELLS:
            for rnd in args.rounds:
                for suffix in ("", "x"):
                    name = run_name(args.prefix, transport, cell, rnd, suffix)
                    if (results / name / "load" / "markers.json").exists():
                        runs[name] = analyze_run(results / name, cell[0], int(cell[1:]), hosts)
                        runs[name]["key"] = (transport, cell, rnd)

    # G-MODE：deploy の後の確かめ（gmode.txt）は deploy を流した実行にだけある．同じ（ラウンド・通信・種類）の実行は，その確かめを共有する
    gmode_ok: dict[tuple[int, str, str], bool] = {}
    for run in runs.values():
        transport, cell, rnd = run["key"]
        if "G-MODE" in run["gates"]:
            key = (rnd, transport, cell[0])
            gmode_ok[key] = gmode_ok.get(key, True) and run["gates"]["G-MODE"]["ok"]
    for run in runs.values():
        transport, cell, rnd = run["key"]
        run["gates"]["G-MODE"] = {"ok": gmode_ok.get((rnd, transport, cell[0]), False)}

    # G-SAME：種類ごとに G-F を満たす最初の plain の実行（ラウンド・セルの順）を基準にする
    same_of = {
        "p": (same_work_p, SAME_P_MIN),
        "r": (same_work_r, SAME_R_MIN),
        "c": (same_work_c, SAME_C_MIN),
    }
    for kind, (same, floor) in same_of.items():
        refs = sorted(
            (run["key"][2], run["key"][1], name)
            for name, run in runs.items()
            if run["key"][0] == "plain" and run["key"][1][0] == kind and run["gates"]["G-F"]["ok"]
        )
        if not refs:
            continue
        ref_name = refs[0][2]
        ref = {r["qid"]: r for r in runs[ref_name]["rows"]}
        for run in runs.values():
            if run["key"][1][0] != kind:
                continue
            frac = sum(same(r, ref[r["qid"]]) for r in run["rows"] if r["qid"] in ref) / max(
                len(ref), 1
            )
            run["gates"]["G-SAME"] = {"ok": frac >= floor, "fraction": frac, "reference": ref_name}

    def valid_for(run: dict[str, Any], quantity: str) -> bool:
        """量 quantity について，この実行が有効か（無視するゲートと，その量に効かないゲートは数えない）．"""
        return all(
            g["ok"]
            for name, g in run["gates"].items()
            if name not in args.ignore_gates and quantity in GATE_SCOPE.get(name, QUANTITIES)
        )

    # (通信 × セル × ラウンド) ごとに，通常の実行が有効ならそれを，無効なら流し直し（x）が有効ならそれを使う（量ごと）
    def chosen(transport: str, cell: str, rnd: int, quantity: str) -> str | None:
        base = run_name(args.prefix, transport, cell, rnd)
        for name in (base, base + "x"):
            if name in runs and valid_for(runs[name], quantity):
                return name
        return None

    def metric(name: str, path: str) -> float | None:
        cur: Any = runs[name]["metrics"]
        for part in path.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        return None if cur is None else float(cur)

    cells: dict[str, dict[str, Any]] = {}
    quantity_of = {
        "X": "X", "X_W": "X", "e2e_s.p50": "X", "e2e_s.p95": "X", "stage_median_s.probe_s": "X",
        "kappa_ms_per_question.requester": "cpu", "kappa_ms_per_question.node": "cpu",
        "kappa_ms_per_question.ollama": "cpu", "active_opens_requester_per_question": "cpu",
        "passive_opens_nodes_per_question": "cpu", "B_ctr_bytes_per_question": "net",
        "B_nic_bytes_per_question": "net",
    }  # fmt: skip
    for transport in TRANSPORTS:
        for cell in CELLS:
            entry: dict[str, Any] = {}
            for key, quantity in quantity_of.items():
                names = [n for r in args.rounds if (n := chosen(transport, cell, r, quantity))]
                vals = [v for n in names if (v := metric(n, key)) is not None]
                entry[key] = {"runs": names, **(spread(vals) if vals else {})}
            entry["n_valid_rounds_X"] = len(entry["X"]["runs"])
            cells[f"{transport}_{cell}"] = entry
    complete = all(c["n_valid_rounds_X"] >= 2 for c in cells.values())

    def pair_ratios(cell: str, key: str, quantity: str) -> dict[int, float]:
        """同じラウンドの比 q_r ＝ tls ÷ plain（両方が有効なラウンドだけ）．"""
        out: dict[int, float] = {}
        for r in args.rounds:
            a, b = chosen("plain", cell, r, quantity), chosen("tls", cell, r, quantity)
            if a and b:
                va, vb = metric(a, key), metric(b, key)
                if va and vb is not None:
                    out[r] = vb / va
        return out

    q_x = {cell: pair_ratios(cell, "X", "X") for cell in CELLS}
    hf2a = band_verdict(list(q_x["p30"].values()), "下がる", "TLS は処理量に差を出さない")
    hf2d = band_verdict(list(q_x["c30"].values()), "下がる", "TLS は処理量に差を出さない")
    qs_r = list(q_x["r30"].values())
    hf2b = (
        "決まらない（有効な組なし）"
        if not qs_r
        else "下がる"
        if all(q < Q_BAND[0] for q in qs_r)
        else "目立たない"
        if all(q >= Q_BAND[0] for q in qs_r)
        else "決まらない"
    )

    # H-F2c：P の p ＝ 1 の同じ問の e2e の差（tls − plain）．ラウンドを層にしたブートストラップ
    def paired_diffs(field_path: str) -> dict[int, list[float]]:
        out: dict[int, list[float]] = {}
        for r in args.rounds:
            a, b = chosen("plain", "p1", r, "X"), chosen("tls", "p1", r, "X")
            if not (a and b):
                continue
            pa = {row["qid"]: row["timings"].get(field_path) for row in runs[a]["rows"]}
            pb = {row["qid"]: row["timings"].get(field_path) for row in runs[b]["rows"]}
            diffs = [pb[q] - pa[q] for q in pa if pa[q] is not None and pb.get(q) is not None]
            if diffs:
                out[r] = diffs
        return out

    plain_p1_e2e = [
        row["timings"]["e2e_s"]
        for r in args.rounds
        if (n := chosen("plain", "p1", r, "X"))
        for row in runs[n]["rows"]
    ]
    hf2c: dict[str, Any] = {"verdict": "決まらない（有効な組なし）"}
    e2e_diffs = paired_diffs("e2e_s")
    if e2e_diffs and plain_p1_e2e:
        ci = bootstrap_median_ci(e2e_diffs)
        p50 = percentile(plain_p1_e2e, 0.5)
        threshold = LATENCY_FRACTION * p50
        hf2c = {
            "delta_e2e_s": ci,
            "plain_e2e_p50_s": p50,
            "threshold_s": threshold,
            "verdict": (
                "増分は e2e の 5% 未満"
                if ci["hi"] < threshold
                else "5% 以上増える"
                if ci["lo"] > threshold
                else "決まらない"
            ),
        }
        probe_diffs = paired_diffs("probe_s")
        if probe_diffs:
            hf2c["delta_probe_s"] = bootstrap_median_ci(probe_diffs)

    # 記述：セルごとの tls ÷ plain の比と差
    descr: dict[str, Any] = {}
    for cell in CELLS:
        descr[cell] = {
            "q_X": q_x[cell],
            "q_kappa_requester": pair_ratios(cell, "kappa_ms_per_question.requester", "cpu"),
            "q_kappa_node": pair_ratios(cell, "kappa_ms_per_question.node", "cpu"),
            "q_kappa_ollama": pair_ratios(cell, "kappa_ms_per_question.ollama", "cpu"),
            "q_B_ctr": pair_ratios(cell, "B_ctr_bytes_per_question", "net"),
        }
        for tag in ("plain", "tls"):
            c = cells[f"{tag}_{cell}"]
            descr[cell][f"{tag}_active_opens_per_q"] = c["active_opens_requester_per_question"].get(
                "median"
            )
        a, b = (
            cells[f"plain_{cell}"]["B_ctr_bytes_per_question"],
            cells[f"tls_{cell}"]["B_ctr_bytes_per_question"],
        )
        descr[cell]["delta_B_q_bytes"] = (
            b["median"] - a["median"] if "median" in a and "median" in b else None
        )
        descr[cell]["delta_B_q_over_plain"] = (
            (b["median"] - a["median"]) / a["median"] if "median" in a and "median" in b else None
        )
        # 併記（記述）：物理 NIC の B_q（D3 の定義）の差．G-CNET で container の量が欠けても見られる
        na, nb = (
            cells[f"plain_{cell}"]["B_nic_bytes_per_question"],
            cells[f"tls_{cell}"]["B_nic_bytes_per_question"],
        )
        descr[cell]["delta_B_nic_bytes"] = (
            nb["median"] - na["median"] if "median" in na and "median" in nb else None
        )
        descr[cell]["delta_B_nic_over_plain"] = (
            (nb["median"] - na["median"]) / na["median"]
            if "median" in na and "median" in nb
            else None
        )
    ratio_p_over_c: dict[str, Any] = {}
    for tag in ("plain", "tls"):
        p, c = cells[f"{tag}_p30"]["X"], cells[f"{tag}_c30"]["X"]
        ratio_p_over_c[tag] = p["median"] / c["median"] if "median" in p and "median" in c else None
    f6 = (
        ratio_p_over_c["tls"] / ratio_p_over_c["plain"]
        if ratio_p_over_c["tls"] and ratio_p_over_c["plain"]
        else None
    )

    def all_in(vals: list[float], lo: float, hi: float) -> bool:
        return bool(vals) and all(lo <= v <= hi for v in vals)

    predictions = {
        "F1": {
            "holds": hf2a.startswith("TLS は処理量に差を出さない")
            and hf2d.startswith("TLS は処理量に差を出さない")
        },
        "F2": {"holds": hf2b == "下がる" and all_in(qs_r, 0.70, 0.95)},
        "F3": {"holds": hf2c["verdict"] == "増分は e2e の 5% 未満"},
        "F4": {"holds": all_in(list(descr["r30"]["q_kappa_requester"].values()), 1.10, 1.50)},
        "F5": {
            "holds": (
                None
                if any(descr[c]["delta_B_q_over_plain"] is None for c in ("p1", "p30", "c30"))
                else descr["p1"]["delta_B_q_over_plain"] <= 0.03
                and descr["p30"]["delta_B_q_over_plain"] <= 0.03
                and descr["c30"]["delta_B_q_over_plain"] <= 0.10
            ),
        },
        "F6": {"holds": f6 is not None and Q_BAND[0] <= f6 <= Q_BAND[1], "value": f6},
    }
    plain_r_range = cells["plain_r30"]["X"].get("range_ratio")

    verdict = {
        "ignored_gates": args.ignore_gates,
        "complete": complete,
        "H-F2a_P_throughput_p30": {"verdict": hf2a, "q_per_round": q_x["p30"]},
        "H-F2b_R_throughput_p30": {
            "verdict": hf2b,
            "q_per_round": q_x["r30"],
            "plain_R_range_ratio": plain_r_range,
        },
        "H-F2c_P_latency_p1": hf2c,
        "H-F2d_C_throughput_p30": {"verdict": hf2d, "q_per_round": q_x["c30"]},
        "X_P30_over_X_C30": ratio_p_over_c,
        "X_ratio_tls_over_plain": f6,
        "predictions": predictions,
        "gates": {
            name: {g: v["ok"] for g, v in run["gates"].items()} for name, run in runs.items()
        },
        "gate_details": {name: run["gates"] for name, run in runs.items()},
        "invalid_runs": sorted(
            name for name, run in runs.items() if not all(valid_for(run, q) for q in QUANTITIES)
        ),
    }
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dump = {"indent": 1, "ensure_ascii": False}
    (out / "verdict.json").write_text(json.dumps(verdict, **dump), encoding="utf-8")
    (out / "f2_summary.json").write_text(
        json.dumps({"cells": cells, "description": descr}, **dump), encoding="utf-8"
    )
    (out / "per_run.json").write_text(
        json.dumps({n: r["metrics"] for n, r in runs.items()}, **dump), encoding="utf-8"
    )
    write_report(out / "analysis_report.md", verdict, cells, descr)
    print(
        json.dumps(
            {
                "complete": complete,
                "H-F2a": hf2a,
                "H-F2b": hf2b,
                "H-F2c": hf2c["verdict"],
                "H-F2d": hf2d,
                "invalid_runs": verdict["invalid_runs"],
            },
            ensure_ascii=False,
            indent=1,
        )
    )


def fmt(x: Any, spec: str = ".3f") -> str:
    """数値の書式（None は - ）．"""
    return "-" if x is None else format(x, spec)


def write_report(
    path: Path, verdict: dict[str, Any], cells: dict[str, Any], descr: dict[str, Any]
) -> None:
    """判定・セルごとの表・予測の照合・無効な実行を Markdown にする．"""
    lines = ["# d0010 F2：通信の暗号化（TLS）の費用（自動生成．scripts/d0010/f2_verdict.py）", ""]
    if verdict["ignored_gates"]:
        lines += [
            f"**事後の感度（verdict_revised）**：ゲート {verdict['ignored_gates']} を有効性の判定に使わない．事前登録の判定ではない．",
            "",
        ]
    lines += [
        f"完了（8 セルの全てで処理量と回答時間の有効なラウンドが 2 以上）: **{verdict['complete']}**",
        "",
        "## 判定",
        "",
    ]
    for key in ("H-F2a_P_throughput_p30", "H-F2b_R_throughput_p30", "H-F2d_C_throughput_p30"):
        lines.append(
            f"- {key}: **{verdict[key]['verdict']}**（q = tls ÷ plain，ラウンドごと: {json.dumps(verdict[key]['q_per_round'])}）"
        )
    c = verdict["H-F2c_P_latency_p1"]
    lines.append(
        f"- H-F2c_P_latency_p1: **{c['verdict']}** {json.dumps({k: v for k, v in c.items() if k != 'verdict'}, ensure_ascii=False)}"
    )
    lines += ["", "## セルごとの値（有効なラウンドの中央値 [範囲 ÷ 中央値]）", ""]
    lines += [
        "| 通信 | セル | 有効ラウンド | X (問/秒) | e2e p50 (s) | p95 | κ_req (ms/問) | κ_node | κ_llm | 接続を開く回数/問 | B_ctr (KB/問) | 揺れ |",
        "|" + "---|" * 12,
    ]
    for key, cell in cells.items():
        transport, name = key.split("_", 1)
        if not cell["X"].get("median"):
            lines.append(f"| {transport} | {name} | 0 |" + " - |" * 9)
            continue
        noisy = ",".join(k for k in ("X", "e2e_s.p50") if cell[k].get("noisy")) or "-"
        lines.append(
            f"| {transport} | {name} | {cell['n_valid_rounds_X']} | {fmt(cell['X']['median'])} [{fmt(cell['X']['range_ratio'], '.1%')}] "
            f"| {fmt(cell['e2e_s.p50'].get('median'), '.2f')} | {fmt(cell['e2e_s.p95'].get('median'), '.1f')} "
            f"| {fmt(cell['kappa_ms_per_question.requester'].get('median'), '.1f')} | {fmt(cell['kappa_ms_per_question.node'].get('median'), '.1f')} "
            f"| {fmt(cell['kappa_ms_per_question.ollama'].get('median'), '.1f')} | {fmt(cell['active_opens_requester_per_question'].get('median'), '.1f')} "
            f"| {fmt((cell['B_ctr_bytes_per_question'].get('median') or 0) / 1000, '.1f')} | {noisy} |"
        )
    lines += [
        "",
        "## tls ÷ plain の比と差（記述）",
        "",
        "```json",
        json.dumps(descr, ensure_ascii=False, indent=1),
        "```",
        "",
        f"X(P30) ÷ X(C30): {json.dumps(verdict['X_P30_over_X_C30'])}（tls ÷ plain = {fmt(verdict['X_ratio_tls_over_plain'], '.4f')}）",
        "",
        "## 予測の照合（判定ではない）",
        "",
    ]
    for name, p in verdict["predictions"].items():
        lines.append(f"- {name}: holds={p['holds']}")
    lines += ["", "## 無効な実行（いずれかの量で無効）", ""]
    for name in verdict["invalid_runs"]:
        failed = [g for g, ok in verdict["gates"][name].items() if not ok]
        lines.append(f"- {name}: {failed}")
    if not verdict["invalid_runs"]:
        lines.append("- なし")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
