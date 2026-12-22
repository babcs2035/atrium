#!/usr/bin/env bash
# d0010 D1（Iteration 61）：deploy の後に，配置の台数・container の起動と停止・healthz を確かめて 1 行ずつ出す（G-DEPLOY・G-PLACE）．制御点で動かす．
#   ssh wafl-ctrl5 "cd <remote_dir> && bash scripts/d0010/d1_deploy_check.sh <N>"
# 出力：`placement nodes=<n> inboxes=<m> unique=<u> per_node_min=<a> per_node_max=<b>`，専門家 30 台ごとに
#   `host=<ip> assigned=<0|1> slots=<k> node_containers_running=<c> ollama_containers_running=<o> healthz=<codes>`．
# slots はそのホストの配置の中のノードの数（N ＝ 60 なら 2），healthz は slot ごと（ポート NODE_PORT + j）のコードの空白区切り．
# 異常（配置の台数が N でない・150 受信箱が 1 回ずつでない・割り当てた台の container の数が slots でない・外した台の container が動いている・
# healthz が全て 200 でない・Ollama の container が 1 つでない）は `FAIL ...` の行にする（Iteration 62：N ＝ 60 の 1 台 2 つ，N ＝ 30 で node1 が残らない）．
source "$(dirname "$0")/../remote/lib.sh"
N=${1:?usage: d1_deploy_check.sh <N>}
PLACEMENT="artifacts/$DATASET/placement.json"
python3 - "$PLACEMENT" "$N" << 'PY'
import json, sys
nodes = json.load(open(sys.argv[1], encoding="utf-8"))["nodes"]
shards = [s for n in nodes for s in n["shard_ids"]]
counts = [len(n["shard_ids"]) for n in nodes]
print(f"placement nodes={len(nodes)} inboxes={len(shards)} unique={len(set(shards))} per_node_min={min(counts)} per_node_max={max(counts)}")
if len(nodes) != int(sys.argv[2]) or len(shards) != len(set(shards)) or len(shards) != 150:
    print("FAIL placement (nodes != N or the 150 inboxes are not each placed once)")
PY
assigned_hosts=$(python3 -c "import json,sys; print(' '.join(n['host'] for n in json.load(open('$PLACEMENT'))['nodes']))")
for host in $EXPERTS; do
  slots=0
  for h in $assigned_hosts; do [ "$h" = "$host" ] && slots=$((slots + 1)); done
  running=$(nssh "$host" "docker ps --filter name=node --filter status=running --format '{{.Names}}' | grep -c 'atrium-node' || true" 2> /dev/null | grep -v '^\*\*' | tail -1)
  ollama=$(nssh "$host" "docker ps --filter name=ollama --filter status=running --format '{{.Names}}' | grep -c 'ollama' || true" 2> /dev/null | grep -v '^\*\*' | tail -1)
  codes=""
  for ((j = 0; j < slots; j++)); do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "http://$host:$((NODE_PORT + j))/healthz" || true)
    codes="$codes $code"
  done
  echo "host=$host assigned=$((slots > 0 ? 1 : 0)) slots=$slots node_containers_running=${running:-?} ollama_containers_running=${ollama:-?} healthz=${codes:- 000}"
  if [ "$slots" -gt 0 ]; then
    [ "${running:-0}" = "$slots" ] || echo "FAIL $host assigned $slots slots but ${running:-?} node containers running"
    [ "${ollama:-0}" = 1 ] || echo "FAIL $host ollama containers running is ${ollama:-?} (expected 1)"
    for c in $codes; do [ "$c" = 200 ] || echo "FAIL $host healthz $c"; done
  elif [ "${running:-0}" != 0 ]; then
    echo "FAIL $host not assigned but a node container is running"
  fi
done
