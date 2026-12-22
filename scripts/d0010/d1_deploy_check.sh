#!/usr/bin/env bash
# d0010 D1（Iteration 61）：deploy の後に，配置の台数・container の起動と停止・healthz を確かめて 1 行ずつ出す（G-DEPLOY・G-PLACE）．制御点で動かす．
#   ssh wafl-ctrl5 "cd <remote_dir> && bash scripts/d0010/d1_deploy_check.sh <N>"
# 出力：`placement nodes=<n> inboxes=<m> unique=<u> per_node_min=<a> per_node_max=<b>`，専門家 30 台ごとに
#   `host=<ip> assigned=<0|1> node_containers_running=<k> healthz=<code>`．
# 異常（配置の台数が N でない・150 受信箱が 1 回ずつでない・割り当てた台の container が 1 つでない・外した台の container が動いている・healthz が 200 でない）は `FAIL ...` の行にする．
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
  a=0
  for h in $assigned_hosts; do [ "$h" = "$host" ] && a=1; done
  running=$(nssh "$host" "docker ps --filter name=node --filter status=running --format '{{.Names}}' | grep -c 'atrium-node' || true" 2> /dev/null | grep -v '^\*\*' | tail -1)
  code=000
  if [ "$a" = 1 ]; then code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "http://$host:$NODE_PORT/healthz" || true); fi
  echo "host=$host assigned=$a node_containers_running=${running:-?} healthz=$code"
  if [ "$a" = 1 ] && { [ "${running:-0}" != 1 ] || [ "$code" != 200 ]; }; then echo "FAIL $host assigned but not healthy"; fi
  if [ "$a" = 0 ] && [ "${running:-0}" != 0 ]; then echo "FAIL $host not assigned but a node container is running"; fi
done
