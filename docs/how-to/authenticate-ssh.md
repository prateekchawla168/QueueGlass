# Authenticate over SSH

The collector runs `ssh -o BatchMode=yes`, so it can never prompt for a
password, passphrase or TOTP. Pick one of these approaches.

## Option 1: load your key into `ssh-agent`

```bash
ssh-add ~/.ssh/<key>
ssh -o BatchMode=yes user@cluster-hostname true
```

When the second command succeeds, start QueueGlass normally:

```bash
pixi run queueglass --target user@cluster-hostname
```

`ssh-agent` must stay running for the lifetime of the collector.

## Option 2: authenticate interactively with `--ssh-login`

Use this when your key has a passphrase you do not want cached, or when the
login host requires TOTP:

```bash
pixi run queueglass --target user@cluster-hostname --ssh-login
```

`--ssh-login` opens an interactive `ssh` session with `ControlMaster=yes` and
`ControlPersist=3600` before the collector starts. The terminal shows the
prompt once; after you authenticate, the collector reuses that master over a
private control path in a temporary directory (`queueglass-ssh-*`). The
directory is removed when the process exits.

The same flag exists on `queueglass-collector`:

```bash
pixi run queueglass-collector --target user@cluster-hostname --ssh-login
```

## If authentication fails

The collector reports `remote command failed on <target>: Permission denied`
and appends a hint about `ssh-add` and `--ssh-login`. Check, in order:

1. `ssh -o BatchMode=yes user@cluster-hostname true` succeeds (agent loaded, or
   the key is in `~/.ssh/config`).
2. `--ssh-login` was passed, or the master is still alive.
3. `sacct -e` works over SSH for a non-interactive shell:
   `ssh -o BatchMode=yes user@cluster-hostname 'sacct -e | head'`.
4. The collector timeout is large enough for slow clusters (`--timeout`, default
   600 seconds).

See also [SSH design](../explanation/ssh-design.md).
