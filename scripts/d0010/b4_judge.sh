#!/usr/bin/env bash
# d0010 B4（Iteration 65）：E3 の 6 実行の最終回答を別の系統の判定モデル（Ministral 3 8B Instruct 2512 Q4_K_M）で採点し直す駆動．wafl500〜509 の Ollama（専用の container）で動かす．
# 使い方（リポジトリの直下．gpu4 の GPU は使わない．運用ルール 13〜15）:
#   bash scripts/d0010/b4_judge.sh free      他の研究者の GPU のプロセスが無いかを確かめる（無ければ 0）
#   bash scripts/d0010/b4_judge.sh import    各台で hf download（既定のキャッシュ．revision 固定）→ sha256 を model/gguf.json に記録 → container を立てて ollama create
#   bash scripts/d0010/b4_judge.sh up        container を起動し，モデルを載せ，SSH の転送を開く
#   bash scripts/d0010/b4_judge.sh ps        各台の `ollama ps`（GPU に全て載っているか）を gpu_ps.log に追記して表示する
#   bash scripts/d0010/b4_judge.sh smoke     50 件の採点（G-J1）
#   bash scripts/d0010/b4_judge.sh judge     全件の採点（--resume．GPU の状態を gpu_usage.log に記録）
#   bash scripts/d0010/b4_judge.sh down      転送を閉じ，専用の container を止める（モデル・image・volume は削除しない）
# 使う台は B4_HOSTS（既定は wafl500〜509）．モデルは環境変数 B4_MODEL_REPO・B4_GGUF・B4_REVISION・B4_TAG・B4_PARALLEL で替えられる
# （予備の Phi-4 は journal の Iteration 65 に事前登録．替えたら記録する）．83 °C 以上の台には新しい要求を送らない（B120）．
# 既存の atrium-ollama-1（qwen3:8b ほか）は止めるだけで消さない．専用の container は atrium-judge-b4（127.0.0.1:11437）．
set -uo pipefail
cd /home/ktakahashi/workspace/atrium || exit 1
OUT=results/d0010_b4_judge_robustness
ALL_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
B4_HOSTS=${B4_HOSTS:-$ALL_HOSTS}
B4_MODEL_REPO=${B4_MODEL_REPO:-mistralai/Ministral-3-8B-Instruct-2512-GGUF}
B4_GGUF=${B4_GGUF:-Ministral-3-8B-Instruct-2512-Q4_K_M.gguf}
B4_REVISION=${B4_REVISION:-0102285ad796bd99af90f58de616092e5630e970}
B4_TAG=${B4_TAG:-ministral3-judge:8b-q4km}
B4_PARALLEL=${B4_PARALLEL:-2}
# Ollama 0.35.1 は Modelfile の TEMPLATE を使わず GGUF の chat template を使い，system が無いと長い既定のシステムプロンプト（Le Chat の説明．
# 「Say hi」で 537 トークン）を入れる．既存の判定（system を渡さない）と入力を揃えるため，SYSTEM を空白 1 文字にして既定の文を置き換える（8 トークン）．
B4_SYSTEM=${B4_SYSTEM-' '} # 空文字を渡すと SYSTEM を書かない（Phi-4．既定の system が無いことを prompt_eval_count で確かめる）
IMAGE=127.0.0.1:5000/mirror/ollama:0.35.1
CONTAINER=atrium-judge-b4
VOLUME=atrium-judge-b4
HOST_PORT=11437
NUM_CTX=16384
WORK='$HOME/workspace/ktakahashi/atrium'
SOCK_DIR=/tmp/b4-tunnels
TEMP_LIMIT_C=83
SNAP_INTERVAL_S=60
INCOMPLETE_EXIT_CODE=3
UP_WAIT_S=300
SSH_B=(-q -o BatchMode=yes -o ConnectTimeout=15)
mkdir -p "$OUT/model" "$OUT/labels" "$SOCK_DIR"

