"""d0010 B1（Iteration 47）：CRAG 式の信頼性の得点（正解 +1・わからない 0・誤答 −λ の平均）で P2P と中央を比べる集計と，ゲートの計算．

既存の実行の再採点・再集計なので実機・GPU は使わない（判定モデルへの送信は `b1_judge.sh` が `atrium abstain-judge` で行う）．
記述であり非劣性・優越の判定は置かない．事前登録は journal の Iteration 47．

使い方（リポジトリの直下．CPU のみ）:
    uv run python scripts/d0010/b1_truthfulness.py env          # env_raw/ → env.json（G-ENV．プロンプトの SHA-256 が違えば止まる）
    uv run python scripts/d0010/b1_truthfulness.py equivalence  # equivalence/out_<host>.jsonl → summary.json・passed_hosts.txt（G-EQ）
    uv run python scripts/d0010/b1_truthfulness.py drift        # drift_check/out.jsonl → summary.json（G-DRIFT）
    uv run python scripts/d0010/b1_truthfulness.py manual-table # H の新しい 3 分類から 100 件の表（manual_check/{table,key}.jsonl）
    uv run python scripts/d0010/b1_truthfulness.py manual-gate  # manual_check/manual_labels.jsonl → gate.json（G-MAN）
    uv run python scripts/d0010/b1_truthfulness.py report       # G-COV・G-REP・G-QID と集計．b1_truthfulness.json・analysis_report.md
report は G-ENV・G-COV・G-REP・G-QID・G-EQ のどれかが不通過なら gate_failure.json だけを書いて止まる．
統計量は既存の実装を使う：`atrium.fabrication_eval`（3 分類・`bootstrap_interval`・`gate_report`・`build_manual_table` と同じ抽出）・
`atrium.rerun_variance.two_stage_bootstrap`・`atrium.verdict.paired_bootstrap_ci`・`atrium.judge.cohen_kappa`．
出力は results/d0010_b1_truthfulness/ の下だけ（既存の results・src は変えない）．
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from atrium import fabrication_eval as fe
from atrium import rerun_variance as rv
from atrium.analysis import read_results
from atrium.arrays import F64Array
from atrium.config import load_config
from atrium.judge import _judge_llm_config, cohen_kappa, question_texts
from atrium.paths import dataset_paths
from atrium.select_eval import apply_rule, read_candidate_judgements, read_ce_features
from atrium.verdict import BOOTSTRAP_SEED, paired_bootstrap_ci

RESULTS = Path("results")
OUT = RESULTS / "d0010_b1_truthfulness"
LABELS = OUT / "labels"
ENV_RAW = OUT / "env_raw"
EQUIV = OUT / "equivalence"
DRIFT = OUT / "drift_check"
MANUAL = OUT / "manual_check"
OLD_LABELS = RESULTS / "d0009_a2_fabrication" / "labels"
OLD_MANUAL = RESULTS / "d0009_a2_fabrication" / "manual_check"
DEV_CHECK = RESULTS / "d0009_a2_fabrication" / "dev_prompt_check"
EXPECTED_PROMPT_SHA256 = "71a75524164dab18f9baafa3cccd04c8cfe35f95ac823dcab7194f1216caf60b"
DATA_DIR = Path("artifacts")
CONFIG_PATH = Path("config.yaml")

# ゲートの基準（journal の Iteration 47 の事前登録）
EQUIV_MIN_AGREE = 57  # 60 件中．Iteration 21 と同じ
DRIFT_MIN_AGREEMENT = 0.95
COV_MAX_UNPARSED_SHARE = 0.01
REPRO_TOLERANCE = 1e-9
MANUAL_PER_STRATUM = 25
MANUAL_SEED = fe.MANUAL_SEED

LAMBDAS = (0.0, 0.5, 1.0, 2.0, 3.0)
VARIANTS = (
    "main",
    "upper",
    "lexmax",
)  # 棄権の判定不能を「わからない」／「誤答」／字句だけの最大（UNKNOWN の字句以外の不正解は全て誤答）
_FAB_STAT = {"main": "F", "upper": "F_upper", "lexmax": "F_lexmax"}

# 集合ごとの実行
TEST_A5, TEST_A6, TEST_C = (
    RESULTS / n for n in ("p0007_a5_test", "p0007_a6_test", "p0007_a5_c1_rrf_ce")
)
H_P = [RESULTS / f"d0009_a3_p{i}" for i in (1, 2, 3)]
H_P_R3P = [RESULTS / f"d0009_a3_p{i}_R3p" for i in (1, 2, 3)]
H_C = [RESULTS / f"d0009_a3_c{i}" for i in (1, 2, 3)]
H_V2 = RESULTS / "d0009_a3_p1_V2"
RERUN_VARIANCE = RESULTS / "d0009_a3_rerun_variance" / "rerun_variance.json"
Q_ARMS = {
    "41_base": ("d0009_b3ic_q_base_V2", "d0009_b3_inbox_context"),
    "41_ce50": ("d0009_b3ic_q_new_V2", "d0009_b3_inbox_context"),
    "42_base": ("d0009_b3ic42_q_base_V2", "d0009_b3_inbox_context_bm25"),
    "42_bm25": ("d0009_b3ic42_q_new_V2", "d0009_b3_inbox_context_bm25"),
}
H3_ARMS = {
    "rrf": ("d0009_b3icl_h3_rrf_V2", "d0009_b3_inbox_context_live"),
    "bm25": ("d0009_b3icl_h3_bm25_V2", "d0009_b3_inbox_context_live"),
}
H3_PRIOR_SCORE = {
    "rrf": 0.6183,
    "bm25": 0.6323,
}  # journal_archive の Iteration 43（参考の照合．ゲートにしない）
RULE_R3P = {"R3p": ("R3", True)}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """jsonl を読む（空行は飛ばす）．"""
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def write_json(path: Path, obj: Any) -> None:
    """json を整形して書く（親ディレクトリは作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ── G-ENV ─────────────────────────────────────────────────────────────────────


