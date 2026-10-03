"""Temporal PoC — canonical pg-backup DAG (#251).

Temporal models the DAG as a *durable workflow*: the workflow code is deterministic
orchestration, every side effect lives in an *activity* which Temporal retries per
RetryPolicy. Run via `run.py`.
"""
import asyncio
from datetime import timedelta

from temporalio import activity, workflow
from temporalio.common import RetryPolicy


def _sim():
    # imported lazily: the workflow sandbox forbids filesystem access at import time
    import backup_sim

    return backup_sim

TARGET = "http://192.168.1.7:8888/post"
TASK_QUEUE = "pg-backup"


@activity.defn
async def dump(db: str, run_id: str) -> str:
    return _sim().dump(db=db, run_id=run_id)["file"]


@activity.defn
async def verify(file: str) -> str:
    return _sim().verify(file)["sha256"]


@activity.defn
async def retention() -> list:
    return _sim().retention()["removed"]


@activity.defn
async def notify(message: str) -> int:
    return _sim().notify(TARGET, message)["code"]


@activity.defn
async def transient() -> int:
    return _sim().transient(fail_times=2)["attempt"]


@activity.defn
async def hard_fail() -> None:
    _sim().hard_fail()


ACT = dict(start_to_close_timeout=timedelta(seconds=30))


@workflow.defn
class BackupWorkflow:
    """dump -> verify -> {retention, notify}  (real cron semantics)."""

    @workflow.run
    async def run(self, run_id: str) -> dict:
        file = await workflow.execute_activity(
            dump, args=["cland_message", run_id], retry_policy=RetryPolicy(maximum_attempts=3), **ACT
        )
        digest = await workflow.execute_activity(
            verify, args=[file], retry_policy=RetryPolicy(maximum_attempts=3), **ACT
        )
        removed, code = await asyncio.gather(
            workflow.execute_activity(retention, **ACT),
            workflow.execute_activity(
                notify, args=[f"pg-backup ok sha256={digest[:12]}"], **ACT
            ),
        )
        return {"file": file, "sha256": digest, "removed": removed, "notify_code": code}


@workflow.defn
class RetryDemoWorkflow:
    @workflow.run
    async def run(self) -> int:
        return await workflow.execute_activity(
            transient,
            retry_policy=RetryPolicy(
                maximum_attempts=3, initial_interval=timedelta(seconds=1)
            ),
            **ACT,
        )


@workflow.defn
class FailDemoWorkflow:
    @workflow.run
    async def run(self) -> None:
        await workflow.execute_activity(
            hard_fail, retry_policy=RetryPolicy(maximum_attempts=1), **ACT
        )
