# Run collector and dashboard separately

The collector and the dashboard only share a cache directory, so they can run
as independent processes, on different schedules, or even on the same machine
under different supervisors.

## Start the collector

```bash
pixi run queueglass-collector --target user@cluster-hostname --cache-dir cached
```

It loops forever, writing `slurmRawData.h5`, `slurmData.json` and
`panelInventory.h5` every cycle.

## Start the dashboard

In a second terminal:

```bash
pixi run queueglass-dashboard --cache-dir cached --port 8080
```

Open the printed login URL. If the collector has not written anything yet, the
page shows `Waiting for the collector to write ...` and fills in as soon as the
first cycle finishes.

Both commands must use the same `--cache-dir`.

## Stop them

Press Ctrl-C in each terminal. Stopping one does not affect the other: the
dashboard keeps showing the last snapshot, and the collector keeps collecting
whether or not the dashboard is running.

## When to split them

- Keep the collector running under a service manager while you open the
  dashboard only when needed.
- Run the dashboard on a laptop against a cache synced from a cluster login
  node.
- Restart the dashboard without losing collection, or restart the collector
  without interrupting a browser session.

See [Architecture](../explanation/architecture.md) for how the processes
coordinate through the cache.