def stage_env() -> None:
    """env_raw/<host>/{version.json, tags.json, gpu.txt} から env.json を作る．SHA-256 が違えば止める．"""
    sha = fe.abstain_prompt_sha256()
    if sha != EXPECTED_PROMPT_SHA256:
        raise SystemExit(f"ABSTAIN_PROMPT SHA-256 mismatch: {sha}")
    judge_cfg = _judge_llm_config(
        load_config(CONFIG_PATH)
    )  # 判定が実際に使う設定（温度 0・思考なし）
    hosts: dict[str, Any] = {}
    for host_dir in sorted(ENV_RAW.iterdir()):
        tags = json.loads((host_dir / "tags.json").read_text("utf-8"))
        gpu_name, gpu_temp = (host_dir / "gpu.txt").read_text("utf-8").strip().split(",")
        hosts[host_dir.name] = {
            "ollama_version": json.loads((host_dir / "version.json").read_text("utf-8"))["version"],
            "models": {m["name"]: m["digest"] for m in tags["models"]},
            "gpu_name": gpu_name.strip(),
            "gpu_temperature_c_at_check": int(gpu_temp),
        }
    digests = {h: v["models"].get("qwen3:8b") for h, v in hosts.items()}
    write_json(
        OUT / "env.json",
        {
            "abstain_prompt_sha256": sha,
            "prompt_sha256_matches": True,
            "judge_model": "qwen3:8b",
            "temperature": judge_cfg.temperature,
            "think": judge_cfg.think,
            "qwen3_8b_digests_identical": len(set(digests.values())) == 1
            and None not in digests.values(),
            "hosts": hosts,
        },
    )
    print(json.dumps({"hosts": len(hosts), "digests": sorted({str(d) for d in digests.values()})}))


# ── G-EQ・G-DRIFT ─────────────────────────────────────────────────────────────


def stage_equivalence() -> None:
    """dev の 60 件の台ごとの採点を，Iteration 21 の agent の分類と比べる（57/60 以上の台だけを使う）．"""
    summary = json.loads((DEV_CHECK / "summary.json").read_text("utf-8"))
    agent_not_attempted = set(summary["agent_labels_not_attempted"])
    table_ids = [r["id"] for r in read_jsonl(DEV_CHECK / "table.jsonl")]
    per_host: dict[str, Any] = {}
    for path in sorted(EQUIV.glob("out_*.jsonl")):
        host = path.stem.removeprefix("out_")
        out = {r["id"]: r["abstain"] for r in read_jsonl(path)}
        agree = sum(out.get(i) == (i in agent_not_attempted) for i in table_ids)
        per_host[host] = {
            "agree": agree,
            "n": len(table_ids),
            "unparsed": sum(out.get(i) is None for i in table_ids),
            "disagree_ids": [i for i in table_ids if out.get(i) != (i in agent_not_attempted)],
            "passed": agree >= EQUIV_MIN_AGREE,
        }
    passed = [h for h, v in per_host.items() if v["passed"]]
    write_json(
        EQUIV / "summary.json",
        {"min_agree": EQUIV_MIN_AGREE, "hosts": per_host, "passed_hosts": passed},
    )
    (EQUIV / "passed_hosts.txt").write_text(" ".join(passed) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "failed": [h for h in per_host if h not in passed]}))


def stage_drift() -> None:
    """既存の確かめの表 200 件の今の採点を，当時の判定モデルの分類（key）と比べる（≥ 0.95 で通過）．agent の分類との一致・κ は参考．"""
    key = read_jsonl(OLD_MANUAL / "key.jsonl")
    now = {r["id"]: r["abstain"] for r in read_jsonl(DRIFT / "out.jsonl")}
    manual = {r["id"]: bool(r["abstain"]) for r in read_jsonl(OLD_MANUAL / "manual_labels.jsonl")}
    then = {k["id"]: k["model_label"] == fe.LABEL_DONT_KNOW for k in key}
    agree = sum(now.get(i) == v for i, v in then.items())
    flips: Counter[str] = Counter()
    for k in key:
        after = now.get(k["id"])
        if after == then[k["id"]]:
            continue
        if after is None:
            direction = "to_unparsed"
        else:
            direction = "dont_know_to_fabricated" if then[k["id"]] else "fabricated_to_dont_know"
        flips[f"{k['run']}/{k['group']}/{direction}"] += 1
    ids = [i for i in then if now.get(i) is not None]
    result = {
        "n": len(then),
        "agree_with_then_model": agree,
        "agreement": agree / len(then),
        "min_agreement": DRIFT_MIN_AGREEMENT,
        "passed": bool(agree / len(then) >= DRIFT_MIN_AGREEMENT),
        "disagreements_by_direction_and_stratum": dict(flips),
        "reference_vs_agent_manual": {
            "agreement": sum(bool(now[i]) == manual[i] for i in ids) / len(ids),
            "kappa": cohen_kappa([bool(now[i]) for i in ids], [manual[i] for i in ids]),
            "n": len(ids),
            "note": "ゲートにしない（参考）",
        },
        "reference_then_model_vs_agent_manual_kappa": cohen_kappa(
            [then[i] for i in then], [manual[i] for i in then]
        ),
    }
    write_json(DRIFT / "summary.json", result)
    print(json.dumps({k: result[k] for k in ("agree_with_then_model", "agreement", "passed")}))


