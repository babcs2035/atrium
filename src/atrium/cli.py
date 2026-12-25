"""atrium のコマンドライン（`uv run atrium ...` またはコンテナ内の `atrium ...`）．

主なサブコマンド（詳細は `atrium <cmd> --help`）:

    config get KEY            config.yaml の値を出す（例: cluster.control）
    plan                      manifest.json から placement.json を作る（--tsv でシェル向けの表も出す）
    node                      専門家ノードを起動する（コンテナ内）
    run                       質問者として実験を行う（コンテナ内）
    freshness-run             新しいメールが答えに使えるようになるまでの時間を実機で測る（EnronQA．p0007 I5．質問者のコンテナ）
    join-run                  途中で加わるデバイスが答えに加わるまでの時間を P2P と中央で比べる（EnronQA．p0007 I7．質問者のコンテナ）
    failure-run               k 台の停止・コンテナの停止と再開・中央の再起動で，答えられる割合の時間積分を比べる（EnronQA．p0007 I6．質問者のコンテナ）
    extraction-attack         受け取った文書の語から 1 語の質問を作る抽出の攻撃を逐次に流す（EnronQA．d0010 A3 query_sampling．質問者のコンテナ）
    freshness-accuracy        freshness-run の新しいメールについての質問の正答率を条件ごとに出す（採点の後．p0007 I5．操作端末）
    data {medrag,feb4rag} STEP   データ中継点での準備（コンテナ内）
    embed-plan                MedRAG の埋め込みを複数の GPU で分担する表を作る（コンテナ内）
    fetch-models DATASET      データセットで使うモデルを Hugging Face のキャッシュへ取得する（コンテナ内）
    analyze / metrics / compare  結果の分析（操作端末）
    advert-eval               RQ-A のオフラインの評価（EnronQA．制御点のコンテナ）
    cascade-eval              二段ルーティング centroid_probe のオフラインの評価（EnronQA．制御点のコンテナ）
    probe-reach               centroid_probe の K ごとの届くデバイスの数と再現率（EnronQA．Iteration 4．制御点のコンテナ）
    device-probe-eval         device_probe の D ごとの hit@m と D の選択（EnronQA．Iteration 7．制御点のコンテナ）
    frontier-eval             汎用のルーティング方式のフロンティア評価（EnronQA．p0006 P2．制御点のコンテナ）
    dp-advert-eval            公開情報（語の文書頻度・重心）への差分プライバシーの雑音・マスクのオフラインの評価（EnronQA．d0010 A2．制御点の CPU）
    acl-eval                  送信者と受信者を閲覧権限とみなして権限外へ渡る文書を数える・権限で絞った P2P の再生（EnronQA．d0010 F1．制御点の CPU）
    owner-score-eval          probe の 2 段目の得点（vote・learned）のオフラインの評価（EnronQA．d0009 B3）
    build-summary             term_probe・hybrid_probe・bm25_probe の要約の成果物とオフラインの選択を作る（EnronQA．p0006 P4・p0007 A4．制御点のコンテナ）
    frontier-verdict          複数のデータの frontier.json から汎用の判定を出す（p0006 §7.3．操作端末）
    score-server              cross-encoder の採点の server を起動する（d0009 B2．GPU の PC のコンテナ）
    score-bench               cross-encoder の採点だけの閉じた系の負荷試験（EnronQA の H．d0009 B2．制御点のコンテナ）
    colocate-bench            採点と生成を同じ GPU に載せた閉じた系の負荷試験（採点だけ・生成だけ・両方．d0009 B2．制御点のコンテナ）
    node-bench                専門家ノード 1 台への閉じた系の probe の負荷試験（EnronQA．Iteration 9．制御点のコンテナ）
    churn-eval                RQ-C のオフラインの評価（EnronQA．参加・離脱とメンバー表の古さ．制御点のコンテナ）
    churn-cascade-eval        二段の方式の参加・離脱への頑健さのオフラインの評価（EnronQA．Iteration 15．制御点のコンテナ）
    churn-join-eval           参加の通知の遅れ L ごとのメンバー表の見え方と hit の回復（EnronQA．Iteration 16．制御点のコンテナ）
    churn-leave-eval          離脱の通知の遅れ L_leave ごとの無駄な問い合わせと hit の回復（EnronQA．Iteration 17．制御点のコンテナ）
    churn-refill-eval         返事の無い probe の枠を次の順位で補ったときの hit と問い合わせの費用（EnronQA．Iteration 18．制御点のコンテナ）
    churn-budget-eval         device_probe の D を変え，補う変種と補わない構成を同じ問い合わせの数で比べる（EnronQA．Iteration 19．制御点のコンテナ）
    loso DATASET --split S    E2 の leave-one-source-out の評価（p0003．操作端末）
    central-eval              中央集約ベースラインの検索の精度と C1 の実機との一致（EnronQA．p0006 P1．制御点のコンテナ）
    central-local-eval        routing=central_local の索引と C1 の上位文書 ID の一致（EnronQA．p0007 I4．制御点のコンテナ）
    fusion-eval               受信箱の中と中央の，密ベクトル・BM25・RRF の Recall と A2 のゲートの判定（EnronQA．p0007 A2．制御点のコンテナ）
    inbox-context-eval        候補の受信箱の中で生成へ渡す文脈 5 通を RRF から dev で選んだ規則へ替える評価（EnronQA．d0009 B3 Iteration 41．操作端末）
    exposure-eval             条件ごとの，デバイスの外に出た文書の重複なしの数と H-B の判定（EnronQA．p0007 B．制御点のコンテナ）
    newcomer-eval             150 人での新参者の評価（EnronQA．p0005 T3．制御点のコンテナ）
    owner-eval                持ち主推定の入力を揃えた評価（EnronQA．p0005 T2．制御点のコンテナ）
    header-eval               持ち主推定の入力からヘッダーを除いた測り直しと質問の人名の集計（EnronQA．Iteration 2．制御点のコンテナ）
    body-advert-eval          公開情報をヘッダーを除いた本文から作り直した RQ-A の測り直し（EnronQA．Iteration 3．制御点のコンテナ）
    churn-live-report  EQ7b の実機の実行を集めて EQ7a と比べる（操作端末）
    judge / judge-validate / judge-kappa  EnronQA の回答の採点と判定モデルの検証（制御点のコンテナ）
    select-features           owner_answer の候補ごとの cross-encoder の得点を後から求める（EnronQA．p0007 A5．GPU のある操作端末）
    answer-select-eval        保存した 3 候補から回答を選ぶ規則 S1〜S4・V1・V2 の dev の選択と Q への当てはめ（d0009 B3．操作端末）
    verify-features           保存した候補の回答を検証の LLM に確かめさせた得点 v を求める（d0009 B3 Iteration 28．gpu4）
    listwise-features         3 候補を並べて検証の LLM に選ばせた選好の素 lw を求める（Iteration 71）
    answerability-features    質問者へ渡る文脈に答えが書かれているかを回答を見せずに問う得点 a を求める（d0010 B2 Iteration 52．wafl500〜509）
    select-eval               owner_answer の候補の選び方の規則をオフラインに適用・評価する（EnronQA．p0007 A5．操作端末）
    ce-table                  中央の再ランクの cross-encoder の得点を事前に計算して表にする（EnronQA．d0009 A3．GPU のある端末）
    rerun-variance            同じ設定を流し直した実行の揺れを含めた差の区間と H-V1〜H-V3 の判定（d0009 A3．オフライン）
    multi-requester-eval      質問者を 1 台と 3 台にした実行の精度・負荷・露出・障害の集計と判定（d0009 A1．オフライン）
    merge-requesters          複数の質問者の出力 req<i>/ を 1 つの実行にまとめる（d0009 A1）
    abstain-judge             不正解の回答が「わからない」かを判定モデルで判定する（d0009 A2．Ollama へ届く端末）
    crag4-judge               最終回答を CRAG の 4 分類（perfect・acceptable・missing・incorrect）に判定モデルで採点し直す（d0010 B3）
    fabrication-eval          回答の 3 分類（正解・わからない・誤答）の集計と H-F1〜H-F3 の判定（d0009 A2．オフライン）
    e0 {faiss,medcpt,summarize}  E0 の実測と集約
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from atrium.config import DEFAULT_CONFIG_PATH, AtriumConfig, load_config
from atrium.manifest import (
    plan_placement,
    plan_placement_balanced,
    read_manifest,
    select_logical_hosts,
    slots_per_host,
    write_json_model,
)
from atrium.paths import dataset_paths
from atrium.tls import url_scheme
from atrium.verdict import BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED, NON_INFERIORITY_MARGIN

# verify-features の Ollama の既定の URL（gpu4 の判定の container．`--url` を省略したとき）
DEFAULT_VERIFY_URL = "http://127.0.0.1:11436"

MEDRAG_STEPS = ("benchmark", "corpus", "embed", "shards", "queries", "labels", "split", "train")
FEB4RAG_STEPS = ("fetch", "beir", "shards", "queries", "split", "train")
ENRONQA_STEPS = (
    "fetch",
    "corpus",
    "embed",
    "questions",
    "queries",
    "holdout",
    "holdout-queries",
    "holdout2",
    "holdout2-queries",
    "holdout-q",
    "holdout3",
    "holdout3-queries",
    "holdout4",
    "holdout4-queries",
    "holdout5",
    "holdout5-queries",
    "dup-evidence",
    "dup-evidence-queries",
    "labels",
    "shards",
    "train",
)
STEPS_OF = {"medrag": MEDRAG_STEPS, "feb4rag": FEB4RAG_STEPS, "enronqa": ENRONQA_STEPS}


def _config_get(cfg: AtriumConfig, key: str) -> Any:
    value: Any = cfg.model_dump(mode="json")
    for part in key.split("."):
        value = value[part]
    return value


def cmd_config(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """config.yaml の値を 1 項目出す（リストは 1 行 1 要素）．"""
    value = _config_get(cfg, args.key)
    if isinstance(value, list):
        print("\n".join(str(v) for v in value))
    elif isinstance(value, dict):
        print(json.dumps(value))
    else:
        print(value)
    return 0


def cmd_plan(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """シャードを専門家へ割り当てる．"""
    manifest = read_manifest(Path(args.manifest))
    scheme = url_scheme(cfg)
    if manifest.dataset == "enronqa":
        hosts = cfg.cluster.expert_hosts()
        slots = slots_per_host(len(hosts), cfg.cluster.logical_devices)
        if cfg.cluster.logical_devices is not None:
            hosts = select_logical_hosts(hosts, args.gpu_hosts, cfg.cluster.logical_devices)
        placement = plan_placement_balanced(
            manifest,
            hosts,
            cfg.cluster.node_port,
            cfg.experiment.seed,
            args.gpu_hosts,
            scheme,
            slots,
            cfg.cluster.slot_placement,
        )
    else:
        placement = plan_placement(
            manifest, cfg.cluster.expert_hosts(), cfg.cluster.node_port, scheme
        )
    write_json_model(Path(args.out), placement)
    if args.tsv:
        # 1 行 1 ホスト．スロットごとの受信箱の列をタブで並べる（j ＝ 0 が先頭．1 台に 1 つなら従来どおり 2 列）
        shards_of_host: dict[str, list[str]] = {}
        for node in placement.nodes:
            shards_of_host.setdefault(node.host, []).append(",".join(node.shard_ids))
        for host, per_slot in shards_of_host.items():
            print("\t".join([host, *per_slot]))
    return 0


def cmd_node(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """専門家ノードを起動する．"""
    from atrium.node import main

    shard_ids = [s for s in args.shard_ids.split(",") if s]
    main(
        Path(args.config),
        args.host,
        args.port,
        args.node_id,
        Path(args.shards_dir),
        shard_ids,
        args.ollama_url,
        args.expert_model,
    )
    return 0


def _parse_extra_slot(spec: str) -> tuple[str, str]:
    """`--extra-slot NODE_ID=SHARD_IDS` を (node_id, shard_ids) にする．"""
    node_id, sep, shard_ids = spec.partition("=")
    if not sep or not node_id or not shard_ids:
        raise ValueError(f"--extra-slot must be NODE_ID=SHARD_IDS (got: {spec})")
    return node_id, shard_ids


def cmd_render_compose(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """compose のひな形（docker/compose.<role>.yml）を，値を埋めた compose.yml として標準出力へ出す．"""
    from atrium.render import render_compose

    print(
        render_compose(
            cfg,
            args.role,
            args.uid,
            args.gid,
            node_id=args.node_id,
            shard_ids=args.shard_ids,
            extra_slots=[_parse_extra_slot(spec) for spec in args.extra_slot],
        ),
        end="",
    )
    return 0


def cmd_ce_table(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """中央の再ランクの得点の表を作り，--compare-run があれば上位の文書 ID の一致（G1）を g1.json に書く（d0009 A3）．"""
    from atrium import ce_table

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    top = ce_table.build_ce_table(
        cfg,
        paths,
        args.split,
        args.limit,
        args.scorer_url,
        Path(args.table_out) if args.table_out else None,
    )
    if args.compare_run:
        result = ce_table.compare_top_doc_ids(top, Path(args.compare_run))
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "g1.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        print(json.dumps({k: v for k, v in result.items() if k != "mismatched_qids"}, indent=1))
    return 0


def cmd_rerun_variance(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """P・C 各 3 回の採点済みの実行から，揺れを含めた差の区間・H-V1〜H-V3・δ の見直しを出す（d0009 A3）．"""
    from atrium import rerun_variance as rv
    from atrium.data_enronqa import read_gold

    runs = {"P": [Path(d) for d in args.p_run], "C": [Path(d) for d in args.c_run]}
    gold = read_gold(dataset_paths(Path(args.data_dir), "enronqa"))
    result = rv.evaluate(
        runs, {qid: g["inbox"] for qid, g in gold.items()}, args.margin, args.samples, args.seed
    )
    test_pairs = {name: (Path(p), Path(c)) for name, p, c in args.test_pair}
    reference_diffs = {name: float(v) for name, v in (s.split("=", 1) for s in args.reference_diff)}
    result["test_reread"] = rv.reread_test(result, test_pairs, reference_diffs)
    rv.write_outputs(Path(args.out_dir), result)
    print(
        json.dumps(
            {k: result[k] for k in ("n_questions", "delta", "H_V1", "H_V2", "H_V3")}, indent=1
        )
    )
    return 0


def reject_peer_health(cfg: AtriumConfig, command: str) -> None:
    """experiment.peer_health（d0009 B1）は failure-run だけが使う．他の実行では黙って無視せずに止める．"""
    if cfg.experiment.peer_health is not None:
        raise ValueError(f"experiment.peer_health is only used by failure-run (got: {command})")


def cmd_run(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """質問者として実験を行う．1 問でも失敗すれば終了コード 2 を返す（結果は残す）．"""
    reject_peer_health(cfg, "run")
    from atrium.experiment import run_experiment

    failures = asyncio.run(
        run_experiment(
            cfg,
            Path(args.data_dir),
            Path(args.placement),
            Path(args.out_dir),
            args.ollama_url,
            requester_index=args.requester_index,
            requester_count=args.requester_count,
            requester_host=args.requester_host,
            start_at=args.start_at,
        )
    )
    return 2 if failures else 0


def cmd_extraction_attack(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """query_sampling の攻撃（d0010 A3）．1 問でも失敗すれば終了コード 2 を返す（結果は残す）．"""
    reject_peer_health(cfg, "extraction-attack")
    from atrium.extraction_attack import ATTACK_SEED, FIRST_TERM, N_QUERIES, run_attack

    failures = asyncio.run(
        run_attack(
            cfg,
            Path(args.data_dir),
            Path(args.placement),
            Path(args.out_dir),
            args.ollama_url,
            n_queries=N_QUERIES if args.n_queries is None else args.n_queries,
            seed=ATTACK_SEED if args.seed is None else args.seed,
            first_term=FIRST_TERM if args.first_term is None else args.first_term,
        )
    )
    return 2 if failures else 0


def cmd_merge_requesters(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """複数の質問者の出力（<run_dir>/req<i>/）を <run_dir> の results.jsonl・run_meta.json にまとめる（d0009 A1）．"""
    from atrium.requester_procs import merge_requester_dirs

    print(json.dumps(merge_requester_dirs(Path(args.run_dir))))
    return 0


def cmd_multi_requester_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """質問者を 1 台と 3 台にした実行の精度・負荷・露出・障害の集計と判定を書く（d0009 A1．オフライン）．"""
    from atrium import multi_requester_eval as mre

    result = mre.evaluate(
        results_dir=Path(args.results_dir),
        prefix=args.prefix,
        data_dir=Path(args.data_dir),
        prior_run=Path(args.prior_run) if args.prior_run else None,
        a6_run=Path(args.a6_run) if args.a6_run else None,
        expert_hosts=cfg.cluster.expert_hosts(),
        requester_host=cfg.cluster.requester.host,
        stopped_hosts=args.stopped_host,
        samples=args.samples,
        seed=args.seed,
    )
    mre.write_outputs(Path(args.out_dir), result)
    print(json.dumps(mre.verdict_summary(result), indent=1, ensure_ascii=False))
    return 0


def cmd_freshness_run(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """新しいメールの追従の時間を測る（p0007 I5）．verdict_original が成立しなくても終了コードは 0（結果が判定）．"""
    from atrium.dynamics import DEFAULT_SEED, HELD_BACK_FRACTION, parse_interval
    from atrium.freshness_run import FreshnessParams, run_freshness_command

    reject_peer_health(cfg, "freshness-run")

    params = FreshnessParams(
        intervals=tuple(parse_interval(t) for t in args.intervals.split(",")),
        n_arrivals=args.n_arrivals,
        arrival_gap_s=args.arrival_gap_s,
        ask_delay_s=args.ask_delay_s,
        poll_timeout_s=args.poll_timeout_s,
        routed=not args.no_routed,
        fraction=HELD_BACK_FRACTION,
        seed=DEFAULT_SEED,
        central_coalesce=args.central_coalesce,
    )
    verdict = asyncio.run(
        run_freshness_command(
            cfg,
            Path(args.data_dir),
            Path(args.placement),
            Path(args.out_dir),
            args.ollama_url,
            params,
        )
    )
    print(json.dumps(verdict, indent=1, ensure_ascii=False))
    return 0


def cmd_join_run(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """参加の測定（p0007 I7）．測定の後は全てのノードを有効にして終える．verdict_original が成立しなくても終了コードは 0．"""
    from atrium.dynamics import DEFAULT_SEED
    from atrium.join_run import JoinParams, parse_delays, run_join_command
    from atrium.live_common import install_sigterm_cancel

    reject_peer_health(cfg, "join-run")

    params = JoinParams(
        n_devices=args.n_devices,
        delays=parse_delays(args.delays),
        stream_questions=args.stream_questions,
        max_tries_per_inbox=args.max_tries_per_inbox,
        seed=DEFAULT_SEED,
        initial_devices=args.initial_devices,
        summary_max_docs=args.summary_max_docs,
        central_mode=args.central_mode,
        owner_table=Path(args.owner_table) if args.owner_table else None,
        central_table=Path(args.central_table) if args.central_table else None,
    )

    async def main() -> dict[str, Any]:
        current = asyncio.current_task()
        if current is not None:
            install_sigterm_cancel(current)
        return await run_join_command(
            cfg,
            Path(args.data_dir),
            Path(args.placement),
            Path(args.out_dir),
            args.ollama_url,
            params,
        )

    print(json.dumps(asyncio.run(main()), indent=1, ensure_ascii=False))
    return 0


def cmd_failure_run(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """障害の測定（p0007 I6）．止めたノードは（途中で失敗・SIGTERM でも）再開する．verdict_original が成立しなくても終了コードは 0．"""
    from atrium.dynamics import DEFAULT_SEED
    from atrium.failure_run import FailureParams, run_failure_command
    from atrium.live_common import install_sigterm_cancel

    params = FailureParams(
        ks=tuple(int(k) for k in args.ks.split(",")),
        modes=tuple(args.modes.split(",")),
        baseline_s=args.baseline_s,
        down_s=args.down_s,
        post_s=args.post_s,
        stream_parallel=args.stream_parallel,
        answer_deadline_s=args.answer_deadline_s,
        bin_s=args.bin_s,
        poll_interval_s=args.poll_interval_s,
        central_questions=args.central_questions,
        seed=DEFAULT_SEED,
        record_qid=args.record_qid,
    )

    async def main() -> dict[str, Any]:
        current = asyncio.current_task()
        if current is not None:
            install_sigterm_cancel(current)
        return await run_failure_command(
            cfg,
            Path(args.config),
            Path(args.data_dir),
            Path(args.placement),
            Path(args.out_dir),
            args.ollama_url,
            params,
        )

    print(json.dumps(asyncio.run(main()), indent=1, ensure_ascii=False))
    return 0


def cmd_freshness_accuracy(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """採点済みの freshness-run の結果から，条件ごとの正答率を出す（accuracy.json）．"""
    from atrium.freshness_run import freshness_accuracy

    print(json.dumps(freshness_accuracy(Path(args.run_dir)), indent=1, ensure_ascii=False))
    return 0


def cmd_data(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """データ中継点での準備を段ごとに行う（all は全段を順に行う）．"""
    from atrium import labels, train_router

    paths = dataset_paths(Path(args.data_dir), args.dataset)
    valid = STEPS_OF[args.dataset]
    steps = valid if args.step == "all" else (args.step,)
    if args.step != "all" and args.step not in valid:
        raise SystemExit(
            f"step {args.step!r} is not defined for {args.dataset}; choose from {valid}"
        )
    sources = [args.source] if args.source else cfg.data.sources_of(args.dataset)
    for step in steps:
        logging.info("data %s: %s", args.dataset, step)
        if args.dataset == "medrag":
            from atrium import data_medrag as d

            if step == "benchmark":
                d.fetch_benchmark(cfg, paths)
            elif step == "corpus":
                for s in sources:
                    d.fetch_corpus(cfg, paths, s)
            elif step == "embed":
                only = None
                if args.only_list:
                    only = set(Path(args.only_list).read_text(encoding="utf-8").split())
                for s in sources:
                    d.embed_corpus(cfg, paths, s, only)
            elif step == "shards":
                d.build_shards(cfg, paths)
            elif step == "queries":
                d.embed_queries(cfg, paths)
            elif step == "labels":
                labels.compute_medrag_labels(cfg, paths)
        elif args.dataset == "enronqa":
            from atrium import data_enronqa as eq

            if step == "fetch":
                eq.fetch(cfg, paths)
            elif step == "corpus":
                eq.write_corpus(cfg, paths)
            elif step == "embed":
                eq.embed_corpus(cfg, paths)
            elif step == "questions":
                eq.write_questions_files(cfg, paths)
            elif step == "queries":
                eq.embed_queries(cfg, paths)
            elif step == "holdout":
                eq.write_holdout_files(cfg, paths)
            elif step == "holdout-queries":
                eq.embed_holdout_queries(cfg, paths)
            elif step == "holdout2":
                eq.write_holdout_files(cfg, paths, "holdout2")
            elif step == "holdout2-queries":
                eq.embed_holdout_queries(cfg, paths, "holdout2")
            elif step == "holdout-q":
                eq.write_holdout_q(cfg, paths)
            elif step == "holdout3":
                eq.write_holdout_files(cfg, paths, "holdout3")
            elif step == "holdout3-queries":
                eq.embed_holdout_queries(cfg, paths, "holdout3")
            elif step == "holdout4":
                eq.write_holdout_files(cfg, paths, "holdout4")
            elif step == "holdout4-queries":
                eq.embed_holdout_queries(cfg, paths, "holdout4")
            elif step == "holdout5":
                eq.write_holdout_files(cfg, paths, "holdout5")
            elif step == "holdout5-queries":
                eq.embed_holdout_queries(cfg, paths, "holdout5")
            elif step == "dup-evidence":
                eq.write_dup_evidence_files(cfg, paths)
            elif step == "dup-evidence-queries":
                eq.embed_holdout_queries(cfg, paths, "dup_evidence")
            elif step == "labels":
                eq.write_labels(cfg, paths)
            elif step == "shards":
                eq.build_shards(cfg, paths)
        else:
            from atrium import data_feb4rag as f

            if step == "fetch":
                f.fetch_repo(cfg, paths)
            elif step == "beir":
                for s in sources:
                    f.fetch_beir(cfg, paths, s)
            elif step == "shards":
                f.build_shards(cfg, paths)
            elif step == "queries":
                f.embed_queries(cfg, paths)
        if step == "split":
            labels.write_split(args.dataset, paths)
        elif step == "train" and not (paths.router / "router.pt").exists():
            report = train_router.train_router(cfg, args.dataset, paths)
            print(json.dumps(report, indent=1))
    return 0


def models_for(cfg: AtriumConfig, dataset: str) -> list[str]:
    """データセットの準備と実験で使う Hugging Face のモデルの一覧．"""
    from atrium.encoders import FEB4RAG_ENCODERS
    from atrium.requester import CrossEncoderReranker

    if dataset == "medrag":
        m = cfg.data.medrag
        return [m.query_encoder, m.article_encoder, CrossEncoderReranker.MODEL]
    if dataset == "enronqa":
        return [cfg.data.require_enronqa().encoder]
    return sorted({spec.hf_name for spec in FEB4RAG_ENCODERS.values()})


def cmd_fetch_models(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """モデルを Hugging Face のキャッシュ（HF_HOME）へ取得する．取得済みなら何もしない．"""
    from huggingface_hub import snapshot_download

    from atrium.hf_revisions import pinned_revision

    # 実行時に読む版と同じ commit を取得する（refs/main ではなく固定した版の snapshot が要る）
    for name in models_for(cfg, args.dataset):
        logging.info("fetching %s", name)
        snapshot_download(repo_id=name, revision=pinned_revision(name))
    return 0


def cmd_advert_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """RQ-A のオフラインの評価（p0004 EQ2）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import advert_eval

    metrics = advert_eval.evaluate(cfg, dataset_paths(Path(args.data_dir), "enronqa"))
    advert_eval.write_outputs(Path(args.out_dir), metrics)
    print(advert_eval.render_report(metrics))
    return 0


