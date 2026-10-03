"""Temporal PoC driver (#251).

    .venv/bin/python run.py worker     # long-running worker (poll task queue)
    .venv/bin/python run.py run-all    # full evidence run: DAG + retry + fail + cron schedule
"""
import asyncio
import sys
import uuid

from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleSpec,
)
from temporalio.worker import Worker

from workflows import (
    TASK_QUEUE,
    BackupWorkflow,
    FailDemoWorkflow,
    RetryDemoWorkflow,
    dump,
    hard_fail,
    notify,
    retention,
    transient,
    verify,
)

ADDRESS = "localhost:7233"
ACTIVITIES = [dump, verify, retention, notify, transient, hard_fail]


async def _client() -> Client:
    return await Client.connect(ADDRESS)


async def run_worker_forever() -> None:
    client = await _client()
    worker = Worker(client, task_queue=TASK_QUEUE, workflows=[BackupWorkflow, RetryDemoWorkflow, FailDemoWorkflow], activities=ACTIVITIES)
    print("worker started on", ADDRESS, "queue", TASK_QUEUE, flush=True)
    await worker.run()


async def run_all() -> None:
    client = await _client()
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[BackupWorkflow, RetryDemoWorkflow, FailDemoWorkflow],
        activities=ACTIVITIES,
    )
    async with worker:
        suffix = uuid.uuid4().hex[:8]

        print("=================== HAPPY DAG ===================", flush=True)
        res = await client.execute_workflow(
            BackupWorkflow.run, "temporal", id=f"pg-backup-{suffix}", task_queue=TASK_QUEUE
        )
        print("BackupWorkflow result:", res, flush=True)

        print("=================== RETRY DEMO ===================", flush=True)
        attempt = await client.execute_workflow(
            RetryDemoWorkflow.run, id=f"retry-demo-{suffix}", task_queue=TASK_QUEUE
        )
        print("RetryDemoWorkflow succeeded on attempt:", attempt, flush=True)

        print("=================== FAIL DEMO ===================", flush=True)
        try:
            await client.execute_workflow(
                FailDemoWorkflow.run, id=f"fail-demo-{suffix}", task_queue=TASK_QUEUE
            )
            print("unexpected success", flush=True)
        except Exception as e:  # noqa: BLE001
            print("FailDemoWorkflow FAILED as expected:", type(e).__name__, str(e)[:120], flush=True)

        print("=================== CRON SCHEDULE ===================", flush=True)
        sched_id = "pg-backup-cron"
        try:
            await client.get_schedule_handle(sched_id).describe()
            await client.get_schedule_handle(sched_id).delete()
        except Exception:  # noqa: BLE001
            pass
        await client.create_schedule(
            sched_id,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    BackupWorkflow.run,
                    "cron",
                    id=f"pg-backup-cron-{suffix}",
                    task_queue=TASK_QUEUE,
                ),
                spec=ScheduleSpec(cron_expressions=["25 3 * * *"]),
            ),
        )
        desc = await client.get_schedule_handle(sched_id).describe()
        print("schedule created:", sched_id, "cron=", desc.schedule.spec.cron_expressions, flush=True)
        await client.get_schedule_handle(sched_id).trigger()
        print("schedule triggered (manual backfill-style run)", flush=True)
        await asyncio.sleep(6)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "run-all"
    if mode == "worker":
        asyncio.run(run_worker_forever())
    else:
        asyncio.run(run_all())
