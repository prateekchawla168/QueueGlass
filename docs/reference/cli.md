# CLI reference

QueueGlass installs three console scripts (see `pyproject.toml`):

| Command | Module | Purpose |
| --- | --- | --- |
| `queueglass` | `queueglass.main:main` | Start the collector thread and the dashboard in one process. |
| `queueglass-collector` | `queueglass.getSlurmData:main` | Run the SSH collector loop (or a single cycle, or a replay). |
| `queueglass-dashboard` | `queueglass.liveDashboard:main` | Serve the NiceGUI dashboard from an existing cache. |

All three accept `--cache-dir` (default `cached`), the directory holding the
cached files described in [Cache files](cache-files.md). The directory is
created with mode `0700` and its ownership/mode are verified before writes.

## `queueglass`

Starts the collector in a daemon thread and the dashboard in the main thread.
On Ctrl-C the collector stop event is set and the thread is joined (up to 5
seconds); the temporary SSH control directory is removed at process exit.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--target` | required | SSH target, e.g. `user@cluster-hostname`. |
| `--cache-dir` | `cached` | Directory for the on-disk caches. |
| `--interval` | `30` | Seconds between collector queries; clamped to 10–3600. |
| `--days` | `3650` | Accounting window queried with `sacct -S now-<days>days`; minimum 1. |
| `--full-every` | `60` | Every Nth cycle performs a full-window reconcile; minimum 1. |
| `--timeout` | `600` | SSH command timeout in seconds. |
| `--port` | `8080` | Dashboard port. |
| `--address` | `127.0.0.1` | Dashboard bind address. |
| `--ssh-login` | off | Authenticate interactively first and keep a `ControlMaster` open for the collector. |

If `--ssh-login` fails, an error is printed to stderr and the process exits
with code 1.

## `queueglass-collector`

Runs the collector loop until interrupted. If the loop hits a `RuntimeError`
(SSH failure, remote command failure, timeout), it records the failure in
`slurmData.json` and retries with exponential backoff: the delay is
`interval * 2^(min(failures - 1, 4))`, capped at 300 seconds.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--target` | required (unless `--replay`) | SSH target, e.g. `user@cluster-hostname`. |
| `--cache-dir` | `cached` | Directory for the on-disk caches. |
| `--interval` | `30` | Seconds between queries; clamped to 10–3600. |
| `--days` | `3650` | Accounting window in days; minimum 1. |
| `--full-every` | `60` | Full reconcile every Nth cycle; minimum 1. |
| `--timeout` | `600` | SSH command timeout in seconds. |
| `--ssh-login` | off | Authenticate interactively first and keep a `ControlMaster` open. |
| `--no-queue` | off | Skip `squeue`; collect `sacct` only. |
| `--once` | off | Run one cycle and exit, printing the number of jobs written. |
| `--replay` | off | Re-run parse and inventory from `slurmRawData.h5` without SSH. |

`--replay` does not require `--target`. Without `--replay`, a missing
`--target` is a usage error.

## `queueglass-dashboard`

Serves the dashboard against an existing cache directory. It does not contact
the cluster.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--cache-dir` | `cached` | Directory containing `slurmData.json` and friends. |
| `--address` | `127.0.0.1` | Bind address. |
| `--port` | `8080` | Port. |

On startup the process prints a one-time login URL containing the auth token
when stdout is a terminal, and the bare URL otherwise. See
[HTTP authentication](http-auth.md).

## Environment

- `ssh` must be on `PATH` for the collector.
- The remote command uses `"$USER"` on the Slurm login host, so `sacct` and
  `squeue` are queried for the SSH login user.
- `sacct` and `squeue` must be on the remote `PATH` for non-interactive shells.
- No QueueGlass-specific environment variables are read.
