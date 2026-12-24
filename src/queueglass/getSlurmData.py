"""Phase 1 — query Slurm over SSH and own cached/slurmRawData.h5."""

import argparse
import atexit
import inspect
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from datetime import datetime, timedelta

import pandas as pd

try:
    from tables.exceptions import PickleSecurityWarning
except ImportError:
    PickleSecurityWarning = None

from queueglass import createPanelInventory, parseData

_HAS_TRACK_TIMES = "track_times" in inspect.signature(pd.HDFStore.put).parameters

MIN_INTERVAL = 10
MAX_INTERVAL = 3600
DEFAULT_INTERVAL = 30
DEFAULT_DAYS = 3650
DEFAULT_FULL_EVERY = 60
DEFAULT_TIMEOUT = 600

RAW_NAME = "slurmRawData.h5"
CONTROL_NAME = "queryControl.json"
MARKER = "__SLURM_SQUEUE__"
SQUEUE_DELIM = "\x1f"

SQUEUE_COLUMNS = [
    "JobID",
    "JobName",
    "User",
    "Account",
    "Partition",
    "QOS",
    "State",
    "Elapsed",
    "TimeLimit",
    "Nodes",
    "NodeList",
    "CPUs",
    "Submit",
    "Start",
    "Priority",
    "WorkDir",
    "Reason",
]
SQUEUE_FORMAT = SQUEUE_DELIM.join(
    [
        "%i",
        "%j",
        "%u",
        "%a",
        "%P",
        "%q",
        "%T",
        "%M",
        "%l",
        "%D",
        "%N",
        "%C",
        "%V",
        "%S",
        "%Q",
        "%Z",
        "%r",
    ]
)

FALLBACK_FIELDS = [
    "Account",
    "AllocCPUS",
    "AllocGRES",
    "AllocNodes",
    "AllocTRES",
    "AssocID",
    "AveCPU",
    "AveRSS",
    "AveVMSize",
    "Cluster",
    "Comment",
    "Constraints",
    "ConsumedEnergy",
    "ConsumedEnergyRaw",
    "CPUTime",
    "CPUTimeRAW",
    "Elapsed",
    "ElapsedRaw",
    "End",
    "ExitCode",
    "FailedNode",
    "GID",
    "Group",
    "JobID",
    "JobName",
    "MaxRSS",
    "MaxVMSize",
    "NNodes",
    "NCPUS",
    "NodeList",
    "Partition",
    "Priority",
    "QOS",
    "ReqCPUS",
    "ReqMem",
    "ReqTRES",
    "Start",
    "State",
    "Submit",
    "SubmitLine",
    "Timelimit",
    "TotalCPU",
    "TRESUsageInTot",
    "TRESUsageOutTot",
    "User",
    "UserCPU",
    "WCKey",
    "WorkDir",
]

WIDTHS = {
    "JobID": 64,
    "JobName": 512,
    "Cluster": 64,
    "Account": 128,
    "Partition": 128,
    "QOS": 128,
    "User": 64,
    "State": 64,
    "Reason": 128,
    "WorkDir": 1024,
    "SubmitLine": 4096,
    "Comment": 1024,
    "AdminComment": 1024,
    "SystemComment": 1024,
    "Constraints": 1024,
    "Extra": 1024,
    "NodeList": 4096,
    "Nodelist": 4096,
    "FailedNode": 1024,
    "Licenses": 512,
    "AllocTRES": 2048,
    "ReqTRES": 2048,
    "ReqGRES": 1024,
    "TRESUsageInTot": 2048,
    "TRESUsageOutTot": 2048,
    "TRESUsageInAve": 2048,
    "TRESUsageInMax": 2048,
    "TRESUsageOutAve": 2048,
    "TRESUsageOutMax": 2048,
    "TRESUsageInMin": 2048,
    "TRESUsageOutMin": 2048,
    "TRESUsageInMaxNode": 2048,
    "TRESUsageInMaxTask": 2048,
    "TRESUsageOutMaxNode": 2048,
    "TRESUsageOutMaxTask": 2048,
}


# --------------------------------------------------------------------------- ssh


def _ssh_control_dir():
    global _SSH_CONTROL_DIR
    if _SSH_CONTROL_DIR is None:
        _SSH_CONTROL_DIR = tempfile.mkdtemp(prefix="queueglass-ssh-")
        atexit.register(cleanup_ssh_control)
    return _SSH_CONTROL_DIR


