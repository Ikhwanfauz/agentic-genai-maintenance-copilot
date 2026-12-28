import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cp, lstat, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const publicInputs = Object.freeze([
  "app/layout.tsx", "app/globals.css", "app/page.tsx", "app/demo/page.tsx", "app/full-application/page.tsx",
  "components/site-shell.tsx", "components/replay.tsx", "lib/replay.ts",
  "postcss.config.mjs", "tsconfig.json", "package-lock.json",
]);

export const publicMedia = Object.freeze([
  "public/full-application/02-choose-demo-experience.png",
  "public/full-application/04-p101-diagnosis-evidence.png",
  "public/full-application/05-p101-assessment-proposal.png",
  "public/full-application/07-supervisor-demo-contact-maintainer.png",
  "public/full-application/10-approved-reconciliation-complete.png",
  "public/full-application/11-authorized-supervisor-decision-form.png",
  "public/full-application/maintenance-copilot-v2-full-application-walkthrough.mp4",
]);

const pages = {
  "/page": "/", "/demo/page": "/demo", "/full-application/page": "/full-application",
  "/_not-found/page": "/_not-found", "/_global-error/page": "/_global-error",
};
const releasedPages = new Map([["/", "index.html"], ["/demo", "demo.html"], ["/full-application", "full-application.html"]]);
const segmentPageFile = route =>
  `${route}/__next.${route}${process.platform === "win32" ? "/" : "."}__PAGE__.txt`;
