# Job fields

A job record in `slurmData.json` is the original `sacct` row (or `squeue` row)
plus normalised and derived fields added by `parseData.normalise_job` and
friends. Unknown or empty values are `null` unless noted.

## Normalised job fields

| Field | Source | Meaning |
| --- | --- | --- |
| `JobID` | `JobID` | Stripped job id; rows containing `.` are steps, not jobs. |
| `state_base` | `State` | First token of `State`, trailing `+` stripped, uppercased; `UNKNOWN` if empty. |
| `exit_signal` | `ExitCode` | Second number of `ExitCode` (`code:signal`), or `null`. |
| `submit_at`, `start_at`, `end_at` | `Submit`, `Start`, `End` | ISO timestamps (seconds precision). |
| `elapsed_s` | `Elapsed` | Seconds. |
| `timelimit_s` | `Timelimit` | Seconds. |
| `wait_s` | `Submit`, `Start` | `start - submit` in seconds when both exist and `start >= submit`. |
| `runtime_s` | `Elapsed`, or `Start`/`End` | Elapsed seconds; falls back to `end - start`. |
| `req_cpus` | `ReqCPUS` | Integer. |
| `alloc_cpus` | `AllocCPUS`, else `NCPUS` | Integer. |
| `req_mem_mb` | `ReqMem` | MiB. |
| `n_nodes` | `NNodes` | Integer. |
| `gpus` | `AllocTRES`, else `ReqTRES` | Sum of `gres/gpu[:type]=N` entries; `null` if none. |
| `max_rss_mb` | `MaxRSS` | MiB. |
| `max_vmsize_mb` | `MaxVMSize` | MiB. |
| `ave_cpu_s` | `AveCPU` | Seconds. |
| `priority` | `Priority` | Float. |
| `step_count` | `steps` | Number of steps attached to the job, excluding `extern`. |
| `source` | — | `sacct` for accounting rows, `squeue` for queue-only jobs. |
| `core_hours` | `alloc_cpus` (or `req_cpus`) × `runtime_s` | Rounded to 4 decimals. |
| `gpu_hours` | `gpus` × `runtime_s` | Rounded to 4 decimals. |
| `live_state` | `squeue` | Set only when a queue entry overlays the job (see below). |

All original Slurm columns (for example `Partition`, `Account`, `User`,
`JobName`, `QOS`, `Cluster`, `ExitCode`, `Reason`, `WorkDir`, `SubmitLine`,
`NodeList`, `AllocTRES`, `ReqTRES`) are kept under their Slurm names.

### Queue-sourced jobs

A job seen in `squeue` but not in `sacct` gets `source: "squeue"` and has
`gpus`, `req_mem_mb`, `max_rss_mb`, `max_vmsize_mb` and `ave_cpu_s` set to
`null`. For non-`RUNNING` states `NodeList` is cleared.

### Queue overlay

For a job present in both `sacct` and `squeue`, if the queue state is active
(see `ACTIVE_STATES`), the queue entry overlays it: `state_base` and
`live_state` take the queue state; `elapsed_s` and `runtime_s` take the queue
elapsed; `start_at` is filled from the queue if missing; when `RUNNING`,
`NodeList`, `n_nodes` and `alloc_cpus` are updated; `core_hours` and
`gpu_hours` are recomputed.

## Step records

Rows whose `JobID` contains `.` become steps in the top-level `steps` list:

| Field | Meaning |
| --- | --- |
| `JobID` | Full id, e.g. `123.batch`. |
| `parent_job_id` | Part before the first `.`. |
| `step_id` | Part after the first `.`. |
| `state_base`, `elapsed_s`, `start_at`, `end_at` | As for jobs. |
| `n_cpus` | `AllocCPUS` or `NCPUS`. |
| `max_rss_mb`, `max_vmsize_mb`, `ave_cpu_s` | As for jobs. |

Steps are attached to their parent job: `step_count` is incremented for every
step except `extern`, and the job's `max_rss_mb` / `max_vmsize_mb` are the
maximum of the job's own value and its steps' values.

## States

`ACTIVE_STATES`: `RUNNING`, `PENDING`, `COMPLETING`, `CONFIGURING`,
`SUSPENDED`, `STAGE_OUT`, `RESIZING`, `REQUEUED`, `REQUEUE_HOLD`,
`REQUEUE_FED`, `SIGNALING`, `STOPPED`, `SPECIAL_EXIT`, `RESV_DEL_HOLD`.

`FAILED_STATES`: `FAILED`, `TIMEOUT`, `OUT_OF_MEMORY`, `NODE_FAIL`,
`BOOT_FAIL`, `DEADLINE`, `REVOKED`.

Active jobs are never pruned from the payload. Non-active jobs are dropped
when their `end_at` (else `submit_at`) is before `window_start`.

## Parsing rules

- **Durations** (`Elapsed`, `TimeLimit`, `AveCPU`): `MM:SS`, `HH:MM:SS` or
  `[D-]HH:MM:SS`. `UNLIMITED`, `INVALID`, `Unknown`, `None`, `N/A` → `null`.
- **Memory** (`ReqMem`, `MaxRSS`, `MaxVMSize`): number plus optional
  `K`/`M`/`G`/`T`, with a trailing `n`/`c`/`p` stripped. Converted to MiB.
- **Timestamps** (`Submit`, `Start`, `End`): ISO strings; `Unknown`, `None`,
  `N/A` → `null`.
- **GPUs**: sum of `gres/gpu=(\d+)` matches in `AllocTRES` or `ReqTRES`.
- **`submit_day` / `submit_hour`**: not stored on the record; computed during
  aggregation from `submit_at` (`YYYY-MM-DD` and `YYYY-MM-DD HH`), or
  `(unknown)` when missing.

## Summary fields

`aggregateData.summary(jobs)` returns: `total`, `running`, `pending`,
`completed`, `failed`, `cancelled`, `core_hours`, `gpu_hours`, `avg_wait_s`,
`avg_runtime_s`, `success_rate` (`completed / (completed + failed + cancelled)`,
or `null`).
