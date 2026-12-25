from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, compare, diagnose, lceda, mcp, netlist, report, runner, trace, verify, web


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)


def _load_baseline(cli: str, baseline_netlist: str | None, baseline_project: str | None) -> tuple[dict | None, str | None]:
    if baseline_netlist and baseline_project:
        raise ValueError("use only one of --baseline-netlist / --baseline-project")
    if baseline_netlist:
        with open(baseline_netlist, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ValueError(f"not an agentlens netlist: {baseline_netlist}")
        return data, "netlist:" + os.path.abspath(baseline_netlist)
    if baseline_project:
        probe = lceda.extract_netlist_probe(cli, baseline_project)
        return netlist.canonicalize(probe, project=os.path.basename(os.path.abspath(baseline_project))), "project:" + os.path.abspath(baseline_project)
    return None, None


def _load_netlists_from_paths(paths: list[str]) -> list[dict]:
    out = []
    for p in paths:
        with open(p, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ValueError(f"not an agentlens netlist: {p}")
        out.append(data)
    return out


def _cmd_doctor(args) -> int:
    try:
        info = lceda.doctor(args.cli)
        info["agentlens"] = __version__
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
        baseline, _ = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        report_, nl = verify.verify_project(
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
            _print_json(report_)
        else:
            print(f"verify: {report_['status']}  project={report_['project']}")
            for r in report_["results"]:
                extra = ""
                if r.get("id") == "netlist" and r.get("stats"):
                    extra = f" stats={r['stats']}"
                if r.get("id") == "netlist_baseline":
                    extra = f" counts={(r.get('diff') or {}).get('counts')}"
                if r.get("id") == "format_validate":
                    extra = f" files={len(r.get('files') or [])}"
                print(f"  - {r.get('id')}: {r.get('status')}{extra}")
        return verify.exit_code_for(report_["status"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _print_diagnose_text(diag: dict) -> None:
    print(f"diagnose: {diag['status']}  verify={diag.get('verify_status')}")
    fbs = diag.get("first_bad_step")
    if fbs:
        print(f"  first-bad-step: {fbs.get('step')} ({fbs.get('reason')}) failures={fbs.get('failure_ids')}")
        if diag.get("recovered"):
            print(f"  recovered at: {diag.get('recovery_step')}")
    for a in diag.get("anti_patterns", []):
        print(f"  ! [{a.get('severity')}] {a.get('code')}: {a.get('message')}")
        for c in (a.get("claims") or [])[:3]:
            print(f"      claim[{c.get('kind')}]: {c.get('text')}")
    for f in diag.get("failures", []):
        extra = f" pins={f.get('changed_pins')}" if f.get("changed_pins") else ""
        print(f"  x {f.get('id')}: {f.get('message')}{extra}")
    for s in diag.get("suggestions", []):
        print(f"  -> {s}")


def _cmd_diagnose(args) -> int:
    try:
        diag = diagnose.diagnose_run(args.run, check_files=not args.no_integrity)
        if args.json:
            _print_json(diag)
        else:
            _print_diagnose_text(diag)
        return diagnose.exit_code_for(diag)
    except diagnose.IntegrityError as exc:
        _print_json({"ok": False, "code": "INTEGRITY_ERROR", "error": str(exc)})
        return 2
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _print_run_summary(result: dict, echo: bool = False) -> None:
    if echo:
        return
    v = result.get("verify") or {}
    d = result.get("diagnose") or {}
    print(f"[agentlens] run={result['run']}")
    print(f"[agentlens] steps={len(result.get('steps') or [])} exit_code={result['exit_code']}")
    print(f"[agentlens] verify={v.get('status')} diagnose={d.get('status')}")
    fbs = d.get("first_bad_step")
    if fbs:
        print(f"[agentlens] first-bad-step={fbs.get('step')} recovered={d.get('recovered')} recovery_step={d.get('recovery_step')}")
    for f in d.get("failures") or []:
        print(f"[agentlens] failure={f.get('id')} pins={f.get('changed_pins')}")
    for a in d.get("anti_patterns") or []:
        print(f"[agentlens] anti-pattern={a.get('code')}")
    for s in d.get("suggestions") or []:
        print(f"[agentlens] next: {s}")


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
        baseline, bsource = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        steps = [{"id": "command", "name": "agent-command", "cmd": cmd}]
        result = runner.execute_steps(
            args.run,
            project,
            steps,
            cli,
            baseline=baseline,
            baseline_source=bsource,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
            model=args.model,
            skill=args.skill,
            label=args.label,
            agent=args.agent,
            echo=True,
            overwrite=args.overwrite,
        )
        if args.json:
            summary = {k: result[k] for k in ("format", "run", "exit_code", "verify", "diagnose", "steps", "duration_ms")}
            _print_json(summary)
        else:
            _print_run_summary(result, echo=False)
        return int(result["exit_code"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_run(args) -> int:
    try:
        cli = lceda.find_cli(args.cli)
        project = os.path.abspath(args.project)
        plan = runner.load_plan(args.plan)
        baseline, bsource = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        result = runner.execute_steps(
            args.run,
            project,
            plan["steps"],
            cli,
            baseline=baseline,
            baseline_source=bsource,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
            model=args.model or plan.get("model"),
            skill=args.skill or plan.get("skill"),
            label=args.label or plan.get("name"),
            agent=args.agent or plan.get("agent"),
            stop_on_fail=args.stop_on_fail,
            echo=False,
            overwrite=args.overwrite,
        )
        if args.json:
            summary = {k: result[k] for k in ("format", "run", "exit_code", "verify", "diagnose", "steps", "duration_ms", "stopped_early")}
            _print_json(summary)
        else:
            _print_run_summary(result)
        return int(result["exit_code"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_compare(args) -> int:
    try:
        cmp = compare.compare_runs(args.run_a, args.run_b)
        md = compare.render_compare_markdown(cmp)
        if args.out:
            out = os.path.abspath(args.out)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(_dumps(cmp) + "\n" if out.lower().endswith(".json") else md)
            if args.json:
                _print_json(cmp)
            else:
                print(f"compare: winner={cmp['verdict']['winner']} score A={cmp['verdict']['score_a']} B={cmp['verdict']['score_b']} -> {out}")
        elif args.json:
            _print_json(cmp)
        else:
            sys.stdout.write(md)
        if args.require_b_better and cmp["verdict"]["winner"] != "B":
            return 1
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_drift(args) -> int:
    try:
        paths: list[str] = list(args.netlist or [])
        for run_dir in args.run or []:
            paths.append(os.path.join(os.path.abspath(run_dir), "netlist.json"))
        if len(paths) < 2:
            raise ValueError("drift needs at least 2 netlists (--netlist f1 --netlist f2 ... or --run dir1 --run dir2 ...)")
        netlists = _load_netlists_from_paths(paths)
        result = netlist.drift(netlists)
        result = {"format": "agentlens-drift-v1", "sources": paths, **result}
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2, sort_keys=True)
        if args.json:
            _print_json(result)
        else:
            print(
                f"drift: runs={result['runs']} pins_total={result['pins_total']} stable={result['stable_count']} unstable={result['unstable_count']}"
            )
            for u in result["unstable"][:20]:
                print(f"  ~ {u['pin']}: values={u['values']} support={u['support']} missing={u['missing']}")
        return 0 if result["unstable_count"] == 0 else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_report(args) -> int:
    try:
        rep = report.build_report(args.run)
        fmt = (args.format or "md").lower()
        if fmt in ("md", "markdown"):
            text = report.render_markdown(rep)
        elif fmt == "html":
            text = report.render_html(rep)
        elif fmt == "json":
            text = report.render_json(rep)
        else:
            raise ValueError(f"unsupported format: {args.format}")
        if args.out:
            out = os.path.abspath(args.out)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            print(f"report: {fmt} -> {out}")
        else:
            sys.stdout.write(text)
        return 0
    except diagnose.IntegrityError as exc:
        _print_json({"ok": False, "code": "INTEGRITY_ERROR", "error": str(exc)})
        return 2
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_mcp(args) -> int:
    try:
        cli = lceda.find_cli(args.cli) if args.cli else args.cli
    except Exception:
        cli = None
    return mcp.serve(cli=cli)


def _cmd_serve(args) -> int:
    try:
        return web.serve(args.runs, host=args.host, port=args.port, open_browser=args.open)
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
    dg.add_argument("--no-integrity", action="store_true", help="skip artifact hash / project snapshot integrity checks")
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
    r.add_argument("--agent", default=None)
    r.add_argument("--label", default=None)
    r.add_argument("--strict", action="store_true")
    r.add_argument("--no-format", action="store_true")
    r.add_argument("--no-netlist", action="store_true")
    r.add_argument("--overwrite", action="store_true")
    r.add_argument("--json", action="store_true")
    r.add_argument("command", nargs=argparse.REMAINDER)
    r.set_defaults(func=_cmd_record)

    rn = sub.add_parser("run", help="multi-step harness: execute a plan of agent steps, verifying after each step")
    rn.add_argument("--run", required=True)
    rn.add_argument("--project", required=True)
    rn.add_argument("--plan", required=True, help="JSON plan: {name, agent, steps:[{id, cmd:[...]}]}")
    rn.add_argument("--baseline-netlist", default=None)
    rn.add_argument("--baseline-project", default=None)
    rn.add_argument("--cli", default=None)
    rn.add_argument("--model", default=None)
    rn.add_argument("--skill", default=None)
    rn.add_argument("--agent", default=None)
    rn.add_argument("--label", default=None)
    rn.add_argument("--strict", action="store_true")
    rn.add_argument("--no-format", action="store_true")
    rn.add_argument("--no-netlist", action="store_true")
    rn.add_argument("--stop-on-fail", action="store_true", help="stop after first step whose process or verify fails")
    rn.add_argument("--overwrite", action="store_true")
    rn.add_argument("--json", action="store_true")
    rn.set_defaults(func=_cmd_run)

    cp = sub.add_parser("compare", help="A/B compare two recorded runs (metrics, verdict, next-step suggestions)")
    cp.add_argument("run_a")
    cp.add_argument("run_b")
    cp.add_argument("--out", default=None, help="write markdown (or JSON if *.json)")
    cp.add_argument("--json", action="store_true")
    cp.add_argument("--require-b-better", action="store_true", help="exit 1 unless B wins")
    cp.set_defaults(func=_cmd_compare)

    dr = sub.add_parser("drift", help="N-way netlist drift: pins that get different nets across netlists")
    dr.add_argument("--netlist", action="append", default=None)
    dr.add_argument("--run", action="append", default=None, help="run directory containing netlist.json")
    dr.add_argument("--out", default=None)
    dr.add_argument("--json", action="store_true")
    dr.set_defaults(func=_cmd_drift)

    rp = sub.add_parser("report", help="render a deterministic report (md/html/json) for a recorded run")
    rp.add_argument("--run", required=True)
    rp.add_argument("--format", default="md", choices=["md", "markdown", "html", "json"])
    rp.add_argument("--out", default=None)
    rp.set_defaults(func=_cmd_report)

    mc = sub.add_parser("mcp", help="run an MCP stdio server exposing AgentLens tools to AI agents")
    mc.add_argument("--cli", default=None)
    mc.set_defaults(func=_cmd_mcp)

    sv = sub.add_parser("ui", aliases=["serve"], help="start the local read-only web dashboard for recorded runs")
    sv.add_argument("--runs", default="runs", help="directory containing recorded run folders (default: runs)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--open", action="store_true", help="open the dashboard in the default browser")
    sv.set_defaults(func=_cmd_serve)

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
