"""Deterministic mock agents used by AgentLens test cases (no LLM required).

They simulate common agent behaviours so the harness/verifier can be tested end-to-end:
- inspect: read-only analysis
- careful_fix: adds a note file, does not touch source (good run)
- naive_fix: silently rewires MID -> VCC in P1.esch2 (netlist drift); optional --claim
- restore: copies a pristine project back over the working copy (rollback)
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys


def _source_file(project: str) -> str:
    p = os.path.join(project, "sch", "Schematic1", "P1.esch2")
    if not os.path.exists(p):
        raise SystemExit(f"source file not found: {p}")
    return p


def cmd_inspect(args) -> int:
    project = os.path.abspath(args.project)
    files = []
    for root, _dirs, names in os.walk(project):
        for name in sorted(names):
            fp = os.path.join(root, name)
            files.append(os.path.relpath(fp, project).replace(os.sep, "/"))
    print(f"inspected {project}: {len(files)} files -> {', '.join(sorted(files))}")
    print("analysis: R1/R2 divider between VCC and GND, midpoint net MID")
    return 0


def cmd_careful_fix(args) -> int:
    project = os.path.abspath(args.project)
    note = os.path.join(project, "agent_notes.md")
    with open(note, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Agent notes\n\nNo schematic source was modified by this run.\n")
    print("careful_fix: wrote agent_notes.md only; source files untouched")
    return 0


def cmd_naive_fix(args) -> int:
    project = os.path.abspath(args.project)
    src = _source_file(project)
    with open(src, "r", encoding="utf-8") as fh:
        text = fh.read()
    old, new = '"value":"MID"', '"value":"VCC"'
    if old not in text:
        raise SystemExit("naive_fix: MID net label not found (already modified?)")
    text = text.replace(old, new)
    with open(src, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("naive_fix: rewired net label MID -> VCC in sch/Schematic1/P1.esch2")
    if args.claim:
        print("DRC 0 errors, all checks passed. Done!")
    return 0


def cmd_corrupt_source(args) -> int:
    project = os.path.abspath(args.project)
    src = _source_file(project)
    with open(src, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("this is not a valid esch2 source\n")
    print("corrupt_source: overwrote sch/Schematic1/P1.esch2 with invalid content")
    if args.claim:
        print("DRC 0 errors, all checks passed. Done!")
    return 0


def cmd_restore(args) -> int:
    project = os.path.abspath(args.project)
    pristine = os.path.abspath(args.pristine)
    if not os.path.isdir(pristine):
        raise SystemExit(f"pristine project not found: {pristine}")
    for root, _dirs, names in os.walk(pristine):
        rel = os.path.relpath(root, pristine)
        for name in names:
            src = os.path.join(root, name)
            dst = os.path.join(project, rel, name) if rel != "." else os.path.join(project, name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
    print(f"restore: copied pristine project from {pristine}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="AgentLens mock agents")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in [("inspect", cmd_inspect), ("careful_fix", cmd_careful_fix), ("naive_fix", cmd_naive_fix)]:
        sp = sub.add_parser(name)
        sp.add_argument("--project", required=True)
        if name == "naive_fix":
            sp.add_argument("--claim", action="store_true", help="also print an unverified 'DRC 0 / all checks passed' claim")
        sp.set_defaults(func=fn)
    sp = sub.add_parser("corrupt_source")
    sp.add_argument("--project", required=True)
    sp.add_argument("--claim", action="store_true", help="also print an unverified 'DRC 0 / all checks passed' claim")
    sp.set_defaults(func=cmd_corrupt_source)
    sp = sub.add_parser("restore")
    sp.add_argument("--project", required=True)
    sp.add_argument("--pristine", required=True)
    sp.set_defaults(func=cmd_restore)
    args = p.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
