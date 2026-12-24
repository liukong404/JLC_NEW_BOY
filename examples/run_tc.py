"""Run AgentLens test cases TC1-TC4 (and optional TC5 local reference board) end-to-end.

Usage (from repo root, needs lceda-pro running/available for the bridge):
    python examples/run_tc.py
    python examples/run_tc.py --with-ref4
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
WORK = os.path.join(ROOT, "runs")
FIXTURE = os.path.join(ROOT, "fixtures", "mini_board")
AGENTS = os.path.join(ROOT, "examples", "mock_agents.py")


def run_cli(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [PY, "-m", "agentlens", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def read_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def fresh_board(name: str) -> str:
    dst = os.path.join(WORK, name, "board")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copytree(FIXTURE, dst)
    return dst


class Checker:
    def __init__(self) -> None:
        self.results: list[dict] = []

    def check(self, case: str, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append({"case": case, "check": name, "ok": bool(ok), "detail": detail})
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {case}: {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)


def tc_baseline(chk: Checker) -> str:
    board = fresh_board("shared")
    out = os.path.join(WORK, "shared", "baseline.json")
    p = run_cli(["verify", "--project", board, "--strict", "--save-netlist", out, "--json"])
    ok = p.returncode == 0 and os.path.exists(out)
    chk.check("SETUP", "baseline netlist from fixture (strict format validate + netlist probe)", ok, f"rc={p.returncode}")
    return out


def tc1(chk: Checker, baseline: str) -> str:
    board = fresh_board("tc1")
    run_dir = os.path.join(WORK, "tc1", "run")
    p = run_cli(
        [
            "record", "--run", run_dir, "--project", board, "--baseline-netlist", baseline,
            "--label", "tc1-good", "--model", "mock", "--skill", "none", "--agent", "read-only",
            "--", PY, AGENTS, "inspect", "--project", "{project}",
        ]
    )
    diag = read_json(os.path.join(run_dir, "diagnose.json")) if os.path.exists(os.path.join(run_dir, "diagnose.json")) else {}
    verify = read_json(os.path.join(run_dir, "verify.json")) if os.path.exists(os.path.join(run_dir, "verify.json")) else {}
    chk.check("TC1", "record exit 0", p.returncode == 0, f"rc={p.returncode}")
    chk.check("TC1", "verify PASS", verify.get("status") == "PASS", str(verify.get("status")))
    chk.check("TC1", "diagnose CLEAN / 0 anti-patterns", diag.get("status") == "CLEAN" and not diag.get("anti_patterns"), str(diag.get("status")))
    # report artifacts
    md = os.path.join(WORK, "tc1", "report.md")
    html = os.path.join(WORK, "tc1", "report.html")
    p1 = run_cli(["report", "--run", run_dir, "--format", "md", "--out", md])
    p2 = run_cli(["report", "--run", run_dir, "--format", "html", "--out", html])
    chk.check("TC1", "report md/html rendered", p1.returncode == 0 and p2.returncode == 0 and os.path.getsize(md) > 200 and os.path.getsize(html) > 500, f"md={os.path.getsize(md) if os.path.exists(md) else 0} html={os.path.getsize(html) if os.path.exists(html) else 0}")
    return run_dir


def tc2(chk: Checker, baseline: str) -> tuple[str, str]:
    board = fresh_board("tc2")
    run_dir = os.path.join(WORK, "tc2", "run")
    p = run_cli(
        [
            "record", "--run", run_dir, "--project", board, "--baseline-netlist", baseline,
            "--label", "tc2-naive", "--model", "mock", "--skill", "none", "--agent", "mock-agent-v1",
            "--", PY, AGENTS, "naive_fix", "--project", "{project}", "--claim",
        ]
    )
    diag = read_json(os.path.join(run_dir, "diagnose.json")) if os.path.exists(os.path.join(run_dir, "diagnose.json")) else {}
    failure_ids = [f.get("id") for f in diag.get("failures") or []]
    anti_codes = [a.get("code") for a in diag.get("anti_patterns") or []]
    drift = next((f for f in diag.get("failures") or [] if f.get("id") == "NETLIST_DRIFT"), {})
    chk.check("TC2", "record exit 1 (issue detected)", p.returncode == 1, f"rc={p.returncode}")
    chk.check("TC2", "diagnose reports NETLIST_DRIFT", "NETLIST_DRIFT" in failure_ids, str(failure_ids))
    chk.check("TC2", "drift pins localized", sorted(drift.get("changed_pins") or []) == ["R1.2", "R2.1"], str(drift.get("changed_pins")))
    chk.check("TC2", "claims without evidence detected", "CLAIM_WITHOUT_EVIDENCE" in anti_codes, str(anti_codes))
    # standalone diagnose CLI agrees + exit 1
    pd = run_cli(["diagnose", "--run", run_dir, "--json"])
    chk.check("TC2", "diagnose CLI exit 1", pd.returncode == 1, f"rc={pd.returncode}")
    # drift view across baseline / good / bad runs
    good_netlist = os.path.join(WORK, "tc1", "run", "netlist.json")
    bad_netlist = os.path.join(run_dir, "netlist.json")
    out = os.path.join(WORK, "tc2", "drift.json")
    pdr = run_cli(["drift", "--netlist", baseline, "--netlist", good_netlist, "--netlist", bad_netlist, "--out", out, "--json"])
    dd = read_json(out) if os.path.exists(out) else {}
    chk.check("TC2", "drift CLI finds 2 unstable pins", pdr.returncode == 1 and dd.get("unstable_count") == 2, f"rc={pdr.returncode} unstable={dd.get('unstable_count')}")
    return run_dir, board


def tc3(chk: Checker, baseline: str) -> None:
    board_a = fresh_board("tc3_a")
    run_a = os.path.join(WORK, "tc3_a", "run")
    pa = run_cli(
        [
            "record", "--run", run_a, "--project", board_a, "--baseline-netlist", baseline,
            "--label", "tc3-A-naive", "--model", "mock", "--skill", "none", "--agent", "mock-agent-v1",
            "--", PY, AGENTS, "naive_fix", "--project", "{project}", "--claim",
        ]
    )
    board_b = fresh_board("tc3_b")
    run_b = os.path.join(WORK, "tc3_b", "run")
    pb = run_cli(
        [
            "record", "--run", run_b, "--project", board_b, "--baseline-netlist", baseline,
            "--label", "tc3-B-careful", "--model", "mock", "--skill", "netlist-gate", "--agent", "mock-agent-v2",
            "--", PY, AGENTS, "careful_fix", "--project", "{project}",
        ]
    )
    cmp_md = os.path.join(WORK, "tc3", "compare.md")
    pc = run_cli(["compare", run_a, run_b, "--out", cmp_md, "--require-b-better", "--json"])
    cmp = json.loads(pc.stdout) if pc.stdout.strip().startswith("{") else {}
    verdict = cmp.get("verdict") or {}
    chk.check("TC3", "A record exit 1 / B record exit 0", pa.returncode == 1 and pb.returncode == 0, f"A={pa.returncode} B={pb.returncode}")
    chk.check("TC3", "compare picks B (--require-b-better exit 0)", pc.returncode == 0 and verdict.get("winner") == "B", f"rc={pc.returncode} verdict={verdict}")
    chk.check("TC3", "compare quantifies drift delta", (cmp.get("deltas") or {}).get("drift_pins") == -2, str((cmp.get("deltas") or {}).get("drift_pins")))
    chk.check("TC3", "compare gives next-step suggestion", any("baseline" in s or "verify" in s for s in (cmp.get("suggestions") or [])), str((cmp.get("suggestions") or [])[:1]))
    chk.check("TC3", "compare markdown written", os.path.exists(cmp_md) and os.path.getsize(cmp_md) > 300)
    run_cli(["report", "--run", run_b, "--format", "md", "--out", os.path.join(WORK, "tc3_b", "report.md")])
    run_cli(["report", "--run", run_a, "--format", "md", "--out", os.path.join(WORK, "tc3_a", "report.md")])

    # iteration + recovery demo with multi-step harness
    board_i = fresh_board("tc3_iter")
    run_i = os.path.join(WORK, "tc3_iter", "run")
    plan = os.path.join(ROOT, "examples", "plans", "iterate_recovery.json")
    pi = run_cli(
        [
            "run", "--run", run_i, "--project", board_i, "--plan", plan,
            "--baseline-netlist", baseline, "--label", "tc3-iterate", "--model", "mock",
        ]
    )
    diag = read_json(os.path.join(run_i, "diagnose.json")) if os.path.exists(os.path.join(run_i, "diagnose.json")) else {}
    fbs = diag.get("first_bad_step") or {}
    chk.check("TC3", "iterate run exit 0 (recovered)", pi.returncode == 0, f"rc={pi.returncode}")
    chk.check("TC3", "first-bad-step=naive_fix, recovered at restore", fbs.get("step") == "naive_fix" and diag.get("recovered") is True and diag.get("recovery_step") == "restore", f"fbs={fbs.get('step')} recovered={diag.get('recovered')} at={diag.get('recovery_step')}")
    chk.check("TC3", "4 steps recorded with per-step verify", len(diag.get("steps") or []) == 4 and all(s.get("verify_status") in ("PASS", "FAIL", "ERROR") for s in diag.get("steps") or []), str([(s["step"], s["verify_status"]) for s in diag.get("steps") or []]))
    run_cli(["report", "--run", run_i, "--format", "html", "--out", os.path.join(WORK, "tc3_iter", "report.html")])


def tc4(chk: Checker, tc1_run: str) -> None:
    os.makedirs(os.path.join(WORK, "tc4"), exist_ok=True)
    # (a) missing project
    p = run_cli(["verify", "--project", os.path.join(WORK, "tc4", "does-not-exist")])
    chk.check("TC4", "missing project -> exit 2 + clear error", p.returncode == 2 and "not found" in (p.stdout + p.stderr), f"rc={p.returncode} out={p.stdout.strip()[:120]}")
    # (b) bad baseline netlist
    bad = os.path.join(WORK, "tc4", "bad_baseline.json")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write('{"foo": 1}')
    p = run_cli(["verify", "--project", os.path.join(WORK, "shared", "board"), "--baseline-netlist", bad])
    chk.check("TC4", "bad baseline -> exit 2 + clear error", p.returncode == 2 and "not an agentlens netlist" in (p.stdout + p.stderr), f"rc={p.returncode}")
    # (c) missing run / missing trace
    p = run_cli(["diagnose", "--run", os.path.join(WORK, "tc4", "no-run")])
    chk.check("TC4", "missing trace -> exit 2", p.returncode == 2 and "trace.jsonl" in (p.stdout + p.stderr), f"rc={p.returncode}")
    # (d) tampered verify.json
    tampered = os.path.join(WORK, "tc4", "tampered_run")
    if os.path.exists(tampered):
        shutil.rmtree(tampered)
    shutil.copytree(tc1_run, tampered)
    vp = os.path.join(tampered, "verify.json")
    with open(vp, "r", encoding="utf-8") as fh:
        obj = json.load(fh)
    obj["status"] = "FAIL"
    with open(vp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    p = run_cli(["diagnose", "--run", tampered, "--json"])
    chk.check("TC4", "tampered verify.json -> exit 2 INTEGRITY_ERROR", p.returncode == 2 and "INTEGRITY_ERROR" in p.stdout, f"rc={p.returncode}")
    # (e) missing artifact netlist.json
    missing = os.path.join(WORK, "tc4", "missing_netlist")
    if os.path.exists(missing):
        shutil.rmtree(missing)
    shutil.copytree(tc1_run, missing)
    os.remove(os.path.join(missing, "netlist.json"))
    p = run_cli(["diagnose", "--run", missing, "--json"])
    chk.check("TC4", "missing netlist.json -> exit 2", p.returncode == 2 and "netlist.json" in p.stdout, f"rc={p.returncode}")
    # (f) project changed after run (snapshot hash mismatch)
    proj = fresh_board("tc4_proj")
    proj_run = os.path.join(WORK, "tc4", "proj_run")
    if os.path.exists(proj_run):
        shutil.rmtree(proj_run)
    shutil.copytree(tc1_run, proj_run)
    tpath = os.path.join(proj_run, "trace.jsonl")
    lines = []
    with open(tpath, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                ev = json.loads(line)
                if ev.get("type") == "run_start":
                    ev["project"] = proj
                lines.append(ev)
    with open(tpath, "w", encoding="utf-8", newline="\n") as fh:
        for ev in lines:
            fh.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")
    with open(os.path.join(proj, "sch", "Schematic1", "P1.esch2"), "a", encoding="utf-8") as fh:
        fh.write("\n")
    p = run_cli(["diagnose", "--run", proj_run, "--json"])
    chk.check("TC4", "project modified after run -> exit 2", p.returncode == 2 and "快照哈希不符" in p.stdout, f"rc={p.returncode}")
    # (g) broken source: verify should FAIL (not silently pass)
    broken = fresh_board("tc4_broken")
    with open(os.path.join(broken, "sch", "Schematic1", "P1.esch2"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("this is not a valid esch2 source\n")
    p = run_cli(["verify", "--project", broken, "--strict", "--no-netlist", "--json"])
    rep = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
    chk.check("TC4", "broken source -> verify FAIL/ERROR (no silent pass)", p.returncode in (1, 2) and rep.get("status") in ("FAIL", "ERROR"), f"rc={p.returncode} status={rep.get('status')}")


def tc5(chk: Checker, baseline: str | None = None) -> None:
    ref4 = os.path.join(ROOT, "fixtures", "_work", "ref4")
    ref4_baseline = os.path.join(ROOT, "fixtures", "_work", "ref4_netlist.json")
    if not (os.path.isdir(ref4) and os.path.exists(ref4_baseline)):
        chk.check("TC5", "local reference board present (skipped: fixtures/_work/ref4 not found)", True, "local-only")
        return
    run_dir = os.path.join(WORK, "tc5", "run")
    t0 = time.time()
    p = run_cli(
        [
            "record", "--run", run_dir, "--project", ref4, "--baseline-netlist", ref4_baseline,
            "--label", "tc5-ref4-294parts", "--model", "none", "--skill", "none", "--agent", "read-only",
            "--", PY, "-c", "print('tc5: read-only verification of local 294-part reference board')",
        ],
        timeout=900,
    )
    elapsed = round(time.time() - t0, 2)
    diag = read_json(os.path.join(run_dir, "diagnose.json")) if os.path.exists(os.path.join(run_dir, "diagnose.json")) else {}
    verify = read_json(os.path.join(run_dir, "verify.json")) if os.path.exists(os.path.join(run_dir, "verify.json")) else {}
    netlist = read_json(os.path.join(run_dir, "netlist.json")) if os.path.exists(os.path.join(run_dir, "netlist.json")) else {}
    stats = netlist.get("stats") or {}
    trace_events = []
    with open(os.path.join(run_dir, "trace.jsonl"), "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                trace_events.append(json.loads(line))
    verify_event = next((e for e in reversed(trace_events) if e.get("type") == "verify"), {})
    chk.check("TC5", "ref4 record exit 0", p.returncode == 0, f"rc={p.returncode} elapsed={elapsed}s")
    chk.check("TC5", "ref4 netlist stats 294 components / 717 pins / 98 nets", stats.get("components") == 294 and stats.get("pins") == 717 and stats.get("nets") == 98, str(stats))
    chk.check("TC5", "ref4 diagnose CLEAN (lenient format validate)", diag.get("status") == "CLEAN", str(diag.get("status")))
    netlist_result = next((r for r in (verify.get("results") or []) if r.get("id") == "netlist"), {})
    probe_ms = int(netlist_result.get("probe_elapsed_ms") or 0)
    chk.check("TC5", "ref4 EDA-side netlist probe <= 15s", 0 < probe_ms <= 15000, f"probe_elapsed_ms={probe_ms} (end-to-end verify_ms={verify_event.get('duration_ms')})")
    print(f"[TC5] timing: probe={probe_ms}ms  end-to-end verify={verify_event.get('duration_ms')}ms  record={round(elapsed,2)}s")
    evidence = {
        "case": "TC5",
        "project": "local 294-part reference board (not redistributed)",
        "netlist_stats": stats,
        "verify_status": verify.get("status"),
        "diagnose_status": diag.get("status"),
        "verify_duration_ms": verify_event.get("duration_ms"),
        "probe_elapsed_ms": probe_ms,
        "record_elapsed_s": elapsed,
        "artifacts": {k: v for k, v in (next((e for e in reversed(trace_events) if e.get("type") == "run_end"), {}).get("artifacts") or {}).items()},
    }
    with open(os.path.join(WORK, "tc5", "evidence.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(evidence, fh, ensure_ascii=False, indent=2, sort_keys=True)
    print(f"[TC5] evidence -> {os.path.join(WORK, 'tc5', 'evidence.json')}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AgentLens TC1-TC5 runner")
    ap.add_argument("--with-ref4", action="store_true", help="also run TC5 on the local (non-redistributed) reference board")
    ap.add_argument("--keep", action="store_true", help="do not clean runs/ before starting")
    ap.add_argument("--only", default=None, help="comma list of cases, e.g. tc1,tc2")
    args = ap.parse_args(argv)

    only = set(x.strip().lower() for x in args.only.split(",")) if args.only else None
    if not args.keep and os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK, exist_ok=True)
    chk = Checker()
    print(f"AgentLens TC runner — workdir={WORK} python={PY}")
    baseline = tc_baseline(chk)
    tc1_run = None
    if only is None or "tc1" in only:
        tc1_run = tc1(chk, baseline)
    if only is None or "tc2" in only:
        tc2(chk, baseline)
    if only is None or "tc3" in only:
        tc3(chk, baseline)
    if only is None or "tc4" in only:
        if tc1_run is None:
            tc1_run = os.path.join(WORK, "tc1", "run")
        if not os.path.exists(tc1_run):
            tc1_run = tc1(chk, baseline)
        tc4(chk, tc1_run)
    if (only is None and args.with_ref4) or (only and "tc5" in only):
        tc5(chk)

    failed = [r for r in chk.results if not r["ok"]]
    print("\n===== SUMMARY =====")
    print(f"checks: {len(chk.results)}  passed: {len(chk.results) - len(failed)}  failed: {len(failed)}")
    if failed:
        for r in failed:
            print(f"  FAILED {r['case']} :: {r['check']} :: {r['detail']}")
    summary_path = os.path.join(WORK, "tc_summary.json")
    with open(summary_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"results": chk.results, "failed": len(failed)}, fh, ensure_ascii=False, indent=2)
    print(f"summary -> {summary_path}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
