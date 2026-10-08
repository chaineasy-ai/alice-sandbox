#!/usr/bin/env python3
"""DolphinScheduler 依赖负控（#433 · hopper）

建 `neg_ctrl_poc`：`prep` 恒失败 → `downstream` 依赖 `prep`。
预期：PI=FAILURE，仅 `prep` 出现且=FAILURE，downstream **不被执行**（依赖被正确执行）。
复现：ds-standalone 已起，`python3 ds_neg_control.py`
"""
import json, random, time, urllib.request, urllib.parse, http.cookiejar

BASE = "http://127.0.0.1:12345/dolphinscheduler"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def post(p, d):
    req = urllib.request.Request(BASE + p, data=urllib.parse.urlencode(d).encode())
    return json.loads(op.open(req, timeout=30).read())


def get(p):
    return json.loads(op.open(BASE + p, timeout=30).read())


post("/login", {"userName": "admin", "userPassword": "dolphinscheduler123"})
pc = [p["code"] for p in get("/projects?pageNo=1&pageSize=10")["data"]["totalList"]
      if p["name"] == "demo_poc_433"][0]


def task(code, name, script):
    return {"code": code, "name": name, "version": 1, "description": "", "delayTime": 0,
            "taskType": "SHELL", "taskParams": {"resourceList": [], "localParams": [],
            "rawScript": script, "dependence": {}}, "flag": "YES", "taskPriority": "MEDIUM",
            "workerGroup": "default", "environmentCode": -1, "failRetryTimes": 0,
            "failRetryInterval": 1, "timeout": 0, "timeoutFlag": "CLOSE",
            "timeoutNotifyStrategy": "", "cpuQuota": -1, "memoryMax": -1,
            "taskExecuteType": "BATCH", "isCache": "NO"}


def rel(post_c, pre_c=0):
    return {"name": "", "preTaskCode": pre_c, "preTaskVersion": 0, "postTaskCode": post_c,
            "postTaskVersion": 1, "conditionType": "NONE", "conditionParams": {}}


a, b = random.randint(10**15, 9 * 10**15), random.randint(10**15, 9 * 10**15)
td = [task(a, "prep", "echo 'prep will fail'; exit 1"),
      task(b, "downstream", "echo 'SHOULD NOT RUN'")]
loc = [{"taskCode": a, "x": 100, "y": 100}, {"taskCode": b, "x": 300, "y": 100}]
print("create:", post(f"/projects/{pc}/process-definition", {
    "name": "neg_ctrl_poc", "description": "dependency negative control", "globalParams": "[]",
    "locations": json.dumps(loc), "taskDefinitionJson": json.dumps(td),
    "taskRelationJson": json.dumps([rel(a), rel(b, a)]), "tenantCode": "default",
    "executionType": "PARALLEL", "releaseState": "ONLINE"}).get("msg"))
code = [d["code"] for d in get(f"/projects/{pc}/process-definition?pageNo=1&pageSize=20")["data"]["totalList"]
        if d["name"] == "neg_ctrl_poc"][0]
post(f"/projects/{pc}/process-definition/{code}/release", {"releaseState": "ONLINE"})
print("trigger:", post(f"/projects/{pc}/executors/start-process-instance", {
    "processDefinitionCode": code, "scheduleTime": "", "failureStrategy": "CONTINUE",
    "execType": "START_PROCESS", "warningType": "NONE", "warningGroupId": 0,
    "runMode": "RUN_MODE_SERIAL", "processInstancePriority": "MEDIUM", "workerGroup": "default",
    "environmentCode": -1, "startParams": "", "dryRun": 0}).get("msg"))
time.sleep(30)
for pi in get(f"/projects/{pc}/process-instances?pageNo=1&pageSize=20")["data"]["totalList"]:
    if pi["name"].startswith("neg_ctrl"):
        print("PI:", pi["name"], "state=", pi["state"])
        for t in get(f"/projects/{pc}/task-instances?processInstanceId={pi['id']}&pageNo=1&pageSize=20")["data"]["totalList"]:
            print("   task", t["name"], "state=", t["state"])
