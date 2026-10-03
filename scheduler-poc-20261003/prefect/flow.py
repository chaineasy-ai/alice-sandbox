#!/usr/bin/env python3
"""Prefect 3 PoC — canonical pg-backup DAG (#251).

Run:
    export PREFECT_API_URL=http://127.0.0.1:4200/api
    .venv/bin/python flow.py                 # happy path (server registered)
    .venv/bin/python flow.py --retry-demo    # transient task retried until success
    .venv/bin/python flow.py --fail-demo     # permanent failure handling
    .venv/bin/python flow.py --serve         # long-running: schedule + worker (cron)
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "dag"))
import backup_sim as sim  # noqa: E402

from prefect import flow, task  # noqa: E402

TARGET = "http://192.168.1.7:8888/post"


@task(retries=2, retry_delay_seconds=2, log_prints=True)
def dump_task(run_id: str) -> str:
    rec = sim.dump(run_id=run_id)
    return rec["file"]


@task(log_prints=True)
def verify_task(file: str) -> str:
    return sim.verify(file)["sha256"]


@task(log_prints=True)
def retention_task() -> list:
    return sim.retention()["removed"]


@task(retries=3, retry_delay_seconds=1, log_prints=True)
def notify_task(message: str) -> int:
    return sim.notify(TARGET, message)["code"]


@task(retries=2, retry_delay_seconds=1, log_prints=True)
def transient_task() -> int:
    return sim.transient(fail_times=2)["attempt"]


@task(log_prints=True)
def hard_fail_task() -> None:
    sim.hard_fail()


@flow(name="pg-backup", log_prints=True)
def backup_flow(run_id: str = "prefect") -> dict:
    """dump -> verify -> {retention, notify}  (real cron semantics)."""
    file = dump_task(run_id)
    digest = verify_task(file)
    removed = retention_task()
    code = notify_task(f"pg-backup ok {file} sha256={digest[:12]}")
    return {"file": file, "sha256": digest, "removed": removed, "notify_code": code}


@flow(name="retry-demo", log_prints=True)
def retry_demo_flow() -> int:
    return transient_task()


@flow(name="fail-demo", log_prints=True)
def fail_demo_flow() -> None:
    hard_fail_task()


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--retry-demo", action="store_true")
    ap.add_argument("--fail-demo", action="store_true")
    ap.add_argument("--serve", action="store_true")
    a = ap.parse_args()
    if a.serve:
        # long-running process: registers deployment + cron schedule + serves runs
        backup_flow.serve(name="pg-backup-cron", cron="25 3 * * *",
                          pause_on_shutdown=False)
    elif a.retry_demo:
        sim.reset()
        retry_demo_flow()
    elif a.fail_demo:
        fail_demo_flow()
    else:
        backup_flow(run_id="manual")
