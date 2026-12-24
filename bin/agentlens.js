#!/usr/bin/env node
// Thin Node launcher for AgentLens (optional). The core CLI is zero-dependency Python 3.
// Usage: node bin/agentlens.js <args...>   (or `npx .` / `npm link` then `agentlens ...`)
const { spawn } = require("node:child_process");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const py = process.env.AGENTLENS_PYTHON || (process.platform === "win32" ? "python" : "python3");
const env = { ...process.env };
env.PYTHONPATH = root + (env.PYTHONPATH ? path.delimiter + env.PYTHONPATH : "");
env.PYTHONIOENCODING = env.PYTHONIOENCODING || "utf-8";

const child = spawn(py, ["-m", "agentlens", ...process.argv.slice(2)], {
  cwd: process.cwd(),
  stdio: "inherit",
  env,
});
child.on("error", (err) => {
  console.error(`agentlens: failed to start python (${py}): ${err.message}`);
  process.exit(2);
});
child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code === null ? 2 : code);
  }
});
