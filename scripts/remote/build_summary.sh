#!/usr/bin/env bash
# 制御点で term_probe・hybrid_probe・bm25_probe の要約の成果物とオフラインの選択を作る（p0006 P4・p0007 A4．`atrium build-summary`）．
#
# 使い方（操作端末から，イメージを publish した後に
# `bash scripts/tasks/remote.sh build_summary <out_name> <placement_run>` を実行し，results/<out_name> を rsync で取得する）:
#   bash scripts/remote/build_summary.sh <out_name> <placement_run> [<summary_dirname> [<placement_file>]]
# 要約は <data_dir>/enronqa/<summary_dirname>/（既定 summary．新しいサブディレクトリ．既存の成果物は変えない）へ，オフラインの選択は results/<out_name>/ へ書く．
# 配置は results/<placement_run>/<placement_file>（既定 placement.json）．環境変数 BUILD_SUMMARY_CPU=1 なら GPU を使わず CPU で流す（運用ルール 8．d0010 D1 の summary_n15）．
# 本文の埋め込みは frontier-eval のキャッシュ（<data_dir>/enronqa/frontier/）を再利用する．
source "$(dirname "$0")/lib.sh"

USAGE="usage: build_summary.sh <out_name> <placement_run>"
OUT=${1:?$USAGE}
PLACEMENT_RUN=${2:?$USAGE}
SUMMARY_NAME=${3:-summary}
PLACEMENT_FILE=${4:-placement.json}
GPU_ARGS=(--runtime nvidia -e NVIDIA_VISIBLE_DEVICES=all)
if [ -n "${BUILD_SUMMARY_CPU:-}" ]; then GPU_ARGS=(); fi
mkdir -p "$DATA_DIR/enronqa/$SUMMARY_NAME" "$DATA_DIR/enronqa/frontier"
docker pull -q "$IMAGE_FULL" > /dev/null
docker run --rm "${GPU_ARGS[@]}" --user "$HOST_UID:$HOST_GID" \
  -e HOME=/tmp -e HF_HOME=/data/.cache/huggingface -e HF_HUB_OFFLINE=1 \
  -v "$DATA_DIR:/data:ro" -v "$DATA_DIR/enronqa/$SUMMARY_NAME:/summary" -v "$DATA_DIR/enronqa/frontier:/frontier" \
  -v "$PWD/results:/results" -v "$PWD/config.yaml:/app/config.yaml:ro" \
  "$IMAGE_FULL" atrium --config /app/config.yaml build-summary --data-dir /data \
  --placement "/results/$PLACEMENT_RUN/$PLACEMENT_FILE" --work-dir /frontier \
  --summary-dir /summary --out-dir "/results/$OUT"
