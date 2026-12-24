# QueueGlass

A live analytics dashboard for a user's Slurm jobs. A background collector pulls accounting data (`sacct`) and the live queue (`squeue`) over SSH into a local cache, and a NiceGUI web app renders KPIs and configurable charts from it.

## What is in this repository

QueueGlass is a small Python package with three entry points and a seven-phase pipeline:

- **Collector** — `queueglass-collector` (or the collector thread started by   `queueglass`) runs `sacct` and `squeue` over SSH for the login user, keeps a raw HDF5 backup of the last cycle, normalises the rows into a JSON snapshot, and refreshes a cached panel inventory.
- **Dashboard** — `queueglass-dashboard` (or `queueglass`) serves a single-page NiceGUI app that reads the cached snapshot and shows KPI cards, filterable panels and a live "jobs running" chart. It never contacts the cluster.
- **Launcher** — `queueglass` starts the collector thread and the dashboard together for the common single-process case.


## Quickstart

See the [getting started tutorial](docs/tutorials/getting-started.md) for the
full walkthrough, or run:

```bash
pixi install
pixi run queueglass --target user@cluster-hostname
```

Open the `http://127.0.0.1:8080/?token=...` URL printed in the terminal. If
your SSH login needs a passphrase or TOTP, add `--ssh-login`:

```bash
pixi run queueglass --target user@cluster-hostname --ssh-login
```

With `uv` instead of pixi:

```bash
uv venv
uv pip install -e .
uv run queueglass --target user@cluster-hostname
```

## Requirements

- Linux (tested with Python 3.14).
- SSH login to a Slurm login host. The collector runs `ssh` with
  `BatchMode=yes`, so no password/TOTP prompt is possible while it is running: load a passphrase-protected key into `ssh-agent` (`ssh-add ~/.ssh/<key>`) or pass `--ssh-login` to authenticate interactively once and open a `ControlMaster` that subsequent collector queries reuse.
- `sacct` and `squeue` on the remote `PATH` for non-interactive shells.

## Run the halves separately

```bash
# collector loop only
pixi run queueglass-collector --target user@cluster-hostname --cache-dir cached

# dashboard only (against an existing cache)
pixi run queueglass-dashboard --cache-dir cached --port 8080
```

Collector extras: `--once` runs a single cycle and exits; `--replay` re-runs
parse and inventory on the last raw backup without touching SSH; `--no-queue`
skips `squeue`; `--ssh-login` authenticates interactively first.

## Documentation

Documentation lives in `docs/`. It is served as a static site with
[ProperDocs](https://properdocs.org), configured in `properdocs.yml`:

```bash
pixi run docs-serve   # live preview at http://127.0.0.1:8000
pixi run docs-build   # strict build into site/
```

With `uv`: `uv pip install -e ".[docs]"` then
`uv run properdocs serve`.

- [Documentation index](docs/index.md)
- **Tutorials** — [Getting started](docs/tutorials/getting-started.md),
  [Explore the dashboard offline](docs/tutorials/explore-offline.md)
- **How-to guides** — [index](docs/how-to/index.md): SSH authentication,
  separate processes, tuning, replay/recovery, dashboard use, exposing the
  dashboard, adding panel fields, development
- **Reference** — [CLI](docs/reference/cli.md),
  [cache files](docs/reference/cache-files.md),
  [job fields](docs/reference/job-fields.md),
  [panels](docs/reference/panels.md),
  [HTTP authentication](docs/reference/http-auth.md),
  [modules](docs/reference/modules.md)
- **Explanation** — [architecture](docs/explanation/architecture.md),
  [caching strategy](docs/explanation/caching-strategy.md),
  [SSH design](docs/explanation/ssh-design.md),
  [security model](docs/explanation/security-model.md),
  [limits and gaps](docs/explanation/limits-and-gaps.md)

## Development

Files are formatted with the Black formatter. To install or refresh it
explicitly:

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

See [Develop QueueGlass](docs/how-to/develop.md) for more.
