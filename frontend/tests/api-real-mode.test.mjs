import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const testDir = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(testDir, "..");
const requireFromFrontend = createRequire(path.join(frontendDir, "package.json"));
const ts = requireFromFrontend("typescript");

function loadApiModule(useMocksEnv) {
  const buildDir = fs.mkdtempSync(path.join(os.tmpdir(), "skillora-api-test-"));
  const libDir = path.join(frontendDir, "lib");

  for (const filename of ["mock-data.ts", "store.ts", "api.ts"]) {
    const src = fs.readFileSync(path.join(libDir, filename), "utf8");
    const out = ts.transpileModule(src, {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
        esModuleInterop: true,
        resolveJsonModule: true,
      },
      fileName: filename,
    });
    fs.writeFileSync(
      path.join(buildDir, filename.replace(/\.ts$/, ".cjs")),
      out.outputText
        .replace('require("./mock-data")', 'require("./mock-data.cjs")')
        .replace('require("./store")', 'require("./store.cjs")'),
      "utf8",
    );
  }

  fs.symlinkSync(
    path.join(frontendDir, "node_modules"),
    path.join(buildDir, "node_modules"),
    "junction",
  );

  const prev = process.env.NEXT_PUBLIC_USE_MOCKS;
  if (useMocksEnv === undefined) delete process.env.NEXT_PUBLIC_USE_MOCKS;
  else process.env.NEXT_PUBLIC_USE_MOCKS = useMocksEnv;

  try {
    const api = requireFromFrontend(path.join(buildDir, "api.cjs"));
    const store = requireFromFrontend(path.join(buildDir, "store.cjs"));
    return {
      api,
      store,
      cleanup: () => fs.rmSync(buildDir, { recursive: true, force: true }),
    };
  } finally {
    if (prev === undefined) delete process.env.NEXT_PUBLIC_USE_MOCKS;
    else process.env.NEXT_PUBLIC_USE_MOCKS = prev;
  }
}

test("NEXT_PUBLIC_USE_MOCKS defaults to live API mode when unset or false", () => {
  const unsetMod = loadApiModule(undefined);
  try {
    assert.equal(unsetMod.api.useMocks, false);
    assert.equal(unsetMod.api.apiMode, "live");
  } finally {
    unsetMod.cleanup();
  }

  const falseMod = loadApiModule("false");
  try {
    assert.equal(falseMod.api.useMocks, false);
    assert.equal(falseMod.api.apiMode, "live");
  } finally {
    falseMod.cleanup();
  }

  const trueMod = loadApiModule("true");
  try {
    assert.equal(trueMod.api.useMocks, true);
    assert.equal(trueMod.api.apiMode, "mock");
  } finally {
    trueMod.cleanup();
  }
});

test("apiRequest propagates network and 5xx errors in live mode instead of falling back to mocks", async () => {
  const { api, cleanup } = loadApiModule("false");
  const originalFetch = globalThis.fetch;
  const originalWindow = globalThis.window;
  const events = [];
  globalThis.window = {
    dispatchEvent: (event) => {
      events.push(event);
      return true;
    },
  };
  try {
    globalThis.fetch = async () => {
      throw new Error("ECONNREFUSED");
    };
    await assert.rejects(
      () => api.apiRequest("/dashboard"),
      (err) => err instanceof api.ApiError && err.status === 0,
    );
    assert.ok(events.some((ev) => ev.type === "skillora:api-error" && ev.detail?.message?.includes("ECONNREFUSED")));

    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Database unavailable" }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      });
    await assert.rejects(
      () => api.apiRequest("/dashboard"),
      (err) =>
        err instanceof api.ApiError &&
        err.status === 503 &&
        err.message.includes("Database unavailable"),
    );
    assert.ok(events.some((ev) => ev.type === "skillora:api-error" && ev.detail?.status === 503));
  } finally {
    globalThis.fetch = originalFetch;
    if (originalWindow === undefined) delete globalThis.window;
    else globalThis.window = originalWindow;
    cleanup();
  }
});

test("apiDownload propagates network and 5xx errors in live mode instead of returning fake Blob", async () => {
  const { api, cleanup } = loadApiModule("false");
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => {
      throw new Error("Socket closed");
    };
    await assert.rejects(
      () => api.apiDownload("/reports/r1/download"),
      (err) => err instanceof api.ApiError && err.status === 0,
    );

    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Report engine down" }), {
        status: 500,
        headers: { "Content-Type": "application/json" },
      });
    await assert.rejects(
      () => api.apiDownload("/reports/r1/download"),
      (err) => err instanceof api.ApiError && err.status === 500,
    );
  } finally {
    globalThis.fetch = originalFetch;
    cleanup();
  }
});
