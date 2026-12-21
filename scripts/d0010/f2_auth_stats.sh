#!/usr/bin/env bash
# d0010 F2（Iteration 58）：専門家 30 台の /healthz（トークンを求めない）から，要求ごとの署名の検証・拒否・委託の署名の累計（tls_token のときの auth 欄）を取る．制御点で動かす．
#   ssh wafl-ctrl5 "cd <REMOTE_DIR> && bash scripts/d0010/f2_auth_stats.sh"
# 1 台 1 行の JSON `{"host": <IP>, "healthz": <応答．取れなければ null>}`．chain が各実行の前と後に取り，差を f2_verdict.py が使う．
source "$(dirname "$0")/../remote/lib.sh"
TLS_CA="$REMOTE_DIR/tls/ca.crt"
SCHEME=https
if [ "$TRANSPORT" = plain ]; then SCHEME=http; fi
for host in $EXPERTS; do
  (
    body=$(curl -fsS --max-time 10 --cacert "$TLS_CA" "$SCHEME://$host:$NODE_PORT/healthz" 2> /dev/null) || body=null
    echo "{\"host\": \"$host\", \"healthz\": $body}"
  ) &
done
wait
