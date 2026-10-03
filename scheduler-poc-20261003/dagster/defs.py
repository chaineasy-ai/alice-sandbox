"""Dagster PoC — canonical pg-backup DAG (#251), asset-oriented.

Run under `dagster dev -m defs -p 3100`, or materialize from the CLI:
    DAGSTER_HOME=$PWD/.dagster .venv/bin/dagster asset materialize -m defs --select '*'
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "dag"))
import backup_sim as sim  # noqa: E402

from dagster import (  # noqa: E402
    Definitions,
    RetryPolicy,
    ScheduleDefinition,
    asset,
    define_asset_job,
)

TARGET = "http://192.168.1.7:8888/post"


@asset(retry_policy=RetryPolicy(max_retries=1))
def raw_dump() -> str:
    """Step 1 — pg_dump | gzip (real cron semantics)."""
    return sim.dump(run_id="dagster")["file"]


@asset(retry_policy=RetryPolicy(max_retries=1))
def verified(raw_dump: str) -> str:
    """Step 2 — gzip -t + sha256."""
    return sim.verify(raw_dump)["sha256"]


@asset
def retention(verified: str) -> list:
    """Step 3a — prune daily >7d."""
    return sim.retention()["removed"]


@asset
def notify(verified: str) -> int:
    """Step 3b — POST to local httpbin mock."""
    return sim.notify(TARGET, f"pg-backup ok sha256={verified[:12]}")["code"]


@asset(retry_policy=RetryPolicy(max_retries=2, delay=1))
def transient(context) -> int:
    """Demo — fails twice then succeeds (retry evidence)."""
    n = sim.transient(fail_times=2)["attempt"]
    context.log.info(f"transient succeeded on attempt {n}")
    return n


@asset
def hard_fail() -> None:
    """Demo — always fails."""
    sim.hard_fail()


backup_job = define_asset_job(
    "backup_job", selection=[raw_dump, verified, retention, notify]
)

# Real cron semantics: pg-backup.sh runs 25 3 * * *
backup_schedule = ScheduleDefinition(
    name="pg_backup_daily", job=backup_job, cron_schedule="25 3 * * *"
)

defs = Definitions(
    assets=[raw_dump, verified, retention, notify, transient, hard_fail],
    jobs=[backup_job],
    schedules=[backup_schedule],
)