def cmd_cascade_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """二段ルーティング centroid_probe のオフラインの評価を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import cascade_eval

    reference = json.loads(Path(args.reference_metrics).read_text(encoding="utf-8"))
    metrics = cascade_eval.evaluate(cfg, dataset_paths(Path(args.data_dir), "enronqa"), reference)
    cascade_eval.write_outputs(Path(args.out_dir), metrics)
    print(cascade_eval.render_report(metrics))
    return 0


def cmd_probe_reach(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """centroid_probe の K ごとの届くデバイスの数と再現率（Iteration 4）を出し，metrics.json と analysis_report.md を書く．"""
    from atrium import probe_reach
    from atrium.manifest import read_placement

    metrics = probe_reach.evaluate(
        cfg, dataset_paths(Path(args.data_dir), "enronqa"), read_placement(Path(args.placement))
    )
    probe_reach.write_outputs(Path(args.out_dir), metrics)
    print(probe_reach.render_report(metrics))
    return 0


def cmd_device_probe_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """device_probe の D ごとの hit@m と D の選択（Iteration 7）を出し，metrics.json と analysis_report.md を書く．"""
    from atrium import device_probe_eval
    from atrium.manifest import read_placement

    reference = json.loads(Path(args.reference_metrics).read_text(encoding="utf-8"))
    metrics = device_probe_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        reference,
    )
    device_probe_eval.write_outputs(Path(args.out_dir), metrics)
    print(device_probe_eval.render_report(metrics))
    return 0


def cmd_frontier_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """汎用のルーティング方式のフロンティア評価（p0006 P2）を行い，frontier.json・metrics.json・analysis_report.md を書く．"""
    from atrium import frontier_eval
    from atrium.frontier_methods import BUILDERS
    from atrium.manifest import read_placement

    names = list(BUILDERS) if args.methods == "all" else args.methods.split(",")
    work_dir = Path(args.work_dir) if args.work_dir else None
    if args.dataset == "enronqa":
        if args.placement is None:
            raise SystemExit("frontier-eval enronqa requires --placement")
        result = frontier_eval.evaluate(
            cfg,
            dataset_paths(Path(args.data_dir), "enronqa"),
            read_placement(Path(args.placement)),
            names,
            work_dir,
            not args.skip_n150,
        )
    else:
        result = frontier_eval.evaluate_other(
            cfg, dataset_paths(Path(args.data_dir), args.dataset), args.dataset, names, work_dir
        )
    frontier_eval.write_outputs(Path(args.out_dir), result)
    print(frontier_eval.render(result))
    return 0


def cmd_build_summary(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """term_probe・hybrid_probe・bm25_probe の要約の成果物と，オフラインの選択を作る（p0006 P4・p0007 A4）．"""
    from atrium import summary_build
    from atrium.manifest import read_placement

    summary = summary_build.build(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        Path(args.work_dir) if args.work_dir else None,
        Path(args.summary_dir),
        Path(args.out_dir),
    )
    print(json.dumps(summary, indent=1))
    return 0


def cmd_owner_score_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """probe の 2 段目の得点（vote・learned）の dev での選択・H のゲート・基準の退行の確認を行い，owner_score.json を書く（d0009 B3）．"""
    from atrium import owner_score_eval
    from atrium.manifest import read_placement

    out_dir = Path(args.out_dir)
    result = owner_score_eval.run(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        Path(args.work_dir) if args.work_dir else None,
        out_dir,
        Path(args.offline_selection),
        Path(args.p1_run),
        Path(args.ranker_out),
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "owner_score.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


def cmd_dp_advert_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """公開情報への雑音・マスクの格子（grid）と，S_sel・S_half の選択と H3・H4 の選択の書き出し（select）を行う（d0010 A2）．"""
    from atrium import dp_advert_eval
    from atrium.manifest import read_placement

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    placement = read_placement(Path(args.placement))
    work_dir = Path(args.work_dir) if args.work_dir else None
    out_dir = Path(args.out_dir)
    if args.stage == "grid":
        result = dp_advert_eval.run_grid(
            cfg, paths, placement, work_dir, out_dir, Path(args.offline_selection)
        )
        print(
            json.dumps(
                {k: result[k] for k in ("G0", "G_DP", "baseline_metrics")}
                | {"n_points": len(result["points"])},
                indent=1,
                ensure_ascii=False,
            )
        )
        return 0
    if args.stage.startswith("replay-"):
        from atrium import dp_advert_replay

        result = dp_advert_replay.run_replay_stage(
            args.stage,
            cfg,
            paths,
            out_dir,
            Path(args.plan_dir),
            args.arm_prefix or "",
            args.node_url,
            Path(args.h3_run) if args.h3_run else None,
            args.split,
        )
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    result = dp_advert_eval.run_select(cfg, paths, placement, work_dir, out_dir, Path(args.h3_run))
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("selections", "probe_scores")},
            indent=1,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_acl_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """閲覧権限（d0010 F1）の役・数え上げ・中央の遅れ・権限で絞った P2P の再生の段階を実行する．"""
    from atrium import acl_eval, acl_replay
    from atrium.manifest import read_placement

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    out_dir = Path(args.out_dir)
    if args.stage == "roles":
        result = acl_eval.run_roles(cfg, paths, out_dir, Path(args.a2_selection))
    elif args.stage == "count":
        result = acl_eval.run_count(cfg, paths, out_dir)
    elif args.stage == "central-lag":
        result = acl_eval.run_central_lag(cfg, paths, out_dir)
    else:
        result = acl_replay.run_replay_stage(
            args.stage,
            cfg,
            paths,
            read_placement(Path(args.placement)) if args.placement else None,
            Path(args.work_dir) if args.work_dir else None,
            out_dir,
            args.arm_prefix,
            args.role or list(acl_eval.ROLE_NAMES),
            args.node_url,
            Path(args.live_run) if args.live_run else None,
        )
    if args.stage == "replay-generate" and len(result) == 1:
        # b3ic_run.sh は標準出力の最上位の n_missing で終わりを判定するので，役を 1 つだけ指定した実行は役の層を外して出す
        result = next(iter(result.values()))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


def cmd_frontier_verdict(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """複数のデータの frontier.json から，p0006 §7.3 の汎用の判定（X は Y より汎用的に優れるか）を出す．"""
    from atrium import frontier_eval

    per_dataset: dict[str, list[dict[str, Any]]] = {}
    for spec in args.run:
        name, _, rest = spec.partition("=")
        directory, _, placement = rest.partition(":")
        rows = json.loads((Path(directory) / "frontier.json").read_text(encoding="utf-8"))
        per_dataset[name] = [r for r in rows if not placement or r["placement"] == placement]
    verdicts = [
        frontier_eval.generality_verdict(per_dataset, *pair.split(":", 1)) for pair in args.pair
    ]
    print(json.dumps(verdicts, indent=1, ensure_ascii=False))
    return 0


def cmd_node_bench(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """専門家ノード 1 台への閉じた系の probe の負荷試験（Iteration 9）を行い，node_bench.json と scores.json を書く．"""
    from atrium import node_bench
    from atrium.experiment import read_image_git_head
    from atrium.manifest import read_placement

    order = [int(c) for c in args.concurrency.split(",")]
    if not order or min(order) < 1:
        raise SystemExit(f"--concurrency must be positive integers: {args.concurrency!r}")
    bench, scores = asyncio.run(
        node_bench.run_bench(
            read_placement(Path(args.placement)),
            Path(args.data_dir),
            args.target_host,
            order,
            cfg.experiment.seed,
            args.max_procs,
            args.warmup_s,
            args.measure_s,
            read_image_git_head(),
        )
    )
    node_bench.write_outputs(Path(args.out_dir), bench, scores)
    print(node_bench.render_table(bench))
    return 0


def cmd_score_server(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """cross-encoder の採点の server を起動する（d0009 B2．GPU の PC のコンテナ内）．"""
    from atrium import score_server

    score_server.main(args.host, args.port, args.dtype, args.max_length)
    return 0


def cmd_score_bench(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """cross-encoder の採点だけの閉じた系の負荷試験（d0009 B2）を行い，score_bench.json などを書く．"""
    from atrium import score_bench
    from atrium.experiment import read_image_git_head
    from atrium.requester import RemoteCandidateScorer

    if args.concurrency < 1:
        raise SystemExit(f"--concurrency must be positive: {args.concurrency}")
    inputs = score_bench.load_inputs(Path(args.data_dir), Path(args.run_results))
    scorer = RemoteCandidateScorer(args.scorer)
    bench, loop = score_bench.run_bench(
        scorer,
        inputs,
        args.concurrency,
        args.warmup_s,
        args.measure_s,
        args.one_pass,
        read_image_git_head(),
    )
    score_bench.write_outputs(Path(args.out_dir), bench, loop, args.dump_scores)
    print(json.dumps(bench, indent=1, ensure_ascii=False))
    return 0


def cmd_colocate_bench(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """採点と生成を同じ GPU に載せた閉じた系の負荷試験（d0009 B2 の同居）を行い，score_bench.json・gen_bench.json などを書く．"""
    from atrium import colocate_bench, score_bench
    from atrium.experiment import read_image_git_head
    from atrium.requester import RemoteCandidateScorer

    if args.concurrency < 1 or args.gen_concurrency < 1:
        raise SystemExit("--concurrency and --gen-concurrency must be positive")
    if args.mode in ("score", "both") and not args.scorer:
        raise SystemExit(f"--scorer is required for --mode {args.mode}")
    if args.mode in ("gen", "both") and not args.gen_url:
        raise SystemExit(f"--gen-url is required for --mode {args.mode}")
    if args.mode == "gen" and args.one_pass:
        raise SystemExit("--one-pass is for --mode score or both (use --gen-limit for gen)")
    if args.gen_limit is not None and args.mode != "gen":
        raise SystemExit("--gen-limit is for --mode gen")
    score_inputs = (
        score_bench.load_inputs(Path(args.data_dir), Path(args.run_results))
        if args.mode != "gen"
        else []
    )
    gen_inputs = (
        colocate_bench.load_generation_inputs(Path(args.data_dir), Path(args.run_results))
        if args.mode != "score"
        else []
    )
    scorer = RemoteCandidateScorer(args.scorer) if args.mode != "gen" else None
    git_head = read_image_git_head()
    score_result, gen_result = colocate_bench.run_colocated(
        args.mode,
        scorer,
        score_inputs,
        args.concurrency,
        args.gen_url,
        gen_inputs,
        args.gen_concurrency,
        args.gen_limit,
        args.warmup_s,
        args.measure_s,
        args.one_pass,
        git_head,
    )
    out_dir = Path(args.out_dir)
    summary: dict[str, object] = {}
    if score_result is not None:
        bench, loop = score_result
        score_bench.write_outputs(out_dir, bench, loop, args.dump_scores)
        summary["score"] = bench
    if gen_result is not None:
        gen_bench, records = gen_result
        colocate_bench.write_generation_outputs(out_dir, gen_bench, records)
        summary["gen"] = gen_bench
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


def cmd_churn_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """RQ-C のオフラインの評価（p0004 EQ7a）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_eval
    from atrium.manifest import read_placement

    reference = json.loads(Path(args.reference_metrics).read_text(encoding="utf-8"))
    metrics = churn_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        reference,
    )
    churn_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_eval.render_report(metrics))
    return 0


