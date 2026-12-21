#!/usr/bin/env bash
# d0010 F2（Iteration 57）の G-MODE：deploy の後に，専門家 30 台の通信の形が config.yaml の experiment.transport のとおりかを制御点で確かめる．
# 使い方：f2_chain.sh が `ssh <制御点> "cd $REMOTE_DIR && bash scripts/d0010/f2_gmode.sh"` で呼ぶ（制御点で動かす．config.yaml は deploy が同期したもの）．
# tls：https の /healthz が CA の検証つきで成功し，http が失敗し，openssl s_client の検証が成功（Verify return code: 0）し版が TLSv1.3．
# tls_token：tls の確かめに加え，確かめ専用の鍵（keyid gmode．$REMOTE_DIR/tls-ca/token/gmode.json．制御点だけが持つ）で署名した GET /v1/alive について，
#   正しいトークン → 200，トークン無し → 401，同じ nonce の 2 回目 → 401，created が 600 秒前 → 401 を確かめる（RFC 9421 の署名の基の文字列は atrium.request_auth と同じ形）．
#   tls の組では，トークン無しの GET /v1/alive が 200 になることを確かめる．
# plain：http の /healthz が成功する．1 台 1 行（<host> <結果> ...）を標準出力へ出し，1 台でも落ちたら終了コード 1．
source "$(dirname "$0")/../remote/lib.sh"

TLS_CA="$REMOTE_DIR/tls/ca.crt"
CHECK_PARALLEL=10
TOKEN_KEY_FILE="$REMOTE_DIR/tls-ca/token/gmode.json"
SKEW_PAST_S=600
export NODE_PORT TLS_CA TOKEN_KEY_FILE SKEW_PAST_S

# alive_status <host> [<created> <nonce>]: GET https://<host>:$NODE_PORT/v1/alive の HTTP の状態の番号．created・nonce を渡すと gmode の鍵で署名を付ける
alive_status() {
  local host=$1 created=${2:-} nonce=${3:-} authority="$1:$NODE_PORT" args=() digest params base sig key
  if [ -n "$created" ]; then
    key=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["key"])' "$TOKEN_KEY_FILE")
    digest="sha-256=:$(printf '' | openssl dgst -sha256 -binary | base64 -w0):"
    params="(\"@method\" \"@path\" \"@authority\" \"content-digest\");created=$created;nonce=\"$nonce\";keyid=\"gmode\";alg=\"hmac-sha256\""
    base=$(printf '"@method": GET\n"@path": /v1/alive\n"@authority": %s\n"content-digest": %s\n"@signature-params": %s' "$authority" "$digest" "$params")
    sig=$(printf '%s' "$base" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:$key" -binary | base64 -w0)
    args=(-H "Content-Digest: $digest" -H "Signature-Input: sig1=$params" -H "Signature: sig1=:$sig:")
  fi
  curl -sS --max-time 5 --cacert "$TLS_CA" -o /dev/null -w '%{http_code}' "${args[@]}" "https://$authority/v1/alive" 2> /dev/null
}

# 署名の基の文字列は，最後の行の後に改行を付けない（RFC 9421 §2.5）．printf '%s' の $(...) は末尾の改行を落とすが，部品の行の間の改行は残る
check_token() {
  local host=$1 now nonce fails=""
  now=$(date +%s)
  nonce=$(openssl rand -hex 16)
  [ "$(alive_status "$host" "$now" "$nonce")" = 200 ] || fails="$fails token-200"
  [ "$(alive_status "$host")" = 401 ] || fails="$fails no-token-401"
  [ "$(alive_status "$host" "$now" "$nonce")" = 401 ] || fails="$fails replay-401"
  [ "$(alive_status "$host" "$((now - SKEW_PAST_S))" "$(openssl rand -hex 16)")" = 401 ] || fails="$fails skew-401"
  echo "$fails"
}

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
  if [ "$TRANSPORT" = tls_token ]; then
    fails="$fails$(check_token "$host")"
  elif [ "$(alive_status "$host")" != 200 ]; then
    fails="$fails alive-without-token-not-200"
  fi
  if [ -z "$fails" ]; then echo "$host ok ${version} ${cipher} verify=$verify"; else echo "$host FAIL$fails"; fi
}
export -f check_host alive_status check_token
export TRANSPORT

# shellcheck disable=SC2086
printf '%s\n' $EXPERTS | xargs -P "$CHECK_PARALLEL" -I{} bash -c 'check_host {}' | sort
