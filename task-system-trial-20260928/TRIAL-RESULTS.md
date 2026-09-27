# #51 本地实测原始记录（Vikunja / Kestra / Gitea）
> 日期: 2026-09-28 05:47–06:10 (Asia/Shanghai) ｜ 执行: turing ｜ 目录: ~/agent-logs/t51
> 环境: 40 核 / 15.7GB RAM（实测时 available ~10GB）/ 无 root（docker socket 不可用）/ java 25.0.3 / node v22 / python 3.13
> 纪律: 模型服务未启动（10303 等端口全关）；全部为一次性试用，未改动现有系统

## 1. Vikunja v2.6.0（任务层候选）

启动（零 root，单二进制 + SQLite）:
```
curl -sL -o vikunja-server.zip https://github.com/go-vikunja/vikunja/releases/download/v2.6.0/vikunja-v2.6.0-linux-amd64-full.zip
unzip -q vikunja-server.zip -d vikunja-server
export VIKUNJA_SERVICE_INTERFACE=127.0.0.1:3456 VIKUNJA_DATABASE_TYPE=sqlite VIKUNJA_DATABASE_PATH=./vikunja.db
export VIKUNJA_SERVICE_JWTSECRET=<random> VIKUNJA_OUTGOINGREQUESTS_ALLOWNONROUTABLEIPS=true
nohup ./vikunja-server/vikunja-v2.6.0-linux-amd64 > vikunja-srv.log 2>&1 &
```

结果（API 实测，均 HTTP 2xx）:
- POST /api/v1/register + /api/v1/login → JWT（注册密码需 ≥8 位且含大小写/数字/特殊字符，首轮 4xx 后修正）
- PUT /api/v1/projects → 建项目 #2；PUT /api/v1/projects/2/tasks → 建任务
- PUT /api/v1/tasks/{id}/relations {"other_task_id":1,"relation_kind":"blocked"} → 依赖关系 OK
- 同接口 relation_kind="subtask" → 子任务 OK；GET task 返回 related_tasks.blocked / subtask
- PUT /api/v1/projects/2/webhooks {target_url, events:[task.created,task.updated,task.relation.created,task.comment.created]} → 建 webhook OK
- 触发更新 → **webhook 实际投递成功**（本机监听 192.168.1.14:39998 收到 task.updated JSON）
- 坑 1：默认 `outgoingrequests.allownonroutableips=false`，webhook 目标是私网/回环会被 SSRF 防护拒绝
  （日志原文：`prohibited IP address: 192.168.1.14 is not a permitted destination (denied by: 192.168.0.0/16)`）；置 true 后投递成功
- 坑 2：relation 字段名是 `other_task_id`（不是 task_id），错了报 4002 "This task does not exist"

veans CLI（v2.6.0 随发行版附带的 agent 专用 CLI，实测）:
- `veans init --server http://127.0.0.1:3456 --token <JWT> --project 2 --no-hooks`
  → 创建 bot 用户 bot-trial-repo、把项目共享给 bot、初始化 Kanban 泳道（To-Do/Doing/In Review/Done/Scrapped）、写 .veans.yml
- `veans prime` → 输出 agent 系统提示词（要求 agent 用 veans 而不是 TodoWrite；给出 claim/create/update 用法）
- `veans claim 1` → **bot 成为 assignee + 任务从 To-Do 移到 Doing + 打标签 `veans:branch:master`**
- `veans list --ready` → 只返回「Todo 且未被 blocked」的任务（实测 #3），依赖门控生效
- `veans create/list/update/api` 可用；`veans init --install-claude/--install-opencode` 可给编码 agent 注入 hook

## 2. Kestra v2.0.3（驱动层候选）

启动（零 root，self-executing jar + 内嵌 H2）:
```
curl -sL -o kestra-2.0.3 https://github.com/kestra-io/kestra/releases/download/v2.0.3/kestra-2.0.3
mkdir -p confs   # 坑：自执行脚本不建 confs 目录，缺目录会因 MICRONAUT_CONFIG_FILES 指向不存在文件而启动失败
export KESTRA_CONFIGURATION='kestra:\n  server:\n    basic-auth:\n      username: admin@kestra.io\n      password: Admin1234'
JAVA_OPTS=-Xmx1500m bash kestra-2.0.3 server local
```
- 2.x 默认强制 HTTP Basic（admin@kestra.io/Admin1234 需显式配置）；API 路径含 tenant：/api/v1/main/...；人工执行 flow 用 `POST /api/v1/main/executions/{namespace}/{flowId}` 且 Content-Type 必须 multipart/form-data（json 报 415）；恢复用 `/api/v1/main/executions/{id}/actions/resume`

实测 flow（trial-flow.yaml）: Webhook 触发 → http.Request 调 Gitea /api/v1/version → Assert 门槛 → Pause 人工审批 → Log
- 手动触发执行：fetch_gitea_version SUCCESS → threshold_gate SUCCESS → human_approval **PAUSED**
- `POST .../resume` 后 → 4 步全 SUCCESS
- Webhook 触发：`POST /api/v1/main/executions/webhook/trial/trial-task-driven/trial-dispatch` 携带 body → 新执行被拉起（trigger.type=io.kestra.plugin.core.trigger.Webhook），同样停在人工审批，resume 后 SUCCESS
- 插件：core（含 http.Request/flow.Pause/execution.Assert/log.Log）+ script-python/shell + ai + docker + jdbc 等；官方 MCP server 独立包 kestra-io/mcp-server-python
- 内存实测：JVM 限 1.5G 可跑（默认 MaxRAMPercentage=50 会拿更多）

## 3. Gitea 1.27.2（现有真源能力核查，只读）

- GET /api/v1/version → {"version":"1.27.2"}
- GET /api/v1/repos/base/cland-crawler/issues/51/dependencies → HTTP 200 + []
- swagger.v1.json 确认端点存在：/repos/{owner}/{repo}/issues/{index}/dependencies (GET/POST/DELETE)、/repos/{owner}/{repo}/issues/{index}/blocks (GET/POST/DELETE)，总 308 个 API path
- 1.24 release note（blog.gitea.com）：Issues 亮点 "Add sub issue list support"；1.27：Projects "Allow multiple projects per issue and pull request"
- 官方 MCP：gitea/gitea-mcp（gitea.com），v1.7.0 2026-08-27，96★，未内置到 Gitea（issue #35506 2026-08-07 closed："I think we better keep it separate"）
- 已知缺口：issue #37151 open「Expose kanban issue ordering via API (critical for working with agentic workflows)」

## 4. 资源与清理
- 实测期间 `free -m` available ≥9GB；未启动任何模型服务
- 服务监听：127.0.0.1:3456（Vikunja）、127.0.0.1:8080/37989（Kestra）、127.0.0.1:39998（webhook 接收器，0.0.0.0 绑定）
- 产物保留于本目录：trial-flow.yaml、hook_server2.py、webhook_received2.log、vikunja-openapi.json、evidence-docs.md、kestra-api.yml