rssh() { ssh "${SSH_B[@]}" "$1" "${@:2}" 2> /dev/null | grep -v '^\*\*'; return "${PIPESTATUS[0]}"; }
num_of() { echo "${1#wafl5}"; }
host_temp() { rssh "$1" 'nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits' | tail -n 1; }
foreign_procs() { # 自分たちの container 以外の GPU のプロセスの数（他の研究者の使用の検出）
  rssh "$1" 'mine=""; for c in atrium-scorer atrium-ollama-1 atrium-node-1 atrium-judge-b4; do mine="$mine $(docker top $c -eo pid 2>/dev/null | tail -n +2 | tr -d " " | tr "\n" " ")"; done;
    n=0; for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader); do case " $mine " in *" $p "*) ;; *) n=$((n+1));; esac; done; echo $n'
}
oll() { rssh "$1" "curl -fsS -m 900 http://127.0.0.1:$HOST_PORT$2 ${3:+-d '$3'}"; }
urls() { for h in $1; do printf -- '--ollama-url http://127.0.0.1:116%s ' "$(num_of "$h")"; done; echo; }
snap() { for h in $B4_HOSTS; do echo "## $h $(date +%FT%T) $(rssh "$h" 'nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,memory.used --format=csv,noheader,nounits | tr -d " "')"; done >> "$OUT/gpu_usage.log"; }

