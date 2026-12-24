"""Phase 5 — panel inventory, panel building and cached/panelInventory.h5."""

import inspect
import json
import math
import os
import re
import tempfile
import warnings
from datetime import datetime

import pandas as pd

try:
    from tables.exceptions import PickleSecurityWarning
except ImportError:
    PickleSecurityWarning = None

from queueglass import aggregateData, parseData

_HAS_TRACK_TIMES = "track_times" in inspect.signature(pd.HDFStore.put).parameters

INVENTORY_NAME = "panelInventory.h5"
PANEL_LIMIT = 15
SCHEMA_VERSION = 1

DIM_COLUMNS = ["key", "label", "kind", "distinct", "high_cardinality"]
MEASURE_COLUMNS = ["key", "label", "kind", "unit", "aggs", "role"]
PANEL_COLUMNS = [
    "id",
    "label",
    "dimension",
    "measure",
    "agg",
    "kind",
    "measure_label",
    "unit",
    "value_kind",
    "default",
]
VALUE_COLUMNS = ["panel_id", "label", "value"]
META_COLUMNS = ["key", "value"]

# Field metadata. Anything not listed here is classified by inspecting the data.
FIELD_SPECS = {
    "state_base": {"label": "State", "kind": "text", "role": "dimension"},
    "Partition": {"label": "Partition", "kind": "text", "role": "dimension"},
    "Account": {"label": "Account", "kind": "text", "role": "dimension"},
    "QOS": {"label": "QoS", "kind": "text", "role": "dimension"},
    "User": {"label": "User", "kind": "text", "role": "dimension"},
    "JobName": {"label": "Job name", "kind": "text", "role": "dimension"},
    "Cluster": {"label": "Cluster", "kind": "text", "role": "dimension"},
    "ExitCode": {"label": "Exit code", "kind": "text", "role": "dimension"},
    "DerivedExitCode": {
        "label": "Derived exit code",
        "kind": "text",
        "role": "dimension",
    },
    "Reason": {"label": "Reason", "kind": "text", "role": "dimension"},
    "submit_day": {"label": "Day", "kind": "text", "role": "dimension"},
    "submit_hour": {"label": "Hour", "kind": "text", "role": "dimension"},
    "n_nodes": {"label": "Nodes", "kind": "int", "role": "dimension"},
    "gpus": {"label": "GPUs", "kind": "int", "role": "dimension"},
    "jobs": {
        "label": "Jobs",
        "kind": "int",
        "role": "measure",
        "unit": " jobs",
        "aggs": ["count"],
    },
    "core_hours": {
        "label": "Core-hours",
        "kind": "float",
        "role": "measure",
        "unit": " core-h",
        "aggs": ["sum", "avg", "max"],
    },
    "gpu_hours": {
        "label": "GPU-hours",
        "kind": "float",
        "role": "measure",
        "unit": " gpu-h",
        "aggs": ["sum", "avg", "max"],
    },
    "runtime_s": {
        "label": "Runtime",
        "kind": "duration",
        "role": "measure",
        "unit": "",
        "aggs": ["sum", "avg", "max"],
    },
    "wait_s": {
        "label": "Queue wait",
        "kind": "duration",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max", "sum"],
    },
    "elapsed_s": {
        "label": "Elapsed",
        "kind": "duration",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max"],
    },
    "timelimit_s": {
        "label": "Time limit",
        "kind": "duration",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max"],
    },
    "max_rss_mb": {
        "label": "Peak RSS",
        "kind": "memory",
        "role": "measure",
        "unit": "",
        "aggs": ["max", "avg", "sum"],
    },
    "max_vmsize_mb": {
        "label": "Peak VMSize",
        "kind": "memory",
        "role": "measure",
        "unit": "",
        "aggs": ["max", "avg"],
    },
    "req_mem_mb": {
        "label": "Requested memory",
        "kind": "memory",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max"],
    },
    "req_cpus": {
        "label": "Requested CPUs",
        "kind": "int",
        "role": "measure",
        "unit": "",
        "aggs": ["sum", "avg", "max"],
    },
    "alloc_cpus": {
        "label": "Allocated CPUs",
        "kind": "int",
        "role": "measure",
        "unit": "",
        "aggs": ["sum", "avg", "max"],
    },
    "ave_cpu_s": {
        "label": "AveCPU",
        "kind": "duration",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max"],
    },
    "priority": {
        "label": "Priority",
        "kind": "float",
        "role": "measure",
        "unit": "",
        "aggs": ["avg", "max"],
    },
    "step_count": {
        "label": "Steps",
        "kind": "int",
        "role": "measure",
        "unit": "",
        "aggs": ["sum", "avg", "max"],
    },
}

