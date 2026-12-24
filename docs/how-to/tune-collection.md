# Tune collection

All collector tuning is available as CLI flags and, for the interval, from the
dashboard sidebar.

## Change the query interval

- From the dashboard: edit **Query interval (s)** in the left sidebar. The
  value is written to `cached/queryControl.json` and the running collector
  picks it up without a restart.
- From the CLI: `--interval <seconds>` (default 30). Values are clamped to
  10–3600.

If the collector is failing, the retry delay doubles each time up to
`min(interval * 2^4, 300)` seconds, and resets to the interval after a
successful cycle.

## Change the accounting window

`--days <N>` (default 3650) sets the `sacct -S now-<N>days` window and the
retention window: non-active jobs older than the window are dropped from the
payload. Minimum 1.

Changing `--days` triggers a full reconcile on the next cycle.

## Control full reconciles

Every cycle is either incremental (query since the last collection minus 10
minutes) or full (query the whole `--days` window and replace all stored jobs).
A cycle is full when it is the first cycle, when the stored payload is
missing, when `days` changed, or every `--full-every` cycles (default 60).

Use a smaller `--full-every` if you want corrections from Slurm to show up
sooner, at the cost of larger SSH transfers.

## Run one cycle and exit

```bash
pixi run queueglass-collector --target user@cluster-hostname --once
```

Useful for a cron job or to prepare a cache for the dashboard.

## Skip the live queue

```bash
pixi run queueglass-collector --target user@cluster-hostname --no-queue
```

This skips `squeue`. The dashboard then shows accounting data only: no
running/pending overlay and no queue-only jobs.

## Raise the SSH timeout

`--timeout <seconds>` (default 600) bounds each remote `sacct`/`squeue`
command. Increase it for clusters with slow accounting databases.

## Flags on the combined command

`queueglass` accepts `--interval`, `--days`, `--full-every` and `--timeout`
too. `--once`, `--replay` and `--no-queue` exist only on
`queueglass-collector`.

See [CLI reference](../reference/cli.md) for defaults and clamps.