def cleanup_ssh_control():
    global _SSH_CONTROL_DIR
    directory = _SSH_CONTROL_DIR
    _SSH_CONTROL_DIR = None
    if not directory:
        return
    control_path = os.path.join(directory, "cm-%C")
    for target in list(_SSH_TARGETS):
        try:
            subprocess.run(
                [
                    "ssh",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "ControlPath=" + control_path,
                    "-O",
                    "exit",
                    "--",
                    target,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    _SSH_TARGETS.clear()
    shutil.rmtree(directory, ignore_errors=True)


def _ssh_control_path():
    return os.path.join(_ssh_control_dir(), "cm-%C")


_SSH_CONTROL_DIR = None
_SSH_TARGETS = set()


def prime_ssh(target, persist=3600):
    """Open an interactive ControlMaster that ssh_run() can reuse."""
    _SSH_TARGETS.add(target)
    cmd = [
        "ssh",
        "-o",
        "ConnectTimeout=20",
        "-o",
        "ControlMaster=yes",
        "-o",
        "ControlPath=" + _ssh_control_path(),
        "-o",
        f"ControlPersist={int(persist)}",
        "-f",
        target,
        "true",
    ]
    try:
        proc = subprocess.run(cmd)
    except FileNotFoundError:
        raise RuntimeError("ssh not found in PATH")
    if proc.returncode != 0:
        raise RuntimeError(
            f"ssh login to {target} failed (exit code {proc.returncode})"
        )
    return _ssh_control_path()


def ssh_run(target, remote_cmd, timeout):
    _SSH_TARGETS.add(target)
    cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=20",
        "-o",
        "ControlMaster=auto",
        "-o",
        "ControlPath=" + _ssh_control_path(),
        "-o",
        "ControlPersist=60",
        target,
        remote_cmd,
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError:
        raise RuntimeError("ssh not found in PATH")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"ssh to {target} timed out after {timeout}s")
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        detail = lines[-1] if lines else f"exit code {proc.returncode}"
        if "Permission denied" in detail:
            detail += (
                " (authentication failed: load your key with `ssh-add` or "
                f"run with `--ssh-login`, e.g. `queueglass --target {target} "
                "--ssh-login`)"
            )
        raise RuntimeError(f"remote command failed on {target}: {detail}")
    return proc.stdout


# ------------------------------------------------------------------------- query


def fetch_fields(target, timeout=DEFAULT_TIMEOUT):
    try:
        out = ssh_run(target, "sacct -e 2>/dev/null", timeout)
    except RuntimeError:
        return list(FALLBACK_FIELDS)
    fields = []
    seen = set()
    for token in re.findall(r"[A-Za-z][A-Za-z0-9]*", out):
        if token in ("Fields", "Field") or token in seen:
            continue
        seen.add(token)
        fields.append(token)
    if "JobID" not in fields or len(fields) < 5:
        return list(FALLBACK_FIELDS)
    return fields


def _field_spec(fields):
    return ",".join(f"{f}%{WIDTHS[f]}" if f in WIDTHS else f for f in fields)


def parse_sacct_text(text, fields):
    rows = []
    width = len(fields)
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) > width:
            parts = parts[:width]
        if len(parts) != width:
            continue
        rows.append(dict(zip(fields, parts)))
    return rows


def parse_squeue_text(text):
    rows = []
    width = len(SQUEUE_COLUMNS)
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split(SQUEUE_DELIM)
        if len(parts) != width:
            continue
        rows.append(
            {col: val.strip() for col, val in zip(SQUEUE_COLUMNS, parts)}
        )
    return rows


def fetch_remote(
    target, since, until, fields, timeout=DEFAULT_TIMEOUT, include_queue=True
):
    spec = _field_spec(fields)
    sacct_cmd = (
        f"sacct -P -n -S {shlex.quote(since)} -E {shlex.quote(until)} "
        f'-u "$USER" -o {shlex.quote(spec)}'
    )
    if include_queue:
        remote = (
            sacct_cmd
            + f" && echo {MARKER}"
            + f' && squeue -h -u "$USER" -o {shlex.quote(SQUEUE_FORMAT)}'
        )
    else:
        remote = sacct_cmd
    out = ssh_run(target, remote, timeout)
    if include_queue:
        if MARKER not in out:
            raise RuntimeError(
                "unexpected remote output: squeue marker missing"
            )
        sacct_text, _, squeue_text = out.partition(MARKER)
    else:
        sacct_text, squeue_text = out, ""
    return parse_sacct_text(sacct_text, fields), parse_squeue_text(squeue_text)


