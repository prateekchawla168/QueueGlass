"""Phase 3 — aggregate parsed jobs (pure functions, no I/O, no formatting)."""

from slurmanalytics import parseData


def _numeric(value, kind="float"):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if kind == "duration":
        return parseData.parse_elapsed(value)
    if kind == "memory":
        return parseData.parse_mem_mb(value)
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def dimension_value(job, dimension):
    if dimension == "submit_day":
        submit = job.get("submit_at") or ""
        return submit[:10] if submit else "(unknown)"
    if dimension == "submit_hour":
        submit = job.get("submit_at") or ""
        return submit[:13].replace("T", " ") if submit else "(unknown)"
    value = job.get(dimension)
    if value is None or value == "":
        return "(none)"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def measure_value(items, measure, agg="sum", kind="float"):
    if measure == "jobs":
        return float(len(items))
    values = []
    for item in items:
        value = _numeric(item.get(measure), kind)
        if value is not None:
            values.append(value)
    if not values:
        return None
    if agg == "sum":
        return float(sum(values))
    if agg == "avg":
        return float(sum(values) / len(values))
    if agg == "max":
        return float(max(values))
    if agg == "min":
        return float(min(values))
    if agg == "count":
        return float(len(values))
    return None


def group_by(
    jobs, dimension, measure, agg="sum", kind="float", limit=15, sort="value"
):
    buckets = {}
    for job in jobs:
        key = dimension_value(job, dimension)
        bucket = buckets.get(key)
        if bucket is None:
            buckets[key] = [job]
        else:
            bucket.append(job)
    rows = []
    for key, items in buckets.items():
        value = measure_value(items, measure, agg=agg, kind=kind)
        if value is not None:
            rows.append((key, value))
    if sort == "key":
        rows.sort(key=lambda row: row[0])
    else:
        rows.sort(key=lambda row: (-row[1], row[0]))
    if limit:
        rows = rows[:limit]
    return rows


def histogram(jobs, field, edges, labels, kind="float"):
    counts = [0] * len(labels)
    for job in jobs:
        value = _numeric(job.get(field), kind)
        if value is None:
            continue
        for index in range(len(labels)):
            low = edges[index]
            high = edges[index + 1] if index + 1 < len(edges) else None
            if value >= low and (high is None or value < high):
                counts[index] += 1
                break
    return [(labels[index], counts[index]) for index in range(len(labels))]


def time_series(jobs, measure="jobs", agg="sum", kind="float"):
    return group_by(
        jobs, "submit_day", measure, agg=agg, kind=kind, limit=None, sort="key"
    )


def summary(jobs):
    total = len(jobs)
    running = pending = completed = failed = cancelled = 0
    core_hours = 0.0
    gpu_hours = 0.0
    waits = []
    runtimes = []
    for job in jobs:
        state = job.get("state_base") or ""
        if state == "RUNNING":
            running += 1
        elif state == "PENDING":
            pending += 1
        elif state == "COMPLETED":
            completed += 1
        elif state in parseData.FAILED_STATES:
            failed += 1
        elif state == "CANCELLED":
            cancelled += 1
        core = job.get("core_hours")
        if core is not None:
            core_hours += float(core)
        gpu = job.get("gpu_hours")
        if gpu is not None:
            gpu_hours += float(gpu)
        wait = job.get("wait_s")
        if wait is not None:
            waits.append(float(wait))
        runtime = job.get("runtime_s")
        if runtime:
            runtimes.append(float(runtime))
    terminal = completed + failed + cancelled
    return {
        "total": total,
        "running": running,
        "pending": pending,
        "completed": completed,
        "failed": failed,
        "cancelled": cancelled,
        "core_hours": core_hours,
        "gpu_hours": gpu_hours,
        "avg_wait_s": (sum(waits) / len(waits)) if waits else None,
        "avg_runtime_s": (sum(runtimes) / len(runtimes)) if runtimes else None,
        "success_rate": (completed / terminal) if terminal else None,
    }
