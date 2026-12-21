"""d0010 D3（Iteration 56）：同時の質問の数 p ∈ {1, 8, 30, 60} の負荷の測定（P と C*）のゲート・数値・予測 P1〜P6 の照合を出す．

使い方（リポジトリの直下．sanitize_results.py を通した後に）:
    uv run python scripts/d0010/d3_verdict.py --out-dir results/d0010_d3_load [--prefix d0010_d3_] [--rounds 1 2 3]
    事後の感度（事前登録の判定ではない）: --ignore-gates G-NET --out-dir results/d0010_d3_load/verdict_revised
入力は results/<prefix>{c,p}<p>_r<k>[x]/（results.jsonl・load/<host>.csv・load/markers.json・access/<host>.tsv）．`x` は流し直した実行．
出力は <out-dir>/{verdict.json,load.json,per_host.json,analysis_report.md}．定義は journal.md の Iteration 56 の「定義」「成功条件」のとおり
（窓 W・CPU の空きの基準・送受信の空きの基準・I_x・s_x・B_q・X・ゲート G-SAMP/G-F/G-SAME/G-REQ/G-NET/G-LITTLE）．
G-T（`mise run check`）と G-CT（表の網羅）は実行の前後に別に確かめる（G-CT は各 P の実行の error に表の欠けが無いことだけをここで見る）．
ホストの時計のずれは補正しない（各ホストの標本の時刻をそのまま使う）．
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PS = (1, 8, 30, 60)
KINDS = ("p", "c")
REQUESTER = "wafl-ctrl5"
FLOOR_CPU_CORES = 0.05
FLOOR_GPU_PCT = 1.0
FLOOR_NET_BYTES_S = 1000.0
FLOOR_REQ_S = 0.01
FAIL_RATE_MAX = 0.01
SAMP_COVERAGE_MIN = 0.99
SAMP_GAP_MAX_S = 5.0
SAME_P_MIN = 0.99
SAME_C_MIN = 0.999
CE_TIE = 1e-6
REQ_TOLERANCE = 0.01
NET_BALANCE_MAX = 0.10
LITTLE_TOLERANCE = 0.10
THERMAL_FRACTION_FLAG = 0.10
RANGE_NOISY = 0.10
B_RATIO_RANGE = (3.0, 10.0)
B_FLAT_MAX = 1.10
SAT_GAIN_MIN = 1.10
LATENCY_GROWTH_MIN = 1.6
TOP_C = 5
NODE_PATHS = ("/v1/probe", "/v1/answer", "/v1/retrieve", "/v1/generate")
OLLAMA_PATH = "ollama:/api/chat"


def role_of(host: str) -> str:
    """ホストの役：質問者・CPU の専門家（192.168.13・14）・GPU の専門家（192.168.15）．"""
    if host == REQUESTER:
        return "requester"
    return "gpu" if host.startswith("192.168.15.") else "cpu"


@dataclass
class HostSeries:
    """1 台の 1 秒ごとの記録（load_log.sh の CSV）．GPU の無い台では gpu_* が空．"""

    ts: list[float] = field(default_factory=list)
    busy: list[int] = field(default_factory=list)
    total: list[int] = field(default_factory=list)
    n_cpu: int = 1
    rx: list[int] = field(default_factory=list)
    tx: list[int] = field(default_factory=list)
    gpu_util: list[float | None] = field(default_factory=list)
    gpu_mem: list[float | None] = field(default_factory=list)
    gpu_power: list[float | None] = field(default_factory=list)
    gpu_temp: list[float | None] = field(default_factory=list)
    slowdown: list[bool] = field(default_factory=list)
    nics: str = ""

    def span(self, start: float, end: float) -> tuple[int, int] | None:
        """[start, end] に入る標本の最初と最後の添字（2 点に満たなければ None）．"""
        i = bisect.bisect_left(self.ts, start)
        j = bisect.bisect_right(self.ts, end) - 1
        return (i, j) if i < j else None


def read_series(path: Path) -> HostSeries:
    """CSV を読む（途中で切れた行・列の足りない行は捨てる）．"""
    s = HostSeries()
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("# nics="):
                s.nics = line.strip().removeprefix("# nics=")
                continue
            parts = line.strip().split(",")
            if line.startswith("#") or len(parts) != 13:
                continue
            try:
                ts, busy, total, n_cpu = (
                    float(parts[0]),
                    int(parts[1]),
                    int(parts[2]),
                    int(parts[3]),
                )
                rx, tx = int(parts[5]), int(parts[6])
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
    return s


def cpu_cores(s: HostSeries, start: float, end: float) -> float | None:
    """区間の平均の使用コア数＝（busy の差 ÷ total の差）× 論理 CPU の数．"""
    sp = s.span(start, end)
    if sp is None:
        return None
    i, j = sp
    d_total = s.total[j] - s.total[i]
    return (s.busy[j] - s.busy[i]) / d_total * s.n_cpu if d_total > 0 else None


def net_bytes_rate(s: HostSeries, start: float, end: float) -> tuple[float, float, float] | None:
    """区間の（rx の速さ，tx の速さ，標本の区間の長さ）．"""
    sp = s.span(start, end)
    if sp is None:
        return None
    i, j = sp
    dt = s.ts[j] - s.ts[i]
    return (s.rx[j] - s.rx[i]) / dt, (s.tx[j] - s.tx[i]) / dt, dt


def gpu_window(s: HostSeries, start: float, end: float) -> dict[str, float] | None:
    """区間の GPU の平均の使用率・メモリ・電力，温度の最大，減速の標本の割合．"""
    sp = s.span(start, end)
    if sp is None or s.gpu_util[sp[0]] is None:
        return None
    i, j = sp
    sel = range(i, j + 1)
    util = [s.gpu_util[k] for k in sel if s.gpu_util[k] is not None]
    mem = [s.gpu_mem[k] for k in sel if s.gpu_mem[k] is not None]
    power = [s.gpu_power[k] for k in sel if s.gpu_power[k] is not None]
    temp = [s.gpu_temp[k] for k in sel if s.gpu_temp[k] is not None]
    if not util:
        return None
    return {
        "util_pct": statistics.fmean(util),
        "mem_mib": statistics.fmean(mem) if mem else float("nan"),
        "power_w": statistics.fmean(power) if power else float("nan"),
        "temp_max_c": max(temp) if temp else float("nan"),
        "slowdown_fraction": sum(s.slowdown[k] for k in sel) / len(sel),
    }


def sampling_quality(s: HostSeries, start: float, end: float) -> dict[str, float]:
    """区間の標本の数 ÷ 区間の秒数（切り捨て．1 を上限）と，最大の欠け（秒）．"""
    sp = s.span(start, end)
    if sp is None:
        return {"coverage": 0.0, "max_gap_s": float("inf")}
    i, j = sp
    ts = s.ts[i : j + 1]
    gaps = [b - a for a, b in zip(ts, ts[1:], strict=False)]
    # 区間の端と最初・最後の標本の間も欠けに数える
    gaps += [ts[0] - start, end - ts[-1]]
    # 1 秒ごとの標本は区間の秒数（切り捨て）以上の数が入る．標本の時刻は 1 秒おきでも秒の区切りとずれて揺れるので，秒の区切りでは数えず標本の数で数える
    seconds_in_window = max(math.floor(end - start), 1)
    covered = len(ts)
    return {"coverage": min(covered / seconds_in_window, 1.0), "max_gap_s": max(gaps)}


def parse_access_ts(text: str) -> float:
    """docker logs -t の時刻（RFC3339．ナノ秒）を UNIX 秒にする．"""
    return datetime.fromisoformat(text[:26].rstrip("Z") + "+00:00").astimezone(UTC).timestamp()


def read_access(path: Path) -> list[tuple[float, str, str]]:
    """アクセスの記録（時刻・道・状態の番号）．読めない行は捨てる．"""
    out: list[tuple[float, str, str]] = []
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 3:
                continue
            try:
                out.append((parse_access_ts(parts[0]), parts[1], parts[2]))
            except ValueError:
                continue
    return out


def percentile(values: list[float], q: float) -> float:
    """線形補間の百分位（numpy の既定と同じ）．"""
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def imbalance(values: dict[str, float], floor: float) -> dict[str, Any]:
    """I = max ÷ max(中央値, 下限)・s = max ÷ 合計・変動係数・最大の台と役．下限に当たったら floored を真にする．"""
    xs = list(values.values())
    med = statistics.median(xs)
    top_host = max(values, key=lambda h: values[h])
    total = sum(xs)
    mean = statistics.fmean(xs)
    return {
        "I": values[top_host] / max(med, floor),
        "I_floored": med < floor,
        "median": med,
        "max": values[top_host],
        "s": values[top_host] / total if total > 0 else float("nan"),
        "cv": statistics.pstdev(xs) / mean if mean > 0 else float("nan"),
        "max_host": top_host,
        "max_role": role_of(top_host),
    }


def role_sums(values: dict[str, float]) -> dict[str, float]:
    """役ごとの合計．"""
    out: dict[str, float] = defaultdict(float)
    for host, v in values.items():
        out[role_of(host)] += v
    return dict(out)


def same_work_p(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """P の 1 問の仕事（選ばれた受信箱・候補の文脈の ID・選んだ候補）が同じか（選んだ候補は ce_max の同点なら同じとみなす）．"""
    oa, ob = a.get("owner_answer") or {}, b.get("owner_answer") or {}
    ctx_a = [c.get("context_doc_ids") for c in oa.get("candidates", [])]
    ctx_b = [c.get("context_doc_ids") for c in ob.get("candidates", [])]
    if a.get("selected_sources") != b.get("selected_sources") or ctx_a != ctx_b:
        return False
    ia, ib = oa.get("chosen_index"), ob.get("chosen_index")
    if ia == ib:
        return True
    ce_a, ce_b = oa.get("ce_max") or [], ob.get("ce_max") or []
    if ia is None or ib is None or not ce_a or not ce_b:
        return False
    return abs(ce_a[ia] - ce_a[ib]) <= CE_TIE and abs(ce_b[ia] - ce_b[ib]) <= CE_TIE


def same_work_c(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """C の 1 問の上位 5 通の ID が同じか．"""
    return list(a.get("top_doc_ids") or [])[:TOP_C] == list(b.get("top_doc_ids") or [])[:TOP_C]


def expected_counts(rows: list[dict[str, Any]], kind: str) -> dict[str, int]:
    """結果の行から見込む道ごとの要求の数（G-REQ）．P：probe・answer・委託の生成，C：生成．"""
    if kind == "c":
        return {"/v1/generate": len(rows)}
    probe = sum(int(r.get("probe_recipients") or 0) for r in rows)
    answer = sum(int((r.get("owner_answer") or {}).get("n_requests") or 0) for r in rows)
    delegated = sum(
        1 for r in rows for na in (r.get("node_answers") or []) if na.get("delegated_to")
    )
    return {"/v1/probe": probe, "/v1/answer": answer, "/v1/generate": delegated}


def analyze_run(run_dir: Path, kind: str, par: int, hosts: list[str]) -> dict[str, Any]:
    """1 実行の数値・ホストごとの値・ゲートを出す．"""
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
    access = {h: read_access(run_dir / "access" / f"{h}.tsv") for h in hosts if h != REQUESTER}

    cpu, cpu_base, tx_full, rx_full, net_w, gpu = {}, {}, {}, {}, {}, {}
    base_rx: dict[str, float] = {}
    base_tx: dict[str, float] = {}
    samp = {}
    for h, s in series.items():
        c, b = cpu_cores(s, w0, w1), cpu_cores(s, idle0, idle1)
        cpu[h] = max((c or 0.0) - (b or 0.0), 0.0)
        cpu_base[h] = b
        idle_net, full_net, win_net = (
            net_bytes_rate(s, idle0, idle1),
            net_bytes_rate(s, t_first, t_last),
            net_bytes_rate(s, w0, w1),
        )
        if idle_net and full_net:
            base_rx[h], base_tx[h] = idle_net[0] * full_net[2], idle_net[1] * full_net[2]
            rx_full[h] = max((full_net[0] - idle_net[0]) * full_net[2], 0.0)
            tx_full[h] = max((full_net[1] - idle_net[1]) * full_net[2], 0.0)
        if idle_net and win_net:
            net_w[h] = (max(win_net[0] - idle_net[0], 0.0), max(win_net[1] - idle_net[1], 0.0))
        g = gpu_window(s, w0, w1)
        if g is not None:
            gpu[h] = g
        samp[h] = {
            "idle": sampling_quality(s, idle0, idle1),
            "run": sampling_quality(s, t_first, t_last),
        }

    # 要求の数：全区間の道ごとの合計（G-REQ）と，窓の中のホストごとの /v1 の速さ
    path_totals: Counter[str] = Counter()
    req_rate: dict[str, float] = {}
    per_host_paths: dict[str, dict[str, int]] = {}
    for h, recs in access.items():
        full = [r for r in recs if t_first - 1 <= r[0] <= t_last + 1]
        win = [r for r in recs if w0 <= r[0] <= w1]
        path_totals.update(Counter(path for _, path, _ in full))
        per_host_paths[h] = dict(Counter(path for _, path, _ in full))
        req_rate[h] = sum(1 for _, p, _ in win if p in NODE_PATHS) / max(w1 - w0, 1.0)
    expected = expected_counts(rows, kind)
    req_check = {
        path: {
            "expected": exp,
            "observed": path_totals.get(path, 0),
            "ok": abs(path_totals.get(path, 0) - exp) <= REQ_TOLERANCE * max(exp, 1),
        }
        for path, exp in expected.items()
    }

    e2e = [r["timings"]["e2e_s"] for r in ok]
    # 窓の処理量 X_W は，窓の中で始まった問（t_start が [w0, w1)）の数 ÷ 窓の長さ．Little の法則の確かめ（G-LITTLE）も同じ問の集合の平均の e2e を使う
    # （窓の中で終わった問で数えると，窓の終わりをまたぐ遅い問が除かれて平均の e2e が短く出る．X_W_end は参考に併記する）
    in_win = [r for r in ok if w0 <= r["t_start"] < w1]
    x_w = len(in_win) / max(w1 - w0, 1e-9)
    x_w_end = sum(1 for r in ok if w0 <= r["t_end"] <= w1) / max(w1 - w0, 1e-9)
    stages = {
        k: statistics.median([r["timings"][k] for r in ok if k in r["timings"]])
        for k in ("probe_s", "route_s", "retrieve_s", "generate_s")
        if any(k in r["timings"] for r in ok)
    }
    n_tx_total, n_rx_total = sum(tx_full.values()), sum(rx_full.values())
    app_bytes = [(r.get("bytes_received") or 0) + (r.get("probe_bytes") or 0) for r in ok]
    b_q = n_tx_total / n_ok if n_ok else float("nan")
    little = (
        x_w * statistics.fmean(r["timings"]["e2e_s"] for r in in_win) / par
        if in_win
        else float("nan")
    )
    hosts_gpu = [h for h in hosts if role_of(h) == "gpu"]
    hosts_expert = [h for h in hosts if h != REQUESTER]
    cpu_i = imbalance(cpu, FLOOR_CPU_CORES)
    gpu_i = imbalance({h: gpu[h]["util_pct"] for h in hosts_gpu if h in gpu}, FLOOR_GPU_PCT)
    net_i = imbalance({h: sum(net_w[h]) for h in hosts if h in net_w}, FLOOR_NET_BYTES_S)
    req_i = imbalance({h: req_rate[h] for h in hosts_expert}, FLOOR_REQ_S)
    slow_hosts = {
        h: g["slowdown_fraction"]
        for h, g in gpu.items()
        if g["slowdown_fraction"] > THERMAL_FRACTION_FLAG
    }
    errors = [str(r["error"]) for r in rows if r.get("error") is not None]
    hot = (run_dir / "hot_abort.txt").exists()
    gates = {
        "G-F": {
            "ok": len(rows) > 0 and len(errors) / len(rows) <= FAIL_RATE_MAX and not hot,
            "fail_rate": len(errors) / max(len(rows), 1),
            "hot_abort": hot,
        },
        "G-CT": {
            "ok": not any("table" in e.lower() for e in errors),
            "n_table_errors": sum("table" in e.lower() for e in errors),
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
        "G-NET": {
            "ok": bool(rx_full)
            and abs(n_tx_total - n_rx_total) <= NET_BALANCE_MAX * max(n_tx_total, n_rx_total)
            and b_q >= statistics.fmean(app_bytes),
            # 空きの基準として引いた量（Σtx と Σrx の差が基準の揺れに由来するかを見るため）
            "baseline_sum_tx": sum(base_tx.values()),
            "baseline_sum_rx": sum(base_rx.values()),
            "sum_tx": n_tx_total,
            "sum_rx": n_rx_total,
            "B_q": b_q,
            "app_bytes_per_question": statistics.fmean(app_bytes) if app_bytes else None,
        },
    }
    if par >= 8:
        gates["G-LITTLE"] = {"ok": abs(little - 1) <= LITTLE_TOLERANCE, "ratio": little}
    metrics = {
        "kind": kind,
        "p": par,
        "n_rows": len(rows),
        "n_ok": n_ok,
        "window_s": w1 - w0,
        "wall_s": t_last - t_first,
        "X": n_ok / (t_last - t_first),
        "X_W": x_w,
        "X_W_end": x_w_end,
        "e2e_s": {
            "p50": percentile(e2e, 0.5),
            "p95": percentile(e2e, 0.95),
            "p99": percentile(e2e, 0.99),
            "max": max(e2e),
            "mean": statistics.fmean(e2e),
        },
        "stage_median_s": stages,
        "cpu_cores_net_by_role": role_sums(cpu),
        "gpu_util_mean_by_role": {
            "gpu": statistics.fmean(g["util_pct"] for g in gpu.values()) if gpu else None
        },
        "tx_bytes_by_role": role_sums(tx_full),
        "rx_bytes_by_role": role_sums(rx_full),
        "requests_per_s_by_role": role_sums(req_rate),
        "requester_rx_plus_tx_per_question": (
            rx_full.get(REQUESTER, 0.0) + tx_full.get(REQUESTER, 0.0)
        )
        / max(n_ok, 1),
        "B_q": b_q,
        "app_bytes_received_per_question": statistics.fmean(
            [r.get("bytes_received") or 0 for r in ok]
        )
        if ok
        else None,
        "app_probe_bytes_per_question": statistics.fmean([r.get("probe_bytes") or 0 for r in ok])
        if ok
        else None,
        "I": {"cpu": cpu_i, "gpu": gpu_i, "net": net_i, "req": req_i},
        "thermal_flagged_hosts": slow_hosts,
        "gpu_temp_max_c": max((g["temp_max_c"] for g in gpu.values()), default=None),
        "request_totals": dict(path_totals),
        "idle_cpu_cores_requester": cpu_base.get(REQUESTER),
    }
    per_host = {
        h: {
            "role": role_of(h),
            "cpu_cores_net": cpu[h],
            "cpu_cores_idle": cpu_base[h],
            "tx_bytes": tx_full.get(h),
            "rx_bytes": rx_full.get(h),
            "net_rate_window_rx_tx": net_w.get(h),
            "gpu": gpu.get(h),
            "requests_per_s": req_rate.get(h),
            "request_paths": per_host_paths.get(h),
            "nics": series[h].nics,
        }
        for h in hosts
    }
    return {"metrics": metrics, "gates": gates, "per_host": per_host, "rows": ok}


def main() -> None:
    """全ての実行を読み，ゲート・セルごとの数値・予測 P1〜P6 の照合を書く．"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--prefix", default="d0010_d3_")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--rounds", type=int, nargs="+", default=[1, 2, 3])
    # 事後の感度（verdict_revised）用．指定したゲートは記録に残すが，実行の有効性の判定に使わない．
    # 事前登録の判定（verdict.json）は指定なしで出し，別の --out-dir に書くこと．
    parser.add_argument("--ignore-gates", nargs="*", default=[])
    args = parser.parse_args()
    results = Path(args.results_dir)
    hosts = [REQUESTER] + [f"192.168.1{s}.10{n}" for n in range(10) for s in (3, 4, 5)]
    runs: dict[str, dict[str, Any]] = {}
    chosen: dict[tuple[str, int, int], str | None] = {}
    for kind in KINDS:
        for par in PS:
            for rnd in args.rounds:
                chosen[(kind, par, rnd)] = None
                for suffix in ("", "x"):
                    name = f"{args.prefix}{kind}{par}_r{rnd}{suffix}"
                    run_dir = results / name
                    if not (run_dir / "load" / "markers.json").exists():
                        continue
                    runs[name] = analyze_run(run_dir, kind, par, hosts)
    # 同じ仕事（G-SAME）：種類ごとに，p が最小・ラウンドが最小の実行を基準にする（基準も G-F を満たすものから選ぶ）
    for kind in KINDS:
        ref_candidates = [
            (par, rnd, name)
            for (k, par, rnd), _ in sorted(chosen.items())
            for name in (f"{args.prefix}{k}{par}_r{rnd}", f"{args.prefix}{k}{par}_r{rnd}x")
            if k == kind and name in runs and runs[name]["gates"]["G-F"]["ok"]
        ]
        if not ref_candidates:
            continue
        ref_name = sorted(ref_candidates)[0][2]
        ref = {r["qid"]: r for r in runs[ref_name]["rows"]}
        same = same_work_p if kind == "p" else same_work_c
        floor = SAME_P_MIN if kind == "p" else SAME_C_MIN
        for run in runs.values():
            if run["metrics"]["kind"] != kind:
                continue
            cmp_rows = [r for r in run["rows"] if r["qid"] in ref]
            frac = sum(same(r, ref[r["qid"]]) for r in cmp_rows) / max(len(ref), 1)
            run["gates"]["G-SAME"] = {"ok": frac >= floor, "fraction": frac, "reference": ref_name}
    for run in runs.values():
        run["valid"] = all(
            g["ok"] for name, g in run["gates"].items() if name not in args.ignore_gates
        )
    # (構成 × p × ラウンド) ごとに，通常の実行が有効ならそれを，無効なら流し直し（x）が有効ならそれを使う
    for key in chosen:
        kind, par, rnd = key
        base = f"{args.prefix}{kind}{par}_r{rnd}"
        for name in (base, base + "x"):
            if name in runs and runs[name]["valid"]:
                chosen[key] = name
                break
    cells: dict[str, dict[str, Any]] = {}
    for kind in KINDS:
        for par in PS:
            names = [chosen[(kind, par, r)] for r in args.rounds if chosen[(kind, par, r)]]
            cell: dict[str, Any] = {"n_valid_rounds": len(names), "runs": names}
            for key_name, getter in {
                "X": lambda m: m["X"],
                "X_W": lambda m: m["X_W"],
                "e2e_p50": lambda m: m["e2e_s"]["p50"],
                "e2e_p95": lambda m: m["e2e_s"]["p95"],
                "e2e_p99": lambda m: m["e2e_s"]["p99"],
                "B_q": lambda m: m["B_q"],
                "I_cpu": lambda m: m["I"]["cpu"]["I"],
                "I_gpu": lambda m: m["I"]["gpu"]["I"],
                "I_net": lambda m: m["I"]["net"]["I"],
                "I_req": lambda m: m["I"]["req"]["I"],
                "s_cpu": lambda m: m["I"]["cpu"]["s"],
                "s_gpu": lambda m: m["I"]["gpu"]["s"],
                "s_net": lambda m: m["I"]["net"]["s"],
                "s_req": lambda m: m["I"]["req"]["s"],
            }.items():
                vals = [getter(runs[n]["metrics"]) for n in names]
                if vals:
                    med = statistics.median(vals)
                    rng = (max(vals) - min(vals)) / med if med else float("nan")
                    cell[key_name] = {
                        "median": med,
                        "min": min(vals),
                        "max": max(vals),
                        "range_ratio": rng,
                        "noisy": rng > RANGE_NOISY,
                    }
            cells[f"{kind}{par}"] = cell
    complete = all(c["n_valid_rounds"] >= 2 for c in cells.values())

    def per_round(fn: Any) -> dict[str, Any]:
        """ラウンドごとの真偽（両方の構成が有効なラウンドだけ）と，全ての有効なラウンドで成り立つか．"""
        res = {str(r): fn(r) for r in args.rounds}
        res = {k: v for k, v in res.items() if v is not None}
        return {"per_round": res, "holds": bool(res) and all(res.values())}

    def m_of(kind: str, par: int, rnd: int) -> dict[str, Any] | None:
        name = chosen[(kind, par, rnd)]
        return runs[name]["metrics"] if name else None

    def p1(r: int) -> bool | None:
        vals = [(m_of("p", par, r), m_of("c", par, r)) for par in PS]
        if any(a is None or b is None for a, b in vals):
            return None
        return all(B_RATIO_RANGE[0] <= a["B_q"] / b["B_q"] <= B_RATIO_RANGE[1] for a, b in vals)  # type: ignore[index]

    def p3(r: int) -> bool | None:
        out = []
        for par in (8, 30, 60):
            a, b = m_of("p", par, r), m_of("c", par, r)
            if a is None or b is None:
                return None
            out.append(
                b["I"]["cpu"]["max_host"] == REQUESTER
                and b["I"]["cpu"]["s"] > a["I"]["cpu"]["s"]
                and b["I"]["cpu"]["I"] > a["I"]["cpu"]["I"]
            )
        return all(out)

    def p4(r: int) -> bool | None:
        ms = {(k, par): m_of(k, par, r) for k in KINDS for par in (8, 30, 60)}
        if any(v is None for v in ms.values()):
            return None
        both = all(ms[(k, 30)]["X"] / ms[(k, 8)]["X"] > SAT_GAIN_MIN for k in KINDS)  # type: ignore[index]
        return both and ms[("p", 60)]["X"] / ms[("p", 30)]["X"] <= SAT_GAIN_MIN  # type: ignore[index]

    def p5(r: int) -> bool | None:
        ms = {(k, par): m_of(k, par, r) for k in KINDS for par in (30, 60)}
        if any(v is None for v in ms.values()):
            return None
        return all(
            ms[(k, 60)]["e2e_s"]["p50"] / ms[(k, 30)]["e2e_s"]["p50"] >= LATENCY_GROWTH_MIN
            for k in KINDS
        )  # type: ignore[index]

    def p6(r: int) -> bool | None:
        out = []
        for par in (30, 60):
            a, b = m_of("p", par, r), m_of("c", par, r)
            if a is None or b is None:
                return None
            out.append(a["I"]["gpu"]["I"] > b["I"]["gpu"]["I"])
        return all(out)

    b_flat = {}
    for kind in KINDS:
        meds = [
            cells[f"{kind}{par}"]["B_q"]["median"] for par in PS if "B_q" in cells[f"{kind}{par}"]
        ]
        b_flat[kind] = {
            "ratio_max_min": max(meds) / min(meds) if meds else None,
            "holds": bool(meds) and max(meds) / min(meds) <= B_FLAT_MAX,
        }
    predictions = {
        "P1": per_round(p1),
        "P2": {"per_kind": b_flat, "holds": all(v["holds"] for v in b_flat.values())},
        "P3": per_round(p3),
        "P4": per_round(p4),
        "P5": per_round(p5),
        "P6": per_round(p6),
    }
    c_sat = {
        str(r): (m_of("c", 60, r)["X"] / m_of("c", 30, r)["X"])
        if m_of("c", 60, r) and m_of("c", 30, r)
        else None  # type: ignore[index]
        for r in args.rounds
    }
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    verdict = {
        "ignored_gates": args.ignore_gates,
        "complete": complete,
        "cells": cells,
        "predictions": predictions,
        "C_X60_over_X30_per_round": c_sat,
        "chosen": {f"{k}{par}_r{r}": v for (k, par, r), v in chosen.items()},
        "gates": {
            name: {g: v["ok"] for g, v in run["gates"].items()} for name, run in runs.items()
        },
        "gate_details": {name: run["gates"] for name, run in runs.items()},
        "invalid_runs": [name for name, run in runs.items() if not run["valid"]],
    }
    (out / "verdict.json").write_text(
        json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (out / "load.json").write_text(
        json.dumps({n: r["metrics"] for n, r in runs.items()}, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )
    (out / "per_host.json").write_text(
        json.dumps({n: r["per_host"] for n, r in runs.items()}, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )
    write_report(out / "analysis_report.md", verdict, runs, args.rounds)
    print(
        json.dumps(
            {
                "complete": complete,
                "predictions": {k: v["holds"] for k, v in predictions.items()},
                "invalid_runs": verdict["invalid_runs"],
            },
            indent=1,
        )
    )


def write_report(
    path: Path, verdict: dict[str, Any], runs: dict[str, dict[str, Any]], rounds: list[int]
) -> None:
    """セルごとの表（p に対する曲線を P と C で並べる）・予測の照合・無効な実行を Markdown にする．"""
    lines = [
        "# d0010 D3：同時の質問の数と PC ごとの負荷・通信量（自動生成．scripts/d0010/d3_verdict.py）",
        "",
    ]
    if verdict["ignored_gates"]:
        lines.append(
            f"**事後の感度（verdict_revised）**：ゲート {verdict['ignored_gates']} を有効性の判定に使わない．事前登録の判定ではない．"
        )
        lines.append("")
    lines.append(f"完了（8 セルの全てで有効なラウンド 2 以上）: **{verdict['complete']}**")
    lines += [
        "",
        "閉じたループ（前の問が終わってから次を送る．考える時間 0）の p 本の値．範囲はラウンドの（最大 − 最小）÷ 中央値．",
        "",
    ]
    header = "| 構成 | p | 有効ラウンド | X (問/秒) | X_W | e2e p50 (s) | p95 | p99 | B_q (KB/問) | I_cpu | I_gpu | I_net | I_req | s_cpu | 揺れ |"
    lines += [header, "|" + "---|" * 15]
    for kind in KINDS:
        for par in PS:
            c = verdict["cells"][f"{kind}{par}"]
            if c["n_valid_rounds"] == 0:
                lines.append(
                    f"| {kind.upper()} | {par} | 0 | - | - | - | - | - | - | - | - | - | - | - | - |"
                )
                continue
            noisy = ",".join(k for k in ("X", "e2e_p50", "B_q") if c[k]["noisy"]) or "-"
            lines.append(
                f"| {kind.upper()} | {par} | {c['n_valid_rounds']} | {c['X']['median']:.3f} [{c['X']['range_ratio']:.1%}] | {c['X_W']['median']:.3f} "
                f"| {c['e2e_p50']['median']:.2f} | {c['e2e_p95']['median']:.1f} | {c['e2e_p99']['median']:.1f} | {c['B_q']['median'] / 1000:.1f} "
                f"| {c['I_cpu']['median']:.2f} | {c['I_gpu']['median']:.2f} | {c['I_net']['median']:.2f} | {c['I_req']['median']:.2f} | {c['s_cpu']['median']:.3f} | {noisy} |"
            )
    lines += ["", "## 予測の照合（判定ではない．全ての有効なラウンドで成り立つときだけ一致）", ""]
    for name, p in verdict["predictions"].items():
        lines.append(
            f"- {name}: holds={p['holds']} {json.dumps(p.get('per_round', p.get('per_kind')), ensure_ascii=False)}"
        )
    lines += [
        "",
        f"C の X(60) ÷ X(30)（ラウンドごと．書くだけ）: {verdict['C_X60_over_X30_per_round']}",
        "",
    ]
    lines += ["## 無効な実行", ""]
    for name in verdict["invalid_runs"]:
        failed = [g for g, ok in verdict["gates"][name].items() if not ok]
        lines.append(f"- {name}: {failed}")
    if not verdict["invalid_runs"]:
        lines.append("- なし")
    lines += ["", "## 熱の減速の印（窓の 10% 超）", ""]
    flagged = {
        n: r["metrics"]["thermal_flagged_hosts"]
        for n, r in runs.items()
        if r["metrics"]["thermal_flagged_hosts"]
    }
    lines.append(json.dumps(flagged, ensure_ascii=False) if flagged else "- なし")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
