#!/usr/bin/env bash
# d0010 B2（Iteration 52）：答えの有無の得点 a の計算（gemma4-12b-it-qat）と，dev の V2・中央 C* の 3 分類（qwen3:8b）．wafl500〜509 だけを使う（gpu4・wafl-ctrl5 の GPU は使わない）．
# 手順（GPU の記録 → 得点 → dev の 3 分類 → 選択 → H4 → 記述）:
#   bash scripts/d0010/b2_post.sh snap <label>        # 各機の GPU の状態を results/d0010_b2_answerability/gpu_snapshots.txt へ追記（他の研究者のプロセスが 0 かも確かめる）
#   bash scripts/d0010/b2_post.sh up-gemma            # Ollama に gemma4-12b-it-qat だけを載せ，SSH の転送を開く
#   bash scripts/d0010/b2_post.sh scores <name>       # 得点（resume なので続きから）．name は下の RUNS のキー（dev h4 f1_none f1_perm cdev ch3 ph3）か all
#   uv run python scripts/d0010/b2_verdict.py derive-dev      # dev の V2（交差検証の外側の予測）の派生の実行
#   bash scripts/d0010/b2_post.sh up-qwen             # Ollama に qwen3:8b だけを載せ，転送を開く
#   bash scripts/d0010/b2_post.sh judge-dev           # dev の V2 の派生と dev の中央 C* の最終回答の棄権の判定（3 分類）
#   bash scripts/d0010/b2_post.sh down                # 転送を閉じ，Ollama・採点・node を止める（削除はしない）
#   uv run python scripts/d0010/b2_verdict.py select|apply|report
# 失敗したら 60 秒おきに繰り返す（resume なので続きから）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: b2_post.sh snap|up-gemma|up-qwen|scores|judge-dev|down [arg]}
ARG=${2:-}
HOSTS=scripts/d0009/b3ic_hosts.sh
OUT=results/d0010_b2_answerability
SCORES=results/d0010_b2_scores
export B3IC_HOSTS="${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
OLLAMA_URLS=$(bash $HOSTS urls ollama 2> /dev/null)
ANSWER_MODEL=gemma4-12b-it-qat
RETRY_WAIT_S=60
# 得点を求める実行（名前 → run_dir）．H4 は 7,758 候補，dev は 8,844，F1 の R_none・R_perm は 1,800・999，中央 C* の dev は 2,948・H3 は 2,684，P2P の H3 は 8,052
declare -A RUNS=(
  [dev]=results/d0009_b3s_dev
  [h4]=results/d0010_a2_h4_base
  [f1_none]=results/d0010_f1_h4_acl_none
  [f1_perm]=results/d0010_f1_h4_acl_perm
  [cdev]=results/d0010_e3_dev_rb
  [ch3]=results/d0010_e3_h3_cstar_r1
  [ph3]=results/d0009_b3icl_h3_rrf
)
ORDER=(dev h4 f1_none f1_perm cdev ch3 ph3)

case "$STAGE" in
  snap)
    mkdir -p "$OUT"
    echo "# ${ARG:-snap} $(date -Is)" >> "$OUT/gpu_snapshots.txt"
    bash $HOSTS snap "$OUT/gpu_snapshots.txt"
    bash $HOSTS free
    ;;
  up-gemma | up-qwen)
    model=$ANSWER_MODEL
    [ "$STAGE" = up-qwen ] && model=qwen3:8b
    bash $HOSTS free || exit 1
    bash $HOSTS ollama-up "$model" || exit 1
    bash $HOSTS tunnels-open ollama
    ;;
  scores)
    names=("$ARG")
    [ "$ARG" = all ] && names=("${ORDER[@]}")
    for name in "${names[@]}"; do
      run=${RUNS[$name]:?unknown run $name}
      dest=$SCORES/$(basename "$run")
      # shellcheck disable=SC2086
      until uv run atrium answerability-features --run-dir "$run" --out-dir "$dest" --data-dir artifacts \
        --model "$ANSWER_MODEL" ${OLLAMA_URLS//--ollama-url/--url} --resume > "$OUT/scores_$name.log" 2>&1; do
        echo "answerability-features($name) failed; retry in ${RETRY_WAIT_S}s ($(date +%s))"
        sleep "$RETRY_WAIT_S"
      done
      tail -1 "$OUT/scores_$name.log"
    done
    ;;
  judge-dev)
    # shellcheck disable=SC2086
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS --run-dir results/d0010_b2_dev_V2oof --run-dir results/d0010_e3_dev_rb --out-dir "$OUT/labels" --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  down)
    bash $HOSTS tunnels-close
    bash $HOSTS all-down
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
