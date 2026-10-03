#!/usr/bin/env python3
"""Canonical minimal DAG used by the scheduler PoC (#251).

Semantics are extracted from a REAL user crontab entry:

    25 3 * * *  /home/alice/work/.../cland-dba/tools/pg-backup.sh

`pg-backup.sh` does, in order:
    dump each DB (pg_dump | gzip)  ->  verify (gzip -t + sha256)  ->
    {retention prune (>7d), weekly snapshot, notify / FAILED marker}

So the canonical DAG is:

    dump ──► verify ──► retention
                  └──► notify

Plus two demo tasks to exercise scheduler retry / failure handling:
    transient  — fails on attempt 1 and 2, succeeds on attempt 3
    hard_fail  — always fails (used to observe failure/alert behaviour)

All side effects land under ../data/ so runs are observable and diffable.
Pure stdlib, deterministic, no paid resources.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DAILY = DATA / "daily"
WEEKLY = DATA / "weekly"
COUNTER = DATA / "attempts.json"
EVENTS = DATA / "events.jsonl"


def _today() -> str:
    return dt.date.today().strftime("%Y%m%d")


def _log(step: str, status: str, **extra) -> dict:
    rec = {"ts": time.time(), "step": step, "status": status, **extra}
    DATA.mkdir(parents=True, exist_ok=True)
    with EVENTS.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def dump(db: str = "cland_message", run_id: str = "0") -> dict:
    """Step 1 — simulate `pg_dump --no-owner -d <db> | gzip > out.sql.gz`."""
    dest = DAILY / _today()
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{db}_{_today()}.sql.gz"
    payload = ("-- pg_dump %s run=%s @ %s\n" % (db, run_id, time.time())).encode() * 20
    with gzip.open(out, "wb") as f:
        f.write(payload)
    return _log("dump", "ok", db=db, file=str(out), bytes=out.stat().st_size)


def verify(file: str) -> dict:
    """Step 2 — gzip integrity + sha256 (mirrors pg-backup.sh verify branch)."""
    p = pathlib.Path(file)
    # gzip integrity
    with gzip.open(p, "rb") as f:
        f.read()
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    (p.with_suffix(p.suffix + ".sha256")).write_text(f"{digest}  {p.name}\n")
    return _log("verify", "ok", file=file, sha256=digest)


def retention() -> dict:
    """Step 3a — prune daily dirs older than 7 days (mirrors `find ... -mtime +7`)."""
    removed = []
    cutoff = dt.datetime.now() - dt.timedelta(days=7)
    if DAILY.exists():
        for d in sorted(DAILY.iterdir()):
            if not d.is_dir():
                continue
            try:
                day = dt.datetime.strptime(d.name, "%Y%m%d")
            except ValueError:
                continue
            if day < cutoff:
                for f in d.iterdir():
                    f.unlink()
                d.rmdir()
                removed.append(d.name)
    return _log("retention", "ok", removed=removed)


def notify(target: str, message: str) -> dict:
    """Step 3b — notify (HTTP POST). Default target is the local httpbin mock."""
    import urllib.request

    body = json.dumps({"text": message}).encode()
    req = urllib.request.Request(
        target, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        status = resp.status
        resp.read()
    return _log("notify", "ok", target=target, code=status, message=message)


def _bump(counter: str) -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    state = json.loads(COUNTER.read_text()) if COUNTER.exists() else {}
    state[counter] = state.get(counter, 0) + 1
    COUNTER.write_text(json.dumps(state))
    return state[counter]


def transient(fail_times: int = 2) -> dict:
    """Demo task — fail `fail_times` times then succeed (retry evidence)."""
    n = _bump("transient")
    if n <= fail_times:
        _log("transient", "fail", attempt=n, reason="simulated transient error")
        raise RuntimeError(f"transient failure attempt {n}")
    return _log("transient", "ok", attempt=n)


def hard_fail() -> dict:
    """Demo task — always fails (failure handling evidence)."""
    _log("hard_fail", "fail", reason="simulated permanent failure")
    raise RuntimeError("permanent failure (intentional)")


def reset() -> None:
    """Clear demo counters so a run always shows the same retry behaviour."""
    if COUNTER.exists():
        COUNTER.unlink()


if __name__ == "__main__":  # tiny CLI for orchestrators that only run shell steps
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["dump", "verify", "retention", "notify", "transient", "hard_fail", "reset"])
    ap.add_argument("--file", default="")
    ap.add_argument("--target", default="http://192.168.1.7:8888/post")
    ap.add_argument("--message", default="pg-backup done")
    ap.add_argument("--run-id", default="0")
    a = ap.parse_args()
    fn = globals()[a.step]
    if a.step == "verify":
        print(json.dumps(fn(a.file)))
    elif a.step == "notify":
        print(json.dumps(fn(a.target, a.message)))
    elif a.step == "dump":
        print(json.dumps(fn(run_id=a.run_id)))
    elif a.step in ("transient", "hard_fail"):
        print(json.dumps(fn()))
    else:
        print(json.dumps(fn()))
