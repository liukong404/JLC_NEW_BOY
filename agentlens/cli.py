from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

from . import __version__, diagnose, lceda, netlist, trace, verify


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def _load_baseline(cli: str, baseline_netlist: str | None, baseline_project: str | None) -> dict | None:
    if baseline_netlist and baseline_project:
        raise ValueError("use only one of --baseline-netlist / --baseline-project")
    if baseline_netlist:
        with open(baseline_netlist, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ValueError(f"not an agentlens netlist: {baseline_netlist}")
        return data
    if baseline_project:
        probe = lceda.extract_netlist_probe(cli, baseline_project)
        return netlist.canonicalize(probe, project=os.path.basename(os.path.abspath(baseline_project)))
    return None


def _cmd_doctor(args) -> int:
    try:
        info = lceda.doctor(args.cli)
        _print_json(info)
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_snapshot(args) -> int:
    try:
        files = trace.snapshot_project(args.project)
        out = {"format": "agentlens-snapshot-v1", "project": os.path.basename(os.path.abspath(args.project)), "files": files}
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True)
        _print_json({"files": len(files), "out": args.out})
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_verify(args) -> int:
    try:
        cli = lceda.find_cli(args.cli)
        baseline = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        report, nl = verify.verify_project(
            cli,
            args.project,
            baseline=baseline,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
        )
        if args.save_netlist and nl is not None:
            with open(args.save_netlist, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(nl, fh, ensure_ascii=False, indent=2, sort_keys=True)
        if args.json:
            _print_json(report)
        else:
            print(f"verify: {report['status']}  project={report['project']}")
            for r in report["results"]:
                extra = ""
                if r.get("id") == "netlist" and r.get("stats"):
                    extra = f" stats={r['stats']}"
                if r.get("id") == "netlist_baseline":
                    extra = f" counts={(r.get('diff') or {}).get('counts')}"
                if r.get("id") == "format_validate":
                    extra = f" files={len(r.get('files') or [])}"
                print(f"  - {r.get('id')}: {r.get('status')}{extra}")
        return verify.exit_code_for(report["status"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_diagnose(args) -> int:
    try:
        diag = diagnose.diagnose_run(args.run)
        if args.json:
            _print_json(diag)
        else:
            print(f"diagnose: {diag['status']}  verify={diag.get('verify_status')}")
            for a in diag.get("anti_patterns", []):
                print(f"  ! [{a.get('severity')}] {a.get('code')}: {a.get('message')}")
            for f in diag.get("failures", []):
                print(f"  x {f.get('id')}: {f.get('message')}")
            for s in diag.get("suggestions", []):
                print(f"  -> {s}")
        return diagnose.exit_code_for(diag)
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_record(args) -> int:
    cmd = list(args.command or [])
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        _print_json({"ok": False, "error": "no command given; usage: agentlens record --run DIR --project PATH -- <command...>"})
        return 2
    try:
        cli = lceda.find_cli(args.cli)
        project = os.path.abspath(args.project)
        if not os.path.isdir(project):
            raise ValueError(f"project directory not found: {project}")
        baseline = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        run_dir = os.path.abspath(args.run)
        os.makedirs(run_dir, exist_ok=True)
        tw = trace.TraceWriter(run_dir)

        before = trace.snapshot_project(project)
        tw.append(
            {
                "type": "run_start",
                "project": project,
                "cmd": cmd,
                "model": args.model,
                "skill": args.skill,
                "label": args.label,
            }
        )
        tw.append({"type": "snapshot", "phase": "before", "files": before})

        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        duration_ms = int((time.time() - t0) * 1000)
        with open(os.path.join(run_dir, "stdout.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(proc.stdout or "")
        with open(os.path.join(run_dir, "stderr.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(proc.stderr or "")
        tw.append(
            {
                "type": "process_exit",
                "code": proc.returncode,
                "duration_ms": duration_ms,
                "stdout": "stdout.txt",
                "stderr": "stderr.txt",
            }
        )
        if proc.stdout:
            sys.stdout.write(proc.stdout)
        if proc.stderr:
            sys.stderr.write(proc.stderr)

        after = trace.snapshot_project(project)
        diff = trace.snapshot_diff(before, after)
        tw.append({"type": "snapshot", "phase": "after", "files": after, "diff": diff})

        report, nl = verify.verify_project(
            cli,
            project,
            baseline=baseline,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
        )
        with open(os.path.join(run_dir, "verify.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)
        if nl is not None:
            with open(os.path.join(run_dir, "netlist.json"), "w", encoding="utf-8", newline="\n") as fh:
                json.dump(nl, fh, ensure_ascii=False, indent=2, sort_keys=True)
        tw.append({"type": "verify", "status": report["status"], "results": report["results"]})

        diag = diagnose.diagnose_run(run_dir)
        with open(os.path.join(run_dir, "diagnose.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(diag, fh, ensure_ascii=False, indent=2, sort_keys=True)

        print(f"[agentlens] run={run_dir}")
        print(f"[agentlens] process_exit={proc.returncode} changed={diff['changed'] + diff['added'] + diff['removed']}")
        print(f"[agentlens] verify={report['status']} diagnose={diag['status']}")
        if report["status"] == "PASS" and diag["status"] == "CLEAN":
            return 0
        if report["status"] == "ERROR":
            return 2
        return 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agentlens",
        description="AgentLens: observe -> verify -> diagnose -> iterate for AI-generated hardware projects.",
    )
    p.add_argument("--version", action="version", version=f"agentlens {__version__}")
    sub = p.add_subparsers(dest="cmd")

    d = sub.add_parser("doctor", help="check lceda-pro CLI availability")
    d.add_argument("--cli", default=None)
    d.set_defaults(func=_cmd_doctor)

    s = sub.add_parser("snapshot", help="hash every file in a project directory")
    s.add_argument("--project", required=True)
    s.add_argument("--out", default=None)
    s.set_defaults(func=_cmd_snapshot)

    v = sub.add_parser("verify", help="run deterministic verifiers (format validate + netlist + baseline diff)")
    v.add_argument("--project", required=True)
    v.add_argument("--baseline-netlist", default=None)
    v.add_argument("--baseline-project", default=None)
    v.add_argument("--cli", default=None)
    v.add_argument("--strict", action="store_true", help="format validate without --lenient")
    v.add_argument("--no-format", action="store_true")
    v.add_argument("--no-netlist", action="store_true")
    v.add_argument("--save-netlist", default=None)
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=_cmd_verify)

    dg = sub.add_parser("diagnose", help="read a recorded run and diagnose process anti-patterns / failures")
    dg.add_argument("--run", required=True)
    dg.add_argument("--json", action="store_true")
    dg.set_defaults(func=_cmd_diagnose)

    r = sub.add_parser("record", help="wrap a command, snapshot project before/after, verify, diagnose")
    r.add_argument("--run", required=True)
    r.add_argument("--project", required=True)
    r.add_argument("--baseline-netlist", default=None)
    r.add_argument("--baseline-project", default=None)
    r.add_argument("--cli", default=None)
    r.add_argument("--model", default=None)
    r.add_argument("--skill", default=None)
    r.add_argument("--label", default=None)
    r.add_argument("--strict", action="store_true")
    r.add_argument("--no-format", action="store_true")
    r.add_argument("--no-netlist", action="store_true")
    r.add_argument("command", nargs=argparse.REMAINDER)
    r.set_defaults(func=_cmd_record)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        return 130
