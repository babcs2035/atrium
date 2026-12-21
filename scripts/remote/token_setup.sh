#!/usr/bin/env bash
# 制御点で，要求ごとの署名付きトークン（experiment.transport: tls_token．d0010 F2）の送り手ごとの対称鍵（32 B の乱数）を作る．
#
# 使い方（制御点で．`mise run deploy` が transport: tls_token のときに自動で呼ぶ）:
#   bash scripts/remote/token_setup.sh
# $REMOTE_DIR/tls-ca/token/（権限 700．repo と操作端末には置かない）に，送り手ごとの <keyid>.json（{"keyid": ..., "key": <hex>}．権限 600）を作る．
# 送り手は質問者（keyid requester），専門家ノード全て（node-<IP>．委託をするノード），G-MODE の確かめ専用（gmode．制御点からだけ使う）．
# 既にある鍵は作り直さない．token_keys.json（全送り手の {keyid: hex} の表）は毎回作り直す（ノードへだけ配る）．
# 配布（各ホストの $REMOTE_DIR/tls/token_key.json，ノードの token_keys.json）は deploy.sh が行う．
source "$(dirname "$0")/lib.sh"

TOKEN_DIR="$REMOTE_DIR/tls-ca/token"
KEY_BYTES=32
umask 077
mkdir -p "$TOKEN_DIR"
chmod 700 "$TOKEN_DIR"
cd "$TOKEN_DIR"

senders=(requester gmode)
for host in $EXPERTS; do senders+=("node-$host"); done
for keyid in "${senders[@]}"; do
  if [ ! -f "$keyid.json" ]; then
    printf '{"keyid": "%s", "key": "%s"}\n' "$keyid" "$(openssl rand -hex "$KEY_BYTES")" > "$keyid.json"
  fi
done
python3 - "${senders[@]}" << 'PY'
import json, sys
table = {k: json.load(open(f"{k}.json"))["key"] for k in sys.argv[1:]}
assert all(len(v) == 64 for v in table.values())
with open("token_keys.json", "w") as f:
    json.dump(table, f)
PY
log "token keys are ready in $TOKEN_DIR (${#senders[@]} senders)"
