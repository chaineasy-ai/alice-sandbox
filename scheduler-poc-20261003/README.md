# scheduler-poc-20261003 — 调度平台无 k8s 单机最小可跑验证

`base/cland-crawler#251`（hopper 切片）PoC harness。对 4 个调度候选做单机最小 DAG 实测：
**Prefect 3.8.7 / Dagster 1.13.25 / Temporal 1.9.1 / Airflow 3.3.2**（全部无 k8s、无 docker、无 root）。

## 最小 DAG（取自真实 crontab `25 3 * * * pg-backup.sh`）

```
dump ──► verify ──► retention
              └────► notify
```

另含 `transient`（前 2 次失败、第 3 次成功）与 `hard_fail` 用于观测重试/失败。

## 目录

- `dag/backup_sim.py` — 共用负载（纯标准库，副作用落 `data/`）
- `prefect/flow.py` — Prefect flow + retry + `flow.serve(cron=...)`
- `dagster/defs.py` — Dagster assets + RetryPolicy + ScheduleDefinition
- `temporal/workflows.py` + `temporal/run.py` — Temporal workflow/activities + cron Schedule
- `airflow/airflow_home/dags/pg_backup.py` — Airflow TaskFlow DAG
- `evidence/` — 原始日志 + UI 截图

## 复现

见角色仓库 `cland-research/docs/evidence/2026-10-03-scheduler-poc/README.md`（含环境/命令/踩坑）。
要点：各工具用独立 `uv venv`；端口 Prefect 4200 / Dagster 3100 / Temporal 8233 / Airflow 8088。

> 零付费：全部本机开源 + local httpbin mock；未调用付费 API/算力。
