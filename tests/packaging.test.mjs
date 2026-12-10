// Packaging checks for the npm packages in this repo.
//  - CommonJS callers can require() each library on Node with require(esm)
//    (20.19+, 22.12+), which needs a "default" condition in "exports".
//  - The CLI's `verify` hands dataset records and Croissant files to
//    @certifieddata/verify's cd-verify, so verdicts and exit codes match it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, mkdtempSync, cpSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const supported = Boolean(process.features?.require_module);

const LIBS = {
  "badge-types": "@certifieddata/badge-types",
  schemas: "@certifieddata/schemas",
  sdk: "@certifieddata/sdk",
  embed: "@certifieddata/embed",
};

for (const [dir, name] of Object.entries(LIBS)) {
  const pkgDir = join(root, "packages", dir);
  const pkg = JSON.parse(readFileSync(join(pkgDir, "package.json"), "utf8"));

  test(`${name}: exports has import and default conditions`, () => {
    assert.equal(pkg.exports["."].import, "./dist/index.js");
    assert.equal(pkg.exports["."].default, "./dist/index.js");
  });

  test(`${name}: require() returns the same exports as import()`, { skip: !supported && "no require(esm) on this Node" }, () => {
    const script = `
      const viaRequire = Object.keys(require(${JSON.stringify(name)})).sort();
      import(${JSON.stringify(name)}).then((m) => {
        const viaImport = Object.keys(m).filter((k) => k !== "default" && k !== "module.exports").sort();
        const missing = viaImport.filter((k) => !viaRequire.includes(k));
        if (missing.length) { console.error("missing via require: " + missing.join(", ")); process.exit(1); }
        console.log("ok " + viaRequire.length);
      });`;
    const r = spawnSync(process.execPath, ["-e", script], { cwd: pkgDir, encoding: "utf8" });
    assert.equal(r.status, 0, r.stderr);
    assert.match(r.stdout, /^ok /);
  });
}

for (const dir of ["sdk", "cli"]) {
  test(`${dir} depends on @certifieddata/verify ^0.3.2`, () => {
    const pkg = JSON.parse(readFileSync(join(root, "packages", dir, "package.json"), "utf8"));
    assert.equal(pkg.dependencies["@certifieddata/verify"], "^0.3.2");
  });
}

const CLI = join(root, "packages", "cli", "dist", "cli.js");
const VECTORS = join(root, "spec", "cdr-v1", "vectors");
const cli = (...args) => spawnSync(process.execPath, [CLI, ...args], { encoding: "utf8" });

test("cli --version matches package.json", () => {
  const pkg = JSON.parse(readFileSync(join(root, "packages", "cli", "package.json"), "utf8"));
  const r = cli("--version");
  assert.equal(r.status, 0);
  assert.equal(r.stdout.trim(), pkg.version);
});

test("cli verify: a valid record passes with cd-verify's wording", () => {
  const r = cli("verify", join(VECTORS, "valid.cdr.json"), "--dir", join(VECTORS, "data"), "--keys", join(VECTORS, "keys.json"), "--offline");
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /VALID/);
  assert.match(r.stdout, /every listed file/);
});

test("cli verify: a Croissant file carrying a record passes", () => {
  const r = cli("verify", join(VECTORS, "data", "croissant.json"), "--dir", join(VECTORS, "data"), "--keys", join(VECTORS, "keys.json"), "--offline");
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /VALID/);
});

test("cli verify: a tampered record fails", () => {
  const r = cli("verify", join(VECTORS, "tampered-record.cdr.json"), "--dir", join(VECTORS, "data"), "--keys", join(VECTORS, "keys.json"), "--offline");
  assert.notEqual(r.status, 0);
  assert.match(r.stdout + r.stderr, /INVALID/);
});

test("cli verify: one changed byte in a data file is a dataset mismatch", () => {
  const tmp = mkdtempSync(join(tmpdir(), "cd-cli-cdr-"));
  try {
    cpSync(join(VECTORS, "data"), tmp, { recursive: true });
    const csv = join(tmp, "transactions.csv");
    const bytes = readFileSync(csv);
    bytes[10] ^= 1;
    writeFileSync(csv, bytes);
    const r = cli("verify", join(VECTORS, "valid.cdr.json"), "--dir", tmp, "--keys", join(VECTORS, "keys.json"), "--offline");
    assert.notEqual(r.status, 0);
    assert.match(r.stdout + r.stderr, /DATASET_MISMATCH/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("cli verify --help covers records and manifests", () => {
  const r = cli("verify", "--help");
  assert.equal(r.status, 0);
  assert.match(r.stdout, /Certified Dataset Record/);
  assert.match(r.stdout, /--strict/);
  assert.match(r.stdout, /signed manifest envelope/);
});