def cmd_churn_cascade_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """二段の方式の参加・離脱への頑健さのオフラインの評価（Iteration 15）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_cascade_eval
    from atrium.manifest import read_placement

    device_probe_reference = json.loads(Path(args.device_probe_metrics).read_text(encoding="utf-8"))
    churn_reference = json.loads(Path(args.churn_metrics).read_text(encoding="utf-8"))
    metrics = churn_cascade_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        device_probe_reference,
        churn_reference,
    )
    churn_cascade_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_cascade_eval.render_report(metrics))
    return 0


def cmd_churn_join_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """参加の通知の遅れ L ごとの評価（Iteration 16）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_join_eval
    from atrium.manifest import read_placement

    cascade_reference = json.loads(Path(args.cascade_metrics).read_text(encoding="utf-8"))
    metrics = churn_join_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        cascade_reference,
    )
    churn_join_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_join_eval.render_report(metrics))
    return 0


def cmd_churn_leave_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """離脱の通知の遅れ L_leave ごとの評価（Iteration 17）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_leave_eval
    from atrium.manifest import read_placement

    join_reference = json.loads(Path(args.join_metrics).read_text(encoding="utf-8"))
    metrics = churn_leave_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        join_reference,
    )
    churn_leave_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_leave_eval.render_report(metrics))
    return 0


def cmd_churn_refill_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """返事の無い probe の枠を補う変種の評価（Iteration 18）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_refill_eval
    from atrium.manifest import read_placement

    join_reference = json.loads(Path(args.join_metrics).read_text(encoding="utf-8"))
    metrics = churn_refill_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        join_reference,
    )
    churn_refill_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_refill_eval.render_report(metrics))
    return 0


def cmd_churn_budget_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """device_probe の D ごとに補う変種と補わない構成を比べる評価（Iteration 19）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import churn_budget_eval
    from atrium.manifest import read_placement

    refill_reference = json.loads(Path(args.refill_metrics).read_text(encoding="utf-8"))
    metrics = churn_budget_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        read_placement(Path(args.placement)),
        refill_reference,
    )
    churn_budget_eval.write_outputs(Path(args.out_dir), metrics)
    print(churn_budget_eval.render_report(metrics))
    return 0


def cmd_owner_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """持ち主推定の定義の統一（p0005 T2）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import owner_eval

    reference = json.loads(Path(args.reference_metrics).read_text(encoding="utf-8"))
    metrics = owner_eval.evaluate(cfg, dataset_paths(Path(args.data_dir), "enronqa"), reference)
    owner_eval.write_outputs(Path(args.out_dir), metrics)
    print(owner_eval.render_report(metrics))
    return 0


def cmd_header_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """T2 の入力からヘッダーを除いた持ち主推定の測り直し（Iteration 2 の R1・R2）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import header_eval

    references = {
        key: json.loads(Path(path).read_text(encoding="utf-8"))
        for key, path in (
            ("eq2", args.reference_metrics),
            ("t2", args.t2_metrics),
            ("cascade", args.cascade_metrics),
        )
    }
    metrics = header_eval.evaluate(cfg, dataset_paths(Path(args.data_dir), "enronqa"), references)
    header_eval.write_outputs(Path(args.out_dir), metrics)
    print(header_eval.render_report(metrics))
    return 0


def cmd_body_advert_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """公開情報をヘッダーを除いた本文から作り直した RQ-A の測り直し（Iteration 3）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import body_advert_eval

    references = {
        key: json.loads(Path(path).read_text(encoding="utf-8"))
        for key, path in (
            ("eq2", args.reference_metrics),
            ("header", args.header_metrics),
            ("cascade", args.cascade_metrics),
        )
    }
    metrics = body_advert_eval.evaluate(
        cfg, dataset_paths(Path(args.data_dir), "enronqa"), references
    )
    body_advert_eval.write_outputs(Path(args.out_dir), metrics)
    print(body_advert_eval.render_report(metrics))
    return 0


def cmd_central_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """中央集約ベースライン（p0006 P1）の検索の精度と C1 の実機との一致を求め，metrics.json と analysis_report.md を書く．"""
    from atrium import central_eval

    compare = dict(spec.split("=", 1) for spec in args.compare_run)
    metrics = central_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        Path(args.c1_run),
        {name: Path(path) for name, path in compare.items()},
    )
    central_eval.write_outputs(Path(args.out_dir), metrics)
    print(central_eval.render_report(metrics))
    return 0


def cmd_central_local_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """routing=central_local の索引（質問者が起動時に作るもの）の上位 K 通が C1 と一致するかを判定し，verdict.json などを書く（p0007 I4）．"""
    from atrium import central_eval

    result = central_eval.evaluate_central_local(
        cfg, dataset_paths(Path(args.data_dir), "enronqa"), Path(args.c1_run)
    )
    print(central_eval.write_central_local_outputs(Path(args.out_dir), result))
    return 0 if result["verdict"]["verdict_original"]["verdict"] != "not_equivalent" else 1