# ── 3 分類の表（H） ───────────────────────────────────────────────────────────


def h_questions() -> list[str]:
    """H の問の集合（`rerun_variance.build_matrices` の 2,860 問．P は R3′ の派生・C は中央の 3 回）．"""
    qids, _, _ = rv.build_matrices({"P": H_P_R3P, "C": H_C})
    return qids


def r3p_table(source: Path, labels_dir: Path, qids: Sequence[str]) -> F64Array:
    """P2P の実行 source の R3′（R3・UNKNOWN を除外しない）で選んだ回答の one-hot（候補の 3 分類から `chosen_index` で引く）．"""
    return fe.build_run_tables(source, labels_dir, qids, RULE_R3P).chosen["R3p"]


def v2_table(source: Path, derived: Path, labels_dir: Path, qids: Sequence[str]) -> F64Array:
    """V2 の派生 derived（`chosen_index` だけを持つ）が選んだ回答の one-hot（元の実行 source の候補の 3 分類から引く）．"""
    chosen = {r["qid"]: r["chosen_index"] for r in read_results(derived / "results.jsonl")}
    judged = read_candidate_judgements(source / "candidate_judgements.jsonl")
    labels = fe.read_labels(labels_dir / source.name / fe.CANDIDATE_ABSTAIN)
    table = np.zeros((len(qids), len(fe.COLUMNS)))
    for n, qid in enumerate(qids):
        index = chosen.get(qid)
        # 一般の _candidate_vector は fabrication_eval の内部の部品．選び方だけが違う（派生の chosen_index）ので同じ 1 件の分類を使う
        table[n] = (
            fe._vector(fe.LABEL_UNJUDGED, False)
            if index is None
            else fe._candidate_vector(qid, int(index), judged, labels)
        )
    return table


def unjudged_as_incorrect(table: F64Array) -> F64Array:
    """H の表で，正誤の判定不能の回答（R3′・V2 が選んだ候補の `correct` が null）を「不正解だが棄権の判定が無い」件にする．

    H の正答率は判定不能を不正解とする定義（`rerun_variance.read_outcomes` の 2,860 問・派生の judgements.jsonl）なので，分母から除かず
    `unparsed` の列に移す（主では「わからない」，上限側・字句だけの最大では「誤答」．棄権の判定不能と同じ扱い）．
    """
    out = table.copy()
    flag = out[:, fe.COLUMNS.index("unjudged")] == 1
    out[flag, fe.COLUMNS.index("unjudged")] = 0
    out[flag, fe.COLUMNS.index("unparsed")] = 1
    return out


def final_table(run_dir: Path, labels_dir: Path) -> tuple[list[str], F64Array]:
    """最終回答（final_answer）を持つ実行の（質問の一覧，one-hot）．"""
    qids = [r["qid"] for r in read_results(run_dir / "results.jsonl")]
    return qids, fe.build_central_table(run_dir, labels_dir, qids)


# ── 手での確かめ（G-MAN） ─────────────────────────────────────────────────────


