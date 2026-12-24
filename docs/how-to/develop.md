# Develop QueueGlass

## Environment

With pixi, the `default` environment includes the base dependencies and the
`dev` feature (Black):

```bash
pixi install
pixi install -e default
```

To add or update the formatter:

```bash
pixi add --feature dev black
```

With `uv`:

```bash
uv venv
uv pip install -e .
uv pip install black
```

## Format

Black is configured in `pyproject.toml` with line length 80 and target
`py314`.

```bash
pixi run format        # black src
pixi run format-check  # black --check --diff src
```

With `uv`:

```bash
uv run black src
uv run black --check --diff src
```

## Serve the documentation

The documentation is built with [ProperDocs](https://properdocs.org) and the
MaterialX theme, configured in `properdocs.yml`. The `docs` pixi feature (part
of the default environment) provides both.

```bash
pixi run docs-serve   # live preview at http://127.0.0.1:8000
pixi run docs-build   # strict build into site/
```

With `uv`, install the `docs` extra and run ProperDocs directly:

```bash
uv pip install -e ".[docs]"
uv run properdocs serve
uv run properdocs build --strict
```

`site/` is ignored by git.

## Where things live

- `src/queueglass/` — the package; see [Modules](../reference/modules.md) for
  the phase-to-module map.
- `docs/` — this documentation (source for the ProperDocs site).
- `properdocs.yml` — site navigation and theme configuration.
- `cached/` — runtime cache, ignored by git.

## Testing a change without a cluster

Use a replay against an existing cache:

```bash
pixi run queueglass-collector --replay --cache-dir cached
```

Then start the dashboard and check the affected panels:

```bash
pixi run queueglass-dashboard --cache-dir cached
```

## Formatting-only changes

Pure formatting helpers live in `formatData.py`; aggregation in
`aggregateData.py`; filtering in `filterData.py`. All three are free of I/O,
so they are easy to exercise from a Python shell against
`cached/slurmData.json`.
