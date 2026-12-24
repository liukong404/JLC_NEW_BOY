#!/usr/bin/env python3
"""Build a self-contained HTML viewer (search + filters + pagination) from contest-repos.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build contest radar HTML viewer")
    parser.add_argument("--data", default="docs/research/contest-radar/contest-repos.json")
    parser.add_argument("--template", default="tools/contest-radar/viewer_template.html")
    parser.add_argument("--out", default="docs/research/contest-radar/index.html")
    args = parser.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = Path(args.template).read_text(encoding="utf-8")
    if "__DATA__" not in template:
        raise SystemExit("template is missing __DATA__ placeholder")
    html = template.replace("__DATA__", payload)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"built {out} ({out.stat().st_size} bytes, {len(data.get('repos', []))} repos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
