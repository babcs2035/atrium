#!/usr/bin/env bash
# 制御点で，専門家ノードの TLS の証明書を openssl で作る（d0010 F2．experiment.transport: tls）．
#
# 使い方（制御点で．操作端末からは `bash scripts/tasks/remote.sh tls_setup`．`mise run deploy` が transport: tls のときに自動で呼ぶ）:
#   bash scripts/remote/tls_setup.sh
# 私設の CA 1 つ（ECDSA P-256．自己署名．有効 30 日）と，専門家 1 台ごとの葉の証明書（ECDSA P-256．subjectAltName は IP．CA で署名．有効 30 日）を
# $REMOTE_DIR/tls-ca/ に作る（ca.key は制御点のここだけに置き，repo と操作端末へは出さない．質問者の container が mount する
# $REMOTE_DIR/tls/ とは分け，質問者へ他のホストの鍵が見えないようにする）．既にあるものは作り直さない．期限の 1 日前を切った CA・葉が
# あれば止まる（消して作り直すのは人間の判断）．配布（各ホストの $REMOTE_DIR/tls/ への ca.crt・node.crt・node.key）は deploy.sh が行う．
source "$(dirname "$0")/lib.sh"

TLS_CA_DIR="$REMOTE_DIR/tls-ca"
TLS_DAYS=30
RENEW_MARGIN_S=86400
mkdir -p "$TLS_CA_DIR"
chmod 700 "$TLS_CA_DIR"
cd "$TLS_CA_DIR"
umask 077

if [ ! -f ca.key ] || [ ! -f ca.crt ]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days "$TLS_DAYS" \
    -subj "/CN=atrium-private-ca" -keyout ca.key -out ca.crt \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
  log "created CA (valid $TLS_DAYS days)"
fi
if ! openssl x509 -in ca.crt -noout -checkend "$RENEW_MARGIN_S" > /dev/null; then
  log "CA certificate expires within 1 day: remove $TLS_CA_DIR by hand and run again" >&2
  exit 1
fi

for host in $EXPERTS; do
  if [ ! -f "$host.crt" ] || [ ! -f "$host.key" ]; then
    printf 'subjectAltName=IP:%s\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature\n' "$host" > "$host.ext"
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$host" -keyout "$host.key" -out "$host.csr"
    openssl x509 -req -in "$host.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -days "$TLS_DAYS" -extfile "$host.ext" -out "$host.crt" 2> /dev/null
    rm -f "$host.csr"
  fi
  if ! openssl x509 -in "$host.crt" -noout -checkend "$RENEW_MARGIN_S" > /dev/null; then
    log "certificate of $host expires within 1 day: remove $TLS_CA_DIR/$host.{crt,key} by hand and run again" >&2
    exit 1
  fi
  openssl verify -CAfile ca.crt "$host.crt" > /dev/null
done
log "tls certificates are ready in $TLS_CA_DIR ($(echo "$EXPERTS" | wc -w) hosts)"
