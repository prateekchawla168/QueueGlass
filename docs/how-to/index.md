# How-to guides

Task-oriented recipes for using and extending QueueGlass. They assume you have
read the [getting started tutorial](../tutorials/getting-started.md).

## Running QueueGlass

- [Authenticate over SSH](authenticate-ssh.md) — make the collector's
  `BatchMode=yes` queries work with passphrase-protected keys or TOTP.
- [Run collector and dashboard separately](run-separate-processes.md) — run
  the two halves as independent processes.
- [Tune collection](tune-collection.md) — change interval, window, full
  reconcile cadence, timeout and queue collection.
- [Replay and recover a cache](replay-and-recover.md) — rebuild the payload
  from the raw backup, or start fresh after a bad cache.
- [Use the dashboard](use-the-dashboard.md) — filters, days slider, panels,
  running chart and formatting controls.
- [Expose the dashboard safely](expose-the-dashboard.md) — bind addresses,
  tokens, cookies and tunnels.

## Changing QueueGlass

- [Add or change a panel field](add-a-panel-field.md) — register a new
  dimension, measure, histogram or default panel.
- [Develop QueueGlass](develop.md) — pixi environments and Black formatting.