KEY_DIMENSIONS = (
    "state_base",
    "Partition",
    "Account",
    "QOS",
    "User",
    "JobName",
    "ExitCode",
    "submit_day",
    "n_nodes",
    "gpus",
    "Cluster",
    "Reason",
)

HIDDEN_FIELDS = frozenset(
    {
        "JobID",
        "State",
        "Submit",
        "Start",
        "End",
        "Elapsed",
        "Timelimit",
        "AllocCPUS",
        "ReqCPUS",
        "ReqMem",
        "NNodes",
        "MaxRSS",
        "MaxVMSize",
        "AveCPU",
        "Priority",
        "NodeList",
        "Nodelist",
        "SubmitTime",
        "StartTime",
        "TimeLimit",
        "CPUs",
        "Nodes",
        "submit_at",
        "start_at",
        "end_at",
        "live_state",
        "source",
        "parent_job_id",
        "step_id",
        "exit_signal",
    }
)

TEXT_FIELDS = frozenset(
    {
        "WorkDir",
        "SubmitLine",
        "Comment",
        "AdminComment",
        "SystemComment",
        "Extra",
        "Constraints",
        "AllocTRES",
        "ReqTRES",
        "ReqGRES",
        "TRESUsageInTot",
        "TRESUsageOutTot",
        "TRESUsageInAve",
        "TRESUsageInMax",
        "TRESUsageOutAve",
        "TRESUsageOutMax",
        "TRESUsageInMin",
        "TRESUsageOutMin",
        "TRESUsageInMaxNode",
        "TRESUsageInMaxTask",
        "TRESUsageOutMaxNode",
        "TRESUsageOutMaxTask",
        "FailedNode",
    }
)

HISTOGRAM_SPECS = {
    "runtime_s": (
        [0, 900, 1800, 3600, 7200, 14400, 28800, 43200, 86400, 172800, None],
        [
            "<15m",
            "15-30m",
            "30m-1h",
            "1-2h",
            "2-4h",
            "4-8h",
            "8-12h",
            "12-24h",
            "1-2d",
            ">2d",
        ],
    ),
    "wait_s": (
        [0, 60, 300, 900, 1800, 3600, 14400, 86400, None],
        ["<1m", "1-5m", "5-15m", "15-30m", "30m-1h", "1-4h", "4-24h", ">1d"],
    ),
    "max_rss_mb": (
        [0, 1024, 4096, 16384, 65536, 262144, None],
        ["<1G", "1-4G", "4-16G", "16-64G", "64-256G", ">256G"],
    ),
}

DEFAULT_PANELS = (
    "state_base__jobs",
    "Partition__jobs",
    "Partition__core_hours",
    "Partition__max_rss_mb",
    "submit_day__jobs",
    "JobName__core_hours",
    "hist__runtime_s",
    "hist__wait_s",
    "hist__max_rss_mb",
)


# ------------------------------------------------------------------ classification


def _humanize(key):
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", key)
    spaced = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", spaced)
    return spaced.strip() or key


