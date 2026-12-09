#!/bin/sh
# dailycheckin-lite 青龙启动脚本
# 整理者：like-tbmost
set -e

BASE_DIR=$(cd "$(dirname "$0")" && pwd)
cd "$BASE_DIR"

if ! python3 -c 'import requests' >/dev/null 2>&1; then
  echo "首次运行：安装 Python 依赖 requests ..."
  python3 -m pip install -q -r requirements.txt
fi

exec python3 -m dailycheckin_lite.main --include BILIBILI ALIYUN FNNASCLUB YOUDAO "$@"
