# Tutorial 1: Getting started

In this tutorial you will install QueueGlass, connect it to a Slurm cluster,
and read your first dashboard. You need:

- Linux with Python 3.14 (the pixi environment provides it).
- SSH access to a Slurm login host where `sacct` and `squeue` are on the
  non-interactive `PATH`.
- Either an SSH key loaded into `ssh-agent`, or the ability to answer a
  passphrase/TOTP prompt once.

## 1. Install

With [pixi](https://pixi.sh) (recommended):

```bash
pixi install
```

Or with `uv`:

```bash
uv venv
uv pip install -e .
```

## 2. Check SSH access

The collector runs `ssh -o BatchMode=yes`, so it cannot prompt for a password
or TOTP while it runs. First try a batch-mode login:

```bash
ssh -o BatchMode=yes user@cluster-hostname true
```

If that succeeds, you are ready. If it fails with `Permission denied`, either
load your key into the agent (`ssh-add ~/.ssh/<key>`) or plan to pass
`--ssh-login` in the next step.

## 3. Start QueueGlass

With pixi:

```bash
pixi run queueglass --target user@cluster-hostname
```

With uv:

```bash
uv run queueglass --target user@cluster-hostname
```

If your SSH login needs an interactive passphrase or TOTP, add `--ssh-login`:

```bash
pixi run queueglass --target user@cluster-hostname --ssh-login
```

That opens a `ControlMaster` interactively once; the collector reuses it for
its queries.

The terminal prints a URL with a per-session token, for example:

```
dashboard: http://127.0.0.1:8080/?token=...
```

Open it in your browser. The token link works once; the dashboard then keeps
you signed in with a session cookie for that browser session.

## 4. Read the dashboard

The first collection runs immediately and writes into the `cached` directory.
After a few seconds the page shows:

- **Left sidebar** — collector status (last collection time, a warning if the
  data is stale or the last cycle failed), the query interval, filters
  (partitions, states, accounts, job name, failed only), theme and formatting
  controls, and the panel picker.
- **Jobs** row — totals for jobs, completed, failed, core-hours, average wait
  and average runtime.
- **Running / Pending** row — live counts from the queue, running core-hours,
  average runtime of running jobs and average wait of pending jobs.
- **Show last N days** slider — defaults to the last 31 jobs' worth of days.
- **Jobs past** — the default panels: jobs by state and partition, core-hours
  by partition, peak RSS by partition, jobs per day, core-hours by job name,
  and runtime/wait/memory distributions.
- **Jobs running** — a horizontal bar chart of running jobs grouped by job
  name; pick the measure with the buttons above it.

## 5. Stop

Press Ctrl-C in the terminal. QueueGlass stops the collector thread, closes
the dashboard, and removes its temporary SSH control directory.

## Next steps

- Connect without a loaded key or with TOTP:
  [Authenticate over SSH](../how-to/authenticate-ssh.md).
- Run the collector and dashboard as separate processes:
  [Run collector and dashboard separately](../how-to/run-separate-processes.md).
- Change how often data is collected:
  [Tune collection](../how-to/tune-collection.md).
- Look up any flag: [CLI reference](../reference/cli.md).
