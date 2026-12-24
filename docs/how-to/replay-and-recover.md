# Replay and recover a cache

The collector keeps the raw `sacct` and `squeue` rows of its last cycle in
`slurmRawData.h5`, so parsing can be re-run without contacting the cluster.

## Re-run parse and inventory from the raw backup

```bash
pixi run queueglass-collector --replay --cache-dir cached
```

`--replay` reads `cached/slurmRawData.h5`, applies the same cycle logic that
produced the backup (full or incremental, taken from the backup's `mode`), and
rewrites `cached/slurmData.json` and `cached/panelInventory.h5`. It prints how
many rows were replayed. No `--target` is needed and SSH is not used.

Use it after changing parsing or panel classification code, or to rebuild a
deleted `slurmData.json` from the raw backup.

If the raw backup does not exist, the command exits with
`error: no raw backup at <path>`.

## Start over from an empty cache

Stop the collector and dashboard, then remove the cache directory contents:

```bash
rm -rf cached
```

The next collector start performs a full cycle and recreates all files. Do not
delete the directory while the collector is writing to it.

## Diagnose a stale or failing dashboard

The dashboard sidebar shows:

- `Last collected: <time>`;
- `Stale: <n> s old (interval <interval> s)` when the snapshot is older than
  twice the configured interval;
- `Error: <message>` when the last collection failed.

When a cycle fails, the collector keeps the last good payload and only updates
`meta.last_collect_ok`, `last_error` and `last_attempt_at`. It retries with
backoff. Check the collector's stderr for the underlying SSH error, and see
[Authenticate over SSH](authenticate-ssh.md).

If `slurmData.json` is corrupt or unreadable, the collector starts from a fresh
payload on its next cycle, and the dashboard waits for a readable file.

## Inspect the cache manually

The files are ordinary HDF5 and JSON. `cached/slurmRawData.h5` has tables
`sacct`, `squeue` and `meta`; `cached/slurmData.json` has `jobs`, `steps`,
`queue` and `meta`. See [Cache files](../reference/cache-files.md).
