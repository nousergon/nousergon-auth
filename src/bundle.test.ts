// The bundle, started the way a release starts it: through a `current` symlink, on an empty database.

import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { once } from "node:events";
import { mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { createServer, type AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterAll, beforeAll, expect, it } from "vitest";

const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const folder = mkdtempSync(join(tmpdir(), "auth-bundle-"));
const server = join(folder, "current", "server.mjs");
let running: ChildProcess | undefined;

beforeAll(() => {
  execFileSync(process.execPath, ["scripts/bundle.mjs", join(folder, "release")], { cwd: REPO_ROOT });
  symlinkSync(join(folder, "release"), join(folder, "current"));
});
afterAll(() => {
  running?.kill();
  rmSync(folder, { recursive: true, force: true });
});

const env = { PATH: process.env.PATH, BETTER_AUTH_SECRET: "test-only-secret-do-not-use-in-prod-0000" };

it("a release started through a symlink serves its keys, and does not end with 0 and no server", async () => {
  const probe = createServer().listen(0, "127.0.0.1");
  await once(probe, "listening");
  const { port } = probe.address() as AddressInfo;
  probe.close();
  await once(probe, "close");

  running = spawn(process.execPath, [server], {
    env: { ...env, PORT: String(port), AUTH_DATABASE_URL: join(folder, "auth.sqlite") },
    stdio: ["ignore", "pipe", "inherit"],
  });
  const [line] = await Promise.race([
    once(running.stdout!, "data"),
    once(running, "exit").then(([code]) => [`ended with ${code}`]),
  ]);
  expect(String(line)).toContain(`listening on 127.0.0.1:${port}`);

  const answer = await fetch(`http://127.0.0.1:${port}/api/auth/jwks`);
  expect(answer.status).toBe(200);
  expect(((await answer.json()) as { keys: unknown[] }).keys).toHaveLength(1);
});

it("--check reports a working release, and a database it cannot open", () => {
  const check = (database: string) =>
    execFileSync(process.execPath, [server, "--check"], {
      env: { ...env, AUTH_DATABASE_URL: database },
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "ignore"],
    });
  expect(check(":memory:")).toContain("check ok");
  expect(() => check(join(folder, "missing", "auth.sqlite"))).toThrow();
});
