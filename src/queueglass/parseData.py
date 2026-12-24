"""Phase 2 — parse Slurm rows into normalised records and own cached/slurmData.json."""

import json
import os
import re
import stat
import tempfile
from datetime import datetime

import numpy as np
import pandas as pd
import tables

DATA_NAME = "slurmData.json"

ACTIVE_STATES = frozenset(
    {
        "RUNNING",
        "PENDING",
        "COMPLETING",
        "CONFIGURING",
        "SUSPENDED",
        "STAGE_OUT",
        "RESIZING",
        "REQUEUED",
        "REQUEUE_HOLD",
        "REQUEUE_FED",
        "SIGNALING",
        "STOPPED",
        "SPECIAL_EXIT",
        "RESV_DEL_HOLD",
    }
)

FAILED_STATES = frozenset(
    {
        "FAILED",
        "TIMEOUT",
        "OUT_OF_MEMORY",
        "NODE_FAIL",
        "BOOT_FAIL",
        "DEADLINE",
        "REVOKED",
    }
)

_MEM_RE = re.compile(r"^([0-9]*\.?[0-9]+)\s*([KMGT]?)", re.I)
_UNIT_MB = {"": 1.0, "K": 1.0 / 1024.0, "M": 1.0, "G": 1024.0, "T": 1024.0**2}
_GPU_RE = re.compile(r"gres/gpu(?::[^,=]+)?=(\d+)")


# ----------------------------------------------------------------------- parsing


def parse_dt(value):
    if isinstance(value, datetime):
        return value
    text = (value or "").strip() if isinstance(value, str) else ""
    if not text or text in ("Unknown", "None", "N/A", "n/a"):
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _iso(dt):
    return dt.isoformat(timespec="seconds") if dt else None


def parse_elapsed(value):
    """Parse Slurm durations: 'MM:SS', 'HH:MM:SS', '[D-]HH:MM:SS'."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    text = (value or "").strip() if isinstance(value, str) else ""
    if not text or text in ("UNLIMITED", "INVALID", "Unknown", "None", "N/A"):
        return None
    days = 0
    if "-" in text:
        day_part, _, text = text.partition("-")
        try:
            days = int(day_part)
        except ValueError:
            return None
    parts = text.split(":")
    try:
        if len(parts) == 3:
            hours, minutes, seconds = (
                int(parts[0]),
                int(parts[1]),
                float(parts[2]),
            )
        elif len(parts) == 2:
            hours, minutes, seconds = 0, int(parts[0]), float(parts[1])
        else:
            return None
    except ValueError:
        return None
    return int(days * 86400 + hours * 3600 + minutes * 60 + seconds)


def parse_mem_mb(value):
    """Parse ReqMem ('4Gn', '4000M') and MaxRSS ('1234K') into MiB."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = (value or "").strip() if isinstance(value, str) else ""
    if not text or text in ("0", "Unknown", "None"):
        return None
    if text[-1] in "ncp":
        text = text[:-1]
    match = _MEM_RE.match(text)
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2).upper()
    return number * _UNIT_MB.get(unit, 1.0)


def parse_exit(value):
    text = (value or "").strip() if isinstance(value, str) else ""
    if ":" in text:
        first, second = text.split(":", 1)
        try:
            return text, int(first), int(second)
        except ValueError:
            return text, None, None
    try:
        return text, int(text), 0
    except ValueError:
        return text, None, None


def base_state(state):
    text = (state or "").strip() if isinstance(state, str) else ""
    if not text:
        return "UNKNOWN"
    return text.split()[0].rstrip("+").upper()


def parse_gpus(tres):
    if not tres or not isinstance(tres, str):
        return None
    total = sum(int(m.group(1)) for m in _GPU_RE.finditer(tres))
    return total or None


