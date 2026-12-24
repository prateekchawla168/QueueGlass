# Architecture

QueueGlass is a small pipeline split into phases, each owned by one module.
The collector drives phases 1, 2 and 5 on a loop; the dashboard runs phases
3, 4, 6 and 7 when it renders.

## Phases

| Phase | Module | Job |
| --- | --- | --- |
| 1 | `getSlurmData.py` | Query `sacct`/`squeue` over SSH, write `slurmRawData.h5`. |
| 2 | `parseData.py` | Normalise rows, merge with previous state, prune, write `slurmData.json`. |
| 3 | `aggregateData.py` | Group, histogram and summarise jobs (pure). |
| 4 | `filterData.py` | Build filter options and filter jobs (pure). |
| 5 | `createPanelInventory.py` | Classify fields, build panels, write `panelInventory.h5`. |
| 6 | `formatData.py` | Format numbers, durations, memory and times (pure). |
| 7 | `liveDashboard.py` | Render KPIs and charts with NiceGUI, authenticate requests. |

`main.py` only wires phase 1 and phase 7 together in one process.

## One collector cycle

`Collector.run_cycle` does the following:

1. Decide whether this is a **full** or **incremental** cycle. It is full on
   the first cycle, when no payload exists, when `--days` changed, or every
   `--full-every` cycles. Full queries `sacct -S now-<days>days -E now`;
   incremental queries since the previous `last_collect_at` minus 10 minutes
   (to catch late updates).
2. Discover the available `sacct` fields once per process with `sacct -e`
   (falling back to `FALLBACK_FIELDS`), and query the user's accounting rows
   plus, unless `--no-queue`, the live queue in one SSH command.
3. For jobs stored as active that have disappeared from `squeue`, re-query
   `sacct -j` in batches of 100 to get their final state.
4. Write the raw rows to `slurmRawData.h5`.
5. Apply the cycle to the payload: normalise jobs and steps; for a full cycle
   replace them, for an incremental cycle upsert new rows and re-attach step
   statistics; overlay active queue entries on matching jobs; add queue-only
   jobs; prune finished jobs older than the window; write `slurmData.json`.
6. Refresh `panelInventory.h5` from the new payload.

On a `RuntimeError` the collector records the error in `meta`, keeps the last
good jobs, and retries with exponential backoff (capped at 300 seconds).

## What the dashboard does

The dashboard loads `slurmData.json` when its file stamp changes (checked by a
one-second timer), caches the parsed payload in memory, and on each refresh:

1. computes the day slider range and default from job submit times;
2. builds filter options and filters the jobs;
3. summarises all, running and pending jobs into the KPI cards;
4. builds the ad-hoc "Jobs running" chart by job name;
5. loads or builds the panel inventory — using `panelInventory.h5` when no
   filter is active and the stamp matches, otherwise building in memory;
6. renders the selected panels.

The dashboard never contacts the cluster and never writes `slurmData.json`.

## Data model

Jobs are kept as a dictionary keyed by `JobID`, steps separately keyed by
their full id, and `squeue` entries as a list. The payload stores them as
sorted lists for the dashboard. See [Job fields](../reference/job-fields.md).