def fetch_by_ids(target, ids, fields, timeout=DEFAULT_TIMEOUT):
    spec = _field_spec(fields)
    remote = (
        f'sacct -P -n -j {shlex.quote(",".join(ids))} -u "$USER" '
        f"-o {shlex.quote(spec)}"
    )
    out = ssh_run(target, remote, timeout)
    return parse_sacct_text(out, fields)


# --------------------------------------------------------------------- raw backup


def raw_path(cache_dir):
    return os.path.join(cache_dir, RAW_NAME)


def _put_table(store, key, frame):
    """Store a frame as a native PyTables table (no pickle)."""
    if frame is None or len(frame) == 0:
        return
    frame = frame.copy()
    for column in list(frame.columns):
        series = frame[column]
        if series.dtype == object or str(series.dtype) in ("str", "string"):
            series = series.fillna("").astype(str)
            if not (series != "").any():
                frame = frame.drop(columns=[column])
                continue
            frame[column] = series
    if len(frame.columns) == 0:
        return
    kwargs = {"format": "table"}
    if _HAS_TRACK_TIMES:
        kwargs["track_times"] = False
    store.put(key, frame, **kwargs)


def write_raw_backup(path, sacct_rows, squeue_rows, fields, meta):
    directory = os.path.dirname(os.path.abspath(path))
    parseData.ensure_private_dir(directory)
    sacct_df = (
        pd.DataFrame(sacct_rows, columns=list(fields)) if sacct_rows else None
    )
    squeue_df = (
        pd.DataFrame(squeue_rows, columns=list(SQUEUE_COLUMNS))
        if squeue_rows
        else None
    )
    meta_df = pd.DataFrame(
        {
            "key": list(meta.keys()),
            "value": [json.dumps(value) for value in meta.values()],
        }
    )
    fd, tmp = tempfile.mkstemp(
        prefix=".slurmRawData-", suffix=".tmp", dir=directory
    )
    os.close(fd)
    try:
        with warnings.catch_warnings():
            # pandas pickles its column metadata into HDF5 node attrs; the table data
            # itself is stored natively, so quiet the metadata-only warning.
            if PickleSecurityWarning is not None:
                warnings.filterwarnings(
                    "ignore", category=PickleSecurityWarning
                )
            with pd.HDFStore(tmp, mode="w") as store:
                _put_table(store, "sacct", sacct_df)
                _put_table(store, "squeue", squeue_df)
                _put_table(store, "meta", meta_df)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_raw_backup(path):
    with pd.HDFStore(path, mode="r") as store:
        keys = set(store.keys())
        sacct_df = store["sacct"] if "/sacct" in keys else pd.DataFrame()
        squeue_df = store["squeue"] if "/squeue" in keys else pd.DataFrame()
        meta_df = (
            store["meta"]
            if "/meta" in keys
            else pd.DataFrame(columns=["key", "value"])
        )
    meta = {}
    for _, row in meta_df.iterrows():
        value = row["value"]
        try:
            meta[row["key"]] = json.loads(value)
        except TypeError, ValueError:
            meta[row["key"]] = value
    sacct_rows = sacct_df.fillna("").to_dict("records") if len(sacct_df) else []
    squeue_rows = squeue_df.fillna("").to_dict("records") if len(squeue_df) else []
    return sacct_rows, squeue_rows, meta


# ------------------------------------------------------------------ control file


def control_path(cache_dir):
    return os.path.join(cache_dir, CONTROL_NAME)


def read_interval(cache_dir, default=DEFAULT_INTERVAL):
    try:
        with open(control_path(cache_dir), encoding="utf-8") as handle:
            data = json.load(handle)
        value = int(data.get("interval", default))
    except OSError, ValueError, TypeError, AttributeError:
        return max(MIN_INTERVAL, min(MAX_INTERVAL, int(default)))
    return max(MIN_INTERVAL, min(MAX_INTERVAL, value))