def to_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = (value or "").strip() if isinstance(value, str) else ""
    if not text or text in ("None", "N/A", "Unknown"):
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def to_float(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = (value or "").strip() if isinstance(value, str) else ""
    if not text or text in ("None", "N/A", "Unknown"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _core_hours(rec):
    cpus = rec.get("alloc_cpus") or rec.get("req_cpus")
    seconds = rec.get("runtime_s")
    if not cpus or not seconds:
        return None
    return round(cpus * seconds / 3600.0, 4)


def _gpu_hours(rec):
    gpus = rec.get("gpus")
    seconds = rec.get("runtime_s")
    if not gpus or not seconds:
        return None
    return round(gpus * seconds / 3600.0, 4)


# ------------------------------------------------------------------- normalising


def normalise_job(row):
    rec = dict(row)
    rec["JobID"] = (rec.get("JobID") or "").strip()
    rec["state_base"] = base_state(rec.get("State"))
    _text, _code, signal = parse_exit(rec.get("ExitCode"))
    rec["exit_signal"] = signal
    submit = parse_dt(rec.get("Submit"))
    start = parse_dt(rec.get("Start"))
    end = parse_dt(rec.get("End"))
    rec["submit_at"] = _iso(submit)
    rec["start_at"] = _iso(start)
    rec["end_at"] = _iso(end)
    elapsed_s = parse_elapsed(rec.get("Elapsed"))
    rec["elapsed_s"] = elapsed_s
    rec["timelimit_s"] = parse_elapsed(rec.get("Timelimit"))
    rec["wait_s"] = (
        int((start - submit).total_seconds())
        if (start and submit and start >= submit)
        else None
    )
    runtime_s = elapsed_s
    if runtime_s is None and start and end:
        runtime_s = int((end - start).total_seconds())
    rec["runtime_s"] = runtime_s
    rec["req_cpus"] = to_int(rec.get("ReqCPUS"))
    rec["alloc_cpus"] = to_int(rec.get("AllocCPUS")) or to_int(rec.get("NCPUS"))
    rec["req_mem_mb"] = parse_mem_mb(rec.get("ReqMem"))
    rec["n_nodes"] = to_int(rec.get("NNodes"))
    rec["gpus"] = parse_gpus(rec.get("AllocTRES")) or parse_gpus(
        rec.get("ReqTRES")
    )
    rec["max_rss_mb"] = parse_mem_mb(rec.get("MaxRSS"))
    rec["max_vmsize_mb"] = parse_mem_mb(rec.get("MaxVMSize"))
    rec["ave_cpu_s"] = parse_elapsed(rec.get("AveCPU"))
    rec["priority"] = to_float(rec.get("Priority"))
    rec["step_count"] = 0
    rec["source"] = "sacct"
    rec["core_hours"] = _core_hours(rec)
    rec["gpu_hours"] = _gpu_hours(rec)
    return rec


def normalise_step(row):
    rec = dict(row)
    job_id = (rec.get("JobID") or "").strip()
    parent, _, step_id = job_id.partition(".")
    rec["JobID"] = job_id
    rec["parent_job_id"] = parent
    rec["step_id"] = step_id
    rec["state_base"] = base_state(rec.get("State"))
    rec["elapsed_s"] = parse_elapsed(rec.get("Elapsed"))
    rec["n_cpus"] = to_int(rec.get("AllocCPUS")) or to_int(rec.get("NCPUS"))
    rec["max_rss_mb"] = parse_mem_mb(rec.get("MaxRSS"))
    rec["max_vmsize_mb"] = parse_mem_mb(rec.get("MaxVMSize"))
    rec["ave_cpu_s"] = parse_elapsed(rec.get("AveCPU"))
    rec["start_at"] = _iso(parse_dt(rec.get("Start")))
    rec["end_at"] = _iso(parse_dt(rec.get("End")))
    return rec


def normalise_queue_row(row):
    rec = {
        key: (value.strip() if isinstance(value, str) else value)
        for key, value in row.items()
    }
    job_id = (rec.get("JobID") or "").strip()
    if not job_id:
        return None
    rec["JobID"] = job_id
    rec["state_base"] = base_state(rec.get("State"))
    rec["elapsed_s"] = parse_elapsed(rec.get("Elapsed"))
    rec["timelimit_s"] = parse_elapsed(rec.get("TimeLimit"))
    rec["n_nodes"] = to_int(rec.get("Nodes"))
    rec["req_cpus"] = to_int(rec.get("CPUs"))
    rec["alloc_cpus"] = (
        to_int(rec.get("CPUs")) if rec["state_base"] == "RUNNING" else None
    )
    submit = parse_dt(rec.get("Submit"))
    start = parse_dt(rec.get("Start"))
    rec["submit_at"] = _iso(submit)
    rec["start_at"] = _iso(start)
    rec["wait_s"] = (
        int((start - submit).total_seconds())
        if (start and submit and start >= submit)
        else None
    )
    rec["runtime_s"] = rec["elapsed_s"]
    rec["priority"] = to_float(rec.get("Priority"))
    if (rec.get("Reason") or "").strip() == "None":
        rec["Reason"] = ""
    rec["core_hours"] = _core_hours(rec)
    rec["gpu_hours"] = _gpu_hours(rec)
    return rec


def job_from_queue(entry):
    rec = dict(entry)
    rec["source"] = "squeue"
    rec["step_count"] = 0
    rec["gpus"] = None
    rec["req_mem_mb"] = None
    rec["max_rss_mb"] = None
    rec["max_vmsize_mb"] = None
    rec["ave_cpu_s"] = None
    if rec.get("state_base") != "RUNNING":
        rec["NodeList"] = ""
    rec["core_hours"] = _core_hours(rec)
    rec["gpu_hours"] = _gpu_hours(rec)
    return rec


def normalise_jobs(sacct_rows):
    jobs = {}
    steps = {}
    for row in sacct_rows:
        job_id = (row.get("JobID") or "").strip()
        if not job_id:
            continue
        if "." in job_id:
            step = normalise_step(row)
            steps[step["JobID"]] = step
            continue
        jobs[job_id] = normalise_job(row)
    return jobs, steps


def normalise_queue(queue_rows):
    queue = []
    for row in queue_rows:
        entry = normalise_queue_row(row)
        if entry is not None:
            queue.append(entry)
    return queue


def attach_step_stats(jobs, steps, parent_ids=None):
    targets = set(jobs) if parent_ids is None else set(parent_ids)
    for parent_id in targets:
        job = jobs.get(parent_id)
        if job is not None:
            job["step_count"] = 0
    for step in steps.values():
        parent_id = step.get("parent_job_id")
        if parent_id not in targets:
            continue
        job = jobs.get(parent_id)
        if job is None:
            continue
        if step.get("step_id") != "extern":
            job["step_count"] = job.get("step_count", 0) + 1
        for key in ("max_rss_mb", "max_vmsize_mb"):
            value = step.get(key)
            if value is None:
                continue
            current = job.get(key)
            if current is None or value > current:
                job[key] = value


def upsert_jobs(jobs, steps, jobs_new, steps_new):
    if not jobs_new and not steps_new:
        return
    parents = set(jobs_new)
    stale = [
        sid
        for sid, step in steps.items()
        if step.get("parent_job_id") in parents
    ]
    for sid in stale:
        del steps[sid]
    steps.update(steps_new)
    for job_id, job in jobs_new.items():
        job["step_count"] = 0
        jobs[job_id] = job
    attach_step_stats(jobs, steps, parent_ids=parents)


def _overlay(job, queue_entry):
    rec = dict(job)
    state = queue_entry.get("state_base")
    if state not in ACTIVE_STATES:
        return rec
    rec["state_base"] = state
    rec["live_state"] = state
    if queue_entry.get("elapsed_s") is not None:
        rec["elapsed_s"] = queue_entry["elapsed_s"]
        rec["runtime_s"] = queue_entry["elapsed_s"]
    if queue_entry.get("start_at") and not rec.get("start_at"):
        rec["start_at"] = queue_entry["start_at"]
    if state == "RUNNING":
        if queue_entry.get("NodeList"):
            rec["NodeList"] = queue_entry["NodeList"]
        if queue_entry.get("n_nodes"):
            rec["n_nodes"] = queue_entry["n_nodes"]
        if queue_entry.get("alloc_cpus"):
            rec["alloc_cpus"] = queue_entry["alloc_cpus"]
    rec["core_hours"] = _core_hours(rec)
    rec["gpu_hours"] = _gpu_hours(rec)
    return rec


def merge_queue(jobs, queue):
    by_id = {entry["JobID"]: entry for entry in queue}
    out = []
    for job_id, job in jobs.items():
        entry = by_id.get(job_id)
        if entry is None:
            out.append(job)
        else:
            out.append(_overlay(job, entry))
    for entry in queue:
        if entry["JobID"] not in jobs:
            out.append(job_from_queue(entry))
    return out


def prune(jobs, steps, window_start):
    if window_start is None:
        return
    cutoff = (
        window_start.isoformat(timespec="seconds")
        if isinstance(window_start, datetime)
        else str(window_start)
    )
    dropped = set()
    for job_id, job in jobs.items():
        if job.get("state_base") in ACTIVE_STATES:
            continue
        end = job.get("end_at") or job.get("submit_at") or ""
        if end and end < cutoff:
            dropped.add(job_id)
    for job_id in dropped:
        del jobs[job_id]
    if dropped:
        stale = [
            sid
            for sid, step in steps.items()
            if step.get("parent_job_id") in dropped
        ]
        for sid in stale:
            del steps[sid]


# ----------------------------------------------------------------------- payload


def build_payload(jobs, steps, queue, *, target, since, until, meta):
    job_list = merge_queue(jobs, queue)
    job_list.sort(
        key=lambda j: (j.get("submit_at") or "", j.get("JobID") or "")
    )
    parent_ids = {job["JobID"] for job in job_list}
    step_list = [
        step
        for step in steps.values()
        if step.get("parent_job_id") in parent_ids
    ]
    step_list.sort(key=lambda s: s.get("JobID") or "")
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target": target,
        "since": since,
        "until": until,
        "meta": dict(meta or {}),
        "jobs": job_list,
        "steps": step_list,
        "queue": list(queue),
    }


def apply_cycle(
    payload,
    sacct_rows,
    queue_rows,
    *,
    full,
    window_start,
    target,
    since,
    until,
    meta,
):
    jobs = {}
    steps = {}
    if payload and not full:
        jobs = {
            job["JobID"]: job
            for job in payload.get("jobs") or []
            if job.get("source") != "squeue"
        }
        steps = {step["JobID"]: step for step in payload.get("steps") or []}
    jobs_new, steps_new = normalise_jobs(sacct_rows)
    queue = normalise_queue(queue_rows)
    if full:
        jobs, steps = jobs_new, steps_new
        attach_step_stats(jobs, steps)
    else:
        upsert_jobs(jobs, steps, jobs_new, steps_new)
    prune(jobs, steps, window_start)
    return build_payload(
        jobs, steps, queue, target=target, since=since, until=until, meta=meta
    )


# ------------------------------------------------------------------------- store


def ensure_private_dir(directory):
    os.makedirs(directory, mode=0o700, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError as exc:
        raise PermissionError(
            f"cannot secure cache directory: {directory}"
        ) from exc

    info = os.stat(directory)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError(
            "cache directory must be owned by the current user and be 0700: "
            f"{directory}"
        )


def read_native_hdf5_tables(path, names):
    frames = {}
    try:
        with tables.open_file(path, mode="r") as handle:
            for name in names:
                try:
                    node = handle.get_node("/", name)
                except tables.NoSuchNodeError:
                    continue
                if isinstance(node, tables.Group):
                    raise ValueError(
                        f"cache node /{name} uses the legacy pandas format"
                    )
                if not isinstance(node, tables.Table):
                    raise ValueError(
                        f"cache node /{name} is not a table"
                    )

                frame = pd.DataFrame.from_records(node.read())
                frame = frame.drop(columns=["index"], errors="ignore")
                for column in frame.columns:
                    frame[column] = frame[column].map(
                        lambda value: value.rstrip(b"\x00").decode("utf-8")
                        if isinstance(value, (bytes, np.bytes_))
                        else value
                    )
                frames[name] = frame
    except (OSError, tables.HDF5ExtError) as exc:
        raise ValueError(f"cannot read HDF5 cache: {path}") from exc
    return frames


def _write_native_table(handle, name, frame):
    if frame is None or len(frame) == 0:
        return
    frame = frame.copy()
    columns = []
    arrays = []
    for column in list(frame.columns):
        series = frame[column]
        if series.dtype == object or str(series.dtype) in ("str", "string"):
            series = series.fillna("").astype(str)
            if not (series != "").any():
                continue
            encoded = [value.encode("utf-8") for value in series]
            width = max(1, max(len(value) for value in encoded))
            columns.append((str(column), tables.StringCol(width)))
            arrays.append(np.array(encoded, dtype=f"S{width}"))
        elif series.dtype == bool:
            columns.append((str(column), tables.BoolCol()))
            arrays.append(series.to_numpy(dtype=bool))
        elif np.issubdtype(series.dtype, np.integer):
            if series.isna().any():
                columns.append((str(column), tables.Float64Col()))
                arrays.append(series.astype(float).to_numpy())
            else:
                columns.append((str(column), tables.Int64Col()))
                arrays.append(series.to_numpy(dtype=np.int64))
        elif np.issubdtype(series.dtype, np.floating):
            columns.append((str(column), tables.Float64Col()))
            arrays.append(series.to_numpy(dtype=float))
        else:
            series = series.fillna("").astype(str)
            encoded = [value.encode("utf-8") for value in series]
            width = max(1, max(len(value) for value in encoded))
            columns.append((str(column), tables.StringCol(width)))
            arrays.append(np.array(encoded, dtype=f"S{width}"))
    if not columns:
        return
    table = handle.create_table("/", name, dict(columns))
    by_name = {col: arr for (col, _atom), arr in zip(columns, arrays)}
    dtype = np.dtype([(col, by_name[col].dtype) for col in table.colnames])
    records = np.empty(len(frame), dtype=dtype)
    for col in table.colnames:
        records[col] = by_name[col]
    table.append(records)


def write_native_hdf5_tables(path, frames):
    directory = os.path.dirname(os.path.abspath(path))
    ensure_private_dir(directory)
    fd, tmp = tempfile.mkstemp(
        prefix=".queueglass-h5-", suffix=".tmp", dir=directory
    )
    os.close(fd)
    try:
        with tables.open_file(tmp, mode="w") as handle:
            for name, frame in frames.items():
                _write_native_table(handle, name, frame)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def data_path(cache_dir):
    return os.path.join(cache_dir, DATA_NAME)


def write_payload(path, payload, compact=True):
    directory = os.path.dirname(os.path.abspath(path))
    ensure_private_dir(directory)
    fd, tmp = tempfile.mkstemp(
        prefix=".slurmData-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            if compact:
                json.dump(payload, handle, separators=(",", ":"))
            else:
                json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_payload(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def store_stamp(path):
    try:
        info = os.stat(path)
    except OSError:
        return None
    return [info.st_ino, info.st_mtime_ns, info.st_size]
