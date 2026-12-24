# Security model

QueueGlass handles accounting data from a cluster and exposes a local web
interface. Its security choices are deliberately simple.

## Network exposure

The dashboard binds to `127.0.0.1` by default. Reaching it from another
machine requires either `--address` (explicit opt-in) or an SSH tunnel. The
recommended remote pattern is a tunnel:

```bash
ssh -L 8080:127.0.0.1:8080 user@host-running-queueglass
```

## Authentication

- A random login token is generated per dashboard process and printed in the
  startup URL.
- Redeeming it sets an `HttpOnly`, `SameSite=Strict` session cookie and
  redirects to `/`; the login token works once per process.
- The cookie is marked `Secure` when the request is HTTPS.
- Token comparison uses `hmac.compare_digest`.
- Restarting the dashboard invalidates both tokens.

There are no user accounts, roles or per-user views: the dashboard shows the
SSH login user's jobs to whoever holds the token.

## Cache directory protection

The cache directory is created with mode `0700`, and before every write
QueueGlass re-checks that it is owned by the current user and still mode
`0700`. This blocks other local users from reading the cached accounting data
or planting files that the dashboard would render.

Writes are atomic (temp file plus `os.replace`), so a crash cannot leave a
partially written file that the dashboard would try to parse.

## Credentials

QueueGlass never reads, stores or prints SSH keys or passwords. Authentication
is delegated entirely to `ssh`, `ssh-agent` and the user's `~/.ssh/config`. The
`--ssh-login` prompt is the ordinary interactive SSH prompt.

## What is not protected

- The dashboard is plain HTTP by default; the token travels in the URL and
  cookie. Use an SSH tunnel or an HTTPS reverse proxy on untrusted networks.
- Data in `cached/` is protected only by filesystem permissions; anyone with
  your user account or root can read it.
- Slurm job metadata (names, paths, account names) is rendered verbatim in the
  dashboard and stored in the cache.
