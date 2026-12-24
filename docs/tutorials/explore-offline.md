# Tutorial 2: Explore the dashboard offline

You can browse a dashboard without any cluster access, using a cache directory
that already contains collected data.

## 1. Get a cache

If you have run the collector before, you already have one (by default in
`cached/`). If not, produce one from a single collector cycle on a machine that
can reach your cluster:

```bash
pixi run queueglass-collector --target user@cluster-hostname --once
```

This writes `cached/slurmRawData.h5`, `cached/slurmData.json` and
`cached/panelInventory.h5`. The `cached/` directory is not checked into the
repository, so every user needs their own copy.

## 2. Start only the dashboard

```bash
pixi run queueglass-dashboard --cache-dir cached
```

The terminal prints the login URL with a token. Open it in your browser.

## 3. Try the controls

- Drag **Show last N days** and watch the KPI row and panels change.
- In the sidebar, pick one or more **Panels** to add or remove charts.
- Under **Filters**, select a partition or state; the caption above the panels
  shows how many jobs are shown out of the total.
- Switch the **Jobs running** measure between Jobs, Core-hours, Runtime, Peak
  RSS and CPUs.
- Under **Formatting → Advanced controls**, change memory units, decimal
  digits and duration style.

## 4. Stop

Press Ctrl-C. Nothing was written to the cluster; only the dashboard read your
cache.

## Next steps

- Learn how the cache is organised: [Cache files](../reference/cache-files.md).
- Use the dashboard against a live collector:
  [Run collector and dashboard separately](../how-to/run-separate-processes.md).
