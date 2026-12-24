"""Iteration 67（p2p.probe_query_rewrite）：質問の書き換えで bm25_probe の持ち主の特定（hit@3）を上げる試みのオフラインの評価．

使い方（リポジトリの直下．駆動は scripts/p2p_rewrite/rewrite_chain.sh．gpu4 の GPU は使わない．運用ルール 8・14）:
    uv run python scripts/p2p_rewrite/rewrite_eval.py generate --split dev|holdout3 --kind kw|q2d --ollama-url URL...  # wafl500〜509 の Ollama で書き換えを生成
    uv run python scripts/p2p_rewrite/rewrite_eval.py embed --split dev|holdout3 --host wafl500 [--host ...]           # q2d・hyde の埋め込みを wafl の GPU で作る
    uv run python scripts/p2p_rewrite/rewrite_eval.py offline-hit --split dev|holdout3 --kinds orig,kw,q2d,hyde      # d1_offline_h4.py と同じ選択の関数で hit@3
    uv run python scripts/p2p_rewrite/rewrite_eval.py select-dev                                                      # G-X・T* の選択・G-D（g_d.json）
    uv run python scripts/p2p_rewrite/rewrite_eval.py g0                                                              # G0（dev の hit@3・H3 の G-OFF）
    uv run python scripts/p2p_rewrite/rewrite_eval.py verdict                                                         # verdict.json（G-D を通らなければ棄却（dev））
出力は results/p2p_probe_query_rewrite/ の下だけ．既存の results・artifacts の queries/ は書き換えない．
選択の関数は summary_build.build・scripts/d0010/d1_offline_h4.py と同じ（質問の語 ∪ 書き換えの語・埋め込みだけを差し替える）．
統計は既存の実装（atrium.verdict.paired_bootstrap_ci）．
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue
from typing import Any

import httpx
import numpy as np

from atrium import query_rewrite as qr
from atrium.advert_eval import QuerySet, score_flood_dense
from atrium.arrays import F32Array, F64Array
from atrium.config import load_config
from atrium.device_probe_eval import device_index_of_inbox
from atrium.frontier_eval import EnronqaBase
from atrium.frontier_methods import (
    bm25_scores,
    cori_scores,
    cori_weights,
    device_first_stage,
    term_index,
    top_devices,
    zscore_masked,
    zscore_rows,
)
from atrium.manifest import read_placement
from atrium.owner_score_eval import load_extra_query_set
from atrium.paths import dataset_paths
from atrium.routing.advert import tokenize, top_m
from atrium.summary_build import BM25_PROBE_OWNER_M, TERM_SIZE
from atrium.verdict import paired_bootstrap_ci

OUT = Path("results/p2p_probe_query_rewrite")
REWRITES = OUT / "rewrites"
OFFLINE = OUT / "offline"
PLACEMENT = Path(
    "results/d0010_e3_h3_p_rrf_r2/placement.json"
)  # dev の C*・H3 の P-rrf と同じ配置（cmp で確かめた）
GEN_MODEL = "llama3.1:8b"
PROBE_D = 24
SEED = 67
BOOTSTRAP_SAMPLES = 10_000
GD_MIN_DIFF = 0.005
TSTAR_TOLERANCE = 0.002
COST_ORDER = ("kw", "q2d", "hyde")  # 費用の小さい順（T* の同点の扱い）
DEV_HIT3_EXPECTED = 0.9261
DEV_HIT3_TOL = 0.0005
G_OFF_MIN = 0.99
G_RW_MAX_FAIL = 0.01
OLLAMA_TIMEOUT_S = 300.0
EMBED_IMAGE = "localhost:5000/atrium-full:latest"
REMOTE_HF = "$HOME/.cache/huggingface/hub"
REMOTE_ATRIUM = "/home/denjo/workspace/ktakahashi/atrium"
SSH = ("ssh", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15")


def load_split(split: str) -> tuple[Any, Any, QuerySet]:
    """設定・データのパス・質問の集合（dev か holdout3）を読む."""
    from atrium.advert_eval import load_query_set

    cfg = load_config(Path("config.yaml"))
    paths = dataset_paths(Path("artifacts"), "enronqa")
    qset = (
        load_query_set(cfg, paths, "dev")
        if split == "dev"
        else load_extra_query_set(cfg, paths, split)
    )
    return cfg, paths, qset


def rewrite_path(split: str, kind: str) -> Path:
    """書き換えの JSONL（問ごと）の置き場所."""
    return REWRITES / f"{split}_{kind}.jsonl"


def read_rewrites(split: str, kind: str) -> dict[str, dict[str, Any]]:
    """保存した書き換えを qid → 行で読む（無ければ空）."""
    path = rewrite_path(split, kind)
    if not path.exists():
        return {}
    return {r["qid"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def chat_once(url: str, kind: str, question: str) -> str:
    """Ollama の /api/chat に 1 回送り，整えた出力を返す（失敗は例外）."""
    payload = {
        "model": GEN_MODEL,
        "messages": qr.build_messages(kind, question),
        "stream": False,
        "think": False,
        "options": {
            "temperature": 0,
            "num_ctx": qr.OLLAMA_NUM_CTX,
            "num_predict": qr.NUM_PREDICT[kind],
        },
    }
    resp = httpx.post(f"{url}/api/chat", json=payload, timeout=OLLAMA_TIMEOUT_S)
    resp.raise_for_status()
    return qr.clean_output(kind, str(resp.json()["message"]["content"]))


def cmd_generate(args: argparse.Namespace) -> int:
    """未生成の問を Ollama（ホストごとに 1 スレッド）へ配り，書き換えを JSONL へ追記する（空・失敗は 1 回送り直し，なお失敗なら空）."""
    _, _, qset = load_split(args.split)
    kind = args.kind
    done = set(read_rewrites(args.split, kind))
    todo: Queue[tuple[str, str]] = Queue()
    for qid, text in zip(qset.qids, qset.texts, strict=True):
        if qid not in done:
            todo.put((qid, text))
    REWRITES.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    out = rewrite_path(args.split, kind).open("a", encoding="utf-8")

    def worker(url: str) -> None:
        while True:
            try:
                qid, text = todo.get_nowait()
            except Empty:
                return
            rewrite, error, attempts = "", None, 0
            for attempt in (1, 2):
                attempts = attempt
                try:
                    rewrite = chat_once(url, kind, text)
                    error = None
                except httpx.HTTPError as exc:
                    rewrite, error = "", repr(exc)
                if rewrite:
                    break
            row = {
                "qid": qid,
                "question": text,
                "rewrite": rewrite,
                "attempts": attempts,
                "error": error,
            }
            with lock:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()

    with ThreadPoolExecutor(max_workers=len(args.ollama_url)) as pool:
        list(pool.map(worker, args.ollama_url))
    out.close()
    rows = read_rewrites(args.split, kind)
    failed = sum(1 for r in rows.values() if not r["rewrite"])
    print(f"{args.split} {kind}: {len(rows)}/{len(qset.qids)} rewritten, {failed} empty")
    return 0 if len(rows) == len(qset.qids) else 3


def run_embed_on_host(
    host: str, queries: Sequence[str], texts: Sequence[str]
) -> tuple[F32Array, F32Array]:
    """wafl の GPU の PC の container で埋め込む（入力を一時ディレクトリへ送り，out.npz を取り戻す．既存のファイル・モデルは変えない）."""
    remote_dir = f"/tmp/rw_embed_{host}"
    with tempfile.TemporaryDirectory() as tmp:
        local_in = Path(tmp) / "in.json"
        local_in.write_text(
            json.dumps({"queries": list(queries), "texts": list(texts)}), encoding="utf-8"
        )
        worker = Path(__file__).with_name("embed_worker.py")
        subprocess.run([*SSH, host, f"mkdir -p {remote_dir}"], check=True)
        subprocess.run(
            ["scp", "-q", str(local_in), str(worker), f"{host}:{remote_dir}/"], check=True
        )
        docker = (
            f"docker run --rm --runtime nvidia -e NVIDIA_VISIBLE_DEVICES=all --user $(id -u):$(id -g) -e HOME=/tmp "
            f"-e HF_HUB_OFFLINE=1 -v {REMOTE_ATRIUM}/hf-cache/hub:/cache/huggingface/hub:ro -e HF_HOME=/cache/huggingface "
            f"-v {remote_dir}:/work {EMBED_IMAGE} python /work/embed_worker.py"
        )
        subprocess.run([*SSH, host, docker], check=True)
        subprocess.run(
            ["scp", "-q", f"{host}:{remote_dir}/out.npz", str(Path(tmp) / "out.npz")], check=True
        )
        subprocess.run(
            [
                *SSH,
                host,
                f"rm -f {remote_dir}/in.json {remote_dir}/out.npz {remote_dir}/embed_worker.py",
            ],
            check=True,
        )
        stored = np.load(Path(tmp) / "out.npz")
        return np.asarray(stored["queries"], np.float32), np.asarray(stored["texts"], np.float32)


def cmd_embed(args: argparse.Namespace) -> int:
    """q2d の「質問 ＋ 疑似のメール」（質問の接頭辞）と hyde の疑似のメール（接頭辞なし）の埋め込みを作って .npy へ置く."""
    _, _, qset = load_split(args.split)
    rows = read_rewrites(args.split, "q2d")
    missing = [q for q in qset.qids if q not in rows]
    if missing:
        print(f"{len(missing)} questions have no q2d rewrite yet", file=sys.stderr)
        return 3
    pseudo = [rows[q]["rewrite"] for q in qset.qids]
    queries = [qr.question_plus_rewrite(t, p) for t, p in zip(qset.texts, pseudo, strict=True)]
    q_emb, doc_emb = run_embed_on_host(args.host[0], queries, pseudo)
    np.save(REWRITES / f"{args.split}_q2d_emb.npy", q_emb)
    np.save(REWRITES / f"{args.split}_hyde_doc_emb.npy", doc_emb)
    print(f"{args.split}: embedded {len(queries)} on {args.host[0]}")
    return 0


def probe_inputs(
    qset: QuerySet, split: str, kind: str
) -> tuple[list[list[str]], F32Array, dict[str, float]]:
    """型ごとの probe の語の列と埋め込み，書き換えの記述統計（空の数・平均の語数・作り話の率）を返す."""
    base_tokens = [tokenize(t) for t in qset.texts]
    if kind == "orig":
        return base_tokens, qset.emb, {}
    rows = read_rewrites(split, "kw" if kind == "kw" else "q2d")
    if len(rows) < len(qset.qids):
        raise ValueError(f"{split} {kind}: rewrites incomplete ({len(rows)}/{len(qset.qids)})")
    rewrites = [rows[q]["rewrite"] for q in qset.qids]
    tokens = [qr.rewrite_terms(t, r) for t, r in zip(qset.texts, rewrites, strict=True)]
    empty = np.asarray([not r for r in rewrites])
    if kind == "kw":
        emb = qset.emb
    elif kind == "q2d":
        emb = np.load(REWRITES / f"{split}_q2d_emb.npy")
        emb = np.where(empty[:, None], qset.emb, emb).astype(np.float32)
    else:
        doc = np.load(REWRITES / f"{split}_hyde_doc_emb.npy")
        emb = np.where(empty[:, None], qset.emb, qr.hyde_embedding(qset.emb, doc)).astype(
            np.float32
        )
    stats = {
        "n_empty_rewrite": float(empty.sum()),
        "mean_added_terms": statistics.fmean(
            len(tk) - len(set(b)) for tk, b in zip(tokens, base_tokens, strict=True)
        ),
        "mean_query_terms": statistics.fmean(len(tk) for tk in tokens),
        "fabrication_rate": statistics.fmean(
            qr.is_fabricated(t, r) for t, r in zip(qset.texts, rewrites, strict=True)
        ),
    }
    return tokens, emb, stats


def cmd_offline_hit(args: argparse.Namespace) -> int:
    """d1_offline_h4.py と同じ選択（D ＝ 24・m ＝ 3）を，質問の語と埋め込みだけ差し替えて当て，hit@3 などを書く."""
    cfg, paths, qset = load_split(args.split)
    base = EnronqaBase(cfg, paths, Path("artifacts/enronqa/frontier"))
    placement = read_placement(PLACEMENT)
    device_of_source = device_index_of_inbox(base.names, placement)
    data = base.data(device_of_source, "n30")
    weights, cf = cori_weights(data, TERM_SIZE)
    vocab = term_index(data)["vocab"]
    gold = np.asarray(qset.gold)
    banks = [base.names[g] for g in qset.gold]
    OFFLINE.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict[str, float]] = {}
    for kind in args.kinds.split(","):
        tokens, emb, stats = probe_inputs(qset, args.split, kind)
        key = f"{args.split}_{kind}"
        data.q_tokens[key] = tokens
        data.q_emb[key] = emb
        data.second[key] = score_flood_dense(emb, base.inboxes)
        terms = cori_scores(vocab, weights, cf, tokens)
        hybrid = zscore_rows(terms) + cfg.routing.summary_weight * zscore_rows(
            device_first_stage(data, key, "body")
        )
        mask = top_devices(hybrid, PROBE_D, device_of_source)
        fused = zscore_masked(data.second[key], mask) + cfg.routing.bm25_weight * zscore_masked(
            bm25_scores(data, key, "published"), mask
        )
        fused_masked = np.where(mask, fused, -np.inf)
        selection = {
            qid: top_m(base.names, row.tolist(), BM25_PROBE_OWNER_M)
            for qid, row in zip(qset.qids, fused_masked, strict=True)
        }
        hit = np.asarray([b in selection[q] for q, b in zip(qset.qids, banks, strict=True)])
        in_first = mask[np.arange(len(gold)), gold]
        np.savez_compressed(
            OFFLINE / f"{key}.npz", qids=np.asarray(qset.qids), hit=hit, in_first=in_first
        )
        (OFFLINE / f"{key}_selection.json").write_text(
            json.dumps(selection, ensure_ascii=False), encoding="utf-8"
        )
        summary[kind] = {
            "n_questions": float(len(qset.qids)),
            "hit3": float(hit.mean()),
            "owner_in_first_stage": float(in_first.mean()),
            **stats,
        }
    path = OFFLINE / f"offline_{args.split}.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps({**previous, **summary}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


def read_hit(split: str, kind: str) -> tuple[list[str], F64Array]:
    """保存した問ごとの hit（0/1）を読む."""
    stored = np.load(OFFLINE / f"{split}_{kind}.npz")
    return [str(q) for q in stored["qids"]], np.asarray(stored["hit"], dtype=np.float64)


def cmd_select_dev(_: argparse.Namespace) -> int:
    """G-X（3 型の dev の値）・T* の選択・G-D を書く."""
    table = json.loads((OFFLINE / "offline_dev.json").read_text(encoding="utf-8"))
    kinds = [k for k in COST_ORDER if k in table]
    best = max(table[k]["hit3"] for k in kinds)
    tstar = next(k for k in kinds if best - table[k]["hit3"] <= TSTAR_TOLERANCE)
    qids, hit_orig = read_hit("dev", "orig")
    qids_t, hit_t = read_hit("dev", tstar)
    if qids != qids_t:
        raise ValueError("dev qids differ between orig and T*")
    diff = hit_t - hit_orig
    lo, hi = paired_bootstrap_ci(diff, BOOTSTRAP_SAMPLES, SEED)
    passed = bool(diff.mean() >= GD_MIN_DIFF and lo > 0)
    (OUT / "dev_selection.json").write_text(
        json.dumps(
            {
                "table": table,
                "tstar": tstar,
                "best_hit3": best,
                "rule": "max hit3; ties within 0.002 -> kw<q2d<hyde",
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    g_d = {
        "tstar": tstar,
        "hit3_orig": float(hit_orig.mean()),
        "hit3_tstar": float(hit_t.mean()),
        "diff": float(diff.mean()),
        "ci95": [lo, hi],
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": SEED},
        "n_changed_questions": int((diff != 0).sum()),
        "n_gain": int((diff > 0).sum()),
        "n_loss": int((diff < 0).sum()),
        "passed": passed,
        "per_kind_diff": {k: float(read_hit("dev", k)[1].mean() - hit_orig.mean()) for k in kinds},
    }
    (OUT / "g_d.json").write_text(json.dumps(g_d, indent=1), encoding="utf-8")
    print(json.dumps(g_d, indent=1))
    return 0


def cmd_g0(_: argparse.Namespace) -> int:
    """G0：元の質問の dev の hit@3 と，H3 のオフラインの選択と E3 の P-rrf の実機の候補の一致（G-OFF）."""
    out: dict[str, Any] = {}
    _qids, hit = read_hit("dev", "orig")
    out["dev_hit3_orig"] = float(hit.mean())
    out["dev_hit3_ok"] = abs(float(hit.mean()) - DEV_HIT3_EXPECTED) <= DEV_HIT3_TOL
    selection = json.loads((OFFLINE / "holdout3_orig_selection.json").read_text(encoding="utf-8"))
    for run in ("r2", "r3"):
        path = Path(f"results/d0010_e3_h3_p_rrf_{run}/results.jsonl")
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        same = [
            set(selection[r["qid"]]) == set(r["owner_answer"]["candidate_sources"])
            for r in rows
            if r["qid"] in selection and r.get("owner_answer")
        ]
        out[f"n_rows_without_owner_answer_{run}"] = sum(1 for r in rows if not r.get("owner_answer"))
        out[f"g_off_{run}"] = statistics.fmean(same)
        out[f"g_off_{run}_n"] = len(same)
    out["g_off_ok"] = all(out[f"g_off_{r}"] >= G_OFF_MIN for r in ("r2", "r3"))
    out["note"] = (
        "Delta_Q (-0.0125, 2-stage [-0.0281, +0.0029]) is reproduced only if G-D passes (not computed here)"
    )
    (OUT / "g0.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def cmd_verdict(_: argparse.Namespace) -> int:
    """verdict.json：G-D を通らなければ「棄却（dev）」．通れば H3 の実機へ進む（この段では実機の判定は作らない）."""
    g_d = json.loads((OUT / "g_d.json").read_text(encoding="utf-8"))
    verdict = {
        "g_d_passed": g_d["passed"],
        "decision": "pending_h3" if g_d["passed"] else "reject_dev",
        "label": "決まらない（H3 の実機が必要）" if g_d["passed"] else "棄却（dev）",
        "tstar": g_d["tstar"],
        "g_d": g_d,
    }
    (OUT / "verdict.json").write_text(
        json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    """サブコマンドを振り分ける."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("generate")
    p.add_argument("--split", required=True, choices=["dev", "holdout3"])
    p.add_argument("--kind", required=True, choices=["kw", "q2d"])
    p.add_argument("--ollama-url", action="append", required=True)
    p.set_defaults(fn=cmd_generate)
    p = sub.add_parser("embed")
    p.add_argument("--split", required=True, choices=["dev", "holdout3"])
    p.add_argument("--host", action="append", required=True)
    p.set_defaults(fn=cmd_embed)
    p = sub.add_parser("offline-hit")
    p.add_argument("--split", required=True, choices=["dev", "holdout3"])
    p.add_argument("--kinds", default="orig,kw,q2d,hyde")
    p.set_defaults(fn=cmd_offline_hit)
    for name, fn in (("select-dev", cmd_select_dev), ("g0", cmd_g0), ("verdict", cmd_verdict)):
        sub.add_parser(name).set_defaults(fn=fn)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
