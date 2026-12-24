# Caching strategy

The cache directory holds three data files plus a control file. Each exists
for a different reader and lifetime.

## `slurmRawData.h5`: the raw backup

The collector writes every row it received from `sacct` and `squeue`, with the
query window and mode in a `meta` table. It exists so that parsing can be
re-run without SSH (`--replay`), and so that a parsing bug can be fixed and
re-applied to the same data. It is overwritten each cycle, not appended.

Native PyTables tables are used rather than a pandas HDFStore so that the file
can be inspected with ordinary HDF5 tools and so that string widths are stored
explicitly. The reader rejects legacy pandas group nodes with a clear error.

## `slurmData.json`: the dashboard snapshot

The payload is a single compact JSON document, replaced atomically each cycle.
It stores normalised jobs, steps, queue entries and collector metadata. The
dashboard polls its `(mtime, size)` stamp once per second and re-reads only
when it changes.

A single-file snapshot means the dashboard always renders a consistent set of
jobs and metadata; there is no partial-update state to handle. Incremental
cycles merge into the previous payload in memory before the file is replaced.

## `panelInventory.h5`: derived data

Building the full inventory means classifying every field and computing
points for every default panel. The collector does that after each cycle and
stores the result keyed by the source stamp of `slurmData.json`. The dashboard
reuses it only when the stamp still matches and no filter is active; with a
filter, it rebuilds the inventory for the filtered jobs in memory without
writing the file.

## `queryControl.json`: a side channel

The dashboard cannot reach into the collector process, so a live interval
change is passed through this file. The collector reads it on every second of
its sleep loop and at the end of each cycle.

## Consistency and failure handling

- All writes go to a temporary file in the same directory followed by
  `os.replace`, so a reader sees either the old file or the new one.
- The cache directory is forced to mode `0700` and verified to be owned by the
  current user before each write; this prevents another local user from
  planting or reading cached cluster data.
- The dashboard treats unreadable or corrupt JSON/HDF5 as "no data" and keeps
  polling; the collector starts from a fresh payload if it cannot read the
  existing one.
- A failed collection does not clear the last good snapshot; it only flips
  `meta.last_collect_ok` and records the error, which the dashboard surfaces.
