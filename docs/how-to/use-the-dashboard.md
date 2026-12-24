# Use the dashboard

The dashboard is a single page that refreshes itself every second when the
collector writes a new snapshot.

## Status and collection interval

The top of the left sidebar shows the collector status:

- **Last collected** — time of the last successful query.
- **Stale** — shown when the snapshot is older than twice the interval.
- **Error** — shown when the last cycle failed.

Below it, **Query interval (s)** changes the collector interval live (10–3600
seconds). The value is stored in `queryControl.json`.

## Filter jobs

The **Filters** section narrows the jobs used for KPIs and panels:

- **Partitions**, **States**, **Accounts** — multi-select lists built from the
  jobs currently in the cache.
- **Job name contains** — case-insensitive substring match.
- **Failed jobs only** — keeps states in `FAILED`, `TIMEOUT`, `OUT_OF_MEMORY`,
  `NODE_FAIL`, `BOOT_FAIL`, `DEADLINE`, `REVOKED`.

The caption above the panels shows `N of M jobs shown`. Active jobs are always
kept by the day filter; finished jobs are filtered by submit time.

## Change the time range

The **Show last N days** slider above the KPI row sets the visible window. It
defaults to the span of the newest 31 jobs and is capped by the collector's
`--days` window. Dragging it to the maximum removes the day filter.

## Choose panels

**Panels** in the sidebar lists every panel in the inventory (for example
"Jobs by Partition", "Core-hours by Job name", "Runtime distribution"). The
default selection is applied on first load. Each chart shows at most the top
15 categories.

When a filter is active, the dashboard rebuilds the inventory for the filtered
jobs instead of using the cached `panelInventory.h5`.

## Read the running chart

The **Jobs running** chart shows currently running jobs grouped by job name.
Use the buttons above it to switch the measure: Jobs, Core-hours, Runtime,
Peak RSS or CPUs.

## Formatting

- **Theme** — Light, System or Dark.
- **Advanced controls** — memory unit (GiB/MiB), decimal digits (0–3) and
  duration style (compact, clock, seconds).

## Keyboard-free operation

The page requires no configuration files; all controls are in the sidebar and
reset when the dashboard restarts, except the query interval, which persists in
`queryControl.json`.

See [Panels reference](../reference/panels.md) for the panel list and
[Job fields](../reference/job-fields.md) for what each measure means.
