#!/usr/bin/env bash
# d0010 F2（Iteration 57）の G-MODE：deploy の後に，専門家 30 台の通信の形が config.yaml の experiment.transport のとおりかを制御点で確かめる．
# 使い方：f2_chain.sh が `ssh <制御点> "cd $REMOTE_DIR && bash scripts/d0010/f2_gmode.sh"` で呼ぶ（制御点で動かす．config.yaml は deploy が同期したもの）．
# tls：https の /healthz が CA の検証つきで成功し，http が失敗し，openssl s_client の検証が成功（Verify return code: 0）し版が TLSv1.3．
# plain：http の /healthz が成功する．1 台 1 行（<host> <結果> ...）を標準出力へ出し，1 台でも落ちたら終了コード 1．
source "$(dirname "$0")/../remote/lib.sh"

TLS_CA="$REMOTE_DIR/tls/ca.crt"
CHECK_PARALLEL=10
export NODE_PORT TLS_CA

check_host() {
  local host=$1 out version cipher verify
  if [ "$TRANSPORT" = plain ]; then
    if curl -fsS --max-time 5 -o /dev/null "http://$host:$NODE_PORT/healthz"; then echo "$host ok http"; else echo "$host FAIL http-healthz"; fi
    return
  fi
  local fails=""
  curl -fsS --max-time 5 --cacert "$TLS_CA" -o /dev/null "https://$host:$NODE_PORT/healthz" 2> /dev/null || fails="$fails https-healthz"
  if curl -fsS --max-time 5 -o /dev/null "http://$host:$NODE_PORT/healthz" 2> /dev/null; then fails="$fails http-accepted"; fi
  out=$(echo | timeout 10 openssl s_client -connect "$host:$NODE_PORT" -CAfile "$TLS_CA" -verify_ip "$host" -verify_return_error 2>&1)
  # `New, TLSv1.3, Cipher is TLS_AES_256_GCM_SHA384` の行（OpenSSL 3.0 の s_client．セッションの表の Protocol の行は標準入力が閉じると出ない）
  version=$(grep -m1 -oE '^New, TLSv[0-9.]+' <<< "$out" | grep -oE 'TLSv[0-9.]+')
  cipher=$(grep -m1 -oE 'Cipher is [A-Za-z0-9_-]+' <<< "$out" | sed 's/Cipher is //')
  verify=$(grep -m1 -oE 'Verify return code: [0-9]+' <<< "$out" | grep -oE '[0-9]+$')
  [ "$version" = TLSv1.3 ] || fails="$fails version=${version:-none}"
  [ "$verify" = 0 ] || fails="$fails verify=${verify:-none}"
  if [ -z "$fails" ]; then echo "$host ok ${version} ${cipher} verify=$verify"; else echo "$host FAIL$fails"; fi
}
export -f check_host
export TRANSPORT

# shellcheck disable=SC2086
printf '%s\n' $EXPERTS | xargs -P "$CHECK_PARALLEL" -I{} bash -c 'check_host {}' | sort
