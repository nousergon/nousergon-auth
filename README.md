# nousergon-auth

[![CI](https://github.com/nousergon/nousergon-auth/actions/workflows/ci.yml/badge.svg)](https://github.com/nousergon/nousergon-auth/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/nousergon/nousergon-auth/badges/coverage.json)](https://github.com/nousergon/nousergon-auth/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/nousergon/nousergon-auth)](LICENSE)

Shared, self-hosted identity service for Nous Ergon products (Metron, Vires, and
future products). Better Auth (magic-link + JWT/JWKS + allowlist-gate), running as its
own standalone Node process at `auth.nousergon.ai` — not embedded in any one product.

**Owns identity only** — id, email, session. Never a tenant/workspace concept: each
product keeps its own local tenant table, mapped to this service's stable `user.id`
via an `identity_user_id` column on its own User model. This is the standard shape for
a shared IdP (how Auth0/Clerk/etc. work) — see each product's own migration for how it
maps a verified identity to its local tenant.

## Why this exists

Metron and Vires each built their own magic-link auth independently — Metron with
Better Auth embedded in its Next.js process, Vires fully hand-rolled in FastAPI. This
service consolidates both onto one real, shared, self-hosted implementation instead of
two divergent ones. Self-hosted (not a third-party identity SaaS) because both
products hold personal financial/health data.

## How products integrate

- **Node/Next.js apps** (Metron): `better-auth/react`'s `createAuthClient({ baseURL: "https://auth.nousergon.ai" })` directly, cross-subdomain session cookie handles the rest.
- **Non-Node backends** (Vires's FastAPI, Metron's own FastAPI backend): verify a
  short-lived JWT (obtained client-side via `GET /api/auth/token`) against this
  service's JWKS (`GET /api/auth/jwks`) — cached locally, no per-request round trip.
- **Sign-in**: `authClient.signIn.magicLink({ email, callbackURL: "<product's own post-login URL>", metadata: { product: "metron" | "vires" } })`. The emailed link points directly at this service's own verify endpoint, which sets the session cookie and redirects to `callbackURL` itself — no product needs its own `/auth/verify` page.

## Development & testing

```
npm install
cp .env.example .env   # fill in RESEND_API_KEY, BETTER_AUTH_SECRET, etc.
npm run dev            # http://localhost:4100; creates the tables in auth.sqlite
```

Run the suite (typecheck, build, and vitest with coverage) the same way CI does:

```
npm run typecheck
npm run build
npm test                # vitest run --coverage
```

`npm test` exits non-zero if coverage drops below the floor in `vitest.config.ts` — a
ratchet, raised as coverage improves and never lowered to make a change pass. The
README's coverage badge above renders whatever CI last measured on `main`.

## Signup allowlist

New signups are gated on an email allowlist per product. Returning users are never gated.
There is no admin page; approve an address in the database, in lower case, because the gate
looks it up that way:

```
sqlite3 auth.sqlite "INSERT INTO allowedEmail (id, email, product, createdAt) \
  VALUES (lower(hex(randomblob(16))), lower('friend@example.com'), 'metron', datetime('now'));"
```

## Deploy

Runs as one Node process behind a reverse proxy. A merge puts nothing live by itself: every green
commit on `main` is published as an immutable GitHub release, a Python wheel that holds the built
service and a hash lock with everything it needs, and a host installs the release that its own
configuration names (`nousergon_lib.host_deploy`). A host needs Linux x86-64 with glibc 2.34
or newer, Python 3.12 and the Node.js of `package.json`'s `engines`.

```
pip install --no-deps --require-hashes -r nousergon-auth-host.lock
nousergon-auth check --node /usr/bin/node      # Node.js version, SQLite, schema and signing key work here
AWS_DEFAULT_REGION=your-region nousergon-auth serve --node /usr/bin/node BETTER_AUTH_SECRET=/your/ssm/parameter
```

`serve` reads the named secrets from SSM Parameter Store into the environment, then becomes the
service. Settings come from the environment, as in [`.env.example`](.env.example). The service adds
missing tables and columns when it starts. To build a wheel: `npm run bundle`, then `pip wheel --no-deps .`.

### Releases

Every green commit on `main` is also published as an immutable GitHub release: a Python wheel that
holds the built service, and a hash lock with everything it needs. It is made for hosts that install
all their services that way (`nousergon_lib.host_deploy`). A host needs Linux x86-64 with glibc 2.34
or newer, Python 3.12 and the Node.js of `package.json`'s `engines`.

```
pip install --no-deps --require-hashes -r nousergon-auth-host.lock
nousergon-auth check --node /usr/bin/node      # Node.js version, SQLite, schema and signing key work here
AWS_DEFAULT_REGION=your-region nousergon-auth serve --node /usr/bin/node BETTER_AUTH_SECRET=/your/ssm/parameter
```

`serve` reads the named secrets from SSM Parameter Store into the environment, then becomes the
service. Settings come from the environment, as in [`.env.example`](.env.example). The service adds
missing tables and columns when it starts. To build a wheel: `npm run bundle`, then `pip wheel --no-deps .`.

## Further documentation

- [`CONTRIBUTING.md`](CONTRIBUTING.md) — how to propose a change, run the suite, and
  what review to expect.
- [`SECURITY.md`](SECURITY.md) — how to report a vulnerability and the response window.
