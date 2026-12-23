// Thin Node HTTP entrypoint — no framework needed. better-auth ships a first-class
// Node adapter (better-auth/node's toNodeHandler) that wraps its Web-standard
// Request/Response handler for plain node:http.
//
// The one thing that adapter doesn't do is browser CORS: Metron (metron.nousergon.ai)
// and Vires (vires.nousergon.ai) both call this service cross-origin from client-side
// JS, so preflight (OPTIONS) and Access-Control-Allow-* headers have to be handled at
// this layer. `trustedOrigins` in auth.ts governs better-auth's own origin/CSRF check;
// this CORS layer governs whether the browser is even allowed to read the response —
// both need the same allowlist, kept in one place (AUTH_TRUSTED_ORIGINS) to avoid the
// two drifting apart.

import { once } from "node:events";
import { realpathSync } from "node:fs";
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { pathToFileURL } from "node:url";
import { auth } from "./auth.js";
import { getMigrations } from "better-auth/db/migration";
import { toNodeHandler } from "better-auth/node";
import { renderConfirmPage } from "./confirm-page.js";
import type { Product } from "./magic-link-templates.js";

const PORT = Number(process.env.PORT ?? 4100);

export function allowedOrigins(): Set<string> {
  return new Set(
    (process.env.AUTH_TRUSTED_ORIGINS ?? "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
  );
}

// Only ever forward the confirm page's button to OUR OWN verify endpoint — without
// this, `/confirm?verify=<attacker-url>` would be an open redirect (the page would
// legitimately say "Continue to Vires" while sending the click somewhere else
// entirely). No cookie-leak risk either way (browsers scope cookie attachment to the
// request's target origin, not the calling page's), but the phishing/social-engineering
// angle alone is worth closing off.
function validatedVerifyUrl(raw: string | null): string | null {
  if (!raw) return null;
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    return null;
  }
  const authOrigin = new URL(process.env.AUTH_BASE_URL ?? "http://localhost:4100").origin;
  if (parsed.origin !== authOrigin || parsed.pathname !== "/api/auth/magic-link/verify") {
    return null;
  }
  return raw;
}

// Exported so tests can build a request listener against an injected `auth` instance
// (e.g. one wired to a throwaway sqlite file) without binding a real network port.
export function createRequestListener(
  authInstance: typeof auth = auth,
): (req: IncomingMessage, res: ServerResponse) => void {
  const handler = toNodeHandler(authInstance);
  return (req, res) => {
    if (req.method === "GET" && req.url === "/health") {
      res.writeHead(200, { "Content-Type": "text/plain" });
      res.end("ok");
      return;
    }
    if (req.method === "GET" && req.url?.startsWith("/confirm")) {
      const parsed = new URL(req.url, `http://${req.headers.host ?? "localhost"}`);
      const verifyUrl = validatedVerifyUrl(parsed.searchParams.get("verify"));
      const productParam = parsed.searchParams.get("product");
      const product: Product = productParam === "vires" ? "vires" : "metron";
      if (!verifyUrl) {
        res.writeHead(400, { "Content-Type": "text/plain" });
        res.end("Missing or invalid sign-in link.");
        return;
      }
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      res.end(renderConfirmPage(verifyUrl, product));
      return;
    }
    const origin = req.headers.origin;
    if (origin && allowedOrigins().has(origin)) {
      res.setHeader("Access-Control-Allow-Origin", origin);
      res.setHeader("Access-Control-Allow-Credentials", "true");
      res.setHeader("Vary", "Origin");
    }
    if (req.method === "OPTIONS") {
      res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
      res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
      res.writeHead(204);
      res.end();
      return;
    }
    handler(req, res);
  };
}

/** Add the tables and columns this version needs and the database lacks. Nothing to add is a no-op. */
async function migrate(instance: typeof auth): Promise<void> {
  const { runMigrations } = await getMigrations(instance.options);
  await runMigrations();
}

/** Before a release is used: SQLite loads on this host, the schema builds, a signing key is made. */
export async function selfCheck(instance: typeof auth): Promise<string> {
  await migrate(instance);
  const { status } = await instance.handler(new Request(`${instance.options.baseURL}/api/auth/jwks`));
  if (status !== 200) throw new Error(`the signing keys answered HTTP ${status}`);
  return "check ok";
}

/** Serve on loopback unless told otherwise: only a reverse proxy on the same host needs this port. */
export async function start(
  instance: typeof auth,
  port = PORT,
  host = process.env.HOST || "127.0.0.1",
): Promise<Server> {
  await migrate(instance);
  const server = createServer(createRequestListener(instance)).listen(port, host);
  await once(server, "listening");
  console.log(`nousergon-auth listening on ${host}:${(server.address() as AddressInfo).port}`);
  return server;
}

// Only run when this module is the process entrypoint (`node dist/server.js` or `tsx watch
// src/server.ts`), not when a test imports it for its exports. The path is resolved first: a release
// is started through a `current` symlink, which argv[1] keeps and import.meta.url does not.
// Comparing them as they are ended the process with 0 and no server.
const script = process.argv[1];
if (script && import.meta.url === pathToFileURL(realpathSync(script)).href) {
  if (process.argv[2] === "--check") console.log(await selfCheck(auth));
  else await start(auth);
}