const exportFiles = [
  "index.html", "demo.html", "full-application.html", "404.html", "_not-found.html", "index.txt", "demo.txt", "full-application.txt", "_not-found.txt",
  "__next.__PAGE__.txt", "__next._tree.txt", "demo/__next._tree.txt", segmentPageFile("demo"),
  "full-application/__next._tree.txt", segmentPageFile("full-application"),
  "_not-found/__next._tree.txt", segmentPageFile("_not-found"),
];
const diagnostics = [
  ".next/BUILD_ID", ".next/routes-manifest.json", ".next/prerender-manifest.json",
  ".next/app-path-routes-manifest.json", ".next/server/app-paths-manifest.json",
  ".next/server/middleware-manifest.json", ".next/server/pages-manifest.json",
  ".next/server/server-reference-manifest.json", ".next/server/functions-config-manifest.json",
  ".next/export-marker.json", ".next/export-detail.json", ".next/build-manifest.json",
  ".next/react-loadable-manifest.json",
  "public-modules-client.json", "public-modules-nodejs.json", "public-modules-edge.json",
];
// Next emits numeric chunk IDs and an eight-digit hexadecimal React chunk ID.
const frameworkChunks = /^(?:\d+|[0-9a-f]{8}|framework|main|main-app|polyfills|webpack)[-.][0-9a-f]+\.js$/;
const appChunks = /^(?:layout|(?:demo\/|full-application\/|_not-found\/|_global-error\/)?page)-[0-9a-f]+\.js$/;
const builtinChunks = /^(?:app-error|forbidden|global-error|not-found|unauthorized)-[0-9a-f]+\.js$/;
const compilerPackages = new Set(["@swc/helpers", "next", "react", "react-dom", "scheduler"]);
const sensitive = [
  /\b(?:BETTER_AUTH_SECRET|AUTH_DATABASE_URL|DATABASE_URL|GROQ_API_KEY|OPENAI_API_KEY|AZURE_OPENAI_API_KEY|TOTP_REPLAY_KEY|MCV2_TEST_SECRET_[A-Z0-9_]+)\b/i,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gsk_|sk-(?:proj-)?)[\w-]{16,}|\bpostgres(?:ql)?(?:\+\w+)?:\/\/[^\s"']+:[^\s"']+@/i,
];
const privateReference = /(?:\/(?:api\/(?:auth|backend|workspace)(?:\/|["'`])|dashboard(?:\/|["'`])|login(?=["'`?#/]))|\bbetter-auth\b|\bworkspace-(?:server|identity|boundary|approval|contract|scope|presentation|home|run|usage|fields)\b|\bapproval-totp-replay\b|\b(?:pg-connection-string|pg-pool|pg-protocol)\b)/i;

const sha256 = data => createHash("sha256").update(data).digest("hex");
const sorted = list => [...list].sort();
const keys = (value, expected, message) => assert.deepEqual(sorted(Object.keys(value)), sorted(expected), message);

async function regularFiles(root, prefix = "") {
  assert.ok((await lstat(path.join(root, prefix))).isDirectory(), "Expected a real artifact directory");
  const result = [];
  for (const entry of await readdir(path.join(root, prefix), { withFileTypes: true })) {
    assert.match(entry.name, /^[A-Za-z0-9_.-]+$/, "Unexpected artifact filename");
    const name = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) result.push(...await regularFiles(root, name));
    else {
      assert.ok(entry.isFile(), "Artifact contains a link or special file");
      result.push(name);
    }
  }
  return sorted(result);
}

async function manifest(root, name) {
  const file = path.join(root, name);
  assert.ok((await lstat(file)).isFile(), "Expected a regular build manifest");
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch {
    throw new Error(`Malformed build manifest: ${name}`);
  }
}

function approvedFile(name, buildId) {
  if (exportFiles.includes(name)) return true;
  if (["_buildManifest.js", "_ssgManifest.js"].some(file => name === `_next/static/${buildId}/${file}`)) return true;
  if (/^_next\/static\/css\/[a-f0-9]+\.css$/.test(name)) return true;
  if (/^full-application\/(?:02-choose-demo-experience|04-p101-diagnosis-evidence|05-p101-assessment-proposal|07-supervisor-demo-contact-maintainer|10-approved-reconciliation-complete|11-authorized-supervisor-decision-form)\.png$/.test(name)) return true;
  if (name === "full-application/maintenance-copilot-v2-full-application-walkthrough.mp4") return true;
  const prefix = "_next/static/chunks/";
  if (!name.startsWith(prefix)) return false;
  const chunk = name.slice(prefix.length);
  const builtin = "next/dist/client/components/builtin/";
  if (chunk.startsWith(builtin)) return builtinChunks.test(chunk.slice(builtin.length));
  if (chunk.startsWith("app/")) return appChunks.test(chunk.slice(4));
  return frameworkChunks.test(chunk);
}

function inspectText(body, name, generatedKeys) {
  if (sensitive.some(pattern => pattern.test(body)) || generatedKeys.some(key => body.includes(key))) {
    throw new Error("Sensitive marker found in generated output");
  }
  assert.ok(!privateReference.test(body), "Private route or module reference in generated output");
  assert.ok(!/sourceMappingURL\s*=/i.test(body), "Generated output references a source map");
  if (name.endsWith(".html")) {
    for (const [, link] of body.matchAll(/\s(?:href|src|action)=["']([^"']+)["']/gi)) {
      assert.match(link, /^(?:#|\/(?!\/))/, "Nonlocal link or resource in public HTML");
      assert.ok(link.startsWith("#") || /^\/(?:demo|full-application)?(?:#.*)?$/.test(link) || link.startsWith("/_next/static/") || /^\/full-application\/[\w-]+\.(?:png|mp4)$/.test(link),
        "Unapproved destination in public HTML");
    }
  }
}

async function inspectRoutes(root) {
  const [routes, prerender, mapping, paths, middleware, legacy, actions, functions, marker, detail] =
    await Promise.all(diagnostics.slice(1, 11).map(name => manifest(root, name)));
  assert.equal(routes.version, 3);
  assert.equal(routes.basePath, "");
  assert.deepEqual(routes.rewrites, { beforeFiles: [], afterFiles: [], fallback: [] });
  for (const name of ["dynamicRoutes", "dataRoutes", "headers", "onMatchHeaders"]) assert.deepEqual(routes[name], []);
  assert.equal(routes.redirects.length, 1);
  const [redirect] = routes.redirects;
  assert.equal(redirect.source, "/:path+/");
  assert.equal(redirect.destination, "/:path+");
  assert.equal(redirect.internal, true);
  assert.equal(redirect.statusCode, 308);
  assert.deepEqual(sorted(routes.staticRoutes.map(route => route.page)), sorted(Object.values(pages)), "Unexpected route manifest entry");
  for (const { page, regex, namedRegex, routeKeys } of routes.staticRoutes) {
    const expected = page === "/" ? "^/(?:/)?$" : `^${page.replaceAll("-", "\\-")}(?:/)?$`;
    assert.ok(regex === expected && namedRegex === expected, "Unexpected public route matching pattern");
    assert.deepEqual(routeKeys, {});
  }
  assert.equal(prerender.version, 4);
  keys(prerender.routes, Object.values(pages), "Unexpected prerendered route");
  assert.deepEqual(prerender.dynamicRoutes, {});
  assert.deepEqual(prerender.notFoundRoutes, []);
  for (const [route, record] of Object.entries(prerender.routes)) {
    assert.equal(record.srcRoute, route);
    assert.equal(record.routeType, "page");
    assert.equal(record.compute, "static");
    assert.equal(record.response, "complete");
    assert.equal(record.initialRevalidateSeconds, false);
    assert.equal(record.dataRoute, route === "/" ? "/index.rsc" : `${route}.rsc`);
  }
  assert.equal(prerender.routes["/_not-found"].initialStatus, 404);
  assert.deepEqual(mapping, pages);
  assert.deepEqual(paths, Object.fromEntries(Object.keys(pages).map(name => [name, `app${name}.js`])));
  assert.deepEqual(middleware, { version: 3, middleware: {}, functions: {}, sortedMiddleware: [] });
  assert.deepEqual(legacy, { "/404": "pages/404.html", "/500": "pages/500.html" });
  keys(actions, ["node", "edge", "encryptionKey"]);
  assert.deepEqual(actions.node, {});
  assert.deepEqual(actions.edge, {});
  assert.deepEqual(functions, { version: 1, functions: {} });
  assert.deepEqual(marker, { version: 1, hasExportPathMap: false, exportTrailingSlash: false, isNextImageImported: false });
  assert.equal(detail.version, 1);
  assert.equal(detail.success, true);
  return [...Object.values(prerender.preview), actions.encryptionKey].filter(key => typeof key === "string" && key.length >= 16);
}

export async function checkPublicArtifact(root) {
  for (const dir of [root, path.join(root, ".next"), path.join(root, ".next/server")]) {
    assert.ok((await lstat(dir)).isDirectory(), "Expected a real build directory");
  }
  const generatedKeys = await inspectRoutes(root);
  const buildId = (await readFile(path.join(root, ".next/BUILD_ID"), "utf8")).trim();
  assert.match(buildId, /^[a-f0-9]{32}$/, "Unexpected public build ID");
  for (const name of diagnostics.slice(-3)) {
    const modules = await manifest(root, name);
    assert.ok(Array.isArray(modules) && (name.endsWith("edge.json") || modules.length > 0), "Missing compiler module inventory");
    for (const resource of modules) {
      assert.ok(typeof resource === "string" && !resource.split("/").includes(".."), "Invalid compiler resource");
      const [, scope, namePart] = resource.split("/");
      const packageName = scope?.startsWith("@") ? `${scope}/${namePart}` : scope;
      assert.ok((resource.startsWith("source/") && publicInputs.includes(resource.slice(7))) ||
        (resource.startsWith("dependency/") && compilerPackages.has(packageName) && !privateReference.test(resource)),
      "Private or unapproved module in a client/server compiler graph");
    }
  }

  const out = path.join(root, "out");
  const names = await regularFiles(out);
  const missing = exportFiles.filter(file => !names.includes(file));
  assert.equal(missing.length, 0, `Public artifact is incomplete: missing ${missing.join(", ")}`);
  const staticPrefix = "_next/static/";
  const staticRoot = path.join(root, ".next/static");
  const compilerAssets = await regularFiles(staticRoot);
  assert.deepEqual(names.filter(name => name.startsWith(staticPrefix)).map(name => name.slice(staticPrefix.length)),
    compilerAssets, "Public export contains unattested or missing compiler assets");
  const build = await manifest(root, ".next/build-manifest.json");
  keys(build.pages, ["/_app"]);
  assert.deepEqual(build.devFiles, []);
  assert.deepEqual(build.rootMainFilesTree, {});
  const lazy = await manifest(root, ".next/react-loadable-manifest.json");
  for (const key of Object.keys(lazy)) {
    assert.match(key.replaceAll("\\", "/"), /\/next\/dist\/client\/index\.js -> \.\.\/pages\/_(?:app|error)$/);
  }
  for (const file of [...build.polyfillFiles, ...build.lowPriorityFiles, ...build.rootMainFiles, ...Object.values(lazy).flatMap(entry => entry.files)]) {
    assert.ok(names.includes(`_next/${file}`), "Build manifest references a missing export asset");
  }

  const files = [];
  for (const name of names) {
    assert.ok(approvedFile(name, buildId), "Unexpected file or route in public artifact");
    const data = await readFile(path.join(out, name));
    assert.ok(data.length > 0, "Public artifact contains an empty file");
    if (name.startsWith(staticPrefix)) {
      const built = await readFile(path.join(staticRoot, name.slice(staticPrefix.length)));
      assert.ok(data.equals(built), "Public export contains altered compiler assets");
    }
    // Only decode and inspect text files; binary media uses buffer directly for hashing
    const isBinary = name.endsWith(".png") || name.endsWith(".mp4");
    if (!isBinary) {
      const body = new TextDecoder("utf-8", { fatal: true }).decode(data);
      inspectText(body, name, generatedKeys);
      if (name.endsWith(".html")) {
        for (const [, asset] of body.matchAll(/\s(?:href|src)="\/(_next\/static\/[^"?]+)(?:\?[^" ]*)?"/g)) {
          assert.ok(names.includes(asset), "HTML references a missing static asset");
        }
      }
      if (name === "index.html") assert.ok(body.includes("Open public demo"), "Missing landing content");
      if (name === "demo.html") assert.ok(body.includes("Recorded synthetic replay"), "Missing replay content");
      if (name === "full-application.html") {
        assert.ok(body.includes("Beyond AI Predictions"), "Missing full-application content");
        assert.ok(body.includes("02-choose-demo-experience.png"), "Missing gallery screenshot reference");
        assert.ok(body.includes("maintenance-copilot-v2-full-application-walkthrough.mp4"), "Missing walkthrough video reference");
      }
      if (name === "404.html") assert.ok(body.includes("This page could not be found"), "Missing 404 content");
    }
    files.push({ path: name, bytes: data.length, sha256: sha256(data) });
  }

  // Inspect compiled application server modules even though `.next` is never served.
  const server = path.join(root, ".next/server");
  for (const dir of ["app", "chunks"]) {
    for (const file of await regularFiles(server, dir)) {
      if (file.endsWith(".js")) inspectText(await readFile(path.join(server, file), "utf8"), file, []);
    }
  }
  return { routes: [...releasedPages.keys()], files, sha256: sha256(JSON.stringify(files)) };
}

async function startPreview(root, inventory, port = 0) {
  const allowed = new Set(inventory.files.map(file => file.path));
  const contentTypes = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".txt": "text/plain", ".png": "image/png", ".mp4": "video/mp4" };
  const server = createServer(async (request, response) => {
    response.setHeader("X-Content-Type-Options", "nosniff");
    if (!["GET", "HEAD"].includes(request.method)) {
      response.writeHead(405, { Allow: "GET, HEAD" }).end();
      return;
    }
    const urlPath = request.url.split("?", 1)[0];
    const asset = urlPath.slice(1);
    const file = releasedPages.get(urlPath) ?? (asset.startsWith("_next/static/") && allowed.has(asset) ? asset : null) ?? (asset.startsWith("full-application/") && (asset.endsWith(".png") || asset.endsWith(".mp4")) && allowed.has(asset) ? asset : null);
    const name = file ?? "404.html";
    try {
      const content = await readFile(path.join(root, "out", name));
      const ext = path.extname(name);
      const contentType = contentTypes[ext] || "application/octet-stream";
      const headers = { "Content-Type": ext === ".png" || ext === ".mp4" ? contentType : `${contentType}; charset=utf-8`, "Content-Length": content.length };
      // Support basic byte-range requests for video seeking
      if (ext === ".mp4") {
        headers["Accept-Ranges"] = "bytes";
        const range = request.headers.range;
        if (range && range.startsWith("bytes=")) {
          const parts = range.slice(6).split("-");
          const start = parseInt(parts[0], 10);
          const end = parts[1] ? parseInt(parts[1], 10) : content.length - 1;
          if (start >= 0 && start < content.length && end >= start && end < content.length) {
            const chunk = content.slice(start, end + 1);
            response.writeHead(206, {
              "Content-Type": contentType,
              "Content-Length": chunk.length,
              "Content-Range": `bytes ${start}-${end}/${content.length}`,
              "Accept-Ranges": "bytes"
            });
            response.end(request.method === "HEAD" ? undefined : chunk);
            return;
          }
        }
      }
      response.writeHead(file ? 200 : 404, headers);
      response.end(request.method === "HEAD" ? undefined : content);
    } catch {
      response.writeHead(500).end();
    }
  });
  await new Promise((resolve, reject) => server.once("error", reject).listen(port, "127.0.0.1", resolve));
  return server;
}

export async function smokePublicArtifact(root, inventory) {
  const server = await startPreview(root, inventory);
  try {
    const origin = `http://127.0.0.1:${server.address().port}`;
    let checks = 0;
    async function verify(route, status, method = "GET") {
      const response = await fetch(origin + route, { method, redirect: "manual", signal: AbortSignal.timeout(3000) });
      assert.equal(response.status, status, `${method} ${route}`);
      assert.ok(!response.headers.has("set-cookie"));
      const body = await response.text();
      if (status === 404) assert.match(body, /This page could not be found/);
      if (route === "/demo" && method === "GET") assert.match(body, /Recorded synthetic replay/);
      if (route === "/full-application" && method === "GET") assert.match(body, /Beyond AI Predictions/);
      checks++;
    }
    for (const route of ["/", "/demo", "/full-application", "/?refresh=1", "/demo?refresh=1", "/full-application?refresh=1"]) await verify(route, 200);
    for (const route of ["/login", "/dashboard", "/dashboard/runs/example", "/api/auth/session", "/api/backend/agent/runs", "/api/workspace/context", "/unknown", "/%6cogin"]) await verify(route, 404);
    await verify("/demo", 405, "POST");
    await verify("/full-application", 405, "POST");
    await verify("/api/backend/agent/investigations", 405, "POST");
    await verify("/demo", 200, "HEAD");
    await verify("/full-application", 200, "HEAD");
    console.log(`Loopback HTTP checks passed: ${checks}`);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
  }
}

export async function runNegativeChecks(root) {
  const cases = [
    ["protected route", "out/login.html", "<h1>Dummy protected route</h1>", "Unexpected file or route"],
    ["auth module", "out/demo.txt", "import better-auth", "Private route or module"],
    ["dummy secret", "out/demo.txt", "MCV2_TEST_SECRET_SYNTHETIC_MARKER", "Sensitive marker"],
    ["API route", "out/api/auth/session.html", "{}", "Unexpected file or route"],
    ["incomplete output", "out/demo.html", null, "incomplete"],
    ["missing required segment", `out/${segmentPageFile("demo")}`, null,
      `Public artifact is incomplete: missing ${segmentPageFile("demo")}`],
    ["manifest entry", ".next/app-path-routes-manifest.json", JSON.stringify({ ...pages, "/unapproved/page": "/unapproved" }), "Expected values"],
    ["compiler dependency", "public-modules-client.json", JSON.stringify(["dependency/pg/index.js"]), "Private or unapproved module"],
    ["unattested static file", "out/_next/static/chunks/12345-abcdef123456.js", "void 0;", "unattested or missing compiler assets"],
    ["unlisted media file", "out/full-application/99-unlisted-screenshot.png", "fake image data", "Unexpected file or route"],
    ["unlisted video file", "out/full-application/unlisted-video.mp4", "fake video data", "Unexpected file or route"],
  ];
  for (const [label, file, content, expected] of cases) {
    const fixture = await mkdtemp(path.join(root, "negative-"));
    try {
      await cp(path.join(root, "out"), path.join(fixture, "out"), { recursive: true });
      await cp(path.join(root, ".next/server"), path.join(fixture, ".next/server"), { recursive: true });
      await cp(path.join(root, ".next/static"), path.join(fixture, ".next/static"), { recursive: true });
      for (const item of diagnostics.filter(item => !item.startsWith(".next/server/"))) {
        await cp(path.join(root, item), path.join(fixture, item));
      }
      const target = path.join(fixture, file);
      if (content === null) await rm(target);
      else {
        await mkdir(path.dirname(target), { recursive: true });
        await writeFile(target, content);
      }
      const result = spawnSync(process.execPath, [fileURLToPath(import.meta.url), fixture], { encoding: "utf8", timeout: 10_000 });
      assert.equal(result.status, 1, `Checker did not fail for ${label}`);
      assert.ok(result.stderr.includes(expected), `Checker rejected ${label} for an unrelated reason`);
      console.log(`Negative check rejected: ${label}`);
    } finally {
      await rm(fixture, { recursive: true, force: true });
    }
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const [directory, mode, ...unexpected] = process.argv.slice(2);
    if (!directory || unexpected.length || (mode && !["--preview", "--self-test"].includes(mode))) {
      throw new Error("Usage: npm run check:public -- <build-directory> [--preview|--self-test]");
    }
    const root = path.resolve(directory);
    const inventory = await checkPublicArtifact(root);
    console.log(`Verified routes: ${inventory.routes.join(", ")}; files: ${inventory.files.length}; SHA-256: ${inventory.sha256}`);
    if (mode === "--preview") {
      const server = await startPreview(root, inventory);
      console.log(`Preview: http://127.0.0.1:${server.address().port}/demo`);
    } else {
      if (mode === "--self-test") await runNegativeChecks(root);
      await smokePublicArtifact(root, inventory);
    }
  } catch (error) {
    console.error(`Public artifact rejected: ${String(error.message).split("\n", 1)[0]}`);
    process.exitCode = 1;
  }
}
