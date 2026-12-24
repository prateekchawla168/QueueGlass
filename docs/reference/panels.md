# Panels

The dashboard builds a panel inventory from the job records. Each panel pairs
a dimension with a measure, or shows a histogram of one field.

## Dimensions and measures

Field classification (`createPanelInventory._classify`):

1. Keys listed in `FIELD_SPECS` use that explicit label, kind and role.
2. Otherwise, if every sampled value is numeric → a `float` measure.
3. If every sampled value parses as a duration → a `duration` measure.
4. If every sampled value looks like a memory size → a `memory` measure.
5. Keys in `TEXT_FIELDS` are hidden.
6. Otherwise the key is a `text` dimension.

Keys in `HIDDEN_FIELDS` are skipped entirely. A dimension with more than 60
distinct values is dropped unless it is in `KEY_DIMENSIONS`
(`state_base`, `Partition`, `Account`, `QOS`, `User`, `JobName`, `ExitCode`,
`submit_day`, `n_nodes`, `gpus`, `Cluster`, `Reason`); kept high-cardinality
dimensions are flagged `high_cardinality`.

`submit_day` and `submit_hour` are always present as dimensions.

The synthetic `jobs` measure counts jobs; its only aggregation is `count`.
Other measures carry their own list of aggregations (`sum`, `avg`, `max`, and
sometimes `min`). `FIELD_SPECS` defines the built-in measures and dimensions:

- Dimensions: `state_base`, `Partition`, `Account`, `QOS`, `User`, `JobName`,
  `Cluster`, `ExitCode`, `DerivedExitCode`, `Reason`, `submit_day`,
  `submit_hour`, `n_nodes`, `gpus`.
- Measures: `jobs`, `core_hours`, `gpu_hours`, `runtime_s`, `wait_s`,
  `elapsed_s`, `timelimit_s`, `max_rss_mb`, `max_vmsize_mb`, `req_mem_mb`,
  `req_cpus`, `alloc_cpus`, `ave_cpu_s`, `priority`, `step_count`.

## Panel ids and kinds

| Id | Kind | Built from |
| --- | --- | --- |
| `<dimension>__<measure>` | `bar` for `submit_day`/`submit_hour`, `barh` otherwise | `group_by(dimension, measure, agg, limit=15, sort="value")` for `barh`; `limit=None, sort="key"` for `bar`. |
| `hist__<field>` | `histogram` | `HISTOGRAM_SPECS[field]` bucket edges and labels. |
| `running__<measure>` | `barh` | Built on the fly for the "Jobs running" chart, not stored in the inventory. |

`PANEL_LIMIT` is 15: horizontal bar panels show at most the top 15 categories
by value. Histograms exist for `runtime_s`, `wait_s` and `max_rss_mb`.

Panel specs have keys `id`, `label`, `dimension`, `measure`, `agg`, `kind`,
`measure_label`, `unit`, `value_kind`, `default`. `panel_payload` adds
`measure_kind` and `points` (a list of `[label, value]` pairs).

## Default panels

`DEFAULT_PANELS`:

- `state_base__jobs`
- `Partition__jobs`
- `Partition__core_hours`
- `Partition__max_rss_mb`
- `submit_day__jobs`
- `JobName__core_hours`
- `hist__runtime_s`
- `hist__wait_s`
- `hist__max_rss_mb`

A default panel is only included if its id exists in the generated inventory
(for example a histogram disappears if the measure was not detected).

## Running chart measures

The "Jobs running" chart can show one of these measures, grouped by `JobName`
(top 15 by value):

| Label | Measure | Kind | Aggregation |
| --- | --- | --- | --- |
| Jobs | `jobs` | int | count |
| Core-hours | `core_hours` | float | sum |
| Runtime | `runtime_s` | duration | sum |
| Peak RSS | `max_rss_mb` | memory | max |
| CPUs | `alloc_cpus` | int | sum |

## Default time view

The dashboard's day slider defaults to the number of days spanning the newest
31 jobs (`DEFAULT_VIEW_JOBS = 31`), capped by the collector window. Dragging it
to the maximum disables the day filter.