def write_interval(cache_dir, seconds):
    path = control_path(cache_dir)
    directory = os.path.dirname(os.path.abspath(path))
    parseData.ensure_private_dir(directory)
    value = max(MIN_INTERVAL, min(MAX_INTERVAL, int(seconds)))
    fd, tmp = tempfile.mkstemp(
        prefix=".queryControl-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"interval": value}, handle)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return value


# ---------------------------------------------------------------------- collector


class Collector:
    """Background pipeline driver: query -> parse -> inventory."""

    def __init__(
        self,
        target,
        cache_dir="cached",
        interval=DEFAULT_INTERVAL,
        days=DEFAULT_DAYS,
        full_every=DEFAULT_FULL_EVERY,
        timeout=DEFAULT_TIMEOUT,
        include_queue=True,
    ):
        self.target = target
        self.cache_dir = cache_dir
        self.interval = max(MIN_INTERVAL, min(MAX_INTERVAL, int(interval)))
        self.days = max(1, int(days))
        self.full_every = max(1, int(full_every))
        self.timeout = int(timeout)
        self.include_queue = bool(include_queue)
        self.fields = None
        self.failures = 0
        self.payload = None

    @property
    def data_path(self):
        return parseData.data_path(self.cache_dir)

    def _load_state(self):
        if os.path.exists(self.data_path):
            try:
                self.payload = parseData.read_payload(self.data_path)
            except OSError, ValueError:
                self.payload = None
        return self.payload

    def run_once(self):
        self._load_state()
        self.payload = self.run_cycle(self.payload)
        self.failures = 0
        return self.payload

    def run(self, stop_event=None):
        if stop_event is None:
            stop_event = threading.Event()
        self._load_state()
        while not stop_event.is_set():
            try:
                self.payload = self.run_cycle(self.payload)
                self.failures = 0
                count = len(self.payload.get("jobs") or [])
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] collected {count} jobs",
                    flush=True,
                )
            except RuntimeError as exc:
                self.failures += 1
                self._record_failure(exc)
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] collect failed: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
            self._sleep(stop_event)
        return self.payload

    def _record_failure(self, exc):
        if not self.payload:
            return
        meta = dict(self.payload.get("meta") or {})
        meta["last_collect_ok"] = False
        meta["last_error"] = str(exc)
        meta["last_attempt_at"] = datetime.now().isoformat(timespec="seconds")
        meta["interval"] = self.interval
        self.payload["meta"] = meta
        try:
            parseData.write_payload(self.data_path, self.payload)
        except OSError:
            pass

    def _sleep(self, stop_event):
        start = time.monotonic()
        while not stop_event.is_set():
            interval = read_interval(self.cache_dir, self.interval)
            self.interval = interval
            if self.failures == 0:
                target = interval
            else:
                target = min(interval * (2 ** min(self.failures - 1, 4)), 300)
            if time.monotonic() - start >= target:
                return
            stop_event.wait(1.0)

    def run_cycle(self, payload):
        now = datetime.now()
        meta_prev = (payload or {}).get("meta") or {}
        cycle = int(meta_prev.get("cycle") or 0)
        last_collect = parseData.parse_dt(meta_prev.get("last_collect_at"))
        full = (
            payload is None
            or cycle == 0
            or last_collect is None
            or (cycle % self.full_every == 0)
        )
        if full:
            since = f"now-{self.days}days"
            window_start = now - timedelta(days=self.days)
        else:
            since = (last_collect - timedelta(minutes=10)).isoformat(
                timespec="seconds"
            )
            stored_start = parseData.parse_dt(meta_prev.get("window_start"))
            window_start = (
                stored_start
                if stored_start is not None
                else (now - timedelta(days=self.days))
            )
        until = "now"
        query_start = datetime.now()

        if self.fields is None:
            self.fields = fetch_fields(self.target, self.timeout)
        sacct_rows, queue_rows = fetch_remote(
            self.target,
            since,
            until,
            self.fields,
            self.timeout,
            self.include_queue,
        )

        # Active jobs that left the queue need a direct sacct lookup for their final state.
        queue_ids = {row.get("JobID", "").strip() for row in queue_rows}
        recheck = []
        for job in (payload or {}).get("jobs") or []:
            if job.get("source") != "sacct":
                continue
            if job.get("state_base") not in parseData.ACTIVE_STATES:
                continue
            job_id = job.get("JobID") or ""
            if job_id and job_id not in queue_ids:
                recheck.append(job_id)
        recheck = sorted(set(recheck))
        if recheck:
            extra = []
            for start in range(0, len(recheck), 100):
                chunk = recheck[start : start + 100]
                try:
                    extra.extend(
                        fetch_by_ids(
                            self.target, chunk, self.fields, self.timeout
                        )
                    )
                except RuntimeError as exc:
                    print(
                        f"warning: recheck failed: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    break
            sacct_rows = list(sacct_rows) + extra

        write_raw_backup(
            raw_path(self.cache_dir),
            sacct_rows,
            queue_rows,
            self.fields,
            {
                "target": self.target,
                "since": since,
                "until": until,
                "fetched_at": query_start.isoformat(timespec="seconds"),
                "mode": "full" if full else "incremental",
                "fields": list(self.fields),
                "days": self.days,
                "window_start": window_start.isoformat(timespec="seconds"),
                "sacct_rows": len(sacct_rows),
                "squeue_rows": len(queue_rows),
                "schema_version": 1,
            },
        )

        interval = read_interval(self.cache_dir, self.interval)
        self.interval = interval
        meta = {
            "last_collect_at": query_start.isoformat(timespec="seconds"),
            "last_attempt_at": query_start.isoformat(timespec="seconds"),
            "last_collect_ok": True,
            "last_error": "",
            "cycle": cycle + 1,
            "interval": interval,
            "days": self.days,
            "full_every": self.full_every,
            "window_start": window_start.isoformat(timespec="seconds"),
        }
        new_payload = parseData.apply_cycle(
            payload,
            sacct_rows,
            queue_rows,
            full=full,
            window_start=window_start,
            target=self.target,
            since=since,
            until=until,
            meta=meta,
        )
        parseData.write_payload(self.data_path, new_payload)
        try:
            createPanelInventory.refresh(self.cache_dir)
        except Exception as exc:  # noqa: BLE001
            print(
                f"warning: inventory refresh failed: {exc}",
                file=sys.stderr,
                flush=True,
            )
        return new_payload


# ------------------------------------------------------------------------- replay


def replay(cache_dir):
    path = raw_path(cache_dir)
    if not os.path.exists(path):
        raise SystemExit(f"error: no raw backup at {path}")
    sacct_rows, squeue_rows, meta = read_raw_backup(path)
    data_path = parseData.data_path(cache_dir)
    payload = None
    if os.path.exists(data_path):
        try:
            payload = parseData.read_payload(data_path)
        except OSError, ValueError:
            payload = None
    full = str(meta.get("mode") or "incremental") == "full"
    now = datetime.now()
    window_start = parseData.parse_dt(meta.get("window_start"))
    if window_start is None:
        window_start = now - timedelta(
            days=int(meta.get("days") or DEFAULT_DAYS)
        )
    cycle = int(((payload or {}).get("meta") or {}).get("cycle") or 0)
    new_payload = parseData.apply_cycle(
        payload,
        sacct_rows,
        squeue_rows,
        full=full,
        window_start=window_start,
        target=str(meta.get("target") or ""),
        since=str(meta.get("since") or ""),
        until=str(meta.get("until") or ""),
        meta={
            "last_collect_at": str(
                meta.get("fetched_at") or now.isoformat(timespec="seconds")
            ),
            "last_attempt_at": now.isoformat(timespec="seconds"),
            "last_collect_ok": True,
            "last_error": "",
            "cycle": cycle + 1,
            "interval": 0,
            "days": int(meta.get("days") or DEFAULT_DAYS),
            "window_start": window_start.isoformat(timespec="seconds"),
        },
    )
    parseData.write_payload(data_path, new_payload)
    createPanelInventory.refresh(cache_dir)
    print(
        f"replayed {len(sacct_rows)} sacct rows and {len(squeue_rows)} queue rows -> {data_path}"
    )
    return new_payload


# --------------------------------------------------------------------------- main


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--target", help="SSH target, e.g. user@cluster-hostname")
    ap.add_argument("--cache-dir", default="cached")
    ap.add_argument("--interval", type=int, default=DEFAULT_INTERVAL)
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS)
    ap.add_argument("--full-every", type=int, default=DEFAULT_FULL_EVERY)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument(
        "--ssh-login",
        action="store_true",
        help="authenticate interactively first and keep a ControlMaster open",
    )
    ap.add_argument("--no-queue", action="store_true")
    ap.add_argument(
        "--once", action="store_true", help="run one cycle and exit"
    )
    ap.add_argument(
        "--replay",
        action="store_true",
        help="re-run parse and inventory on cached/slurmRawData.h5",
    )
    args = ap.parse_args(argv)

    parseData.ensure_private_dir(args.cache_dir)

    if args.replay:
        replay(args.cache_dir)
        return 0

    if not args.target:
        ap.error("--target is required (unless --replay is used)")

    if args.ssh_login:
        try:
            prime_ssh(args.target)
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(
            f"authenticated {args.target}; collector will reuse the ControlMaster",
            flush=True,
        )

    collector = Collector(
        target=args.target,
        cache_dir=args.cache_dir,
        interval=args.interval,
        days=args.days,
        full_every=args.full_every,
        timeout=args.timeout,
        include_queue=not args.no_queue,
    )
    if args.once:
        payload = collector.run_once()
        print(
            f"wrote {collector.data_path}: {len(payload.get('jobs') or [])} jobs"
        )
        return 0
    try:
        collector.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
