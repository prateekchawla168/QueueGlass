# SSH design

The collector's queries must run unattended, so it uses a small set of fixed
SSH options and a shared `ControlMaster`.

## Batch mode for queries

Every query runs:

```
ssh -o BatchMode=yes -o ConnectTimeout=20 \
    -o ControlMaster=auto -o ControlPath=<tmp>/cm-%C -o ControlPersist=60 \
    -- <target> <remote command>
```

`BatchMode=yes` guarantees the command never blocks on a prompt: it either
authenticates non-interactively (agent, unencrypted key, existing master) or
fails immediately. That is the right behaviour for a background loop, and the
error text is rewritten to explain the two ways to authenticate (load a key
with `ssh-add`, or run with `--ssh-login`).

`ConnectTimeout=20` stops a dead host from hanging for the full command
timeout, and the Python `subprocess.run(..., timeout=...)` bounds the whole
command (default 600 seconds).

## The interactive escape hatch

When a key has a passphrase or the cluster requires TOTP, batch mode cannot
succeed on its own. `--ssh-login` calls `prime_ssh`, which runs one
interactive `ssh` with `ControlMaster=yes` and `ControlPersist=3600` and no
`BatchMode`, so the user can answer the prompt. The resulting master socket is
then reused by every batch-mode query through the shared `ControlPath`.

`ControlPersist=60` on the query connections keeps the master around briefly
between cycles without holding it forever.

## The control directory

The control socket lives in a fresh directory created with
`tempfile.mkdtemp(prefix="queueglass-ssh-")`, so concurrent QueueGlass
processes and other SSH sessions do not share or collide on sockets. At
process exit, an `atexit` handler sends `ssh -O exit` for each target and
removes the directory.

## Remote command shape

`sacct` and `squeue` are combined into one remote command separated by a
marker line (`__SLURM_SQUEUE__`), halving SSH round trips. `squeue` output
uses the ASCII unit separator (`\x1f`) as its field delimiter so that spaces
in job names and paths do not break parsing. `sacct` uses its own
pipe-delimited `-P` output, with explicit column widths for known long fields.

`sacct -e` is queried once per process to learn which fields this Slurm
version supports, falling back to a built-in field list if that fails. See
[CLI reference](../reference/cli.md) and
[Cache files](../reference/cache-files.md) for the resulting data.
