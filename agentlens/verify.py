from __future__ import annotations

import os

from . import lceda, netlist

SOURCE_EXTS = (".esch2", ".epcb2")


def _find_source_files(project: str) -> list[str]:
    out: list[str] = []
    for root, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for name in names:
            if name.lower().endswith(SOURCE_EXTS):
                out.append(os.path.join(root, name))
    return sorted(out)


def verifier_format(cli: str, project: str, lenient: bool = True) -> dict:
    files = _find_source_files(project)
    if not files:
        return {"id": "format_validate", "status": "INCONCLUSIVE", "summary": "no .esch2/.epcb2 files found", "files": []}
    details: list[dict] = []
    any_fail = False
    any_error = False
    for f in files:
        rel = os.path.relpath(f, project).replace(os.sep, "/")
        args = ["format", "validate", "--file", f, "--max-problems", "5"]
        if lenient:
            args.append("--lenient")
        try:
            env = lceda.run_cli(cli, args, timeout=120)
            val = env.get("value") or {}
            summary = val.get("summary") or {}
            if not env.get("ok"):
                any_error = True
                status = "ERROR"
            elif val.get("ok"):
                status = "PASS"
            else:
                any_fail = True
                status = "FAIL"
            details.append(
                {
                    "file": rel,
                    "status": status,
                    "errors": summary.get("error", 0),
                    "warnings": summary.get("warning", 0),
                    "problems": [
                        {
                            "severity": p.get("severity"),
                            "code": p.get("code"),
                            "message": p.get("message"),
                            "fileLine": p.get("fileLine"),
                            "type": p.get("type"),
                        }
                        for p in (val.get("problems") or [])[:5]
                    ],
                }
            )
        except Exception as exc:  # CLI error on this file
            any_error = True
            details.append({"file": rel, "status": "ERROR", "error": str(exc)})
    status = "ERROR" if any_error else ("FAIL" if any_fail else "PASS")
    return {"id": "format_validate", "status": status, "lenient": lenient, "files": details}


def verifier_netlist(cli: str, project: str, baseline: dict | None = None) -> tuple[list[dict], dict | None]:
    try:
        probe = lceda.extract_netlist_probe(cli, project)
        nl = netlist.canonicalize(probe, project=os.path.basename(os.path.abspath(project)))
    except Exception as exc:
        return [{"id": "netlist", "status": "ERROR", "error": str(exc)}], None
    results: list[dict] = [
        {
            "id": "netlist",
            "status": "PASS",
            "stats": nl.get("stats"),
            "duplicates": nl.get("duplicates") or [],
            "probe_elapsed_ms": probe.get("elapsedMs") if isinstance(probe, dict) else None,
        }
    ]
    if baseline is not None:
        diff = netlist.diff_netlists(baseline, nl)
        results.append(
            {
                "id": "netlist_baseline",
                "status": "PASS" if diff["equivalent"] else "FAIL",
                "diff": diff,
            }
        )
    return results, nl


def overall_status(results: list[dict]) -> str:
    statuses = [r.get("status") for r in results]
    if any(s == "ERROR" for s in statuses):
        return "ERROR"
    if any(s == "FAIL" for s in statuses):
        return "FAIL"
    if any(s == "INCONCLUSIVE" for s in statuses):
        return "INCONCLUSIVE"
    if statuses and all(s == "PASS" for s in statuses):
        return "PASS"
    return "INCONCLUSIVE"


def exit_code_for(status: str) -> int:
    return {"PASS": 0, "FAIL": 1}.get(status, 2)


def verify_project(
    cli: str,
    project: str,
    baseline: dict | None = None,
    lenient: bool = True,
    do_format: bool = True,
    do_netlist: bool = True,
) -> tuple[dict, dict | None]:
    """Run the deterministic verifier suite. Returns (report, canonical_netlist_or_None)."""
    project = os.path.abspath(project)
    if not os.path.isdir(project):
        raise ValueError(f"project directory not found: {project}")
    results: list[dict] = []
    if do_format:
        results.append(verifier_format(cli, project, lenient=lenient))
    nl = None
    if do_netlist:
        nres, nl = verifier_netlist(cli, project, baseline=baseline)
        results.extend(nres)
    status = overall_status(results)
    report = {
        "format": "agentlens-verify-v1",
        "project": os.path.basename(project),
        "status": status,
        "results": results,
    }
    return report, nl
