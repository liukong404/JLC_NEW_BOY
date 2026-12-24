from __future__ import annotations

import hashlib
import json
import os
import time

IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv"}
TRACE_SCHEMA = "agentlens-trace-v1"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def sha256_json(obj) -> str:
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256_text(payload)


def snapshot_project(path: str) -> dict[str, dict]:
    """Hash every file under a project directory -> {relpath: {sha256, size}}."""
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise ValueError(f"project directory not found: {path}")
    files: dict[str, dict] = {}
    for root, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        for name in sorted(names):
            fp = os.path.join(root, name)
            rel = os.path.relpath(fp, path).replace(os.sep, "/")
            files[rel] = {"sha256": sha256_file(fp), "size": os.path.getsize(fp)}
    return files


def snapshot_diff(before: dict, after: dict) -> dict:
    before = before or {}
    after = after or {}
    changed = sorted(k for k in before if k in after and before[k].get("sha256") != after[k].get("sha256"))
    added = sorted(k for k in after if k not in before)
    removed = sorted(k for k in before if k not in after)
    return {"changed": changed, "added": added, "removed": removed}


class TraceWriter:
    def __init__(self, run_dir: str):
        self.run_dir = os.path.abspath(run_dir)
        os.makedirs(self.run_dir, exist_ok=True)
        self.path = os.path.join(self.run_dir, "trace.jsonl")

    def append(self, event: dict) -> dict:
        event = {"ts": now_iso(), **event}
        with open(self.path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        return event


def read_trace(run_dir: str) -> list[dict]:
    path = os.path.join(os.path.abspath(run_dir), "trace.jsonl")
    if not os.path.exists(path):
        raise FileNotFoundError(f"trace.jsonl not found in {run_dir}")
    events = []
    with open(path, "r", encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception as exc:
                raise ValueError(f"bad trace line {i}: {exc}") from exc
    return events


def write_trace(run_dir: str, events: list[dict]) -> str:
    """Write a trace.jsonl from events (used by tests and tooling)."""
    os.makedirs(run_dir, exist_ok=True)
    path = os.path.join(os.path.abspath(run_dir), "trace.jsonl")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    return path
