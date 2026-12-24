#!/usr/bin/env bash
# Iteration 66（p2p.context_pooling）：wafl500〜509 の GPU の PC を使う段階の駆動（採点の server → 生成の node → 判定の Ollama）．gpu4 の GPU は使わない（運用ルール 14）．
# 使い方（リポジトリの直下．各段階は失敗したら 60 秒おきに繰り返す．済んだ件は飛ばす）:
#   bash scripts/p2p_pool/pool_chain.sh free                  他の研究者の GPU のプロセスが無いか確かめる（無ければ 0）
#   bash scripts/p2p_pool/pool_chain.sh scorers <dev|h3>      score-server を起動し，15 通の cross-encoder の得点を求め，止める
#   bash scripts/p2p_pool/pool_chain.sh generate <dev|h3>     生成の node を起動し，pool_replay.py の generate・build を流す（dev の初回は g-prompt も）
#   bash scripts/p2p_pool/pool_chain.sh judge <dev|h3>        Ollama に qwen3:8b を載せ，新しい実行のディレクトリだけを `atrium judge`（既存の run には流さない）
#   bash scripts/p2p_pool/pool_chain.sh abstain               H3 のまとめた 3 回の棄権の判定（CRAG 式の得点用．labels/）
#   bash scripts/p2p_pool/pool_chain.sh down                  転送を閉じ，採点の server・node・Ollama を止める（削除はしない）
# 環境変数 B3IC_HOSTS で使う台を絞れる（既定は wafl500〜509）．83 °C 以上の台は記録（gpu_monitor.csv）で確かめ，熱の減速は測定を無効にしない（B137 (a)）．
# 使った台・開始と終了の GPU の状態は results/p2p_context_pooling/gpu_usage.log に追記する．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
OUT=results/p2p_context_pooling
HOSTS=scripts/d0009/b3ic_hosts.sh
export B3IC_HOSTS=${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}
REPLAY="uv run python scripts/p2p_pool/pool_replay.py"
RETRY_WAIT_S=60
JUDGE_MODEL=qwen3:8b
mkdir -p "$OUT"

retry() { # retry <command...>（未完了の終了コード 3・monitor の 143 は続きから繰り返す．それ以外の失敗は返す）
  until "$@"; do
    rc=$?
    echo "[$(date +%T)] $* exit $rc; retry in ${RETRY_WAIT_S}s"
    [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && return "$rc"
    sleep "$RETRY_WAIT_S"
  done
}
snap() { bash $HOSTS snap "$OUT/gpu_usage.log"; }

cmd=${1:?usage: pool_chain.sh free|scorers|generate|judge|abstain|down}
shift
case "$cmd" in
  free)
    bash $HOSTS free
    ;;
  scorers)
    split=${1:?usage: scorers <dev|h3>}
    snap
    bash $HOSTS free && bash $HOSTS scorers-up && bash $HOSTS tunnels-open scorer || exit 1
    # shellcheck disable=SC2046,SC2086
    retry $REPLAY ce-scores --split "$split" $(bash $HOSTS urls scorer)
    rc=$?
    snap
    bash $HOSTS tunnels-close
    bash $HOSTS scorers-down
    exit "$rc"
    ;;
  generate)
    split=${1:?usage: generate <dev|h3>}
    snap
    bash $HOSTS free && bash $HOSTS gen-up && bash $HOSTS tunnels-open node || exit 1
    node_args=$(bash $HOSTS urls node)
    if [ "$split" = dev ] && [ ! -s "$OUT/plan/g_prompt.json" ]; then
      # shellcheck disable=SC2086
      $REPLAY g-prompt $node_args || exit 1
    fi
    # shellcheck disable=SC2086
    retry $REPLAY generate --split "$split" $node_args || exit 1
    $REPLAY build --split "$split" || exit 1
    snap
    bash $HOSTS tunnels-close
    ;;
  judge)
    split=${1:?usage: judge <dev|h3>}
    snap
    bash $HOSTS free && bash $HOSTS ollama-up "$JUDGE_MODEL" && bash $HOSTS tunnels-open ollama || exit 1
    ollama_args=$(bash $HOSTS urls ollama)
    if [ "$split" = dev ]; then runs=("$OUT/dev_pool"); else runs=("$OUT"/h3_pool_r1 "$OUT"/h3_pool_r2 "$OUT"/h3_pool_r3); fi
    for d in "${runs[@]}"; do
      # 同じ（質問，回答）は，この段の先の実行の進捗から使い回す（P2P の 3 回の候補が同じなら，まとめた 5 通も回答も同じなので 1 回だけ採点する．E3 の e3_post.sh と同じ）
      share=()
      for f in artifacts/enronqa/judge_raw/h3_pool_r*.qwen3_8b.progress.jsonl; do
        [ -e "$f" ] && [ "$f" != "artifacts/enronqa/judge_raw/$(basename "$d").qwen3_8b.progress.jsonl" ] && share+=(--share-progress "$f")
      done
      # shellcheck disable=SC2086
      retry uv run atrium judge --data-dir artifacts $ollama_args --resume --run-dir "$d" "${share[@]}" || exit 1
    done
    snap
    bash $HOSTS tunnels-close
    ;;
  abstain)
    snap
    bash $HOSTS free && bash $HOSTS ollama-up "$JUDGE_MODEL" && bash $HOSTS tunnels-open ollama || exit 1
    ollama_args=$(bash $HOSTS urls ollama)
    runs=()
    for r in 1 2 3; do runs+=(--run-dir "$OUT/h3_pool_r$r"); done
    # shellcheck disable=SC2086
    retry uv run atrium abstain-judge --data-dir artifacts $ollama_args "${runs[@]}" --out-dir "$OUT/labels" --resume
    rc=$?
    snap
    bash $HOSTS tunnels-close
    exit "$rc"
    ;;
  down)
    bash $HOSTS tunnels-close
    bash $HOSTS all-down
    ;;
  *)
    echo "unknown command $cmd" >&2
    exit 2
    ;;
esac