cmd=${1:?usage: b4_judge.sh free|import|up|ps|smoke|judge|down}
case "$cmd" in
  free)
    rc=0
    for h in $B4_HOSTS; do
      n=$(foreign_procs "$h")
      if [ "$n" != 0 ]; then echo "$h: ${n:-unknown} GPU process(es) of other users" >&2; rc=1; fi
    done
    exit "$rc"
    ;;
  import)
    bash "$0" free || { echo "a GPU is used by another user; stop" >&2; exit 1; }
    for h in $B4_HOSTS; do
      # 既存の Ollama は止めるだけ（消さない）．GPU を空けてから専用の container を立てる
      rssh "$h" "docker stop atrium-scorer atrium-node-1 atrium-ollama-1 $CONTAINER > /dev/null 2>&1; true"
      rssh "$h" "$WORK/.venv-hf/bin/hf download $B4_MODEL_REPO $B4_GGUF --revision $B4_REVISION" | tail -n 1
      snapshot_dir="\$HOME/.cache/huggingface/hub/models--${B4_MODEL_REPO/\//--}/snapshots/$B4_REVISION"
      sha=$(rssh "$h" "sha256sum \$(readlink -f $snapshot_dir/$B4_GGUF) | cut -d' ' -f1")
      echo "{\"host\": \"$h\", \"repo\": \"$B4_MODEL_REPO\", \"file\": \"$B4_GGUF\", \"revision\": \"$B4_REVISION\", \"sha256\": \"$sha\"}" >> "$OUT/model/gguf.json"
      rssh "$h" "set -e
        BLOB=\$(readlink -f $snapshot_dir/$B4_GGUF)
        docker volume create $VOLUME > /dev/null
        docker rm -f $CONTAINER > /dev/null 2>&1 || true
        docker run -d --name $CONTAINER --runtime nvidia -e NVIDIA_VISIBLE_DEVICES=all -p 127.0.0.1:$HOST_PORT:11434 \
          -e OLLAMA_NUM_PARALLEL=$B4_PARALLEL -e OLLAMA_VULKAN=0 -v $VOLUME:/root/.ollama -v \"\$BLOB\":/gguf/$B4_GGUF:ro $IMAGE > /dev/null
        until curl -s localhost:$HOST_PORT/api/version > /dev/null; do sleep 2; done
        true" || { echo "$h: container start failed" >&2; exit 1; }
      # Modelfile は手元で作って流し込む（引用符を ssh の入れ子で壊さないため）
      { printf 'FROM /gguf/%s\n' "$B4_GGUF"; [ -n "$B4_SYSTEM" ] && printf 'SYSTEM "%s"\n' "$B4_SYSTEM"; true; } > "$OUT/model/Modelfile"
      ssh "${SSH_B[@]}" "$h" "docker exec -i $CONTAINER sh -c 'cat > /tmp/Modelfile' && docker exec $CONTAINER ollama create $B4_TAG -f /tmp/Modelfile" < "$OUT/model/Modelfile" 2>&1 | grep -v '^\*\*' | tail -n 2
      rssh "$h" "docker exec $CONTAINER ollama show --modelfile $B4_TAG" > "$OUT/model/modelfile_$h.txt"
      [ -s "$OUT/model/modelfile_$h.txt" ] || { echo "$h: ollama create failed" >&2; exit 1; }
      echo "$h imported"
    done
    ;;
  up)
    bash "$0" free || { echo "a GPU is used by another user; stop" >&2; exit 1; }
    for h in $B4_HOSTS; do
      n=$(num_of "$h")
      rssh "$h" "docker stop atrium-scorer atrium-node-1 atrium-ollama-1 > /dev/null 2>&1; docker start $CONTAINER > /dev/null" || exit 1
      waited=0
      until oll "$h" /api/version > /dev/null 2>&1; do
        sleep 3
        waited=$((waited + 3))
        [ "$waited" -ge "$UP_WAIT_S" ] && { echo "$h: ollama did not start" >&2; exit 1; }
      done
      oll "$h" /api/generate "{\"model\":\"$B4_TAG\",\"keep_alive\":-1,\"options\":{\"num_ctx\":$NUM_CTX}}" > /dev/null || { echo "$h: could not load $B4_TAG" >&2; exit 1; }
      sock="$SOCK_DIR/$h.sock"
      [ -S "$sock" ] && ssh -S "$sock" -O exit "$h" > /dev/null 2>&1
      ssh "${SSH_B[@]}" -f -N -M -S "$sock" -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L "116$n:127.0.0.1:$HOST_PORT" "$h" || exit 1
    done
    snap
    ;;
  ps)
    for h in $B4_HOSTS; do { echo "## $h $(date +%FT%T)"; oll "$h" /api/ps; echo; } | tee -a "$OUT/gpu_ps.log"; done
    ;;
  smoke)
    read -r -a url <<< "$(urls "$B4_HOSTS")"
    uv run python scripts/d0010/b4_judge_robustness.py smoke --model "$B4_TAG" "${url[@]}" 2>&1 | tee -a "$OUT/smoke.log"
    ;;
  judge)
    (while true; do snap; sleep "$SNAP_INTERVAL_S"; done) &
    snap_pid=$!
    trap 'kill "$snap_pid" 2> /dev/null' EXIT
    while true; do
      # 温度が上限以上の台は外す（残りが 0 になったら冷めるまで待つ）
      usable=""
      for h in $B4_HOSTS; do
        t=$(host_temp "$h")
        if [ -n "$t" ] && [ "$t" -lt "$TEMP_LIMIT_C" ]; then usable="$usable $h"; else echo "$h: ${t:-unknown} C; excluded this round" >&2; fi
      done
      if [ -z "$usable" ]; then sleep 120; continue; fi
      read -r -a url <<< "$(urls "${usable# }")"
      uv run python scripts/d0010/b4_judge_robustness.py judge --model "$B4_TAG" "${url[@]}" 2>&1 | tee -a "$OUT/judge.log"
      rc=${PIPESTATUS[0]}
      echo "judge exit $rc"
      [ "$rc" -eq 0 ] && break
      [ "$rc" -eq "$INCOMPLETE_EXIT_CODE" ] || exit "$rc"
      sleep 60
    done
    ;;
  down)
    for sock in "$SOCK_DIR"/*.sock; do [ -S "$sock" ] && ssh -S "$sock" -O exit dummy > /dev/null 2>&1; done
    for h in $B4_HOSTS; do rssh "$h" "docker stop $CONTAINER > /dev/null 2>&1; true"; done
    ;;
  *)
    echo "unknown command $cmd" >&2
    exit 2
    ;;
esac
