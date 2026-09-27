#!/usr/bin/env bash
# Vikunja v2.6.0 单二进制试用（零 root，SQLite）——任务层候选
# 用法: bash run_vikunja.sh [端口] [数据目录]
set -euo pipefail
PORT="${1:-3456}"; DATA="${2:-$(pwd)/vikunja-data}"
mkdir -p "$DATA"
[ -f vikunja-server/vikunja-v2.6.0-linux-amd64 ] || {
  curl -sL -o vikunja-server.zip https://github.com/go-vikunja/vikunja/releases/download/v2.6.0/vikunja-v2.6.0-linux-amd64-full.zip
  unzip -q vikunja-server.zip -d vikunja-server
}
export VIKUNJA_SERVICE_INTERFACE="127.0.0.1:$PORT" \
       VIKUNJA_SERVICE_PUBLICURL="http://127.0.0.1:$PORT/" \
       VIKUNJA_DATABASE_TYPE=sqlite \
       VIKUNJA_DATABASE_PATH="$DATA/vikunja.db" \
       VIKUNJA_SERVICE_JWTSECRET="${VIKUNJA_SERVICE_JWTSECRET:-change-me-trial}" \
       VIKUNJA_OUTGOINGREQUESTS_ALLOWNONROUTABLEIPS=true
exec ./vikunja-server/vikunja-v2.6.0-linux-amd64
