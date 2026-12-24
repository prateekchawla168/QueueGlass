# Expose the dashboard safely

By default the dashboard binds to `127.0.0.1:8080` and requires a per-process
token.

## Keep it local and tunnel from elsewhere

Leave the defaults and forward the port over SSH when you need remote access:

```bash
ssh -L 8080:127.0.0.1:8080 user@host-running-queueglass
```

Then open the printed `http://127.0.0.1:8080/?token=...` URL in your local
browser. The traffic stays inside the SSH tunnel.

## Bind to another address

```bash
pixi run queueglass-dashboard --address 0.0.0.0 --port 8080
```

or on the combined command:

```bash
pixi run queueglass --target user@cluster-hostname --address 0.0.0.0 --port 8080
```

Only do this behind a firewall or reverse proxy.

## How the token protects the page

- Starting the dashboard generates a login token and prints it in the URL.
- The first request with `?token=` sets an `HttpOnly`, `SameSite=Strict`
  cookie and redirects to `/`. The login token can be redeemed only once per
  process.
- Requests without the session cookie get `401`.
- If the URL scheme is `https`, the cookie is marked `Secure`.

Restarting the dashboard invalidates all tokens and cookies, so every user
needs the newly printed URL.

## If stdout is not a terminal

Under a service manager or when stdout is redirected, the startup line shows
only `http://<host>:<port>/` and notes that the one-time login URL requires an
interactive terminal. Run the dashboard once interactively to obtain the URL,
or capture the token output in your supervisor's log.

See [HTTP authentication reference](../reference/http-auth.md) and
[Security model](../explanation/security-model.md).
