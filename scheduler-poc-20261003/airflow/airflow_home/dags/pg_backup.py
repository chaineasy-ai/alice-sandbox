"""Airflow PoC — canonical pg-backup DAG (#251).

Placed in $AIRFLOW_HOME/dags/. Uses the TaskFlow API; retries mirror the other PoCs.
"""
import datetime
import sys

sys.path.insert(0, "/home/alice/work/agentic/alice-sandbox/scheduler-poc-20261003/dag")
import backup_sim as sim  # noqa: E402

from airflow.decorators import dag, task  # noqa: E402

TARGET = "http://192.168.1.7:8888/post"
START = datetime.datetime(2026, 1, 1)


@dag(
    dag_id="pg_backup",
    schedule="25 3 * * *",  # real cron semantics from user crontab
    start_date=START,
    catchup=False,
    tags=["poc", "backup"],
)
def pg_backup():
    @task(retries=2, retry_delay=datetime.timedelta(seconds=2))
    def dump() -> str:
        return sim.dump(run_id="airflow")["file"]

    @task
    def verify(file: str) -> str:
        return sim.verify(file)["sha256"]

    @task
    def retention(sha: str) -> list:
        return sim.retention()["removed"]

    @task
    def notify(sha: str) -> int:
        return sim.notify(TARGET, f"pg-backup ok sha256={sha[:12]}")["code"]

    sha = verify(dump())
    notify(sha)
    retention(sha)


@dag(
    dag_id="retry_demo",
    schedule=None,
    start_date=START,
    catchup=False,
    tags=["poc", "retry"],
)
def retry_demo():
    @task(retries=2, retry_delay=datetime.timedelta(seconds=1))
    def transient() -> int:
        return sim.transient(fail_times=2)["attempt"]

    transient()


@dag(dag_id="fail_demo", schedule=None, start_date=START, catchup=False, tags=["poc", "fail"])
def fail_demo():
    @task
    def hard_fail() -> None:
        sim.hard_fail()

    hard_fail()


pg_backup()
retry_demo()
fail_demo()
