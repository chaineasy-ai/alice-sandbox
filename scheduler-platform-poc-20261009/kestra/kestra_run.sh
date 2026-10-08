#!/usr/bin/env bash
# Kestra (docker, server local) PoC 复现 — #433 hopper
# 用法: bash kestra_run.sh
# 依赖: docker 权限（本机经 sg docker）；镜像 kestra/kestra:latest（内置 220 插件）
set -euo pipefail
AUTH="admin@kestra.io:Admin1234"
HERE="$(cd "$(dirname "$0")" && pwd)"

sg docker -c "docker rm -f kestra-poc" >/dev/null 2>&1 || true
sg docker -c "docker run -d --name kestra-poc -p 8080:8080 -e 'KESTRA_CONFIGURATION=
kestra:
  server:
    basic-auth:
      username: admin@kestra.io
      password: Admin1234' kestra/kestra:latest server local"
echo "等待 Kestra 就绪 ..."; sleep 35

# 建 flow（Kestra 2.x API 收 application/x-yaml；dependsOn → 用 Sequential/Dag；maxAttempt→maxAttempts）
for f in pg_backup_poc retry_fail_poc; do
  curl -s -u "$AUTH" -X POST "http://127.0.0.1:8080/api/v1/main/flows" \
    -H "Content-Type: application/x-yaml" --data-binary "@$HERE/flows/$f.yaml" -o /dev/null -w "create $f HTTP=%{http_code}\n"
done

sg docker -c "docker exec kestra-poc rm -f /tmp/k_transient" >/dev/null 2>&1 || true
for f in pg_backup_poc retry_fail_poc; do
  curl -s -u "$AUTH" -X POST "http://127.0.0.1:8080/api/v1/main/executions/poc/$f" -o /tmp/ke.json -w "exec $f HTTP=%{http_code}\n"
  python3 -c "import json;d=json.load(open('/tmp/ke.json'));print('  execId',d['id'],d['state']['current'])"
done

echo "等待执行 ..."; sleep 25
for eid in $(curl -s -u "$AUTH" "http://127.0.0.1:8080/api/v1/main/executions/search?namespace=poc" \
    | python3 -c "import sys,json;[print(x['id']) for x in json.load(sys.stdin)['results']]" 2>/dev/null | head -2); do
  curl -s -u "$AUTH" "http://127.0.0.1:8080/api/v1/main/executions/$eid" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);print('flow',d['flowId'],d['state']['current']);[print('  ',t['taskId'],t['state']['current'],'attempts=',len(t.get('attempts',[]))) for t in d.get('taskRunList',[])]"
done
