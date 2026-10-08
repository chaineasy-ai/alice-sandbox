#!/usr/bin/env python3
"""DolphinScheduler 3.2.2 standalone PoC（#433 · hopper）

真跑：建项目 → 建 2 个 DAG → 上线 → 触发 → 轮询任务状态（含重试/失败）。
依赖：docker 权限（本机经 `sg docker`）+ 已启动 ds-standalone 容器。

复现：
  sg docker -c "docker run -d --name ds-standalone -p 12345:12345 apache/dolphinscheduler-standalone-server:3.2.2"
  # 等 ~1 分钟 health UP
  python3 ds_poc.py
"""
import json, random, time, urllib.request, urllib.parse, http.cookiejar

BASE = "http://127.0.0.1:12345/dolphinscheduler"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def post(path, data):
    req = urllib.request.Request(BASE + path, data=urllib.parse.urlencode(data).encode())
    return json.loads(op.open(req, timeout=30).read())


def get(path):
    return json.loads(op.open(BASE + path, timeout=30).read())


r = post("/login", {"userName": "admin", "userPassword": "dolphinscheduler123"})
assert r["code"] == 0, r
print("login:", r["msg"])

post("/projects", {"projectName": "demo_poc_433", "description": "hopper poc"})
pc = [p["code"] for p in get("/projects?pageNo=1&pageSize=10")["data"]["totalList"]
      if p["name"] == "demo_poc_433"][0]
print("projectCode =", pc)


def task(code, name, script, retry=0):
    # 注意：DS 3.2 必须带 isCache，否则服务端 transformTask NPE（踩坑 #1）
    return {
        "code": code, "name": name, "version": 1, "description": "",
        "delayTime": 0, "taskType": "SHELL",
        "taskParams": {"resourceList": [], "localParams": [],
                       "rawScript": script, "dependence": {}},
        "flag": "YES", "taskPriority": "MEDIUM", "workerGroup": "default",
        "environmentCode": -1, "failRetryTimes": retry, "failRetryInterval": 1,
        "timeout": 0, "timeoutFlag": "CLOSE", "timeoutNotifyStrategy": "",
        "cpuQuota": -1, "memoryMax": -1, "taskExecuteType": "BATCH", "isCache": "NO",
    }


def rel(post_code, pre_code=0):
    return {"name": "", "preTaskCode": pre_code, "preTaskVersion": 0,
            "postTaskCode": post_code, "postTaskVersion": 1,
            "conditionType": "NONE", "conditionParams": {}}


def create_wf(name, tasks, rels):
    locs = [{"taskCode": t["code"], "x": 100 + i * 150, "y": 100} for i, t in enumerate(tasks)]
    return post(f"/projects/{pc}/process-definition", {
        "name": name, "description": "hopper #433 poc", "globalParams": "[]",
        "locations": json.dumps(locs), "taskDefinitionJson": json.dumps(tasks),
        "taskRelationJson": json.dumps(rels), "tenantCode": "default",
        "executionType": "PARALLEL", "releaseState": "ONLINE"})


def online_and_trigger(code, name):
    print("online", name, post(f"/projects/{pc}/process-definition/{code}/release",
                               {"releaseState": "ONLINE"}).get("msg"))
    r = post(f"/projects/{pc}/executors/start-process-instance", {
        "processDefinitionCode": code, "scheduleTime": "", "failureStrategy": "CONTINUE",
        "execType": "START_PROCESS", "warningType": "NONE", "warningGroupId": 0,
        "runMode": "RUN_MODE_SERIAL", "processInstancePriority": "MEDIUM",
        "workerGroup": "default", "environmentCode": -1, "startParams": "", "dryRun": 0})
    print("trigger", name, r.get("msg"), r.get("data"))


# A) pg_backup_poc: dump -> verify -> {retention, notify}
c = [random.randint(10**15, 9 * 10**15) for _ in range(4)]
dump, verify, retention, notify = c
create_wf("pg_backup_poc", [
    task(dump, "dump", 'echo "dump $(date)"; echo "sha256=deadbeef"'),
    task(verify, "verify", 'echo "gzip -t ok; sha256 match"'),
    task(retention, "retention", 'echo "retention cleanup ok"'),
    task(notify, "notify", 'echo "notify httpbin -> 200"'),
], [rel(dump), rel(verify, dump), rel(retention, verify), rel(notify, verify)])

# B) retry_fail_poc: transient (fail 2 then ok) -> hard_fail
c2 = [random.randint(10**15, 9 * 10**15) for _ in range(2)]
transient, hard_fail = c2
create_wf("retry_fail_poc", [
    task(transient, "transient",
         'F=/tmp/ds_transient_cnt; n=$(cat $F 2>/dev/null || echo 0); n=$((n+1)); echo $n > $F; '
         'echo "attempt $n"; if [ $n -lt 3 ]; then exit 1; fi; echo success', retry=2),
    task(hard_fail, "hard_fail", 'echo "always fail"; exit 1'),
], [rel(transient), rel(hard_fail, transient)])

defs = {d["name"]: d["code"]
        for d in get(f"/projects/{pc}/process-definition?pageNo=1&pageSize=10")["data"]["totalList"]}
for name, code in defs.items():
    online_and_trigger(code, name)

print("waiting for executions ...")
for _ in range(40):
    time.sleep(15)
    r = get(f"/projects/{pc}/process-instances?pageNo=1&pageSize=10")["data"]["totalList"]
    if all(pi["state"] not in ("RUNNING_EXECUTION", "SUBMITTED_SUCCESS") for pi in r):
        break
for pi in get(f"/projects/{pc}/process-instances?pageNo=1&pageSize=10")["data"]["totalList"]:
    print("PI:", pi["name"], "state=", pi["state"])
    for t in get(f"/projects/{pc}/task-instances?processInstanceId={pi['id']}&pageNo=1&pageSize=20")["data"]["totalList"]:
        print("   task", t["name"], "state=", t["state"], "retryTimes=", t.get("retryTimes"))
