import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFile, lstat, mkdir, mkdtemp, readFile, realpath, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkPublicArtifact, publicInputs, publicMedia, runNegativeChecks, smokePublicArtifact } from "./check-public-artifact.mjs";

const frontend = fileURLToPath(new URL("../", import.meta.url));
const publicPackages = ["next", "react", "react-dom", "@tailwindcss/postcss", "tailwindcss", "postcss", "typescript"];
const nextConfig = `
import { realpathSync, writeFileSync } from "node:fs";
import path from "node:path";

const dependencyRoot = realpathSync("node_modules");
function relativeWithin(root, resource) {
  const relative = path.relative(root, resource);
  if (relative && !path.isAbsolute(relative) && !relative.split(path.sep).includes("..")) {
    return relative.split(path.sep).join("/");
  }
}

export default {
  output: "export",
  productionBrowserSourceMaps: false,
  generateBuildId: async () => process.env.MCV2_PUBLIC_BUILD_ID,
  webpack(config, { isServer, nextRuntime }) {
    const compilerName = isServer ? nextRuntime : "client";
    config.plugins.push({ apply(compiler) {
      compiler.hooks.done.tap("PublicModuleInventory", stats => {
        const resources = new Set();
        function collect(modules) {
          for (const module of modules) {
            if (module.resource) {
              const resource = module.resource.split("?")[0];
              const dependency = relativeWithin(dependencyRoot, resource);
              const source = relativeWithin(process.cwd(), resource);
              resources.add(dependency ? "dependency/" + dependency : source ? "source/" + source : "outside");
            }
            if (module.modules) collect(module.modules);
          }
        }
        collect(stats.compilation.modules);
        writeFileSync("public-modules-" + compilerName + ".json", JSON.stringify([...resources].sort()));
      });
    }});
    return config;
  },
};
`;

async function build(negative) {
  const deps = await realpath(path.join(frontend, "node_modules"));
  const lock = JSON.parse(await readFile(path.join(frontend, "package-lock.json"), "utf8"));
  const versions = {};
  for (const name of publicPackages) {
    const { version } = JSON.parse(await readFile(path.join(deps, name, "package.json"), "utf8"));
    if (version !== lock.packages[`node_modules/${name}`]?.version) {
      throw new Error(`Installed ${name} does not match the frontend lockfile.`);
    }
    versions[name] = version;
  }

  const root = await mkdtemp(path.join(await realpath(tmpdir()), "mcv2-public-"));
  const linkedDeps = path.join(root, "node_modules");
  let linked = false;
  try {
    const digest = createHash("sha256").update(nextConfig).update(JSON.stringify(versions));
    for (const input of publicInputs) {
      const source = path.join(frontend, input);
      if (!(await lstat(source)).isFile() || await realpath(source) !== source) {
        throw new Error(`Expected a regular public build input: ${input}`);
      }
      const destination = path.join(root, input);
      await mkdir(path.dirname(destination), { recursive: true });
      await copyFile(source, destination);
      digest.update(input).update(await readFile(destination));
    }
    for (const media of publicMedia) {
      const source = path.join(frontend, media);
      if (!(await lstat(source)).isFile() || await realpath(source) !== source) {
        throw new Error(`Expected a regular public media file: ${media}`);
      }
      const destination = path.join(root, media);
      await mkdir(path.dirname(destination), { recursive: true });
      await copyFile(source, destination);
      digest.update(media).update(await readFile(destination));
    }
    await writeFile(path.join(root, "package.json"), JSON.stringify({
      name: "maintenance-copilot-public-build", private: true, type: "module", dependencies: versions,
    }));
    await writeFile(path.join(root, "next.config.mjs"), nextConfig);
    await symlink(deps, linkedDeps, process.platform === "win32" ? "junction" : "dir");
    linked = true;

    const env = Object.fromEntries(["PATH", "SystemRoot", "WINDIR"].flatMap(key =>
      process.env[key] === undefined ? [] : [[key, process.env[key]]],
    ));
    const result = spawnSync(process.execPath, [path.join(deps, "next/dist/bin/next"), "build", "--webpack"], {
      cwd: root,
      env: { ...env, TEMP: root, TMP: root, TMPDIR: root, NEXT_TELEMETRY_DISABLED: "1",
        NEXT_PUBLIC_MAINTENANCE_REPLAY_EXPORT: "1", MCV2_PUBLIC_BUILD_ID: digest.digest("hex").slice(0, 32) },
      stdio: "inherit",
      timeout: 180_000,
    });
    if (result.error || result.status !== 0) throw new Error("The isolated Next.js export failed.");

    const inventory = await checkPublicArtifact(root);
    await smokePublicArtifact(root, inventory);
    if (negative) await runNegativeChecks(root);
    await writeFile(path.join(root, "public-inventory.json"), JSON.stringify(inventory, null, 2) + "\n");
    await rm(linkedDeps);
    linked = false;
    console.log(`Verified build directory: ${root}`);
    console.log(`Static output: ${path.join(root, "out")}`);
    console.log(`Files: ${inventory.files.length}; inventory SHA-256: ${inventory.sha256}`);
  } catch (error) {
    if (linked) await rm(linkedDeps);
    await rm(root, { recursive: true, force: true });
    throw error;
  }
}

const args = process.argv.slice(2);
if (args.length > 1 || args.some(arg => arg !== "--self-test")) {
  console.error("Usage: npm run build:public -- [--self-test]");
  process.exitCode = 2;
} else {
  try {
    await build(args.includes("--self-test"));
  } catch (error) {
    console.error(`Public export rejected: ${String(error.message).split("\n", 1)[0]}`);
    process.exitCode = 1;
  }
}