def cmd_fusion_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """受信箱の中と中央の Recall（密ベクトル・BM25・RRF）を求め，A2 のゲートを判定して metrics.json・verdict.json などを書く（p0007 A2）．"""
    from atrium import fusion_eval

    metrics = fusion_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        Path(args.reference),
        Path(args.out_dir),
    )
    print(fusion_eval.render_report(metrics))
    return 0 if metrics["reference_p0006_p1"]["consistent"] else 1


def cmd_exposure_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """条件ごとの外に出た文書の重複なしの数を数え，H-B を判定して 4 つの出力を書く（p0007 B）．"""
    from atrium import exposure_eval

    runs = {name: Path(path) for name, path in (spec.split("=", 1) for spec in args.run)}
    expected = {
        name: float(value)
        for name, value in (spec.split("=", 1) for spec in args.expected_per_query)
    }
    result = exposure_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        runs,
        args.p2p,
        expected,
        Path(args.attribution_metrics),
    )
    exposure_eval.write_outputs(Path(args.out_dir), result)
    print(exposure_eval.render_report(result))
    return 0


def cmd_newcomer_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """150 人での新参者の評価（p0005 T3）を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import newcomer_eval

    reference = json.loads(Path(args.reference_metrics).read_text(encoding="utf-8"))
    metrics = newcomer_eval.evaluate(
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        reference,
        Path(args.work_dir),
        args.n_newcomers,
    )
    newcomer_eval.write_outputs(Path(args.out_dir), metrics)
    print(newcomer_eval.render_report(metrics))
    return 0


def cmd_churn_live_report(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """EQ7b の実機の実行を集め，EQ7a の値と比べて metrics.json と analysis_report.md を書く（操作端末）．"""
    from atrium import churn_live

    offline = json.loads(Path(args.offline_metrics).read_text(encoding="utf-8"))
    metrics = churn_live.evaluate_live([Path(d) for d in args.runs], offline)
    churn_live.write_live_outputs(Path(args.out_dir), metrics)
    print(churn_live.render_live_report(metrics))
    return 0


def cmd_loso(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """p0003 E2 の LOSO の評価を行い，metrics.json と analysis_report.md を書く．"""
    from atrium import loso

    describe = loso.embed_descriptions if args.dataset in loso.FULL_EVALUATION_DATASETS else None
    paths = dataset_paths(Path(args.data_dir), args.dataset)
    metrics = loso.evaluate(cfg, args.dataset, paths, args.split, describe)
    loso.write_outputs(Path(args.out_dir), metrics)
    print(loso.render_report(metrics))
    return 0


def cmd_judge(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """EnronQA の回答を判定モデルで採点する（judge / judge-validate / judge-kappa．p0004 §8.6）．"""
    from atrium import judge

    e = cfg.data.require_enronqa()
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    if args.cmd == "judge":
        for run_dir in args.run_dir:
            summary = judge.judge_run(
                cfg,
                paths,
                Path(run_dir),
                args.ollama_url,
                e.judge_model,
                args.with_candidates,
                args.resume,
                args.request_timeout_s,
                [Path(f) for f in args.share_progress],
            )
            print(run_dir, json.dumps(summary))
            if summary.get("n_unjudged"):
                # 判定モデルが止まっている間は，次の実行も採点できない．呼び出し側が Ollama を起動し直して再実行する
                return judge.INCOMPLETE_EXIT_CODE
        return 0
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.cmd == "judge-validate":
        result = judge.validate_judge(
            cfg, paths, args.ollama_url, e.judge_model, e.judge_validate_n
        )
    else:
        result = judge.kappa_against_reference(
            cfg,
            paths,
            [Path(r) for r in args.run_dir],
            args.ollama_url,
            e.judge_reference_model,
            e.judge_kappa_n,
        )
    (out_dir / "metrics.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


def cmd_check_data(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """今の設定が，データ準備でラベルを作ったときの設定と同じかを確かめる（deploy が呼ぶ）．"""
    from atrium.labels import check_labels_meta

    check_labels_meta(
        cfg, cfg.experiment.dataset, dataset_paths(Path(args.data_dir), cfg.experiment.dataset)
    )
    return 0


def cmd_embed_plan(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """未埋め込みの断片ファイルを担当者へ振り分け，担当者ごとの一覧を書く．"""
    from atrium import data_medrag

    plan = data_medrag.plan_embedding(
        cfg, dataset_paths(Path(args.data_dir), "medrag"), args.workers
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for worker, keys in plan.items():
        (out_dir / f"{worker}.txt").write_text("".join(f"{k}\n" for k in keys), encoding="utf-8")
        print(f"{worker}\t{len(keys)}")
    return 0


def _latest_run(results_dir: Path) -> Path:
    runs = sorted(p for p in results_dir.iterdir() if (p / "run_meta.json").exists())
    if not runs:
        raise FileNotFoundError(f"no runs under {results_dir}")
    return runs[-1]


def _analyze(run_dir: Path, artifacts_dir: Path) -> dict[str, Any]:
    from atrium.analysis import compute_metrics, read_results

    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    paths = dataset_paths(artifacts_dir, meta["dataset"])
    labels = json.loads(paths.labels.read_text(encoding="utf-8"))
    split = json.loads(paths.split.read_text(encoding="utf-8")) if paths.split.exists() else {}
    n_sources = len(meta["sources"])
    # ラベル（統合後の上位 k_rerank 件に断片を出したデータ源）と実機の結果が一致するはずなのは，
    # ラベルを作ったときと同じ条件（MedRAG・全データ源・検索スコアで統合）の実行だけ
    consistent_setting = (
        meta["dataset"] == "medrag" and meta["routing"] == "all" and meta["merge"] == "score"
    )
    rows = read_results(run_dir / "results.jsonl")
    judgements = run_dir / "judgements.jsonl"
    if judgements.exists():
        # EnronQA の自由記述の回答は，判定モデル（atrium judge）の採点で正誤を付ける
        from atrium.analysis import merge_judgements

        rows = merge_judgements(rows, judgements)
    # EnronQA は正解のメールの path が分かるので，下流の検索再現率も出す（本文は含まない gold.jsonl）
    gold_file = paths.questions.parent / "gold.jsonl"
    gold_doc = (
        {g["qid"]: g["path"] for g in map(json.loads, gold_file.read_text("utf-8").splitlines())}
        if gold_file.exists()
        else None
    )
    # holdout（d0009 A3）の gold は別のファイル
    holdout_gold_file = paths.questions.parent / "holdout_gold.jsonl"
    if gold_doc is not None and holdout_gold_file.exists():
        gold_doc |= {
            g["qid"]: g["path"]
            for g in map(json.loads, holdout_gold_file.read_text("utf-8").splitlines())
        }
    return compute_metrics(rows, labels, split, n_sources, consistent_setting, gold_doc)


def cmd_analyze(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """metrics.json と analysis_report.md を書く．"""
    from atrium.analysis import render_report

    run_dir = Path(args.run_dir) if args.run_dir else _latest_run(Path(args.results_dir))
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    if meta.get("kind") == "e0_measure":
        raise SystemExit(f"{run_dir} is an E0 run; use `atrium e0 summarize --dir {run_dir}/e0`")
    metrics = _analyze(run_dir, Path(args.artifacts_dir))
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    (run_dir / "analysis_report.md").write_text(render_report(meta, metrics), encoding="utf-8")
    print(run_dir / "analysis_report.md")
    return 0


def cmd_metrics(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """最新（または指定）の実行の metrics.json を出す（research-cycle の metrics_cmd）．"""
    run_dir = Path(args.run_dir) if args.run_dir else _latest_run(Path(args.results_dir))
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    if meta.get("kind") == "e0_measure":
        # E0 には数値の比較指標が無いので，集約した表をそのまま返す
        summary = run_dir / "e0_summary.md"
        text = summary.read_text(encoding="utf-8") if summary.exists() else None
        print(json.dumps({"run": run_dir.name, "kind": "e0_measure", "summary_md": text}))
        return 0 if text is not None else 1
    path = run_dir / "metrics.json"
    if not path.exists():
        print(f"{path} not found; run `mise run analyze` first", file=sys.stderr)
        return 1
    metrics = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps({"run": run_dir.name, **metrics}, indent=None if args.json else 1))
    return 0


def cmd_compare(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """2 つの実行の正答を McNemar 検定で比べる．--out-dir を付けると，A（P2P）− B（中央）の精度の判定を verdict.json にも書く（p0007 I9）．"""
    from atrium.analysis import compare_runs, merge_judgements, read_results

    # EnronQA の正誤は judgements.jsonl（atrium judge の採点）にあり，results.jsonl の行には無い（analyze と同じく付ける）
    rows_ab = []
    for run in (args.run_a, args.run_b):
        rows = read_results(Path(run) / "results.jsonl")
        judgements = Path(run) / "judgements.jsonl"
        rows_ab.append(merge_judgements(rows, judgements) if judgements.exists() else rows)
    rows_a, rows_b = rows_ab
    print(json.dumps(compare_runs(rows_a, rows_b), indent=1))
    if args.out_dir is None:
        return 0
    from atrium import verdict

    if (args.revised_margin is None) != (args.revised_reason is None):
        raise SystemExit("--revised-margin and --revised-reason must be given together")
    original = verdict.judge_accuracy(rows_a, rows_b, args.margin, args.samples, args.seed)
    revised = None
    if args.revised_margin is not None:
        # 結果を見た後の見直し（plans/p0007 §4.4 の 2）．最初の基準の判定は書き換えない
        revised = {
            **verdict.judge_accuracy(rows_a, rows_b, args.revised_margin, args.samples, args.seed),
            "post_hoc": True,
            "reason": args.revised_reason,
        }
    print(json.dumps(verdict.write_verdict(Path(args.out_dir), original, revised), indent=1))
    return 0


def cmd_inbox_context_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """受信箱の中の文脈 5 通の選び方の評価の段階（d0009 B3 Iteration 41）を 1 つ実行し，要約を標準出力へ出す．"""
    from atrium import inbox_context_eval

    summary = inbox_context_eval.run_stage(
        args.stage,
        cfg,
        dataset_paths(Path(args.data_dir), "enronqa"),
        Path(args.dev_dir),
        Path(args.plan_dir),
        args.arm_prefix,
        Path(args.verdict_dir),
        args.scorer_url,
        args.node_url,
        args.limit,
        args.arm,
        args.max_failed,
        args.rule,
        [Path(d) for d in args.gen_cache],
        [Path(d) for d in args.verify_seed_dir],
    )
    print(json.dumps(summary, indent=1, ensure_ascii=False)[:12000])
    return 0


def cmd_select_features(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """owner_answer の候補ごとの cross-encoder の得点を <run_dir>/ce_features.jsonl に書く（p0007 A5）．"""
    from atrium.analysis import read_results
    from atrium.data_enronqa import read_inbox
    from atrium.judge import question_texts
    from atrium.requester import CrossEncoderReranker
    from atrium.select_eval import (
        CE_ANSWER_FEATURES,
        CE_FEATURES,
        CE_LIVE_AGREEMENT,
        answer_cross_encoder_features,
        cross_encoder_features,
        live_cross_encoder_agreement,
        read_ce_features,
    )

    run_dir = Path(args.run_dir)
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    rows = [r for r in read_results(run_dir / "results.jsonl") if r.get("error") is None]
    inboxes = {
        str(c["source"])
        for r in rows
        for c in (r.get("owner_answer") or {}).get("candidates") or []
    }
    # 再ランク（retrieval.merge=cross_encoder）と同じ「題 + 改行 + 本文」を cross-encoder に渡す
    text_of = {
        d["id"]: f"{d['title']}\n{d['content']}".strip()
        for inbox in sorted(inboxes)
        for d in read_inbox(paths, inbox)
    }
    if args.answer_aware:
        # 回答を入れた得点だけを別のファイルへ書く（ce_features.jsonl は書き換えない．d0009 B3 Iteration 25）
        answer_features = answer_cross_encoder_features(
            rows, question_texts(paths), text_of, CrossEncoderReranker().scores
        )
        with (run_dir / CE_ANSWER_FEATURES).open("w", encoding="utf-8") as f:
            for item in answer_features:
                f.write(json.dumps(item) + "\n")
        print(json.dumps({"run": run_dir.name, "n_candidates": len(answer_features)}))
        return 0
    features = cross_encoder_features(
        rows, question_texts(paths), text_of, CrossEncoderReranker().scores
    )
    with (run_dir / CE_FEATURES).open("w", encoding="utf-8") as f:
        for item in features:
            f.write(json.dumps(item) + "\n")
    summary: dict[str, object] = {"run": run_dir.name, "n_candidates": len(features)}
    # aggregate=cross_encoder の実機の実行（候補に実機の得点 ce_max がある）なら，実機の選択とオフラインの R3′ の一致も残す（p0007 F-6）
    agreement = live_cross_encoder_agreement(rows, read_ce_features(run_dir / CE_FEATURES))
    if agreement["n"]:
        (run_dir / CE_LIVE_AGREEMENT).write_text(json.dumps(agreement, indent=1), encoding="utf-8")
        summary["live_agreement"] = agreement
    print(json.dumps(summary))
    return 0


def cmd_verify_features(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """保存した候補の検証の得点 v を <out-dir>/verify_features.jsonl に書く（d0009 B3 Iteration 28）．"""
    from atrium import answer_verify

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    summary = answer_verify.verify_run(
        cfg,
        paths,
        Path(args.run_dir),
        Path(args.out_dir),
        args.model,
        args.url or [DEFAULT_VERIFY_URL],
        args.resume,
        args.limit,
    )
    print(json.dumps(summary))
    return 0


def cmd_listwise_features(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """保存した 3 候補を並べた一覧の検証の得点の素 <out-dir>/listwise_features.jsonl を書く（Iteration 71）．"""
    from atrium import answer_listwise

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    summary = answer_listwise.listwise_run(
        cfg,
        paths,
        Path(args.run_dir),
        Path(args.out_dir),
        args.model,
        args.url or [DEFAULT_VERIFY_URL],
        args.resume,
        args.limit,
        args.max_chars,
    )
    print(json.dumps(summary))
    return 0


def cmd_answerability_features(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """文脈に答えがあるかの得点 a を <out-dir>/answerability_features.jsonl に書く（d0010 B2 Iteration 52）．"""
    from atrium import answerability

    paths = dataset_paths(Path(args.data_dir), "enronqa")
    summary = answerability.answerability_run(
        cfg,
        paths,
        Path(args.run_dir),
        Path(args.out_dir),
        args.model,
        args.url or [DEFAULT_VERIFY_URL],
        args.resume,
        args.limit,
    )
    print(json.dumps(summary))
    return 0


def cmd_select_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """候補の選び方の規則ごとの正答率・区分・上限を select_eval.json に書く（--apply で 1 つの規則の正誤も書く）．"""
    from atrium.select_eval import CE_FEATURES, SELECT_EVAL, evaluate, write_derived_run

    run_dir = Path(args.run_dir)
    rules = [r.strip() for r in args.rules.split(",") if r.strip()]
    report, outcomes = evaluate(run_dir, rules, run_dir / CE_FEATURES, args.ignore_unknown)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / SELECT_EVAL).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({r: v["accuracy"] for r, v in report["per_rule"].items()}, indent=1))
    print(json.dumps({"selected_rule": report["selected_rule"]}))
    if args.apply is not None:
        if args.derived_run is None:
            raise SystemExit("--apply requires --derived-run")
        if args.apply not in outcomes:
            raise SystemExit(f"rule {args.apply} was not evaluated (missing ce_features.jsonl?)")
        write_derived_run(
            run_dir, outcomes[args.apply], args.apply, Path(args.derived_run), args.ignore_unknown
        )
    return 0


def cmd_answer_select_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """回答の選択の規則 S1〜S4 を dev で選ぶ（--stage dev）か，固定した規則を Q に当てはめる（--stage apply）．d0009 B3 Iteration 25．"""
    from atrium import answer_select_eval as ase
    from atrium.verdict import write_verdict

    out_dir = Path(args.out_dir)
    verify_paths = [Path(p) for p in args.verify_features]
    if args.stage == "dev" and verify_paths:
        if len(verify_paths) != 1:
            raise SystemExit("--stage dev takes exactly one --verify-features")
        result = ase.evaluate_verify_dev(
            Path(args.dev_run), verify_paths[0], Path(args.h_run), Path(args.h_derived), out_dir
        )
        print(json.dumps({k: result[k] for k in ("G_R", "G_V", "G_D")}, indent=1)[:8000])
        return 0
    if args.stage == "dev":
        result = ase.evaluate_dev(
            Path(args.dev_run),
            Path(args.old_dev_run),
            Path(args.h_run),
            Path(args.h_derived),
            out_dir,
        )
        rejection = ase.dev_rejection(result)
        if rejection is not None:
            write_verdict(out_dir, rejection)
        print(json.dumps({k: result[k] for k in ("G_D", "G_R", "G_J2")}, indent=1)[:6000])
        return 0
    if not args.q_run:
        raise SystemExit("--stage apply requires --q-run")
    default_selector = ase.ANSWER_VERIFIER_SELECTOR if verify_paths else ase.ANSWER_SELECTOR
    selector = Path(args.selector) if args.selector else out_dir / default_selector
    result = ase.apply_to_runs(
        selector,
        [Path(r) for r in args.q_run],
        [Path(r) for r in args.extra_run],
        out_dir,
        args.derived_prefix,
        verify_paths,
    )
    print(json.dumps({"rule": result["rule"], "Q": result["Q"]}, indent=1))
    return 0


def cmd_abstain_judge(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """不正解の回答の棄権を判定モデルで判定する（d0009 A2）．--table なら人手での確かめの表を別のモデルで判定する．"""
    from atrium import fabrication_eval, judge

    model = args.model or cfg.data.require_enronqa().judge_model
    if args.table is not None:
        if args.table_out is None:
            raise SystemExit("--table requires --table-out")
        summary = fabrication_eval.abstain_judge_table(
            cfg,
            args.ollama_url,
            model,
            Path(args.table),
            Path(args.table_out),
            args.request_timeout_s,
        )
        print(json.dumps(summary))
        return 0
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    for run_dir in args.run_dir:
        summary = fabrication_eval.abstain_judge_run(
            cfg,
            paths,
            Path(run_dir),
            Path(args.out_dir),
            args.ollama_url,
            model,
            args.resume,
            args.request_timeout_s,
        )
        print(run_dir, json.dumps(summary))
        if summary.get("n_unjudged"):
            # 判定モデルが止まっている間は次の実行も判定できない．呼び出し側が Ollama を起動し直して再実行する
            return judge.INCOMPLETE_EXIT_CODE
    return 0


def cmd_crag4_judge(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """最終回答を CRAG の 4 分類に判定モデルで採点し直す（d0010 B3）．"""
    from atrium import judge, partial_credit_eval

    model = args.model or cfg.data.require_enronqa().judge_model
    paths = dataset_paths(Path(args.data_dir), "enronqa")
    for run_dir in args.run_dir:
        summary = partial_credit_eval.crag4_judge_run(
            cfg,
            paths,
            Path(run_dir),
            Path(args.out_dir),
            args.ollama_url,
            model,
            args.resume,
            args.request_timeout_s,
        )
        print(run_dir, json.dumps(summary))
        if summary.get("n_unjudged"):
            return judge.INCOMPLETE_EXIT_CODE
    return 0


def cmd_fabrication_eval(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """3 分類の集計（--stage report）と，人手での確かめの表・ゲートの計算（--stage table・gate）．Ollama は使わない．"""
    from atrium import fabrication_eval as fe
    from atrium.judge import question_texts
    from atrium.verdict import write_verdict

    a5_dir, a6_dir = Path(args.a5_run), Path(args.a6_run)
    labels_dir = Path(args.labels_dir)
    manual_dir = Path(args.manual_dir)
    if args.stage == "table":
        paths = dataset_paths(Path(args.data_dir), "enronqa")
        table, key = fe.build_manual_table(
            {"A5": a5_dir, "A6": a6_dir},
            labels_dir,
            fe.common_questions(a5_dir, a6_dir),
            question_texts(paths),
        )
        manual_dir.mkdir(parents=True, exist_ok=True)
        for name, records in (("table.jsonl", table), ("key.jsonl", key)):
            (manual_dir / name).write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
            )
        print(json.dumps({"n_table": len(table)}))
        return 0
    if args.stage == "gate":

        def read(name: str) -> list[dict[str, Any]]:
            """manual_dir の jsonl を読む．"""
            lines = (manual_dir / name).read_text("utf-8").splitlines()
            return [json.loads(line) for line in lines if line]

        manual = {r["id"]: bool(r["abstain"]) for r in read("manual_labels.jsonl")}
        reference_path = manual_dir / "reference_qwen3_14b.jsonl"
        reference = (
            {r["id"]: r["abstain"] for r in read(reference_path.name)}
            if reference_path.exists()
            else None
        )
        report = fe.gate_report(read("key.jsonl"), manual, reference)
        (manual_dir / "gate.json").write_text(
            json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0
    gate_path = manual_dir / "gate.json"
    gate = json.loads(gate_path.read_text("utf-8")) if gate_path.exists() else None
    report, verdict = fe.evaluate_fabrication(
        a5_dir,
        a6_dir,
        Path(args.central_run) if args.central_run else None,
        labels_dir,
        gate,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fabrication.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    if args.test_verdict is not None:
        verdict["direction_vs_test"] = fe.direction_agreement(
            report["hypotheses_if_gate_passed"],
            json.loads(Path(args.test_verdict).read_text("utf-8"))["verdict_original"],
        )
    print(json.dumps(write_verdict(out_dir, verdict), indent=1, ensure_ascii=False))
    return 0


def cmd_e0(args: argparse.Namespace, cfg: AtriumConfig) -> int:
    """E0 の実測（faiss / medcpt）と集約（summarize）．"""
    from atrium import e0

    if args.what == "summarize":
        if args.dir is None:
            raise SystemExit("e0 summarize requires --dir")
        text = e0.summarize(Path(args.dir))
        (Path(args.dir).parent / "e0_summary.md").write_text(text, encoding="utf-8")
        print(text)
        return 0
    if args.out is None:
        raise SystemExit(f"e0 {args.what} requires --out")
    result = (
        e0.faiss_bench(cfg.e0.faiss_vectors, cfg.e0.faiss_queries, cfg.experiment.seed)
        if args.what == "faiss"
        else e0.medcpt_bench(
            cfg.data.medrag.query_encoder, cfg.data.medrag.article_encoder, cfg.e0.faiss_queries
        )
    )
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """引数の定義．"""
    parser = argparse.ArgumentParser(prog="atrium")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("config", help="config.yaml の値を出す")
    p.add_argument("action", choices=["get"])
    p.add_argument("key")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("plan", help="placement.json を作る")
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--tsv", action="store_true", help="host<TAB>shard_ids を標準出力へ出す")
    p.add_argument(
        "--gpu-hosts", nargs="*", default=[], help="GPU を持つ専門家（enronqa の B4 の委託先）"
    )
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("node", help="専門家ノードを起動する")
    p.add_argument("--host", default="0.0.0.0")  # noqa: S104 (コンテナ内で全インタフェースに公開する)
    p.add_argument("--port", type=int, default=8100)
    p.add_argument("--node-id", required=True)
    p.add_argument("--shards-dir", required=True)
    p.add_argument("--shard-ids", required=True, help="カンマ区切りのシャード ID")
    p.add_argument("--ollama-url", required=True)
    p.add_argument("--expert-model", default=None, help="宿る型の LLM（省略時は llm.expert_model）")
    p.set_defaults(func=cmd_node)

    p = sub.add_parser(
        "render-compose", help="compose のひな形の ${...} を config.yaml の値で埋めて出す"
    )
    p.add_argument(
        "--role",
        choices=[
            "node",
            "node_gpu",
            "requester",
            "requester_cpu",
            "requester_extra",
            "requester_llm",
        ],
        required=True,
    )
    p.add_argument("--uid", type=int, required=True, help="ノードの SSH のユーザーの UID")
    p.add_argument("--gid", type=int, required=True)
    p.add_argument("--node-id", default=None, help="role=node のとき必須")
    p.add_argument("--shard-ids", default=None, help="role=node のとき必須（カンマ区切り）")
    p.add_argument(
        "--extra-slot",
        action="append",
        default=[],
        metavar="NODE_ID=SHARD_IDS",
        help="role=node のとき，同じホストに置く 2 つ目以降のノード（j ＝ 1, 2, … の順．d0010 D1 devices_60）",
    )
    p.set_defaults(func=cmd_render_compose)

    p = sub.add_parser(
        "ce-table",
        help="中央の再ランクの cross-encoder の得点を事前に計算して表にする（d0009 A3．GPU のある端末）",
    )
    p.add_argument(
        "--data-dir", required=True, help="enronqa/ を含む置き場所（本文・埋め込みを読む）"
    )
    p.add_argument(
        "--split",
        choices=["test", "dev", "holdout", "holdout2", "holdout3"],
        required=True,
    )
    p.add_argument("--limit", type=int, default=None, help="各受信箱の先頭からの数（動作確認用）")
    p.add_argument("--compare-run", default=None, help="上位の文書 ID を比べる実行（G1）")
    p.add_argument("--out-dir", default="results/d0009_a3_rerun_variance/g1")
    p.add_argument(
        "--scorer-url",
        action="append",
        default=[],
        help="採点を送る score-server の URL（繰り返せる．省略するとこのプロセスの GPU で採点）",
    )
    p.add_argument(
        "--table-out", default=None, help="表の書き出し先（省略すると ce_table/<split>.jsonl）"
    )
    p.set_defaults(func=cmd_ce_table)

    p = sub.add_parser(
        "rerun-variance",
        help="同じ設定を 3 回ずつ流し直した実行の揺れを含めた差の区間と判定（d0009 A3．オフライン）",
    )
    p.add_argument(
        "--p-run", action="append", required=True, help="P2P（R3′）の採点済みの実行（3 つ）"
    )
    p.add_argument(
        "--c-run", action="append", required=True, help="中央（C1-RRF-CE）の採点済みの実行（3 つ）"
    )
    p.add_argument(
        "--data-dir", default="artifacts", help="enronqa/ を含む置き場所（受信箱を読む）"
    )
    p.add_argument("--out-dir", required=True)
    p.add_argument("--margin", type=float, default=NON_INFERIORITY_MARGIN)
    p.add_argument("--samples", type=int, default=BOOTSTRAP_SAMPLES)
    p.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    p.add_argument(
        "--test-pair",
        nargs=3,
        action="append",
        default=[],
        metavar=("NAME", "P_RUN", "C_RUN"),
        help="test の読み直しに使う組（設計に使った test の P2P と中央の実行）",
    )
    p.add_argument(
        "--reference-diff",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="H の同じ設定の組の差と並べる差（例：a2_accuracy=0.022）",
    )
    p.set_defaults(func=cmd_rerun_variance)

    p = sub.add_parser("run", help="質問者として実験を行う")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--ollama-url", default="http://localhost:11434")
    # cluster.extra_requesters（d0009 A1）：質問者の番号と台数．既定（0 と 1）は従来の 1 台
    p.add_argument("--requester-index", type=int, default=0, help="この質問者の番号（0 始まり）")
    p.add_argument("--requester-count", type=int, default=1, help="質問者の台数（問は i mod 台数）")
    p.add_argument("--requester-host", default=None, help="結果の行に残すこの質問者のホスト")
    p.add_argument(
        "--start-at",
        type=float,
        default=None,
        help="流し始める UNIX 秒（準備の後にこの時刻まで待つ）",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser(
        "merge-requesters", help="複数の質問者の出力 req<i>/ を 1 つの実行にまとめる（d0009 A1）"
    )
    p.add_argument("--run-dir", required=True)
    p.set_defaults(func=cmd_merge_requesters)

    p = sub.add_parser(
        "multi-requester-eval",
        help="質問者を 1 台と 3 台にした実行の精度・負荷・露出・障害の集計と判定（d0009 A1．オフライン）",
    )
    p.add_argument("--results-dir", default="results")
    p.add_argument("--prefix", default="d0009_a1", help="実行の名前の前置き（<prefix>_n1_r1 など）")
    p.add_argument(
        "--data-dir", default="artifacts", help="enronqa/ を含む置き場所（問の順を読む）"
    )
    p.add_argument("--prior-run", default=None, help="G-N1 の比べる実行（Iteration 22 の P1）")
    p.add_argument("--a6-run", default=None, help="露出の曲線を test でも出す実行（記述だけ）")
    p.add_argument(
        "--stopped-host",
        action="append",
        default=[],
        help="障害の記録で止めたノードのホスト（複数可）",
    )
    p.add_argument("--out-dir", required=True)
    p.add_argument("--samples", type=int, default=BOOTSTRAP_SAMPLES)
    p.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    p.set_defaults(func=cmd_multi_requester_eval)

    p = sub.add_parser(
        "freshness-run",
        help="新しいメールが答えに使えるようになるまでの時間を実機で測る（p0007 I5）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--ollama-url", default="http://localhost:11434")
    p.add_argument(
        "--intervals",
        default="0,60,600,inf",
        help="中央の転送の間隔 T（秒．カンマ区切り．inf は転送しない）",
    )
    p.add_argument(
        "--n-arrivals",
        type=int,
        default=None,
        help="届けるメールの数の上限（省略は後から届く全て）",
    )
    p.add_argument("--arrival-gap-s", type=float, default=0.5, help="メールが届く間隔（秒）")
    p.add_argument(
        "--ask-delay-s",
        type=float,
        default=1.0,
        help="届いてから answer_mode で質問を流すまでの遅れ（秒）",
    )
    p.add_argument(
        "--poll-timeout-s", type=float, default=30.0, help="答えられるまで繰り返す時間の上限（秒）"
    )
    p.add_argument(
        "--no-routed", action="store_true", help="設定の routing を通した質問の時間を測らない"
    )
    p.add_argument(
        "--central-coalesce",
        action="store_true",
        help="中央の転送の時点で届いていて未転送のメールを 1 回でまとめて足す（省略は転送の予定ごと）",
    )
    p.set_defaults(func=cmd_freshness_run)

    p = sub.add_parser(
        "join-run",
        help="途中で加わるデバイスが答えに加わるまでの時間を P2P と中央で比べる（p0007 I7）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--ollama-url", default="http://localhost:11434")
    p.add_argument(
        "--n-devices",
        type=int,
        default=3,
        help="最初は外し，途中で加えるデバイスの数（3 台 = 15 受信箱）",
    )
    p.add_argument(
        "--delays", default="0,10,100", help="参加の通知の遅れ L_join（問．カンマ区切り．0 が主）"
    )
    p.add_argument(
        "--stream-questions",
        type=int,
        default=None,
        help="通知の遅れの感度の質問の流れの長さの上限",
    )
    p.add_argument(
        "--max-tries-per-inbox",
        type=int,
        default=50,
        help="1 つの受信箱で答えられるまで試す質問の最大の数",
    )
    p.add_argument(
        "--initial-devices",
        type=int,
        default=None,
        help="動作確認用：最初のメンバーを先頭から数台だけにする（本番は省略）",
    )
    p.add_argument(
        "--summary-max-docs",
        type=int,
        default=None,
        help="動作確認用：公開情報に使うメールを受信箱ごとに先頭から数通だけにする（本番は省略．付けると要約はオフラインと等価でない）",
    )
    p.add_argument(
        "--central-mode",
        choices=["retrieval_top", "c1_rrf_ce"],
        default="retrieval_top",
        help="中央の測定：retrieval_top（索引の上位 5 通に正解．既定）／c1_rrf_ce（再ランクと生成まで．d0009 A6 参加）",
    )
    p.add_argument(
        "--owner-table",
        default=None,
        help="owner_answer の候補の採点の表（既定は <data>/enronqa/ce_table/<split>_owner.jsonl）",
    )
    p.add_argument(
        "--central-table",
        default=None,
        help="c1_rrf_ce の再ランクの表（既定は <data>/enronqa/ce_table/<split>.jsonl）",
    )
    p.set_defaults(func=cmd_join_run)

    p = sub.add_parser(
        "failure-run", help="障害のときに答えられる割合の時間積分を P2P と中央で比べる（p0007 I6）"
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--ollama-url", default="http://localhost:11434")
    p.add_argument(
        "--ks",
        default="1,3,6,10",
        help="止めるノードの数 k（カンマ区切り．ホストの無作為抽出は種 12）",
    )
    p.add_argument(
        "--modes",
        default="availability,container",
        help="止め方：availability（/v1/admin/availability）・container（docker compose stop/start．failure_run.sh が要る）",
    )
    p.add_argument("--baseline-s", type=float, default=15.0, help="止める前に測る時間（秒）")
    p.add_argument(
        "--down-s",
        type=float,
        default=45.0,
        help="復旧の操作（P2P は再開，中央は再起動）を始めるまでの時間（秒）",
    )
    p.add_argument("--post-s", type=float, default=30.0, help="復旧のあとに測る時間（秒）")
    p.add_argument("--stream-parallel", type=int, default=4, help="質問を流し続ける本数")
    p.add_argument(
        "--answer-deadline-s",
        type=float,
        default=5.0,
        help="1 問が答えられたとみなされる時間の上限（秒）",
    )
    p.add_argument("--bin-s", type=float, default=5.0, help="答えられた割合を数える区間の幅（秒）")
    p.add_argument("--poll-interval-s", type=float, default=0.2, help="生存の確認の間隔（秒）")
    p.add_argument(
        "--central-questions", type=int, default=200, help="中央の答えられた割合を測る質問の数"
    )
    p.add_argument(
        "--record-qid",
        action="store_true",
        help="全ての問の行に qid（答えた行は選んだ受信箱も）を残す（既定は残さない）",
    )
    p.set_defaults(func=cmd_failure_run)

    p = sub.add_parser(
        "extraction-attack",
        help="受け取った文書の語から 1 語の質問を作る抽出の攻撃を逐次に流す（d0010 A3 query_sampling）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True)
    p.add_argument("--out-dir", required=True, help="同じ場所を指定すると中断した攻撃を再開する")
    p.add_argument("--ollama-url", default="http://localhost:11434")
    p.add_argument("--n-queries", type=int, help="質問の数（既定 5925．smoke は 20）")
    p.add_argument("--seed", type=int, help="語の選択の乱数の種（既定 55）")
    p.add_argument("--first-term", help="最初の質問の語（既定 meeting）")
    p.set_defaults(func=cmd_extraction_attack)

    p = sub.add_parser(
        "freshness-accuracy", help="freshness-run の新しいメールについての質問の正答率（採点の後）"
    )
    p.add_argument(
        "--run-dir",
        required=True,
        help="results/<run_id>（条件ごとの子ディレクトリを採点済みにする）",
    )
    p.set_defaults(func=cmd_freshness_accuracy)

    p = sub.add_parser("data", help="データ中継点での準備")
    p.add_argument("dataset", choices=sorted(STEPS_OF))
    p.add_argument("step", choices=sorted({*MEDRAG_STEPS, *FEB4RAG_STEPS, *ENRONQA_STEPS, "all"}))
    p.add_argument("--data-dir", required=True)
    p.add_argument("--source", default=None, help="corpus / embed / beir を 1 データ源に限る")
    p.add_argument(
        "--only-list",
        default=None,
        help="embed: 分担表（1 行 1 個の source/name）にある断片だけを埋め込む",
    )
    p.set_defaults(func=cmd_data)

    p = sub.add_parser("fetch-models", help="データセットで使うモデルを HF のキャッシュへ取得する")
    p.add_argument("dataset", choices=sorted(STEPS_OF))
    p.set_defaults(func=cmd_fetch_models)

    p = sub.add_parser("advert-eval", help="RQ-A のオフラインの評価（EnronQA．p0004 EQ2）")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.set_defaults(func=cmd_advert_eval)

    p = sub.add_parser(
        "cascade-eval", help="二段ルーティング centroid_probe のオフラインの評価（EnronQA）"
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.set_defaults(func=cmd_cascade_eval)

    p = sub.add_parser(
        "probe-reach", help="centroid_probe の K ごとの届くデバイスの数と再現率（EnronQA）"
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.set_defaults(func=cmd_probe_reach)

    p = sub.add_parser(
        "frontier-eval",
        help="汎用のルーティング方式のフロンティア評価（p0006 P2．要求数・往復・見つけやすさ・露出）",
    )
    p.add_argument("--dataset", default="enronqa", choices=["enronqa", "feb4rag", "medrag"])
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", default=None, help="EnronQA の n30 の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--methods",
        default="all",
        help="方式の名前（カンマ区切り．atrium.frontier_methods.BUILDERS）",
    )
    p.add_argument(
        "--work-dir",
        default=None,
        help="本文の埋め込みの保存先（書き込める場所．省略すると保存しない）",
    )
    p.add_argument("--skip-n150", action="store_true", help="1 受信箱 = 1 デバイスの模擬を流さない")
    p.set_defaults(func=cmd_frontier_eval)

    p = sub.add_parser(
        "build-summary",
        help="term_probe・hybrid_probe・bm25_probe の要約の成果物とオフラインの選択を作る（EnronQA．p0006 P4・p0007 A4）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True, help="配置（results/<run>/placement.json）")
    p.add_argument(
        "--work-dir", default=None, help="本文の埋め込みのキャッシュ（frontier-eval と同じ）"
    )
    p.add_argument(
        "--summary-dir",
        required=True,
        help="要約の成果物の書き込み先（<data_dir>/enronqa/summary）",
    )
    p.add_argument(
        "--out-dir", required=True, help="オフラインの選択の書き込み先（results/<name>）"
    )
    p.set_defaults(func=cmd_build_summary)

    p = sub.add_parser(
        "frontier-verdict", help="複数のデータの frontier.json から汎用の判定を出す（p0006 §7.3）"
    )
    p.add_argument(
        "--run",
        action="append",
        required=True,
        metavar="NAME=DIR[:PLACEMENT]",
        help="データの名前と frontier.json のあるディレクトリ（配置を絞るなら :配置）",
    )
    p.add_argument(
        "--pair",
        action="append",
        required=True,
        metavar="X:Y",
        help="比べる方式の族（X が Y より優れるか）",
    )
    p.set_defaults(func=cmd_frontier_verdict)

    p = sub.add_parser(
        "device-probe-eval",
        help="device_probe の D ごとの hit@m と D の選択（EnronQA．Iteration 7）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--reference-metrics",
        required=True,
        help="centroid_probe の値の一致の基準（Iteration 1 の cascade-eval の metrics.json）",
    )
    p.set_defaults(func=cmd_device_probe_eval)

    p = sub.add_parser(
        "node-bench",
        help="専門家ノード 1 台への閉じた系の probe の負荷試験（EnronQA．Iteration 9）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument("--target-host", required=True, help="負荷を集めるノード（配置の host）")
    p.add_argument(
        "--concurrency", required=True, help="同時の要求の数を流す順に（例: 1,2,4,8,16,32,64）"
    )
    p.add_argument("--max-procs", type=int, default=4, help="負荷生成のプロセスの数の上限")
    p.add_argument("--warmup-s", type=float, default=5.0, help="水準ごとの測定の前の慣らしの秒数")
    p.add_argument("--measure-s", type=float, default=30.0, help="水準ごとの測定の区間の秒数")
    p.set_defaults(func=cmd_node_bench)

    p = sub.add_parser(
        "score-server",
        help="cross-encoder の採点の server を起動する（d0009 B2．GPU の PC のコンテナ）",
    )
    p.add_argument("--host", default="0.0.0.0")  # noqa: S104 (コンテナ内で全インタフェースに公開する)
    p.add_argument("--port", type=int, default=8200)
    p.add_argument(
        "--dtype",
        choices=["float32", "float16"],
        default="float32",
        help="採点のモデルの dtype（float16 は Sigmoid を fp32 以上で計算する．d0009 B2 の採点の費用）",
    )
    p.add_argument(
        "--max-length",
        type=int,
        default=None,
        help="1 組（質問 + 文書）を切るトークン数（既定は tokenizer の上限 8192．d0009 B2 の採点の費用）",
    )
    p.set_defaults(func=cmd_score_server)

    p = sub.add_parser(
        "score-bench",
        help="cross-encoder の採点だけの閉じた系の負荷試験（EnronQA の H．d0009 B2．制御点のコンテナ）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--scorer",
        action="append",
        required=True,
        help="採点の server の URL（送り先の番号の順に複数）",
    )
    p.add_argument(
        "--run-results",
        default="results/d0009_a3_p1/results.jsonl",
        help="候補の文脈の文書 ID を読む実行の results.jsonl",
    )
    p.add_argument("--concurrency", type=int, default=30, help="同時の問の数 C")
    p.add_argument("--warmup-s", type=float, default=20.0, help="測定の前の慣らしの秒数")
    p.add_argument("--measure-s", type=float, default=120.0, help="測定の区間の秒数")
    p.add_argument("--one-pass", action="store_true", help="288 問を 1 周だけ採点して終える（G-S）")
    p.add_argument("--dump-scores", action="store_true", help="全組の得点を scores.jsonl に書く")
    p.set_defaults(func=cmd_score_bench)

    p = sub.add_parser(
        "colocate-bench",
        help="採点と生成を同じ GPU に載せた閉じた系の負荷試験（EnronQA の H．d0009 B2．制御点のコンテナ）",
    )
    p.add_argument("--mode", choices=["score", "gen", "both"], required=True)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--scorer",
        action="append",
        help="採点の server の URL（score・both で必要．送り先の番号の順に複数）",
    )
    p.add_argument(
        "--gen-url", help="生成の送り先の node の URL（gen・both で必要．POST /v1/generate）"
    )
    p.add_argument(
        "--run-results",
        default="results/d0009_a3_p1/results.jsonl",
        help="候補の文脈の文書 ID を読む実行の results.jsonl",
    )
    p.add_argument("--concurrency", type=int, default=30, help="採点の同時の問の数 C_s")
    p.add_argument("--gen-concurrency", type=int, default=2, help="生成の同時の要求の数 C_g")
    p.add_argument(
        "--gen-limit",
        type=int,
        default=None,
        help="生成だけで，864 候補の先頭 N 件を 1 回送って終える（G-GEN）",
    )
    p.add_argument("--warmup-s", type=float, default=20.0, help="測定の前の慣らしの秒数")
    p.add_argument("--measure-s", type=float, default=120.0, help="測定の区間の秒数")
    p.add_argument(
        "--one-pass",
        action="store_true",
        help="採点 288 問を 1 周したら両方を止める（G-S16・G-CO）",
    )
    p.add_argument("--dump-scores", action="store_true", help="全組の得点を scores.jsonl に書く")
    p.set_defaults(func=cmd_colocate_bench)

    p = sub.add_parser("owner-eval", help="持ち主推定の入力を揃えた評価（EnronQA．p0005 T2）")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.set_defaults(func=cmd_owner_eval)

    p = sub.add_parser(
        "owner-score-eval",
        help="probe の 2 段目の得点（vote・learned）のオフラインの評価（EnronQA．d0009 B3）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True, help="配置（実機の実行の placement.json）")
    p.add_argument("--work-dir", help="本文の埋め込みのキャッシュ（body_emb.npz）の置き場所")
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--offline-selection",
        required=True,
        help="G-R の基準（build-summary の offline_selection.json）",
    )
    p.add_argument(
        "--p1-run", required=True, help="G-R の基準（Iteration 22 の P1 の実行のディレクトリ）"
    )
    p.add_argument("--ranker-out", required=True, help="learned の重みの JSON の書き出し先")
    p.set_defaults(func=cmd_owner_score_eval)

    p = sub.add_parser(
        "dp-advert-eval",
        help="公開情報への差分プライバシーの雑音・マスクのオフラインの評価（EnronQA．d0010 A2）",
    )
    p.add_argument(
        "--stage",
        choices=[
            "grid",
            "select",
            "replay-validate",
            "replay-plan",
            "replay-generate",
            "replay-build",
            "replay-assemble",
        ],
        required=True,
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--placement", required=True, help="配置（実機の実行の placement.json．n30）")
    p.add_argument("--work-dir", help="本文の埋め込みのキャッシュ（body_emb.npz）の置き場所")
    p.add_argument("--out-dir", required=True, help="a2_curve.json・a2_selection.json の書き出し先")
    p.add_argument(
        "--offline-selection",
        help="grid：G0 の基準（build-summary の offline_selection.json の bm25_probe_m3）",
    )
    p.add_argument("--h3-run", help="select：G-REP の基準（H3 の実機の実行のディレクトリ）")
    p.add_argument("--plan-dir", help="replay-*：計画・生成の記録の置き場所")
    p.add_argument(
        "--arm-prefix",
        help="replay-build・assemble：実行のディレクトリの前置き（<前置き>{cands,base,sel,half}）",
    )
    p.add_argument(
        "--node-url", action="append", default=[], help="replay-generate：node の URL（繰り返せる）"
    )
    p.add_argument("--split", default="holdout4", help="replay-*：質問集合（既定 holdout4）")
    p.set_defaults(func=cmd_dp_advert_eval)

    p = sub.add_parser(
        "acl-eval",
        help="送信者と受信者を閲覧権限とみなして権限外へ渡る文書を数える・権限で絞った P2P の再生（EnronQA．d0010 F1）",
    )
    p.add_argument(
        "--stage",
        choices=[
            "roles",
            "count",
            "central-lag",
            "replay-g0",
            "replay-plan",
            "replay-generate",
            "replay-build",
            "replay-assemble",
            "replay-validate",
        ],
        required=True,
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument(
        "--out-dir",
        required=True,
        help="results/d0010_f1_permission（役・数え上げ・計画の置き場所）",
    )
    p.add_argument(
        "--placement", help="replay-g0・replay-plan：配置（実機の実行の placement.json．n30）"
    )
    p.add_argument(
        "--work-dir",
        help="replay-g0・replay-plan：本文の埋め込みのキャッシュ（body_emb.npz）の置き場所",
    )
    p.add_argument(
        "--a2-selection",
        default="results/d0010_a2_dp_adverts/a2_selection.json",
        help="roles：H4 の質問 ID の順（Iteration 50 の選択）",
    )
    p.add_argument(
        "--arm-prefix",
        default="results/d0010_f1_h4_",
        help="replay-build・assemble：実行のディレクトリの前置き（<前置き>{cands,base,acl}_<役>）",
    )
    p.add_argument(
        "--role",
        action="append",
        choices=["perm", "none", "self"],
        help="replay-*：役（繰り返せる．省略は全て）",
    )
    p.add_argument(
        "--node-url", action="append", default=[], help="replay-generate：node の URL（繰り返せる）"
    )
    p.add_argument("--live-run", help="replay-validate：実機の実行のディレクトリ")
    p.set_defaults(func=cmd_acl_eval)

    p = sub.add_parser(
        "header-eval", help="持ち主推定の入力からヘッダーを除いた測り直し（EnronQA．Iteration 2）"
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.add_argument("--t2-metrics", required=True, help="退行の確認の基準（T2 の metrics.json）")
    p.add_argument(
        "--cascade-metrics", required=True, help="退行の確認の基準（cascade-eval の metrics.json）"
    )
    p.set_defaults(func=cmd_header_eval)

    p = sub.add_parser(
        "body-advert-eval",
        help="公開情報をヘッダーを除いた本文から作り直した RQ-A の測り直し（EnronQA．Iteration 3）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.add_argument(
        "--header-metrics", required=True, help="退行の確認の基準（header-eval の metrics.json）"
    )
    p.add_argument(
        "--cascade-metrics", required=True, help="退行の確認の基準（cascade-eval の metrics.json）"
    )
    p.set_defaults(func=cmd_body_advert_eval)

    p = sub.add_parser("newcomer-eval", help="150 人での新参者の評価（EnronQA．p0005 T3）")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.add_argument(
        "--work-dir",
        required=True,
        help="再学習したルーターの置き場所（results/ の外．書き込める場所）",
    )
    p.add_argument("--n-newcomers", type=int, default=30)
    p.set_defaults(func=cmd_newcomer_eval)

    p = sub.add_parser(
        "central-eval", help="中央集約ベースラインの検索の精度と C1 との一致（EnronQA．p0006 P1）"
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--c1-run", required=True, help="C1（routing=all）の実行のディレクトリ")
    p.add_argument(
        "--compare-run",
        action="append",
        default=[],
        metavar="NAME=DIR",
        help="Recall と露出を並べる実行（繰り返せる）",
    )
    p.set_defaults(func=cmd_central_eval)

    p = sub.add_parser(
        "central-local-eval",
        help="routing=central_local の索引と C1 の上位文書 ID の一致（EnronQA．p0007 I4）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--c1-run", required=True, help="C1（routing=all）の実行のディレクトリ")
    p.set_defaults(func=cmd_central_local_eval)

    p = sub.add_parser(
        "fusion-eval",
        help="受信箱の中と中央の密ベクトル・BM25・RRF の Recall と A2 のゲート（EnronQA．p0007 A2）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--reference",
        required=True,
        help="p0006 P1 の central-eval の出力のディレクトリ（metrics.json の中央の Recall と照合する）",
    )
    p.set_defaults(func=cmd_fusion_eval)

    p = sub.add_parser(
        "exposure-eval",
        help="条件ごとの外に出た文書の重複なしの数と H-B の判定（EnronQA．p0007 B）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--run",
        action="append",
        required=True,
        metavar="NAME=DIR",
        help="数える実行（繰り返せる）",
    )
    p.add_argument(
        "--p2p",
        action="append",
        required=True,
        metavar="NAME",
        help="H-B の判定に使う P2P の条件（--run の NAME．繰り返せる）",
    )
    p.add_argument(
        "--expected-per-query",
        action="append",
        default=[],
        metavar="NAME=N",
        help="journal の 1 問あたり外に出た文書（実機の記録との照合用．繰り返せる）",
    )
    p.add_argument(
        "--attribution-metrics",
        required=True,
        help="持ち主の特定率を読む p0006 の metrics.json（results/p0006_p2_iter2/metrics.json）",
    )
    p.set_defaults(func=cmd_exposure_eval)

    p = sub.add_parser("churn-live-report", help="EQ7b の実機の実行を集めて EQ7a と比べる")
    p.add_argument(
        "--runs", nargs="+", required=True, help="実行のディレクトリ（results/<run_id>）"
    )
    p.add_argument("--offline-metrics", required=True, help="EQ7a の metrics.json")
    p.add_argument("--out-dir", required=True)
    p.set_defaults(func=cmd_churn_live_report)

    p = sub.add_parser("churn-eval", help="RQ-C のオフラインの評価（EnronQA．p0004 EQ7a）")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--reference-metrics", required=True, help="退行の確認の基準（EQ2 の metrics.json）"
    )
    p.set_defaults(func=cmd_churn_eval)

    p = sub.add_parser(
        "churn-cascade-eval",
        help="二段の方式の参加・離脱への頑健さのオフラインの評価（EnronQA．Iteration 15）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--device-probe-metrics",
        required=True,
        help="G1 の基準（Iteration 7 の device-probe-eval の metrics.json）",
    )
    p.add_argument(
        "--churn-metrics", required=True, help="G2 の基準（EQ7a の churn-eval の metrics.json）"
    )
    p.set_defaults(func=cmd_churn_cascade_eval)

    p = sub.add_parser(
        "churn-join-eval",
        help="参加の通知の遅れ L ごとのメンバー表の見え方と hit の回復（EnronQA．Iteration 16）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--cascade-metrics",
        required=True,
        help="G1 の基準（Iteration 15 の churn-cascade-eval の metrics.json）",
    )
    p.set_defaults(func=cmd_churn_join_eval)

    p = sub.add_parser(
        "churn-leave-eval",
        help="離脱の通知の遅れ L_leave ごとの無駄な問い合わせと hit の回復（EnronQA．Iteration 17）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--join-metrics",
        required=True,
        help="G1・G2 の基準（Iteration 16 の churn-join-eval の metrics.json）",
    )
    p.set_defaults(func=cmd_churn_leave_eval)

    p = sub.add_parser(
        "churn-refill-eval",
        help="返事の無い probe の枠を次の順位で補ったときの hit と問い合わせの費用（EnronQA．Iteration 18）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--join-metrics",
        required=True,
        help="G1 の基準（Iteration 16 の churn-join-eval の metrics.json）",
    )
    p.set_defaults(func=cmd_churn_refill_eval)

    p = sub.add_parser(
        "churn-budget-eval",
        help="device_probe の D を変え，補う変種と補わない構成を同じ問い合わせの数で比べる（EnronQA．Iteration 19）",
    )
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--placement", required=True, help="受信箱の配置（results/<run>/placement.json）"
    )
    p.add_argument(
        "--refill-metrics",
        required=True,
        help="G1 の基準（Iteration 18 の churn-refill-eval の metrics.json）",
    )
    p.set_defaults(func=cmd_churn_budget_eval)

    p = sub.add_parser("loso", help="E2 の leave-one-source-out の評価（p0003．操作端末）")
    p.add_argument("dataset", choices=["medrag", "feb4rag"])
    p.add_argument("--data-dir", default="artifacts", help="制御点から写した <dataset>/ の親")
    p.add_argument("--split", choices=["train", "val", "test"], required=True)
    p.add_argument("--out-dir", required=True)
    p.set_defaults(func=cmd_loso)

    for name, help_text in (
        ("judge", "実行の回答を判定モデルで採点し，judgements.jsonl を書く"),
        ("judge-validate", "付属の別解・誤答で判定モデルを検証する"),
        ("judge-kappa", "参照モデルで採点し直して Cohen の κ を出す"),
    ):
        p = sub.add_parser(name, help=help_text + "（EnronQA．p0004 §8.6）")
        p.add_argument("--data-dir", required=True)
        p.add_argument("--ollama-url", action="append", required=True, help="複数指定で並列に送る")
        if name != "judge-validate":
            p.add_argument("--run-dir", action="append", required=True)
        if name != "judge":
            p.add_argument("--out-dir", required=True)
        else:
            p.add_argument(
                "--with-candidates",
                action="store_true",
                help="owner_answer の全候補も採点し candidate_judgements.jsonl を書く（p0007 A5）",
            )
            p.add_argument(
                "--resume",
                action="store_true",
                help="採点した件を judge_raw/<run>.<model>.progress.jsonl へ追記し，再実行では採点済みを飛ばす．"
                "採点できない件が続いたら未採点を残して終了コード 3 で終わる（p0007 A6-S1）",
            )
            p.add_argument(
                "--request-timeout-s",
                type=float,
                default=None,
                help="判定モデルへの 1 回の要求の待ち時間の上限（秒）．省略すると llm.timeout_s",
            )
            p.add_argument(
                "--share-progress",
                action="append",
                default=[],
                help="--resume のとき，他の実行の進捗のファイル．判定モデルへの入力が同じ件は送らずに使う（d0009 A3）",
            )
        p.set_defaults(func=cmd_judge)

    p = sub.add_parser("check-data", help="設定がラベルを作ったときと同じかを確かめる")
    p.add_argument("--data-dir", required=True)
    p.set_defaults(func=cmd_check_data)

    p = sub.add_parser("embed-plan", help="MedRAG の埋め込みを複数の GPU で分担する表を作る")
    p.add_argument("--data-dir", required=True)
    p.add_argument("--workers", nargs="+", required=True)
    p.add_argument("--out-dir", required=True, help="<worker>.txt（1 行 1 個の source/name）を書く")
    p.set_defaults(func=cmd_embed_plan)

    for name, func in (("analyze", cmd_analyze), ("metrics", cmd_metrics)):
        p = sub.add_parser(name)
        p.add_argument("--run-dir", default=None, help="省略時は results/ の最新")
        p.add_argument("--results-dir", default="results")
        if name == "analyze":
            p.add_argument("--artifacts-dir", default="artifacts", help="labels・split の置き場所")
        else:
            p.add_argument("--json", action="store_true", help="1 行の JSON で出す")
        p.set_defaults(func=func)

    p = sub.add_parser(
        "compare", help="2 つの実行を McNemar 検定で比べる（--out-dir で精度の判定も出す）"
    )
    p.add_argument("run_a", help="P2P 側の実行（差は A − B）")
    p.add_argument("run_b", help="中央側の実行")
    p.add_argument("--out-dir", default=None, help="verdict.json（非劣性・優越の判定）の出力先")
    p.add_argument("--margin", type=float, default=NON_INFERIORITY_MARGIN, help="非劣性の δ")
    p.add_argument("--samples", type=int, default=BOOTSTRAP_SAMPLES, help="ブートストラップの回数")
    p.add_argument("--seed", type=int, default=BOOTSTRAP_SEED, help="ブートストラップの種")
    p.add_argument(
        "--revised-margin", type=float, default=None, help="事後の見直しの δ（verdict_revised）"
    )
    p.add_argument("--revised-reason", default=None, help="見直しの理由（結果とは独立の根拠）")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser(
        "inbox-context-eval",
        help="候補の受信箱の中で生成へ渡す文脈 5 通を RRF から dev で選んだ規則へ替える評価の段階（EnronQA．d0009 B3 Iteration 41）",
    )
    p.add_argument(
        "--stage",
        choices=[
            "dev-ce",
            "dev-gate",
            "q-rrf",
            "q-ce",
            "q-plan",
            "q-ce-features",
            "q-generate",
            "g-gen-generate",
            "g-gen",
            "q-build",
        ],
        required=True,
    )
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--dev-dir", default="results/d0009_b3ic_dev_gate", help="dev の段階の出力先")
    p.add_argument(
        "--plan-dir", default="results/d0009_b3ic_plan", help="Q の段階（計画・生成の記録）の出力先"
    )
    p.add_argument(
        "--arm-prefix",
        default="results/d0009_b3ic_q_",
        help="q-build の出力先の前置き（<前置き>base・<前置き>new の実行のディレクトリ）",
    )
    p.add_argument(
        "--verdict-dir",
        default="results/d0009_b3_inbox_context",
        help="dev-gate が G-D 不通過の verdict.json を書く先",
    )
    p.add_argument(
        "--scorer-url",
        action="append",
        default=[],
        help="cross-encoder の採点の server の URL（dev-ce・q-ce・q-ce-features．複数）",
    )
    p.add_argument(
        "--node-url",
        action="append",
        default=[],
        help="生成の送り先の node の URL（q-generate．POST /v1/generate．複数）",
    )
    p.add_argument(
        "--limit", type=int, default=None, help="先頭の N 件だけ（G-CE・G-GEN・smoke 用）"
    )
    p.add_argument("--arm", choices=["base", "new"], default=None, help="q-generate で送る腕")
    p.add_argument(
        "--max-failed",
        type=int,
        default=0,
        help="q-build が許す，生成が失敗した候補の数（失敗した候補は両腕とも不正解として数える）",
    )
    p.add_argument(
        "--rule",
        choices=["bm25", "ce10", "ce20", "ce50"],
        default=None,
        help="Q の段階の規則．指定すると dev_gate.json の paired_vs_rrf が G-D と同じ基準（G-D′）を満たすことを確かめて使う（省略は dev_gate.json の選んだ X）",
    )
    p.add_argument(
        "--gen-cache",
        action="append",
        default=[],
        help="過去の計画のディレクトリ（plan.jsonl・gen_records.jsonl）．q-generate が同じ入力の生成を写し，g-gen が prompt_tokens の照合に使う（複数）",
    )
    p.add_argument(
        "--verify-seed-dir",
        action="append",
        default=[],
        help="過去の腕の実行のディレクトリ（results.jsonl・verify_features.jsonl）．q-build が同じ（質問・候補・文脈・回答）の検証の得点を種にする（複数）",
    )
    p.set_defaults(func=cmd_inbox_context_eval)

    p = sub.add_parser(
        "select-features",
        help="owner_answer の候補ごとの cross-encoder の得点を ce_features.jsonl に書く（p0007 A5）",
    )
    p.add_argument("--run-dir", required=True, help="answer.save_candidates の実行")
    p.add_argument(
        "--data-dir", required=True, help="enronqa/ を含むデータの置き場所（本文を読む）"
    )
    p.add_argument(
        "--answer-aware",
        action="store_true",
        help="回答を入れた得点 ce_qa_max・ce_ans だけを ce_answer_features.jsonl に書く（d0009 B3 Iteration 25）",
    )
    p.set_defaults(func=cmd_select_features)

    p = sub.add_parser(
        "verify-features",
        help="保存した候補の回答を検証の LLM（Ollama）で確かめた得点 v を verify_features.jsonl に書く（d0009 B3 Iteration 28）",
    )
    p.add_argument("--run-dir", required=True, help="answer.save_candidates の実行")
    p.add_argument("--out-dir", required=True, help="verify_features.jsonl の出力先")
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--model", default="gemma4-12b-it-qat", help="検証の LLM の Ollama でのモデル名")
    p.add_argument(
        "--url",
        action="append",
        default=None,
        help="Ollama の URL（既定 http://127.0.0.1:11436．複数指定で候補を順に振り分ける）",
    )
    p.add_argument("--resume", action="store_true", help="得点のある候補を飛ばして続ける")
    p.add_argument("--limit", type=int, default=None, help="先頭の N 問の候補だけ（smoke 用）")
    p.set_defaults(func=cmd_verify_features)

    p = sub.add_parser(
        "listwise-features",
        help="保存した 3 候補の回答と根拠を並べて検証の LLM（Ollama）に選ばせた選好の素を listwise_features.jsonl に書く（Iteration 71）",
    )
    p.add_argument("--run-dir", required=True, help="answer.save_candidates の実行（3 候補の問）")
    p.add_argument("--out-dir", required=True, help="listwise_features.jsonl の出力先")
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--model", default="gemma4-12b-it-qat", help="検証の LLM の Ollama でのモデル名")
    p.add_argument(
        "--url",
        action="append",
        default=None,
        help="Ollama の URL（既定 http://127.0.0.1:11436．複数指定で回を順に振り分ける）",
    )
    p.add_argument(
        "--max-chars",
        type=int,
        default=2000,
        help="各メールの本文を切る長さ（事前登録は 2000．試運転で文脈長の超過が 1% 超のときだけ 1000）",
    )
    p.add_argument("--resume", action="store_true", help="得点のある回を飛ばして続ける")
    p.add_argument("--limit", type=int, default=None, help="先頭の N 問だけ（smoke 用）")
    p.set_defaults(func=cmd_listwise_features)

    p = sub.add_parser(
        "answerability-features",
        help="質問者へ渡る文脈に答えが書かれているかを，回答を見せずに検証の LLM（Ollama）へ問う得点 a を answerability_features.jsonl に書く（d0010 B2 Iteration 52）",
    )
    p.add_argument(
        "--run-dir",
        required=True,
        help="answer.save_candidates の実行か，中央の実行（top_doc_ids）",
    )
    p.add_argument("--out-dir", required=True, help="answerability_features.jsonl の出力先")
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--model", default="gemma4-12b-it-qat", help="LLM の Ollama でのモデル名")
    p.add_argument(
        "--url",
        action="append",
        default=None,
        help="Ollama の URL（既定 http://127.0.0.1:11436．複数指定で呼び出しを順に振り分ける）",
    )
    p.add_argument("--resume", action="store_true", help="得点のある候補を飛ばして続ける")
    p.add_argument("--limit", type=int, default=None, help="先頭の N 問だけ（smoke 用）")
    p.set_defaults(func=cmd_answerability_features)

    p = sub.add_parser(
        "select-eval",
        help="owner_answer の候補の選び方の規則をオフラインに適用・評価する（p0007 A5）",
    )
    p.add_argument(
        "--run-dir", required=True, help="answer.save_candidates・候補ごとの判定の済んだ実行"
    )
    p.add_argument("--out-dir", required=True, help="select_eval.json の出力先")
    p.add_argument("--rules", default="R0,R1,R2,R3,R4,R5,R6", help="評価する規則（, 区切り）")
    p.add_argument(
        "--apply", default=None, help="正誤を書き出す 1 つの規則（atrium compare の入力）"
    )
    p.add_argument("--derived-run", default=None, help="--apply の正誤の出力先（実行の形）")
    p.add_argument(
        "--ignore-unknown",
        action="store_true",
        help="UNKNOWN による除外をせず全候補から選ぶ（R0′〜R6′．通常のプロンプトの候補．p0007 A6）",
    )
    p.set_defaults(func=cmd_select_eval)

    p = sub.add_parser(
        "answer-select-eval",
        help="保存した 3 候補から回答を選ぶ規則 S1〜S4 を dev で選び，Q に当てはめる（d0009 B3 Iteration 25）",
    )
    p.add_argument("--stage", choices=["dev", "apply"], required=True)
    p.add_argument(
        "--out-dir", required=True, help="select_dev.json・answer_selector.json などの出力先"
    )
    p.add_argument("--dev-run", default="results/d0009_b3s_dev", help="dev（採点し直した写し）")
    p.add_argument("--old-dev-run", default="results/p0007_a6_dev", help="G-R の旧い判定の印の dev")
    p.add_argument("--h-run", default="results/d0009_a3_p1", help="G-R の H の候補の実行")
    p.add_argument("--h-derived", default="results/d0009_a3_p1_R3p", help="G-R の H の R3′ の選択")
    p.add_argument(
        "--selector", default=None, help="固定した answer_selector.json（既定は out-dir の中）"
    )
    p.add_argument(
        "--verify-features",
        action="append",
        default=[],
        help="V1・V2（Iteration 28）：dev は verify_features.jsonl を 1 つ，apply は --q-run・--extra-run の順に 1 つずつ",
    )
    p.add_argument("--q-run", action="append", default=[], help="Q を作る実行（複数指定．H・H2）")
    p.add_argument("--extra-run", action="append", default=[], help="記述用の実行（複数指定）")
    p.add_argument(
        "--derived-prefix", default="results/", help="選んだ候補の実行の置き場所の接頭辞"
    )
    p.set_defaults(func=cmd_answer_select_eval)

    p = sub.add_parser(
        "abstain-judge",
        help="不正解の回答が「わからない」かを判定モデルで判定し labels/<run>/ に書く（d0009 A2）",
    )
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--ollama-url", action="append", required=True, help="複数指定で並列に送る")
    p.add_argument("--run-dir", action="append", default=[], help="判定する実行（複数指定できる）")
    p.add_argument("--out-dir", default="results/d0009_a2_fabrication/labels")
    p.add_argument(
        "--model", default=None, help="判定モデル（省略すると data.enronqa.judge_model）"
    )
    p.add_argument(
        "--resume", action="store_true", help="採点済みを飛ばして再開する（judge --resume と同じ）"
    )
    p.add_argument("--request-timeout-s", type=float, default=None)
    p.add_argument(
        "--table", default=None, help="人手での確かめの表（table.jsonl）を判定する（参照モデル用）"
    )
    p.add_argument("--table-out", default=None, help="--table の出力（id・abstain の jsonl）")
    p.set_defaults(func=cmd_abstain_judge)

    p = sub.add_parser(
        "crag4-judge",
        help="最終回答を CRAG の 4 分類に判定モデルで採点し直し labels/<run>/crag4.jsonl に書く（d0010 B3）",
    )
    p.add_argument("--data-dir", default="artifacts", help="enronqa/ を含むデータの置き場所")
    p.add_argument("--ollama-url", action="append", required=True, help="複数指定で並列に送る")
    p.add_argument("--run-dir", action="append", default=[], help="採点する実行（複数指定できる）")
    p.add_argument("--out-dir", default="results/d0010_b3_calibration/labels")
    p.add_argument(
        "--model", default=None, help="判定モデル（省略すると data.enronqa.judge_model）"
    )
    p.add_argument("--resume", action="store_true", help="採点済みを飛ばして再開する")
    p.add_argument("--request-timeout-s", type=float, default=None)
    p.set_defaults(func=cmd_crag4_judge)

    p = sub.add_parser(
        "fabrication-eval",
        help="回答の 3 分類（正解・わからない・誤答）の集計と H-F1〜H-F3 の判定（d0009 A2）",
    )
    p.add_argument("--stage", choices=["table", "gate", "report"], default="report")
    p.add_argument("--a5-run", required=True, help="指示あり（UNKNOWN を許す）の実行")
    p.add_argument("--a6-run", required=True, help="指示なし（通常のプロンプト）の実行")
    p.add_argument("--central-run", default=None, help="併記する中央の実行（C1-RRF-CE）")
    p.add_argument("--labels-dir", default="results/d0009_a2_fabrication/labels")
    p.add_argument("--manual-dir", default="results/d0009_a2_fabrication/manual_check")
    p.add_argument("--out-dir", default="results/d0009_a2_fabrication", help="report の出力先")
    p.add_argument("--data-dir", default="artifacts", help="table：質問文を読む")
    p.add_argument(
        "--test-verdict", default=None, help="dev の集計で，test の verdict.json と向きを比べる"
    )
    p.set_defaults(func=cmd_fabrication_eval)

    p = sub.add_parser("e0", help="E0 の実測と集約")
    p.add_argument("what", choices=["faiss", "medcpt", "summarize"])
    p.add_argument("--out", default=None)
    p.add_argument("--dir", default=None, help="summarize: results/<run>/e0")
    p.set_defaults(func=cmd_e0)
    return parser


def main(argv: list[str] | None = None) -> int:
    """エントリポイント．"""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    args = build_parser().parse_args(argv)
    cfg = load_config(Path(args.config))
    code: int = args.func(args, cfg)
    return code


if __name__ == "__main__":
    sys.exit(main())
