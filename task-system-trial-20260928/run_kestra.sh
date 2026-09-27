#!/usr/bin/env bash
# Kestra v2.0.3 self-executing jar 试用（零 root，内嵌存储）——驱动层候选
# 用法: bash run_kestra.sh [工作目录]
set -euo pipefail
WORK="${1:-$(pwd)/kestra-trial}"; mkdir -p "$WORK/confs"; cd "$WORK"
[ -f kestra-2.0.3 ] || curl -sL -o kestra-2.0.3 https://github.com/kestra-io/kestra/releases/download/v2.0.3/kestra-2.0.3
export JAVA_OPTS="-Xmx1500m"
export KESTRA_CONFIGURATION='kestra:
  server:
    basic-auth:
      username: admin@kestra.io
      password: Admin1234'
exec bash kestra-2.0.3 server local
