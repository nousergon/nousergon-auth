// Bundle the service into packaging/nousergon_auth/app/, which the wheel ships: one script, the
// SQLite addon beside it, the licences of what went in, and the Node.js version it needs.
//
// The addon is better-sqlite3's own prebuilt linux-x64 file. It uses Node-API, so it does not
// depend on the Node major that built it; it needs glibc 2.34, which is what the wheel's
// platform tag says (pyproject.toml).
import { readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { build } from "esbuild";

const app = process.argv[2] ?? "packaging/nousergon_auth/app";
rmSync(app, { recursive: true, force: true });
const { metafile } = await build({
  entryPoints: ["src/server.ts"],
  outdir: app,
  outExtension: { ".js": ".mjs" },
  bundle: true,
  platform: "node",
  target: "node24",
  format: "esm",
  alias: { "better-sqlite3": "better-sqlite3/linux-x64" },
  loader: { ".node": "copy" },
  // resend loads it only for an e-mail given as a React component. This service sends HTML.
  external: ["@react-email/render"],
  // better-sqlite3 is CommonJS and requires its addon.
  banner: { js: 'import{createRequire}from"node:module";const require=createRequire(import.meta.url);' },
  legalComments: "none",
  metafile: true,
  logLevel: "warning",
});

const packages = new Set(
  Object.keys(metafile.inputs).flatMap((path) => /^(?:.*\/)?node_modules\/(?:@[^/]+\/)?[^/]+/.exec(path) ?? []),
);
const notices = [...packages].sort().map((folder) => {
  const { name, version, license } = JSON.parse(readFileSync(`${folder}/package.json`, "utf-8"));
  const texts = readdirSync(folder)
    .filter((file) => /^(licen[cs]e|notice|copying)/i.test(file))
    .map((file) => readFileSync(`${folder}/${file}`, "utf-8").trim());
  return [`${name} ${version} (${license})`, ...texts].join("\n\n");
});
const { engines } = JSON.parse(readFileSync("package.json", "utf-8"));
writeFileSync(`${app}/package.json`, JSON.stringify({ engines }) + "\n");
writeFileSync(`${app}/THIRD-PARTY-NOTICES.txt`, notices.join(`\n\n${"-".repeat(80)}\n\n`) + "\n");
