# Cache files

Everything the collector and dashboard share lives in the directory given by
`--cache-dir` (default `cached`). The directory is created with mode `0700`,
and every write re-checks that it is owned by the current user and still mode
`0700` (`parseData.ensure_private_dir`).

Writes are atomic: data is written to a temporary file in the same directory
and moved into place with `os.replace`. The dashboard polls file stamps, so it
never reads a half-written file.

| File | Written by | Read by | Purpose |
| --- | --- | --- | --- |
| `slurmRawData.h5` | collector, every cycle | `--replay`, tests/debugging | Raw `sacct` and `squeue` rows from the last cycle. |
| `slurmData.json` | collector, every cycle | dashboard | Normalised job snapshot rendered by the dashboard. |
| `panelInventory.h5` | collector after each cycle; dashboard on cache miss | dashboard | Cached panel inventory and default-panel values. |
| `queryControl.json` | dashboard sidebar | collector | Live query interval override. |

## `slurmRawData.h5`

A native PyTables HDF5 file (not a pandas HDFStore; legacy pandas group nodes
are rejected with `ValueError`). Tables:

| Table | Columns |
| --- | --- |
| `/sacct` | Whatever fields `sacct` was asked for (`sacct -e`, falling back to `FALLBACK_FIELDS`). |
| `/squeue` | `JobID`, `JobName`, `User`, `Account`, `Partition`, `QOS`, `State`, `Elapsed`, `TimeLimit`, `Nodes`, `NodeList`, `CPUs`, `Submit`, `Start`, `Priority`, `WorkDir`, `Reason`. |
| `/meta` | `key`, `value` (JSON-encoded). |

`/meta` keys written by the collector: `target`, `since`, `until`, `fetched_at`,
`mode` (`full` or `incremental`), `fields`, `days`, `window_start`,
`sacct_rows`, `squeue_rows`, `schema_version` (currently `1`).

## `slurmData.json`

Compact JSON with these top-level keys:

| Key | Meaning |
| --- | --- |
| `generated_at` | ISO timestamp when the payload was built. |
| `target` | SSH target. |
| `since`, `until` | The `sacct` window strings used for the last query. |
| `meta` | Collector metadata (below). |
| `jobs` | Normalised jobs, sorted by `submit_at` then `JobID`. |
| `steps` | Normalised job steps, sorted by `JobID`. |
| `queue` | Normalised `squeue` rows from the last cycle. |

`meta` keys:

| Key | Meaning |
| --- | --- |
| `last_collect_at` | Start time of the last successful query. |
| `last_attempt_at` | Start time of the last attempt (success or failure). |
| `last_collect_ok` | `false` after a failed cycle. |
| `last_error` | Error text when `last_collect_ok` is `false`. |
| `cycle` | Number of completed cycles. |
| `interval` | Effective query interval in seconds. `0` after a replay. |
| `days` | Accounting window in days. |
| `full_every` | Full-reconcile cadence (not set by replay). |
| `window_start` | Start of the retained window, ISO timestamp. |

See [Job fields](job-fields.md) for the record schema.

## `panelInventory.h5`

Native HDF5 tables:

| Table | Columns |
| --- | --- |
| `/dimensions` | `key`, `label`, `kind`, `distinct`, `high_cardinality`. |
| `/measures` | `key`, `label`, `kind`, `unit`, `aggs` (JSON list), `role`. |
| `/panels` | `id`, `label`, `dimension`, `measure`, `agg`, `kind`, `measure_label`, `unit`, `value_kind`, `default`. |
| `/values` | `panel_id`, `label`, `value` — points for the default panels. |
| `/meta` | `key`, `value`: `source_stamp` (JSON), `built_at`, `schema_version` (`SCHEMA_VERSION`, currently `1`). |

`source_stamp` is the `(mtime, size)` stamp of `slurmData.json` when the
inventory was built. The dashboard reuses the cached inventory only if the
stamp still matches and no filter is active.

## `queryControl.json`

`{"interval": <seconds>}`, clamped to 10–3600. Written when the user changes
"Query interval (s)" in the dashboard sidebar. The collector reads it at the
end of each cycle and on every second of its sleep loop, so a change takes
effect without restarting anything.
