# HTTP authentication

The dashboard is protected by a per-process token. Starting the dashboard
creates two secrets with `secrets.token_urlsafe(24)`:

- **login token** — printed once in the startup URL as `?token=...`;
- **session token** — stored in the `queueglass_token` cookie.

## Startup output

`print_dashboard_url` behaves differently depending on stdout:

- If stdout is a terminal, it prints `dashboard: http://<host>:<port>/?token=<token>`.
- If stdout is not a terminal (for example a redirected log or a service
  manager), it prints `dashboard: http://<host>:<port>/` plus a note that the
  one-time login URL requires an interactive terminal.

## Request handling

`_TokenAuthMiddleware` wraps every request:

1. If the `queueglass_token` cookie matches the session token, the request is
   served normally.
2. Else, if the login token has not yet been redeemed in this process and
   `?token=` matches it, the middleware marks it redeemed, responds with a
   `302` redirect to `/`, and sets `queueglass_token` with `HttpOnly`,
   `SameSite=Strict`, and `Secure` only when the request scheme is `https`.
3. Otherwise it returns `401` plain text: "QueueGlass: unauthorized; open the
   URL with ?token= printed in the terminal."

Consequences:

- The `?token=` login link works once per dashboard process. Opening it a
  second time in a new browser session returns `401`.
- The cookie lives until the browser session ends (no `Max-Age`/`Expires` is
  set). Restarting the dashboard invalidates both the login token and the
  session token.
- Tokens are compared with `hmac.compare_digest`.
- The default bind address is `127.0.0.1`, so the dashboard is local-only
  unless `--address` is changed. The token is sent in the URL and cookie; use
  HTTPS or an SSH tunnel when exposing it beyond localhost.

See [Expose the dashboard safely](../how-to/expose-the-dashboard.md).
