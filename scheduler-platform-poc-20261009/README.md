# scheduler-platform-poc-20261009 — 平台级调度 PoC（#433 · hopper）

`base/cland-crawler#433`（Owner 2026-10-09：要**平台级**调度系统、自建否决；docker 权限已放开）的 hopper 切片：**compose 类候选真跑**。

## 候选与结果（本目录新增真跑）

| 候选 | 形态 | 部署步数 | 资源占用（docker stats） | UI | DAG | 重试 | 失败 | 定时 |
|---|---|---|---|---|---|---|---|---|
| **DolphinScheduler 3.2.2** | 单容器 standalone | 1（docker run） | 空闲/在跑 **3.45 GiB** | ✅ 12345 | ✅ SUCCESS | ✅ attempt3 | ✅ FAILURE | ✅ 内置 cron |
| **Kestra (latest 2.x)** | **docker compose** 单容器 `server local` | 1（compose up） | 空闲 1.2 / 在跑 **2.06 GiB**（PSS ≈1.45 GiB） | ✅ 8080 | ✅ SUCCESS | ✅ 3 attempts | ✅ FAILED | ✅ Schedule cron |

> 资源为 `docker stats` 口径（容器总占用）。两套同时在跑 ≈5.5 GiB；**生产建议只起一套**。
> 另 4 候选（Prefect/Dagster/Temporal/Airflow）见上一轮 `scheduler-poc-20261003/` 的 pip 真跑。

## 目录

- `dolphinscheduler/ds_poc.py` — DS API 建 DAG/上线/触发/轮询（含踩坑说明）
- `dolphinscheduler/ds_neg_control.py` — DS 依赖负控（prep 失败 → downstream 不跑）
- `kestra/docker-compose.yml` — Kestra 单容器 compose（内嵌 H2）
- `kestra/kestra_run.sh` + `kestra/flows/*.yaml` — Kestra 建 flow/执行（含告警红/绿：`alert_fail_poc`/`alert_ok_poc`）
- `kestra/alert_sink.py` — 本机告警接收器（:8099，验「失败→告警红；成功→绿」）
- `evidence/` — UI 截图（DS/Kestra）
- `logs/` — 容器原始日志

## 复现

```bash
# DolphinScheduler
sg docker -c "docker run -d --name ds-standalone -p 12345:12345 apache/dolphinscheduler-standalone-server:3.2.2"
sleep 60 && curl -s http://127.0.0.1:12345/dolphinscheduler/actuator/health   # {"status":"UP",...}
python3 dolphinscheduler/ds_poc.py
python3 dolphinscheduler/ds_neg_control.py

# Kestra（compose，推荐）
sg docker -c "docker compose -f kestra/docker-compose.yml up -d"
# 等价 docker run：bash kestra/kestra_run.sh

# 告警红/绿验证：起 sink → 跑 alert_fail_poc（红）/ alert_ok_poc（绿）
python3 kestra/alert_sink.py &   # :8099
# 见 kestra/flows/alert_{fail,ok}_poc.yaml，执行后查 /tmp/alert_sink.log
```

> 本机当前 shell 不在 docker 组内（需重登），用 `sg docker -c "..."` 临时取得权限。
> 零付费：全部本机开源镜像；未调用付费 API/算力。

## 关键踩坑（复现必备）

1. **DolphinScheduler 3.2 API 建 DAG**：taskDefinitionJson 每个 task **必须带 `"isCache": "NO"`**，否则服务端 `ProcessServiceImpl.transformTask` NPE → 报 `request parameter {0} is not valid`（日志在容器内可见）。
2. **DS 会话**：`/login` 返回 `sessionId`，**用 cookie（sessionId）鉴权**；放 `token` 头会 401。
3. **Kestra 2.x API**：收 `Content-Type: application/x-yaml`（不是 multipart）；`dependsOn` 字段已移除 → 用 `io.kestra.plugin.core.flow.Sequential`；retry 是 `maxAttempts`（非 `maxAttempt`）。
4. **Kestra 任务默认 taskRunner=Docker** → 容器内无 docker.sock 会失败；显式设 `taskRunner.type=io.kestra.plugin.core.runner.Process`。
5. **Kestra `server local` 默认无 basic-auth** → API 401；须用 `KESTRA_CONFIGURATION` 注入 `kestra.server.basic-auth`。

## 容器身份 / 执行 id（复核用）

| 项 | 值 |
|---|---|
| DS 容器 | `ds-standalone` = `c56324418749…`；镜像 `apache/dolphinscheduler-standalone-server:3.2.2` @ `sha256:e6c558bf48bb…` |
| Kestra 容器 | `kestra-poc`（compose service）；镜像 `kestra/kestra:latest` @ `sha256:bcb1bc92…` |
| DS execution | `pg_backup_poc-1-20261009041202876`(SUCCESS) · `retry_fail_poc-1-20261009041200796`(FAILURE) · `neg_ctrl_poc-1-20261009042546037`(FAILURE) |
| Kestra execution | `1kPL2Y0uA7TXBoG1U4fzSv`(SUCCESS) · `7W0ORmLOWsbWph1aOuE1Qo`(FAILED) · `yHglZrcDuhqDxt8pfRaBJ`(FAILED) · `2gnConYEK2zTxiugzzip6O`(SUCCESS) |

## 依赖负控（DAG 顺序）

`neg_ctrl_poc`：`prep` 恒失败 → `downstream` 依赖 `prep`。实测 PI=FAILURE，仅 `prep` 出现且=FAILURE，**`downstream` 未被执行** → 依赖被正确执行。

## 告警能红能绿（Kestra）

`errors` 块 + `io.kestra.plugin.core.http.Request` 调本机 sink（`:8099`）：
- `alert_fail_poc`（work 失败）→ sink **收到** POST（**红**）；
- `alert_ok_poc`（work 成功）→ sink **未收到**（**绿**）。

## 资源回收（复核后清理）

```bash
sg docker -c "docker rm -f kestra-poc ds-standalone"   # 回收；之后 docker ps 无残留
# 实测：回收前 used 10Gi / available 5.1Gi → 回收后 used 4.8Gi / available 10Gi
```
