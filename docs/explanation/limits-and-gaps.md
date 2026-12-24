# Limits and gaps

Assumptions and constraints worth knowing before relying on QueueGlass.

## Scope

- **One user per collector.** Queries use the remote `"$USER"`, so it collects
  the SSH login user's jobs only.
- **One cluster per cache.** A cache directory holds the data of one
  `--target`. Use separate `--cache-dir` values for multiple clusters.
- **Local dashboard, single operator.** The token model assumes a single
  trusted operator; there is no multi-user access control.

## Data

- **Last cycle only in the raw backup.** `slurmRawData.h5` is overwritten each
  cycle; replay reproduces the most recent cycle, not the full history.
- **Retention equals the query window.** Non-active jobs older than `--days`
  are pruned. Default `--days` is 3650, so a large first query can be slow.
- **Queue data is live-only.** `squeue` has no history; queue-only jobs exist
  in the payload only while they are in the queue.
- **GPU information is partial.** GPUs are parsed from `AllocTRES`/`ReqTRES`;
  queue-sourced jobs have no GPU, memory or step data.
- **Fields depend on Slurm.** The collector uses whatever `sacct -e` reports,
  falling back to a fixed list; fields unavailable on a cluster are simply
  absent.