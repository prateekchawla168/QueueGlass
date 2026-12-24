# QueueGlass

A live analytics dashboard for a user's Slurm jobs: a background collector pulls
accounting data (`sacct`) and the live queue (`squeue`) over SSH, and a NiceGUI web app renders KPIs and configurable charts from it.

## Requirements

- Linux (tested with Python 3.14)
- SSH login to a Slurm login host: the collector runs `ssh` with
  `BatchMode=yes`, so no password/TOTP prompt is possible while it is running.
  Either load a passphrase-protected key into `ssh-agent` (`ssh-add ~/.ssh/<key>`)
  or pass `--ssh-login` to authenticate interactively once; that opens a
  `ControlMaster` which subsequent collector queries reuse
- `sacct` and `squeue` on the remote `PATH` for non-interactive shells

## Install

### Pixi (recommended)

```bash
pixi install
```

### uv

```bash
uv venv
uv pip install -e .
```

## Run

### Pixi (recommended)

```bash
pixi run queueglass --target user@cluster-hostname
```

### uv

```bash
uv run queueglass --target user@cluster-hostname
```

This starts the collector thread and the dashboard; the terminal prints the
URL with a per-session auth token (e.g.
`http://127.0.0.1:8080/?token=...`).  Press Ctrl-C to stop both and clean up
the temporary SSH control directory.

Options:

| flag           | default     | meaning                                                                                              |
| -------------- | ----------- | ---------------------------------------------------------------------------------------------------- |
| `--target`     | (required)  | SSH target, e.g. `user@cluster-hostname`                                                             |
| `--cache-dir`  | `cached`    | directory for the on-disk caches                                                                     |
| `--interval`   | `30`        | seconds between collector queries (min 10, max 3600)                                                 |
| `--days`       | `3650`      | accounting window queried with `sacct -S now-<days>days`                                             |
| `--full-every` | `60`        | every Nth cycle does a full-window reconcile                                                         |
| `--timeout`    | `600`       | ssh command timeout in seconds                                                                       |
| `--port`       | `8080`      | dashboard port                                                                                       |
| `--address`    | `127.0.0.1` | dashboard bind address                                                                               |
| `--ssh-login`  | off         | authenticate interactively (passphrase/TOTP) first and keep a `ControlMaster` open for the collector |

The collector and the dashboard can also run as separate processes:

```bash
# collector loop only
pixi run queueglass-collector --target user@cluster-hostname --cache-dir cached

# dashboard only (against an existing cache)
pixi run queueglass-dashboard --cache-dir cached --port 8080
```

Collector extras: `--once` runs a single cycle and exits; `--replay` re-runs
parse and inventory on the last raw backup without touching SSH; `--no-queue`
skips `squeue`; `--ssh-login` authenticates interactively first.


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

### uv

```bash
uv pip install black
```

And then, to format, run:

```bash
uv run black src
uv run black --check --diff src
```