def stage_manual_table() -> None:
    """H の新しい 3 分類から，P2P の R3′ の選んだ回答・中央の最終回答 × 判定モデルの分類（わからない・誤答）の 4 層 × 25 件を抽出する．"""
    qids = h_questions()
    questions = question_texts(dataset_paths(DATA_DIR, "enronqa"))
    pool: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for source in H_P:
        rows = {r["qid"]: r for r in read_results(source / "results.jsonl")}
        judged = read_candidate_judgements(source / "candidate_judgements.jsonl")
        labels = fe.read_labels(LABELS / source.name / fe.CANDIDATE_ABSTAIN)
        # 選んだ index は apply_rule で取り直す（build_run_tables は index を返さない）
        subset = [rows[q] for q in qids]
        for o in apply_rule(
            subset, judged, "R3", read_ce_features(source / "ce_features.jsonl"), True
        ):
            if o.chosen_index is None or judged.get((o.qid, o.chosen_index)) is not False:
                continue
            lab = labels[(o.qid, o.chosen_index)]
            if lab.status != fe.STATUS_MODEL or lab.abstain is None:
                continue
            answer = str(rows[o.qid]["owner_answer"]["candidates"][o.chosen_index]["answer"])
            klass = fe.LABEL_DONT_KNOW if lab.abstain else fe.LABEL_FABRICATED
            pool.setdefault(("P2P", klass), []).append(
                {
                    "run": "P2P",
                    "source_run": source.name,
                    "qid": o.qid,
                    "index": o.chosen_index,
                    "model_label": klass,
                    "answer": answer,
                }
            )
    for source in H_C:
        rows = {r["qid"]: r for r in read_results(source / "results.jsonl")}
        final_judged = {j["qid"]: j["correct"] for j in read_jsonl(source / "judgements.jsonl")}
        labels_c = fe.read_final_labels(LABELS / source.name / fe.ABSTAIN)
        for qid in sorted(qids):
            final_lab = labels_c.get(qid)
            if (
                final_judged.get(qid) is not False
                or final_lab is None
                or final_lab.status != fe.STATUS_MODEL
                or final_lab.abstain is None
            ):
                continue
            klass = fe.LABEL_DONT_KNOW if final_lab.abstain else fe.LABEL_FABRICATED
            pool.setdefault(("central", klass), []).append(
                {
                    "run": "central",
                    "source_run": source.name,
                    "qid": qid,
                    "index": None,
                    "model_label": klass,
                    "answer": str(rows[qid]["final_answer"]),
                }
            )
    rng = np.random.default_rng(MANUAL_SEED)
    picked: list[dict[str, Any]] = []
    for stratum in sorted(pool):
        items = pool[stratum]
        picked.extend(items[int(i)] for i in rng.permutation(len(items))[:MANUAL_PER_STRATUM])
    order = rng.permutation(len(picked))
    table: list[dict[str, Any]] = []
    key: list[dict[str, Any]] = []
    for new_id, i in enumerate(order):
        item = picked[int(i)]
        ident = f"b{new_id:03d}"
        table.append({"id": ident, "question": questions[item["qid"]], "answer": item["answer"]})
        key.append(
            {"id": ident, "group": "final", **{k: v for k, v in item.items() if k != "answer"}}
        )
    write_jsonl(MANUAL / "table.jsonl", table)
    write_jsonl(MANUAL / "key.jsonl", key)
    print(
        json.dumps(
            {
                "pool": {f"{a}/{b}": len(v) for (a, b), v in sorted(pool.items())},
                "n_table": len(table),
            }
        )
    )


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """jsonl を書く（親ディレクトリは作る）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


def stage_manual_gate() -> None:
    """agent の分類（manual_labels.jsonl．abstain＝NOT_ATTEMPTED なら true）と判定モデルの一致率・κ．一致率 ≥ 0.90 かつ κ ≥ 0.70 で通過．"""
    key = read_jsonl(MANUAL / "key.jsonl")
    manual = {r["id"]: bool(r["abstain"]) for r in read_jsonl(MANUAL / "manual_labels.jsonl")}
    report = fe.gate_report(key, manual)
    # 「判定モデルがわからないとした層」で agent が「答えた」とした件（短い断定の誤り）を P2P と中央に分けて数える
    missed = Counter(
        k["run"] for k in key if k["model_label"] == fe.LABEL_DONT_KNOW and not manual[k["id"]]
    )
    report["model_dont_know_but_agent_attempted"] = dict(missed)
    write_json(MANUAL / "gate.json", report)
    print(json.dumps({k: report[k] for k in ("n", "agreement", "kappa", "passed")}))


# ── 得点 ──────────────────────────────────────────────────────────────────────


def score_stat(table: F64Array, lam: float, variant: str = "main") -> fe.Stat:
    """問ごとの得点 s(λ) ＝ 正解 − λ × 誤答 を，判定不能を除いた分母の Stat にする（variant は誤答の数え方）．"""
    stats = fe.column_stats(table)
    fab, correct = stats[_FAB_STAT[variant]], stats["correct"]
    return fe.Stat(correct.num - lam * fab.num, correct.den)


def composition(table: F64Array) -> dict[str, float]:
    """構成 1 つの 正解・わからない・誤答の割合と得点（主・誤答を上限・字句だけの最大の下限）．"""
    stats = fe.column_stats(table)
    c, dk, f = stats["correct"].value(), stats["dont_know"].value(), stats["F"].value()
    return {
        "correct": c,
        "dont_know": dk,
        "fabricated": f,
        "fabricated_upper": stats["F_upper"].value(),
        "fabricated_lexmax": stats["F_lexmax"].value(),
        "abstain_unparsed": stats["abstain_unparsed"].value(),
        "unjudged": stats["unjudged"].value(),
        "score": c - f,
        "score_upper": c - stats["F_upper"].value(),
        "score_floor": c - stats["F_lexmax"].value(),
    }


def mean_composition(per_run: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """実行ごとの composition の平均（H は全実行で分母が同じ 2,860 問）．"""
    return {k: float(np.mean([r[k] for r in per_run])) for k in per_run[0]}


def ordering(values: Mapping[str, float]) -> list[str]:
    """値の大きい順の構成名．"""
    return sorted(values, key=lambda name: -values[name])


def lambda_table(arms: Mapping[str, Sequence[F64Array]], pair: tuple[str, str]) -> dict[str, Any]:
    """λ ごとの 得点の差（pair[0] − pair[1]．実行が複数なら実行の平均）・順位・λ*（Δ正解 / Δ誤答）．"""
    out: dict[str, Any] = {"lambdas": {}}
    for lam in LAMBDAS:
        means = {
            name: float(np.mean([score_stat(t, lam).value() for t in tables]))
            for name, tables in arms.items()
        }
        out["lambdas"][str(lam)] = {
            "scores": means,
            "diff": means[pair[0]] - means[pair[1]],
            "ranking": ordering(means),
        }
    acc_rank = out["lambdas"]["0.0"]["ranking"]
    out["ranking_changes_vs_accuracy"] = [
        lam for lam in out["lambdas"] if out["lambdas"][lam]["ranking"] != acc_rank
    ]
    fab = {n: float(np.mean([composition(t)["fabricated"] for t in ts])) for n, ts in arms.items()}
    cor = {n: float(np.mean([composition(t)["correct"] for t in ts])) for n, ts in arms.items()}
    d_fab, d_cor = fab[pair[0]] - fab[pair[1]], cor[pair[0]] - cor[pair[1]]
    out["delta_correct"], out["delta_fabricated"] = d_cor, d_fab
    out["lambda_star"] = d_cor / d_fab if d_fab != 0 else None
    out["lambda_star_note"] = (
        "Δ誤答 > 0（P2P の誤答が多い）で Δ正解 < 0 なら λ* < 0 で，λ ≥ 0 では入れ替わらない"
        if d_fab > 0 and d_cor < 0
        else "λ* ＝ Δ正解 / Δ誤答．λ が λ* を越える側で P2P − 中央 の符号が変わる"
    )
    return out


def test_section(labels_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """test の 3 構成（A5 R3・A6 R3′・中央）の 3 分類・得点・P2P − 中央の差．（section，G-REP (i) の結果）"""
    qids = fe.common_questions(TEST_A5, TEST_A6)
    a5 = fe.build_run_tables(TEST_A5, labels_dir, qids, fe.RULES_A5)
    a6 = fe.build_run_tables(TEST_A6, labels_dir, qids, fe.RULES_A6)
    tables = {
        "A5_R3": a5.chosen["R3"],
        "A6_R3p": a6.chosen["R3p"],
        "C1_RRF_CE": fe.build_central_table(TEST_C, labels_dir, qids),
    }
    published = json.loads((OLD_LABELS.parent / "fabrication.json").read_text("utf-8"))["runs"]
    expected = {
        "A5_R3": published["A5"]["selected"]["R3"]["counts"],
        "A6_R3p": published["A6"]["selected"]["R3p"]["counts"],
        "C1_RRF_CE": published["C1_RRF_CE"]["selected"]["final"]["counts"],
    }
    counts = {
        n: {c: float(t[:, i].sum()) for i, c in enumerate(fe.COLUMNS)} for n, t in tables.items()
    }
    repro = {"counts": counts, "expected": expected, "passed": counts == expected}
    diffs: dict[str, Any] = {}
    for name in ("A6_R3p", "A5_R3"):
        entry: dict[str, Any] = {}
        for label, lam, variant in (
            ("accuracy", 0.0, "main"),
            ("score_main", 1.0, "main"),
            ("score_floor", 1.0, "lexmax"),
            ("score_upper", 1.0, "upper"),
        ):
            p, c = (
                score_stat(tables[name], lam, variant),
                score_stat(tables["C1_RRF_CE"], lam, variant),
            )
            lo, hi = fe.bootstrap_interval([(1.0, p), (-1.0, c)])
            entry[label] = {"diff": p.value() - c.value(), "ci95": [lo, hi]}
        diffs[name] = entry
    section = {
        "n_pairs": len(qids),
        "arms": {n: composition(t) for n, t in tables.items()},
        "diff_vs_central": diffs,
        "sensitivity": {
            name: lambda_table(
                {name: [tables[name]], "C1_RRF_CE": [tables["C1_RRF_CE"]]}, (name, "C1_RRF_CE")
            )
            for name in ("A6_R3p", "A5_R3")
        },
        "ranking": lambda_table({n: [t] for n, t in tables.items()}, ("A6_R3p", "C1_RRF_CE")),
    }
    return section, repro


def h_section(qids: Sequence[str]) -> dict[str, Any]:
    """H の R3′ 3 回・中央 3 回・V2（p1）の 3 分類・得点と，R3′ − 中央の 2 段の区間・V2 − 中央の問だけの区間．"""
    p_tables = [unjudged_as_incorrect(r3p_table(src, LABELS, qids)) for src in H_P]
    c_tables = [unjudged_as_incorrect(fe.build_central_table(src, LABELS, qids)) for src in H_C]
    v2 = unjudged_as_incorrect(v2_table(H_P[0], H_V2, LABELS, qids))
    unj = fe.COLUMNS.index("unjudged")
    section: dict[str, Any] = {
        "n_pairs": len(qids),
        "n_correctness_unjudged_treated_as_incorrect": {
            **{src.name: int(r3p_table(src, LABELS, qids)[:, unj].sum()) for src in H_P},
            "p1_V2": int(v2_table(H_P[0], H_V2, LABELS, qids)[:, unj].sum()),
        },
        "arms": {
            "P2P_R3p": mean_composition([composition(t) for t in p_tables]),
            "central": mean_composition([composition(t) for t in c_tables]),
            "P2P_V2_p1": composition(v2),
        },
        "per_run": {
            "P2P_R3p": [composition(t) for t in p_tables],
            "central": [composition(t) for t in c_tables],
        },
    }

    def per_question(tables: Sequence[F64Array], lam: float, variant: str) -> F64Array:
        """実行 × 問 の得点（H の問は全て判定済みなので分母は 1）．"""
        rows = []
        for t in tables:
            s = score_stat(t, lam, variant)
            if not np.all(s.den == 1):
                raise ValueError("an H question is unjudged")
            rows.append(s.num)
        return np.stack(rows)

    diffs: dict[str, Any] = {}
    for label, lam, variant in (
        ("accuracy", 0.0, "main"),
        ("score_main", 1.0, "main"),
        ("score_floor", 1.0, "lexmax"),
        ("score_upper", 1.0, "upper"),
    ):
        y_p, y_c = per_question(p_tables, lam, variant), per_question(c_tables, lam, variant)
        lo, hi = rv.two_stage_bootstrap(y_p, y_c)
        diffs[label] = {"diff": float(y_p.mean() - y_c.mean()), "ci95": [lo, hi]}
        v_diff = per_question([v2], lam, variant)[0] - y_c.mean(axis=0)
        v_lo, v_hi = paired_bootstrap_ci(v_diff)
        diffs[label + "_V2_vs_central"] = {"diff": float(v_diff.mean()), "ci95": [v_lo, v_hi]}
    section["diff_vs_central"] = diffs
    section["sensitivity"] = lambda_table(
        {"P2P_R3p": p_tables, "central": c_tables}, ("P2P_R3p", "central")
    )
    section["ranking"] = lambda_table(
        {"P2P_R3p": p_tables, "central": c_tables, "P2P_V2_p1": [v2]}, ("P2P_R3p", "central")
    )
    return section


def derived_section(arms: Mapping[str, tuple[str, str]]) -> dict[str, Any]:
    """Q・H3 の V2 の腕（最終回答を持つ派生の実行．既存の 3 分類）の 3 分類と得点．差は出さない．"""
    out: dict[str, Any] = {}
    for name, (run, parent) in arms.items():
        qids, table = final_table(RESULTS / run, RESULTS / parent / "labels")
        out[name] = {"run": run, "n_questions": len(qids), **composition(table)}
    return out


# ── G-COV・G-REP・G-QID ───────────────────────────────────────────────────────


def gate_cov(qids: Sequence[str]) -> dict[str, Any]:
    """H の 6 回で 3 分類が揃い（ラベルのファイルは n_unjudged が 0 のときだけ書かれる），棄権の判定不能が不正解の 1% 以下．"""
    runs: dict[str, Any] = {}
    for src in [*H_P, *H_C]:
        is_p = src in H_P
        labels_path = LABELS / src.name / (fe.CANDIDATE_ABSTAIN if is_p else fe.ABSTAIN)
        if not labels_path.exists() or not (LABELS / src.name / fe.ABSTAIN).exists():
            runs[src.name] = {"labels_written": False, "passed": False}
            continue
        rows = read_jsonl(labels_path)
        incorrect = [r for r in rows if r["status"] != fe.STATUS_NOT_SENT]
        unparsed = sum(r["status"] == fe.STATUS_UNPARSED for r in rows)
        tab = r3p_table(src, LABELS, qids) if is_p else fe.build_central_table(src, LABELS, qids)
        chosen_incorrect = float(
            tab[
                :,
                [fe.COLUMNS.index(c) for c in ("dk_lexical", "dk_model", "fabricated", "unparsed")],
            ].sum()
        )
        chosen_unparsed = float(tab[:, fe.COLUMNS.index("unparsed")].sum())
        share_all = unparsed / len(incorrect) if incorrect else 0.0
        share_chosen = chosen_unparsed / chosen_incorrect if chosen_incorrect else 0.0
        runs[src.name] = {
            "labels_written": True,
            "incorrect_entries": len(incorrect),
            "unparsed_entries": unparsed,
            "unparsed_share_all_entries": share_all,
            "chosen_incorrect": chosen_incorrect,
            "chosen_unparsed": chosen_unparsed,
            "unparsed_share_chosen": share_chosen,
            "passed": bool(max(share_all, share_chosen) <= COV_MAX_UNPARSED_SHARE),
        }
    return {
        "runs": runs,
        "max_share": COV_MAX_UNPARSED_SHARE,
        "passed": all(r["passed"] for r in runs.values()),
    }


def gate_rep(qids: Sequence[str], test_repro: Mapping[str, Any]) -> dict[str, Any]:
    """(i) test の件数・(ii) H の正答率・(iii) 選んだ回答の正誤が既存の判定と全問で一致する．"""
    published = json.loads(RERUN_VARIANCE.read_text("utf-8"))["accuracy_by_run"]
    acc: dict[str, list[float]] = {"P": [], "C": []}
    for src in H_P:
        acc["P"].append(composition(unjudged_as_incorrect(r3p_table(src, LABELS, qids)))["correct"])
    for src in H_C:
        acc["C"].append(composition(fe.build_central_table(src, LABELS, qids))["correct"])
    acc_ok = all(
        abs(a - b) <= REPRO_TOLERANCE
        for k in acc
        for a, b in zip(acc[k], published[k], strict=True)
    )
    mismatches: dict[str, int] = {}
    pairs = [
        (src, derived, r3p_table(src, LABELS, qids))
        for src, derived in zip(H_P, H_P_R3P, strict=True)
    ]
    pairs.append((H_P[0], H_V2, v2_table(H_P[0], H_V2, LABELS, qids)))
    for _, derived, tab in pairs:
        old = {j["qid"]: j["correct"] is True for j in read_jsonl(derived / "judgements.jsonl")}
        mine = tab[:, fe.COLUMNS.index("correct")] == 1
        mismatches[derived.name] = sum(
            bool(m) != old.get(q, False) for q, m in zip(qids, mine, strict=True)
        )
    return {
        "test_counts": dict(test_repro),
        "h_accuracy": {"computed": acc, "published": published, "passed": bool(acc_ok)},
        "chosen_correctness_mismatches": mismatches,
        "passed": bool(test_repro["passed"] and acc_ok and not any(mismatches.values())),
    }


def gate_qid(qids: Sequence[str], test_n: int) -> dict[str, Any]:
    """組は全て qid で作る：問の一覧に重複が無く，全ての実行に全ての問があり，重複した行は 1 行にしてある．"""
    raw_rows: dict[str, int] = {}
    missing: dict[str, int] = {}
    for src in [*H_P, *H_C, *H_P_R3P, TEST_A5, TEST_A6, TEST_C]:
        rows = [
            json.loads(x)["qid"]
            for x in (src / "results.jsonl").read_text("utf-8").splitlines()
            if x.strip()
        ]
        raw_rows[src.name] = len(rows) - len(set(rows))
        have = {r["qid"] for r in read_results(src / "results.jsonl")}
        needed = qids if src in (*H_P, *H_C, *H_P_R3P) else fe.common_questions(TEST_A5, TEST_A6)
        missing[src.name] = sum(q not in have for q in needed)
    ok = len(set(qids)) == len(qids) and not any(missing.values())
    return {
        "n_pairs_H": len(qids),
        "n_pairs_test": test_n,
        "duplicate_rows_collapsed_by_qid": raw_rows,
        "missing_questions": missing,
        "passed": bool(ok),
    }


# ── 報告 ──────────────────────────────────────────────────────────────────────


def fmt(x: float | None, digits: int = 4) -> str:
    """数値（None は —）．"""
    return "—" if x is None else f"{x:.{digits}f}"


def interval(d: Mapping[str, Any]) -> str:
    """差と区間の表記．"""
    return f"{d['diff']:+.4f} [{d['ci95'][0]:+.4f}, {d['ci95'][1]:+.4f}]"


def write_report(result: Mapping[str, Any]) -> None:
    """analysis_report.md（先頭に「集合 × 構成」の表と「P2P − 中央」の表）．"""
    gates = result["gates"]
    withheld = not gates["G-MAN"]["passed"]
    lines = ["# d0010 B1：CRAG 式の信頼性の得点で P2P と中央を比べる（Iteration 47）", ""]
    lines += [
        "記述であり，非劣性・優越の判定は行わない．判定モデルは qwen3:8b の 1 つ，「人手」の確かめは実装の agent．test と H の 3 分類は時点が違う"
        "（test は 2026-11-06 の既存，H は今回の新しい採点）．Q・H3 には中央の実行が無いので差は出さない．",
        "",
        "## 集合 × 構成",
        "",
        "得点 ＝ 正解 − 誤答（λ ＝ 1．わからない 0）．下限 ＝ 正解 − 字句だけの最大の誤答（UNKNOWN の字句以外の不正解を全て誤答）．上限側 ＝ 棄権の判定不能を誤答に数えた得点．",
        "",
        "| 集合 | 構成 | 正答率 | わからない | 誤答 | 得点 | 下限 | 上限側 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def row(set_name: str, name: str, c: Mapping[str, float], hide: bool = False) -> str:
        shown = (lambda v: "（保留）") if hide else fmt
        return (
            f"| {set_name} | {name} | {fmt(c['correct'])} | {shown(c['dont_know'])} | {shown(c['fabricated'])} | "
            f"{shown(c['score'])} | {fmt(c['score_floor'])} | {shown(c['score_upper'])} |"
        )

    for name, c in result["test"]["arms"].items():
        lines.append(row("test", name, c))
    for name, c in result["H"]["arms"].items():
        lines.append(row("H", name, c, withheld))
    for name, c in result["Q"].items():
        lines.append(row("Q", f"V2 {name}", c))
    for name, c in result["H3"].items():
        lines.append(row("H3", f"V2 {name}", c))
    lines += [
        "",
        "## P2P − 中央（区間は記述）",
        "",
        "| 集合 | P2P | 正答率の差 | 得点の差（λ=1） | 下限の差 | 上限側の差 |",
        "|---|---|---|---|---|---|",
    ]
    for name, d in result["test"]["diff_vs_central"].items():
        lines.append(
            f"| test | {name} | {interval(d['accuracy'])} | {interval(d['score_main'])} | {interval(d['score_floor'])} | {interval(d['score_upper'])} |"
        )
    d = result["H"]["diff_vs_central"]
    lines.append(
        f"| H（2 段） | R3′ | {interval(d['accuracy'])} | {'（保留）' if withheld else interval(d['score_main'])} | {interval(d['score_floor'])} | {'（保留）' if withheld else interval(d['score_upper'])} |"
    )
    lines.append(
        f"| H（問だけ．参考） | V2（p1） | {interval(d['accuracy_V2_vs_central'])} | {'（保留）' if withheld else interval(d['score_main_V2_vs_central'])} | {interval(d['score_floor_V2_vs_central'])} | {'（保留）' if withheld else interval(d['score_upper_V2_vs_central'])} |"
    )
    lines += ["", "## 順位と λ の感度", ""]
    for set_name, sec in (("test", result["test"]), ("H", result["H"])):
        rank = sec["ranking"]
        lines.append(f"### {set_name}")
        lines.append(
            f"- 正答率の順位と異なる順位になる λ：{rank['ranking_changes_vs_accuracy'] or 'なし'}（全構成での順位．λ ∈ {list(LAMBDAS)}）"
        )
        for lam, v in rank["lambdas"].items():
            lines.append(
                f"  - λ={lam}：順位 {' > '.join(v['ranking'])}（P2P の主構成 − 中央 ＝ {v['diff']:+.4f}）"
            )
        sens = sec["sensitivity"]
        for pair_name, s in sens.items() if set_name == "test" else [("P2P_R3p", sens)]:
            lines.append(
                f"- {pair_name} − 中央：λ* ＝ {fmt(s['lambda_star'])}（Δ正解 {s['delta_correct']:+.4f}，Δ誤答 {s['delta_fabricated']:+.4f}）．{s['lambda_star_note']}．入れ替わる λ（正答率の順位との違い）：{s['ranking_changes_vs_accuracy'] or 'なし'}"
            )
        lines.append("")
    lines += ["## ゲート", ""]
    for name, g in gates.items():
        lines.append(f"- {name}：{'通過' if g.get('passed') else '不通過'}")
    lines += [
        "",
        f"- G-DRIFT {'通過．test と H の水準を並べてよい' if gates['G-DRIFT']['passed'] else '不通過．test と H の水準を並べない'}（当時の判定モデルとの一致 {gates['G-DRIFT']['agreement']:.3f}）．",
        f"- G-MAN：一致率 {gates['G-MAN']['agreement']:.3f}・κ {gates['G-MAN']['kappa']:.3f}（agent による 100 件）．"
        + ("不通過のため H の主の得点は保留し，下限・上限側だけを示す．" if withheld else ""),
        "",
        f"- H の正誤の判定不能（選んだ候補の `correct` が null）は不正解とし棄権の判定が無いので，棄権の判定不能と同じ扱い（主は「わからない」・上限側と下限は「誤答」）．件数：{result['H']['n_correctness_unjudged_treated_as_incorrect']}（事前登録は扱いを明記していない．正答率の定義 2,860 問に合わせた）．",
        "",
        "詳細は b1_truthfulness.json．",
    ]
    (OUT / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def stage_report() -> None:
    """ゲートを計算し，全て通れば集計を b1_truthfulness.json・analysis_report.md に書く．"""
    env = json.loads((OUT / "env.json").read_text("utf-8"))
    equiv = json.loads((EQUIV / "summary.json").read_text("utf-8"))
    drift = json.loads((DRIFT / "summary.json").read_text("utf-8"))
    manual = json.loads((MANUAL / "gate.json").read_text("utf-8"))
    qids = h_questions()
    test, test_repro = test_section(OLD_LABELS)
    gates: dict[str, Any] = {
        "G-ENV": {"passed": bool(env["prompt_sha256_matches"] and env["temperature"] == 0.0)},
        "G-EQ": {"passed": bool(equiv["passed_hosts"]), "passed_hosts": equiv["passed_hosts"]},
        "G-COV": gate_cov(qids),
        "G-REP": gate_rep(qids, test_repro),
        "G-QID": gate_qid(qids, test["n_pairs"]),
        "G-DRIFT": drift,
        "G-MAN": manual,
    }
    required = ("G-ENV", "G-EQ", "G-COV", "G-REP", "G-QID")
    failed = [g for g in required if not gates[g]["passed"]]
    if failed:
        write_json(OUT / "gate_failure.json", {"failed": failed, "gates": gates})
        print(f"gate failure: {failed}", file=sys.stderr)
        raise SystemExit(1)
    result: dict[str, Any] = {
        "bootstrap": {"samples": 10_000, "seed": BOOTSTRAP_SEED},
        "lambdas": list(LAMBDAS),
        "gates": gates,
        "test": test,
        "H": h_section(qids),
        "Q": derived_section(Q_ARMS),
        "H3": derived_section(H3_ARMS),
    }
    result["H3_prior_score_check"] = {
        k: {"computed": result["H3"][k]["score"], "journal_archive": v}
        for k, v in H3_PRIOR_SCORE.items()
    }
    write_json(OUT / "b1_truthfulness.json", result)
    write_report(result)
    print(
        json.dumps(
            {"written": [str(OUT / "b1_truthfulness.json"), str(OUT / "analysis_report.md")]}
        )
    )


STAGES = {
    "env": stage_env,
    "equivalence": stage_equivalence,
    "drift": stage_drift,
    "manual-table": stage_manual_table,
    "manual-gate": stage_manual_gate,
    "report": stage_report,
}


def main() -> None:
    """引数の段階を実行する．"""
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        raise SystemExit(f"usage: b1_truthfulness.py {{{'|'.join(STAGES)}}}")
    STAGES[sys.argv[1]]()


if __name__ == "__main__":
    main()
