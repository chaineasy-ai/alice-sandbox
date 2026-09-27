# 任务管理系统选型 —— 本地试用 harness（2026-09-28）

来源：Gitea base/cland-crawler#51 调研任务（turing）。目的：验证「任务层」与「驱动层」两类候选
在无 root、无 Docker 权限、15GB RAM 的本机是否可跑，以及关键能力（依赖关系 / webhook / 人工审批 / agent 认领）。

## 环境
- 40 核 / 15.7GB RAM（实测 available ~10GB）/ Ubuntu；无 Docker 权限（socket 属 root）
- 试用期间未启动任何模型服务（内存纪律）

## 目录
| 文件 | 说明 |
|------|------|
| `run_vikunja.sh` | 起 Vikunja v2.6.0（任务层候选，单二进制+SQLite） |
| `run_kestra.sh` | 起 Kestra v2.0.3（驱动层候选，self-executing jar，JVM 限 1.5G） |
| `hook_server.py` | 本地 webhook 接收器（0.0.0.0:39998，验证投递） |
| `trial-flow.yaml` | Kestra 流程：Webhook 触发 → HTTP 调 Gitea → Assert 门槛 → Pause 人工审批 → Log |
| `TRIAL-RESULTS.md` | 原始实测记录（含命令、返回、坑） |

## 复现（摘要，完整见 TRIAL-RESULTS.md）
```bash
bash run_vikunja.sh 3456 &            # 单二进制，~50MB 内存
bash run_kestra.sh   /tmp/kestra-trial &   # JVM 约 1.5G
python3 hook_server.py &              # 0.0.0.0:39998
```
- Vikunja：注册/登录 → 建项目/任务 → PUT /api/v1/tasks/{id}/relations（blocked/subtask）→ 建 project webhook 触发投递
  注意 `outgoingrequests.allownonroutableips=false` 默认会拒绝私网/回环目标（SSRF 防护）
- Vikunja agent CLI（v2.6 附带）：`veans init/claim/prime/list --ready`
- Kestra：`POST /api/v1/main/executions/trial/trial-task-driven`（multipart）→ 停在 Pause → `.../resume` → SUCCESS；
  webhook 触发：`POST /api/v1/main/executions/webhook/trial/trial-task-driven/trial-dispatch`

## 结论（与调研报告一致）
- Vikunja：任务模型/依赖/webhook/agent 认领均可跑；但与 Gitea 真源并存会有双写风险（CI-013）
- Kestra：webhook 触发 + 门槛断言 + 人工审批暂停/恢复一次跑通，可作驱动层备选实现（Apache-2.0）