def _is_number(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    try:
        float(str(value))
        return True
    except TypeError, ValueError:
        return False


def _is_memory(value):
    text = str(value).strip()
    if len(text) < 2:
        return False
    if text[-1] not in "KMGTPE":
        return False
    return _is_number(text[:-1])


def _sample(jobs, key, limit=50):
    sample = []
    for job in jobs:
        value = job.get(key)
        if value is None or value == "":
            continue
        sample.append(value)
        if len(sample) >= limit:
            break
    return sample


def _classify(key, jobs):
    if key in FIELD_SPECS:
        return dict(FIELD_SPECS[key])
    sample = _sample(jobs, key)
    if not sample:
        return None
    if all(_is_number(value) for value in sample):
        return {
            "label": _humanize(key),
            "kind": "float",
            "role": "measure",
            "unit": "",
            "aggs": ["sum", "avg", "max", "min"],
        }
    if all(parseData.parse_elapsed(value) is not None for value in sample):
        return {
            "label": _humanize(key),
            "kind": "duration",
            "role": "measure",
            "unit": "",
            "aggs": ["sum", "avg", "max", "min"],
        }
    if all(_is_memory(value) for value in sample):
        return {
            "label": _humanize(key),
            "kind": "memory",
            "role": "measure",
            "unit": "",
            "aggs": ["sum", "avg", "max", "min"],
        }
    if key in TEXT_FIELDS:
        return None
    return {"label": _humanize(key), "kind": "text", "role": "dimension"}


def _distinct(jobs, key, cap=1000):
    seen = set()
    for job in jobs:
        seen.add(aggregateData.dimension_value(job, key))
        if len(seen) >= cap:
            break
    return len(seen)


# ----------------------------------------------------------------------- inventory


def panel_inventory(jobs):
    keys = set()
    for job in jobs:
        keys.update(job.keys())

    dimensions = []
    measures = []
    seen_dims = set()
    seen_measures = set()

    for key in ("submit_day", "submit_hour"):
        spec = FIELD_SPECS[key]
        dimensions.append(
            {
                "key": key,
                "label": spec["label"],
                "kind": "text",
                "distinct": _distinct(jobs, key),
                "high_cardinality": False,
            }
        )
        seen_dims.add(key)

    for key in sorted(keys):
        if (
            key in HIDDEN_FIELDS
            or key in TEXT_FIELDS
            or key in seen_dims
            or key in seen_measures
        ):
            continue
        spec = _classify(key, jobs)
        if spec is None:
            continue
        if spec.get("role") == "measure":
            measures.append(
                {
                    "key": key,
                    "label": spec.get("label", key),
                    "kind": spec.get("kind", "float"),
                    "unit": spec.get("unit", ""),
                    "aggs": list(spec.get("aggs", ["sum", "avg", "max"])),
                    "role": "measure",
                }
            )
            seen_measures.add(key)
        elif spec.get("role") == "dimension":
            distinct = _distinct(jobs, key)
            high = distinct > 60
            if high and key not in KEY_DIMENSIONS:
                continue
            dimensions.append(
                {
                    "key": key,
                    "label": spec.get("label", key),
                    "kind": spec.get("kind", "text"),
                    "distinct": distinct,
                    "high_cardinality": high,
                }
            )
            seen_dims.add(key)

    measures.insert(
        0,
        {
            "key": "jobs",
            "label": "Jobs",
            "kind": "int",
            "unit": " jobs",
            "aggs": ["count"],
            "role": "measure",
        },
    )
    dimensions.sort(key=lambda item: item["label"].lower())
    measures.sort(
        key=lambda item: (item["key"] != "jobs", item["label"].lower())
    )
    measure_by_key = {item["key"]: item for item in measures}

    panels = []
    for dim in dimensions:
        for measure in measures:
            agg = measure["aggs"][0]
            kind = (
                "bar" if dim["key"] in ("submit_day", "submit_hour") else "barh"
            )
            if measure["key"] == "jobs":
                label = f"Jobs by {dim['label']}"
            else:
                label = f"{measure['label']} by {dim['label']}"
            panels.append(
                {
                    "id": f"{dim['key']}__{measure['key']}",
                    "label": label,
                    "dimension": dim["key"],
                    "measure": measure["key"],
                    "agg": agg,
                    "kind": kind,
                    "measure_label": measure["label"],
                    "unit": measure.get("unit", ""),
                    "value_kind": measure["kind"],
                    "default": False,
                }
            )

    for field, (_edges, _labels) in HISTOGRAM_SPECS.items():
        measure = measure_by_key.get(field)
        if measure is None:
            continue
        panels.append(
            {
                "id": f"hist__{field}",
                "label": f"{measure['label']} distribution",
                "dimension": None,
                "measure": field,
                "agg": "count",
                "kind": "histogram",
                "measure_label": measure["label"],
                "unit": measure.get("unit", ""),
                "value_kind": measure["kind"],
                "default": False,
            }
        )

    existing = {panel["id"] for panel in panels}
    defaults = [pid for pid in DEFAULT_PANELS if pid in existing]
    for panel in panels:
        if panel["id"] in defaults:
            panel["default"] = True

    return {
        "dimensions": dimensions,
        "measures": measures,
        "panels": panels,
        "default": defaults,
        "values": {},
    }


def panel_payload(spec, points):
    measure_kind = spec.get("value_kind", "float")
    value_kind = measure_kind
    if spec.get("kind") == "histogram":
        value_kind = "int"
    return {
        "id": spec["id"],
        "label": spec["label"],
        "kind": spec["kind"],
        "dimension": spec.get("dimension"),
        "measure": spec.get("measure"),
        "measure_label": spec.get("measure_label", spec.get("measure")),
        "unit": spec.get("unit", ""),
        "value_kind": value_kind,
        "measure_kind": measure_kind,
        "points": points,
    }


def build_panel(jobs, spec):
    kind = spec.get("kind")
    measure = spec.get("measure")
    value_kind = spec.get("value_kind", "float")
    if kind == "histogram":
        edges, labels = HISTOGRAM_SPECS[measure]
        points = aggregateData.histogram(
            jobs, measure, edges, labels, kind=value_kind
        )
    elif kind == "bar":
        points = aggregateData.group_by(
            jobs,
            spec.get("dimension"),
            measure,
            agg=spec.get("agg", "sum"),
            kind=value_kind,
            limit=None,
            sort="key",
        )
    else:
        points = aggregateData.group_by(
            jobs,
            spec.get("dimension"),
            measure,
            agg=spec.get("agg", "sum"),
            kind=value_kind,
            limit=PANEL_LIMIT,
            sort="value",
        )
    return panel_payload(spec, points)


def build_inventory(jobs):
    inventory = panel_inventory(jobs)
    specs = {panel["id"]: panel for panel in inventory["panels"]}
    values = {}
    for panel_id in inventory["default"]:
        spec = specs.get(panel_id)
        if spec is not None:
            values[panel_id] = build_panel(jobs, spec)["points"]
    inventory["values"] = values
    return inventory


# ---------------------------------------------------------------------------- h5


def inventory_path(cache_dir):
    return os.path.join(cache_dir, INVENTORY_NAME)


def _records(frame):
    rows = []
    for record in frame.to_dict("records"):
        row = {}
        for key, value in record.items():
            if isinstance(value, float) and math.isnan(value):
                value = None
            elif hasattr(value, "item") and not isinstance(value, (str, bytes)):
                try:
                    value = value.item()
                except ValueError, AttributeError:
                    pass
            row[key] = value
        rows.append(row)
    return rows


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


def write_inventory(path, inventory, source_stamp):
    directory = os.path.dirname(os.path.abspath(path))
    parseData.ensure_private_dir(directory)
    dims_df = pd.DataFrame(
        [
            {
                "key": str(item.get("key") or ""),
                "label": str(item.get("label") or ""),
                "kind": str(item.get("kind") or ""),
                "distinct": int(item.get("distinct") or 0),
                "high_cardinality": bool(item.get("high_cardinality")),
            }
            for item in inventory.get("dimensions") or []
        ],
        columns=DIM_COLUMNS,
    )
    measures_df = pd.DataFrame(
        [
            {
                "key": str(item.get("key") or ""),
                "label": str(item.get("label") or ""),
                "kind": str(item.get("kind") or ""),
                "unit": str(item.get("unit") or ""),
                "aggs": json.dumps(list(item.get("aggs") or [])),
                "role": str(item.get("role") or ""),
            }
            for item in inventory.get("measures") or []
        ],
        columns=MEASURE_COLUMNS,
    )
    panels_df = pd.DataFrame(
        [
            {
                "id": str(item.get("id") or ""),
                "label": str(item.get("label") or ""),
                "dimension": str(item.get("dimension") or ""),
                "measure": str(item.get("measure") or ""),
                "agg": str(item.get("agg") or ""),
                "kind": str(item.get("kind") or ""),
                "measure_label": str(item.get("measure_label") or ""),
                "unit": str(item.get("unit") or ""),
                "value_kind": str(item.get("value_kind") or ""),
                "default": bool(item.get("default")),
            }
            for item in inventory.get("panels") or []
        ],
        columns=PANEL_COLUMNS,
    )
    value_rows = []
    for panel_id, points in (inventory.get("values") or {}).items():
        for label, value in points:
            value_rows.append(
                {
                    "panel_id": str(panel_id),
                    "label": "" if label is None else str(label),
                    "value": float("nan") if value is None else float(value),
                }
            )
    values_df = pd.DataFrame(value_rows, columns=VALUE_COLUMNS)
    if len(values_df):
        values_df["value"] = values_df["value"].astype(float)
    meta_df = pd.DataFrame(
        {
            "key": ["source_stamp", "built_at", "schema_version"],
            "value": [
                json.dumps(source_stamp),
                datetime.now().isoformat(timespec="seconds"),
                str(SCHEMA_VERSION),
            ],
        },
        columns=META_COLUMNS,
    )
    fd, tmp = tempfile.mkstemp(
        prefix=".panelInventory-", suffix=".tmp", dir=directory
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
                _put_table(store, "dimensions", dims_df)
                _put_table(store, "measures", measures_df)
                _put_table(store, "panels", panels_df)
                _put_table(store, "values", values_df)
                _put_table(store, "meta", meta_df)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_inventory(path):
    if not os.path.exists(path):
        return None
    try:
        with pd.HDFStore(path, mode="r") as store:
            keys = set(store.keys())
            dims_df = (
                store["dimensions"]
                if "/dimensions" in keys
                else pd.DataFrame(columns=DIM_COLUMNS)
            )
            measures_df = (
                store["measures"]
                if "/measures" in keys
                else pd.DataFrame(columns=MEASURE_COLUMNS)
            )
            panels_df = (
                store["panels"]
                if "/panels" in keys
                else pd.DataFrame(columns=PANEL_COLUMNS)
            )
            values_df = (
                store["values"]
                if "/values" in keys
                else pd.DataFrame(columns=VALUE_COLUMNS)
            )
            meta_df = (
                store["meta"]
                if "/meta" in keys
                else pd.DataFrame(columns=META_COLUMNS)
            )
    except OSError, ValueError, KeyError:
        return None

    measures = _records(measures_df)
    for measure in measures:
        aggs = measure.get("aggs")
        if isinstance(aggs, str):
            try:
                measure["aggs"] = json.loads(aggs)
            except ValueError:
                measure["aggs"] = [aggs] if aggs else []
    panels = _records(panels_df)
    for panel in panels:
        if panel.get("dimension") == "":
            panel["dimension"] = None
    values = {}
    for record in _records(values_df):
        panel_id = record.get("panel_id")
        if not panel_id:
            continue
        values.setdefault(panel_id, []).append(
            (record.get("label") or "", record.get("value"))
        )

    meta = {}
    for record in _records(meta_df):
        meta[str(record.get("key"))] = record.get("value")
    stamp = None
    raw_stamp = meta.get("source_stamp")
    if raw_stamp:
        try:
            stamp = json.loads(raw_stamp)
        except TypeError, ValueError:
            stamp = None

    return {
        "dimensions": _records(dims_df),
        "measures": measures,
        "panels": panels,
        "default": [panel["id"] for panel in panels if panel.get("default")],
        "values": values,
        "meta": {"source_stamp": stamp, "built_at": meta.get("built_at")},
    }


def refresh(cache_dir):
    data_path = parseData.data_path(cache_dir)
    if not os.path.exists(data_path):
        return None
    try:
        payload = parseData.read_payload(data_path)
    except OSError, ValueError:
        return None
    inventory = build_inventory(payload.get("jobs") or [])
    write_inventory(
        inventory_path(cache_dir), inventory, parseData.store_stamp(data_path)
    )
    return inventory


def load_or_build(cache_dir, jobs, filtered):
    if not filtered:
        path = inventory_path(cache_dir)
        stamp = parseData.store_stamp(parseData.data_path(cache_dir))
        cached = read_inventory(path)
        if (
            cached is not None
            and cached.get("meta", {}).get("source_stamp") == stamp
        ):
            return cached
        inventory = build_inventory(jobs)
        try:
            write_inventory(path, inventory, stamp)
        except OSError:
            pass
        return inventory
    return panel_inventory(jobs)
