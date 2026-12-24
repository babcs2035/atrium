#!/usr/bin/env bash
# Iteration 67（p2p.probe_query_rewrite）：wafl500〜509 の GPU の PC を使う段階の駆動（書き換えの生成 → 埋め込み）．gpu4 の GPU は使わない（運用ルール 14）．
# 使い方（リポジトリの直下．済んだ件は飛ばして続きから）:
#   bash scripts/p2p_rewrite/rewrite_chain.sh free                      他の研究者の GPU のプロセスが無いか確かめる（無ければ 0）
#   bash scripts/p2p_rewrite/rewrite_chain.sh generate <dev|holdout3> <kw|q2d>   Ollama に llama3.1:8b を載せて書き換えを生成する
#   bash scripts/p2p_rewrite/rewrite_chain.sh embed <dev|holdout3>      q2d・hyde の埋め込みを wafl の GPU で作る（Ollama・node・採点の server は止める）
#   bash scripts/p2p_rewrite/rewrite_chain.sh down                      転送を閉じ，container を止める（削除はしない）
# 環境変数 B3IC_HOSTS で使う台を絞れる（既定は wafl500〜509．83 °C 以上の台は外す）．使った台・GPU の状態は results/p2p_probe_query_rewrite/gpu_usage.log に追記する．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
OUT=results/p2p_probe_query_rewrite
HOSTS=scripts/d0009/b3ic_hosts.sh
export B3IC_HOSTS=${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}
EVAL="uv run python scripts/p2p_rewrite/rewrite_eval.py"
RETRY_WAIT_S=60
GEN_MODEL=llama3.1:8b
mkdir -p "$OUT"
snap() { bash $HOSTS snap "$OUT/gpu_usage.log"; }
cmd=${1:?usage: rewrite_chain.sh free|generate|embed|down}
shift
case "$cmd" in
  free) bash $HOSTS free ;;
  generate)
    split=${1:?usage: generate <dev|holdout3> <kw|q2d>}
    kind=${2:?usage: generate <dev|holdout3> <kw|q2d>}
    snap
    bash $HOSTS free && bash $HOSTS ollama-up "$GEN_MODEL" && bash $HOSTS tunnels-open ollama || exit 1
    # shellcheck disable=SC2046,SC2086
    until $EVAL generate --split "$split" --kind "$kind" $(bash $HOSTS urls ollama); do
      rc=$?
      [ "$rc" -ne 3 ] && break
      sleep "$RETRY_WAIT_S"
    done
    snap
    bash $HOSTS tunnels-close
    exit "${rc:-0}"
    ;;
  embed)
    split=${1:?usage: embed <dev|holdout3>}
    snap
    bash $HOSTS free && bash $HOSTS all-down || exit 1
    host=${B3IC_HOSTS%% *}
    $EVAL embed --split "$split" --host "$host"
    rc=$?
    snap
    exit "$rc"
    ;;
  down)
    bash $HOSTS tunnels-close
    bash $HOSTS all-down
    ;;
  *) echo "unknown command $cmd" >&2; exit 2 ;;
esac
