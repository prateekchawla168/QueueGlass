# QueueGlass

A live analytics dashboard for a user's Slurm jobs: a background collector pulls
accounting data (`sacct`) and the live queue (`squeue`) over SSH, parses it into
a JSON checkpoint, and a NiceGUI web app renders KPIs and configurable bar
charts from it.

## Requirements

- Linux (tested with Python 3.14)
- SSH key-based login to a Slurm login host (`ssh` runs with `BatchMode=yes`,
  so no password/TOTP prompt; an authenticated `ControlMaster` is reused if one
  is present)
- `sacct` and `squeue` on the remote `PATH` for non-interactive shells

## Install

```bash
pixi install
```

## Run

```bash
pixi run queueglass --target user@cluster-hostname
```

This starts the collector thread and the dashboard on
<http://127.0.0.1:8080>. Press Ctrl-C to stop both.

Options:

| flag | default | meaning |
|---|---|---|
| `--target` | (required) | SSH target, e.g. `user@cluster-hostname` |
| `--cache-dir` | `cached` | directory for the on-disk caches |
| `--interval` | `30` | seconds between collector queries (min 10, max 3600) |
| `--days` | `365` | accounting window queried with `sacct -S now-<days>days` |
| `--full-every` | `60` | every Nth cycle does a full-window reconcile |
| `--timeout` | `600` | ssh command timeout in seconds |
| `--port` | `8080` | dashboard port |
| `--address` | `127.0.0.1` | dashboard bind address |

The collector and the dashboard can also run as separate processes:

```bash
# collector loop only
pixi run queueglass-collector --target user@cluster-hostname --cache-dir cached

# dashboard only (against an existing cache)
pixi run queueglass-dashboard --cache-dir cached --port 8080
```

Collector extras: `--once` runs a single cycle and exits; `--replay` re-runs
parse and inventory on the last raw backup without touching SSH; `--no-queue`
skips `squeue`.

## Dashboard

- **Collector** status (last collection time, staleness, error banner) and a
  query-interval control that writes to the collector's control file; changes
  take effect within a second.
- **Filters**: partitions, states, accounts, job-name substring, failed only,
  plus a `Show last N days` slider (active jobs are always kept).
- **Formatting**: theme (`Auto` follows the system preference, or `Light` /
  `Dark`); under *Advanced controls*: memory unit (`GiB`/`MiB`), decimals, and
  duration style (`compact` / `clock` / `seconds`).
- **Panels**: a dropdown of panels built from the fields present in the data
  (dimension x measure combinations plus histograms of runtime, queue wait and
  peak RSS). Selecting a panel renders an ECharts bar chart; memory bins and
  axes follow the chosen memory unit.
- The UI reloads automatically when the cache file changes.

## Development

Files are formatted with the Black formatter. To install or refresh it explicitly:

```bash
pixi install -e default      # default env = base + dev feature (includes black)
pixi add --feature dev black # add/update the black dev dependency
```

And then, to format, run:

```bash
pixi run format        # black src
pixi run format-check  # black --check --diff src
```
