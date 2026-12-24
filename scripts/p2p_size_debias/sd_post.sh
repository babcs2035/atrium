#!/usr/bin/env bash
# Iteration 68（p2p.probe_size_debias）：P_sd の実機 3 回（results/p2p_sd_h3_p_r{1,2,3}）の後処理（ce → 判定 → 検証 → 棄権の判定）を順に流す駆動．
#   (nohup setsid bash scripts/p2p_size_debias/sd_post.sh results/p2p_probe_size_debias/post.log > /dev/null 2>&1 < /dev/null &)
# 部品は E3・D1 と同じ（b3icl_ce_features.py・atrium judge --with-candidates・e3_seed_verify.py・atrium verify-features・atrium abstain-judge）．
# wafl500〜509 だけを使う（gpu4・wafl-ctrl5 の GPU は使わない．運用ルール 8・14）．他の研究者の GPU のプロセスがあれば b3ic_hosts.sh が起動を拒む．
# 同じ入力の採点は E3 の P-rrf の 3 回の進捗・検証の得点から使い回す（判定モデル・検証モデルは温度 0）．
# 各機の配布物 config.yaml は P_sd の設定（routing.owner_score: size_debiased）で，古い scorer の image が読めないので，
# 後処理の間だけ fused_max に差し替える（config.yaml.sd_bak に退避し，最後に戻す．B175 (5) (ii) と同じ扱い）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=${1:?usage: sd_post.sh <log>}
export B3IC_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
HOSTS=scripts/d0009/b3ic_hosts.sh
read -r -a HOST_LIST <<< "$B3IC_HOSTS"
RUNS=(p2p_sd_h3_p_r1 p2p_sd_h3_p_r2 p2p_sd_h3_p_r3)
E3_P_RRF=(results/d0009_b3icl_h3_rrf results/d0010_e3_h3_p_rrf_r2 results/d0010_e3_h3_p_rrf_r3)
LABELS=results/p2p_probe_size_debias/labels
REMOTE_DIR='~/workspace/ktakahashi/atrium'
RETRY_WAIT_S=60
VERIFY_MODEL=gemma4-12b-it-qat
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }

restore_remote_config() {
  local h
  for h in "${HOST_LIST[@]}"; do
    ssh -n -q -o BatchMode=yes -o ConnectTimeout=15 "$h" \
      "cd $REMOTE_DIR && if [ -f config.yaml.sd_bak ]; then mv config.yaml.sd_bak config.yaml; fi" 2> /dev/null
  done
}
fail() {
  say "FAILED: $*"
  bash $HOSTS tunnels-close > /dev/null 2>&1
  bash $HOSTS all-down > /dev/null 2>&1
  restore_remote_config
  exit 1
}

# 未完了の終了コード 3 と monitor の 143 は続きから繰り返す
until_done() {
  local what=$1 rc
  shift
  until "$@"; do
    rc=$?
    echo "$what exit $rc; retry in ${RETRY_WAIT_S}s"
    [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && return "$rc"
    sleep "$RETRY_WAIT_S"
  done
}

say start
for h in "${HOST_LIST[@]}"; do
  ssh -n -q -o BatchMode=yes -o ConnectTimeout=15 "$h" \
    "cd $REMOTE_DIR && cp -n config.yaml config.yaml.sd_bak && sed -i -e 's/^  owner_score: size_debiased\$/  owner_score: fused_max/' -e '/^  owner_size_family:/d' -e '/^  owner_size_weight:/d' config.yaml && ! grep -q owner_size config.yaml" \
    || fail "config swap on $h"
done
say "remote config swapped"

# ce（score-server．fp16・最大長 1,024）
bash $HOSTS scorers-up > "$LOG.scorers_up" 2>&1 || fail scorers-up
bash $HOSTS tunnels-open scorer > "$LOG.tunnels" 2>&1 || fail tunnels-open-scorer
read -r -a SCORER_ARGS <<< "$(bash $HOSTS urls scorer)"
for r in "${RUNS[@]}"; do
  until_done "ce $r" uv run python scripts/d0009/b3icl_ce_features.py "results/$r" "${SCORER_ARGS[@]}" --resume >> "$LOG.ce" 2>&1 || fail "ce $r"
done
say "ce done"
bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS scorers-down > /dev/null 2>&1

# 判定（qwen3:8b．最終回答と全候補．E3 の P-rrf の進捗と，この段の先の実行の進捗を使い回す）
bash $HOSTS ollama-up qwen3:8b > "$LOG.ollama_up" 2>&1 || fail ollama-up-qwen3
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama
read -r -a OLLAMA_ARGS <<< "$(bash $HOSTS urls ollama)"
for r in "${RUNS[@]}"; do
  share=()
  for f in artifacts/enronqa/judge_raw/e3rj_p_rrf_r1.qwen3_8b.progress.jsonl \
    artifacts/enronqa/judge_raw/d0010_e3_h3_p_rrf_r{2,3}.qwen3_8b.progress.jsonl \
    artifacts/enronqa/judge_raw/p2p_sd_h3_p_r*.qwen3_8b.progress.jsonl; do
    [ -e "$f" ] && share+=(--share-progress "$f")
  done
  until_done "judge $r" uv run atrium judge --data-dir artifacts "${OLLAMA_ARGS[@]}" --resume \
    --with-candidates "${share[@]}" --run-dir "results/$r" >> "$LOG.judge" 2>&1 || fail "judge $r"
done
say "judge done"
bash $HOSTS tunnels-close > /dev/null 2>&1

# 検証（gemma4-12b-it-qat．V2 の特徴量）．入力が同じ候補の得点は E3 の P-rrf（と先に済んだ P_sd の回）から種として写す
bash $HOSTS ollama-up "$VERIFY_MODEL" > "$LOG.ollama_up2" 2>&1 || fail ollama-up-gemma
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama2
read -r -a VERIFY_ARGS <<< "$(bash $HOSTS urls ollama | sed 's/--ollama-url/--url/g')"
done_runs=()
for r in "${RUNS[@]}"; do
  uv run python scripts/d0010/e3_seed_verify.py "results/$r" --from "${E3_P_RRF[@]}" "${done_runs[@]}" >> "$LOG.verify" 2>&1 || fail "seed-verify $r"
  until uv run atrium verify-features --run-dir "results/$r" --out-dir "results/$r" --data-dir artifacts \
    --model "$VERIFY_MODEL" "${VERIFY_ARGS[@]}" --resume > "results/$r/verify.log" 2>&1; do
    echo "verify-features $r failed; retry in ${RETRY_WAIT_S}s" >> "$LOG.verify"
    sleep "$RETRY_WAIT_S"
  done
  tail -1 "results/$r/verify.log" >> "$LOG.verify"
  done_runs+=("results/$r")
done
say "verify done"
bash $HOSTS tunnels-close > /dev/null 2>&1

# 棄権の判定（qwen3:8b．CRAG 式の得点の併記用．labels は results/p2p_probe_size_debias/labels/）
bash $HOSTS ollama-up qwen3:8b > "$LOG.ollama_up3" 2>&1 || fail ollama-up-qwen3-2
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama3
run_args=()
for r in "${RUNS[@]}"; do run_args+=(--run-dir "results/$r"); done
until_done abstain uv run atrium abstain-judge --data-dir artifacts "${OLLAMA_ARGS[@]}" "${run_args[@]}" \
  --out-dir "$LABELS" --resume >> "$LOG.abstain" 2>&1 || fail abstain
say "abstain done"

bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS all-down > /dev/null 2>&1
restore_remote_config
say "ALL POST DONE"
