import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webDirectory = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repositoryRoot = path.resolve(webDirectory, "../..");
const testDataDirectory = path.join(repositoryRoot, ".clipforge-e2e");
const databasePath = path.join(testDataDirectory, "clipforge.db").replaceAll("\\", "/");
const pythonExecutable = path.join(repositoryRoot, ".venv", "Scripts", "python.exe");
const apiEnvironment = {
  ...process.env,
  CLIPFORGE_HOST: "127.0.0.1",
  CLIPFORGE_PORT: "8100",
  CLIPFORGE_ENVIRONMENT: "development",
  CLIPFORGE_WEB_ORIGIN: "http://127.0.0.1:3100",
  CLIPFORGE_DATA_DIR: testDataDirectory,
  CLIPFORGE_STORAGE_DIR: path.join(testDataDirectory, "media"),
  CLIPFORGE_DATABASE_URL: `sqlite:///${databasePath}`
};
const webEnvironment = {
  ...process.env,
  NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8100"
};
const servers = [];

function start(command, args, options) {
  const child = spawn(command, args, { ...options, stdio: "inherit" });
  servers.push(child);
  return child;
}

async function waitFor(url, child) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`Server exited before becoming ready: ${url}`);
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {
      // A refused connection is expected until the child server finishes starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Server did not become ready: ${url}`);
}

function stop(child) {
  if (!child.pid || child.exitCode !== null) return Promise.resolve();
  if (process.platform !== "win32") {
    child.kill("SIGTERM");
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    const killer = spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true
    });
    const timer = setTimeout(() => {
      killer.kill();
      child.kill();
      child.unref();
      resolve();
    }, 5_000);
    killer.once("error", () => {
      clearTimeout(timer);
      child.kill();
      child.unref();
      resolve();
    });
    killer.once("exit", () => {
      clearTimeout(timer);
      child.unref();
      resolve();
    });
  });
}

try {
  const api = start(
    pythonExecutable,
    ["-m", "uvicorn", "app.main:app", "--app-dir", "services/api", "--host", "127.0.0.1", "--port", "8100"],
    { cwd: repositoryRoot, env: apiEnvironment }
  );
  const web = start(
    process.execPath,
    ["./node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1", "--port", "3100"],
    { cwd: webDirectory, env: webEnvironment }
  );
  await Promise.all([
    waitFor("http://127.0.0.1:8100/api/v1/health", api),
    waitFor("http://127.0.0.1:3100", web)
  ]);

  const seed = start(
    pythonExecutable,
    [path.join(webDirectory, "e2e", "seed_candidates.py")],
    { cwd: repositoryRoot, env: apiEnvironment }
  );
  const seedExit = await new Promise((resolve, reject) => {
    seed.once("error", reject);
    seed.once("exit", (code) => resolve(code ?? 1));
  });
  if (seedExit !== 0) throw new Error(`Candidate E2E seed exited with code ${seedExit}`);

  const testRunner = spawn(
    process.execPath,
    ["./node_modules/@playwright/test/cli.js", "test"],
    { cwd: webDirectory, stdio: ["inherit", "pipe", "pipe"], env: process.env }
  );
  const exitCode = await new Promise((resolve, reject) => {
    let output = "";
    let summaryTimer;
    let summaryFinalized = false;
    const forward = (stream, destination) => {
      stream.on("data", (chunk) => {
        const text = chunk.toString();
        output += text;
        destination.write(text);
        if (/\d+ passed|\d+ failed/.test(output) && !summaryTimer) {
          summaryTimer = setTimeout(async () => {
            summaryFinalized = true;
            await stop(testRunner);
            resolve(/\d+ failed/.test(output) ? 1 : 0);
          }, 3_000);
        }
      });
    };
    forward(testRunner.stdout, process.stdout);
    forward(testRunner.stderr, process.stderr);
    testRunner.once("error", reject);
    testRunner.once("exit", (code, signal) => {
      clearTimeout(summaryTimer);
      if (summaryFinalized) return;
      if (signal) reject(new Error(`Playwright exited with ${signal}`));
      else resolve(code ?? 1);
    });
  });
  process.exitCode = exitCode;
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  await Promise.all(servers.map(stop));
  // Stop lingering Windows process handles after the reporters finish writing their results.
  process.exit(process.exitCode ?? 0);
}
