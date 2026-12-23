"""Phase 4 — filter parsed jobs (pure functions, no I/O)."""

from datetime import datetime, timedelta

from slurmanalytics import parseData


def filter_options(jobs):
    partitions = set()
    states = set()
    accounts = set()
    qos = set()
    for job in jobs:
        if job.get("Partition"):
            partitions.add(str(job["Partition"]))
        if job.get("state_base"):
            states.add(str(job["state_base"]))
        if job.get("Account"):
            accounts.add(str(job["Account"]))
        if job.get("QOS"):
            qos.add(str(job["QOS"]))
    return {
        "partitions": sorted(partitions),
        "states": sorted(states),
        "accounts": sorted(accounts),
        "qos": sorted(qos),
    }


def is_filtered(filters):
    if not filters:
        return False
    for key in (
        "partitions",
        "states",
        "accounts",
        "name",
        "failed_only",
        "min_runtime_s",
    ):
        if filters.get(key):
            return True
    return filters.get("days") is not None


def filter_jobs(jobs, filters, now=None):
    filters = filters or {}
    now = now or datetime.now()
    days = filters.get("days")
    cutoff = None
    if days is not None:
        cutoff = (now - timedelta(days=float(days))).isoformat(
            timespec="seconds"
        )
    partitions = set(filters.get("partitions") or [])
    states = set(filters.get("states") or [])
    accounts = set(filters.get("accounts") or [])
    name = (filters.get("name") or "").strip().lower()
    failed_only = bool(filters.get("failed_only"))
    min_runtime = filters.get("min_runtime_s")
    out = []
    for job in jobs:
        if cutoff is not None:
            active = job.get("state_base") in parseData.ACTIVE_STATES
            submit = job.get("submit_at") or ""
            if not active and (not submit or submit < cutoff):
                continue
        if partitions and job.get("Partition") not in partitions:
            continue
        if states and job.get("state_base") not in states:
            continue
        if accounts and job.get("Account") not in accounts:
            continue
        if name and name not in (job.get("JobName") or "").lower():
            continue
        if failed_only and job.get("state_base") not in parseData.FAILED_STATES:
            continue
        if (
            min_runtime is not None
            and (job.get("runtime_s") or 0) < min_runtime
        ):
            continue
        out.append(job)
    return out
