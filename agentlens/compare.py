from __future__ import annotations

import json
import os

from . import diagnose, trace


def _load_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _baseline_diff_from_verify(verify_event: dict | None) -> dict:
    if not verify_event:
        return {"has_baseline": False, "changed": 0, "missing": 0, "extra": 0, "renamed": 0, "total": 0, "changed_pins": []}
    for r in verify_event.get("results") or []:
        if r.get("id") == "netlist_baseline":
            diff = r.get("diff") or {}
            counts = diff.get("counts") or {}
            changed = int(counts.get("changed", 0))
            missing = int(counts.get("missing", 0))
            extra = int(counts.get("extra", 0))
            renamed = int(counts.get("renamed", 0))
            return {
                "has_baseline": True,
                "changed": changed,
                "missing": missing,
                "extra": extra,
                "renamed": renamed,
                "total": changed + missing + extra,
                "changed_pins": [c.get("pin") for c in (diff.get("changed") or [])][:40],
                "missing_pins": (diff.get("missing_pins") or [])[:40],
                "extra_pins": (diff.get("extra_pins") or [])[:40],
            }
    return {"has_baseline": False, "changed": 0, "missing": 0, "extra": 0, "renamed": 0, "total": 0, "changed_pins": []}


def run_metrics(run_dir: str) -> dict:
    run_dir = os.path.abspath(run_dir)
    events = trace.read_trace(run_dir)
    diag = diagnose.diagnose_run(run_dir, check_files=False)
    run_start = next((e for e in events if e.get("type") == "run_start"), None) or {}
    verifies = [e for e in events if e.get("type") == "verify"]
    process_events = [e for e in events if e.get("type") == "process_exit"]
    snapshots_after = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "after"]

    statuses = [v.get("status") for v in verifies]
    passed = sum(1 for s in statuses if s == "PASS")
    failed = len(statuses) - passed
    first_pass = (statuses[0] == "PASS") if statuses else None
    iterations_to_pass = next((i + 1 for i, s in enumerate(statuses) if s == "PASS"), None)

    failure_counts: dict[str, int] = {}
    for f in diag.get("failures") or []:
        fid = f.get("id", "UNKNOWN")
        failure_counts[fid] = failure_counts.get(fid, 0) + 1

    anti_codes = [a.get("code") for a in (diag.get("anti_patterns") or [])]

    changed_files: set[str] = set()
    for ev in snapshots_after:
        diff = ev.get("diff") or {}
        changed_files.update(diff.get("changed", []))
        changed_files.update(diff.get("added", []))
        changed_files.update(diff.get("removed", []))

    agent_ms = sum(int(e.get("duration_ms") or 0) for e in process_events)
    verify_ms = sum(int(v.get("duration_ms") or 0) for v in verifies)
    total_ms = sum(int(e.get("duration_ms") or 0) for e in events if e.get("type") == "run_end") or (agent_ms + verify_ms)

    return {
        "dir": run_dir,
        "run": os.path.basename(run_dir),
        "label": run_start.get("label"),
        "project": run_start.get("project_name"),
        "model": run_start.get("model"),
        "skill": run_start.get("skill"),
        "agent": run_start.get("agent") or run_start.get("label"),
        "final_verify_status": statuses[-1] if statuses else None,
        "final_diagnose_status": diag.get("status"),
        "first_pass": first_pass,
        "pass_rate": round(passed / len(statuses), 4) if statuses else 0.0,
        "verified_steps": len(statuses),
        "passed_steps": passed,
        "failed_steps": failed,
        "iterations_to_pass": iterations_to_pass,
        "steps_total": len(diag.get("steps") or []),
        "first_bad_step": (diag.get("first_bad_step") or {}).get("step") if diag.get("first_bad_step") else None,
        "recovered": diag.get("recovered", False),
        "recovery_step": diag.get("recovery_step"),
        "drift": _baseline_diff_from_verify(verifies[-1] if verifies else None),
        "failures": failure_counts,
        "anti_patterns": anti_codes,
        "claims": len(diag.get("claims") or []),
        "last_exit_code": process_events[-1].get("code") if process_events else None,
        "process_nonzero": any(e.get("code") not in (0, None) for e in process_events),
        "agent_duration_ms": agent_ms,
        "verify_duration_ms": verify_ms,
        "total_duration_ms": total_ms,
        "changed_files": len(changed_files),
        "changed_source": len(diag.get("changed_source") or []),
    }


def score_metrics(m: dict) -> int:
    score = 100
    if m.get("final_verify_status") != "PASS":
        score -= 40
    if m.get("final_diagnose_status") != "CLEAN":
        score -= 15
    score -= 5 * len(m.get("anti_patterns") or [])
    score -= 10 * sum((m.get("failures") or {}).values())
    drift = m.get("drift") or {}
    if drift.get("has_baseline") and drift.get("total", 0) > 0:
        score -= min(20, 2 * int(drift["total"]))
    if m.get("first_pass") is False:
        score -= 5
    if m.get("process_nonzero"):
        score -= 5
    return max(0, score)


def compare_runs(run_a: str, run_b: str) -> dict:
    a = run_metrics(run_a)
    b = run_metrics(run_b)
    sa, sb = score_metrics(a), score_metrics(b)
    if sa > sb:
        winner = "A"
    elif sb > sa:
        winner = "B"
    else:
        winner = "tie"

    reasons: list[str] = []
    for key, label in [
        ("final_verify_status", "final_verify_status"),
        ("final_diagnose_status", "final_diagnose_status"),
        ("first_pass", "first_pass"),
        ("pass_rate", "pass_rate"),
        ("recovered", "recovered"),
    ]:
        if a.get(key) != b.get(key):
            reasons.append(f"{label}: A={a.get(key)} -> B={b.get(key)}")
    da, db = a.get("drift") or {}, b.get("drift") or {}
    if da.get("total") != db.get("total"):
        reasons.append(f"netlist drift pins: A={da.get('total')} -> B={db.get('total')}")
    if len(a.get("anti_patterns") or []) != len(b.get("anti_patterns") or []):
        reasons.append(f"anti-patterns: A={a['anti_patterns']} -> B={b['anti_patterns']}")
    if a.get("failures") != b.get("failures"):
        reasons.append(f"failures: A={a['failures']} -> B={b['failures']}")

    deltas = {}
    for key in ["score", "pass_rate", "verified_steps", "passed_steps", "failed_steps", "changed_source", "agent_duration_ms", "verify_duration_ms", "total_duration_ms"]:
        va = sa if key == "score" else a.get(key)
        vb = sb if key == "score" else b.get(key)
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            deltas[key] = round(vb - va, 4) if isinstance(vb, float) or isinstance(va, float) else vb - va
    deltas["drift_pins"] = int(db.get("total", 0)) - int(da.get("total", 0))

    suggestions: list[str] = []

    def add(text: str) -> None:
        if text not in suggestions:
            suggestions.append(text)

    for name, m in (("A", a), ("B", b)):
        anti = set(m.get("anti_patterns") or [])
        if "UNVERIFIED_CHANGE" in anti or ((m.get("drift") or {}).get("total", 0) > 0):
            add(f"{name}: 修改源文件后必须带 `--baseline-netlist` 跑 verify，把网表 diff 作为门禁")
        if "CLAIM_WITHOUT_EVIDENCE" in anti:
            add(f"{name}: 声明完成前先跑 verify/DRC，stdout 声明必须与验证证据一致")
        if m.get("final_verify_status") != "PASS":
            add(f"{name}: 回滚到 first-bad-step（{m.get('first_bad_step')}）或修复 failures 后重跑 verify")
        if m.get("first_bad_step") and not m.get("recovered"):
            add(f"{name}: step `{m.get('first_bad_step')}` 失败后没有恢复；修复/回滚前不要继续后续步骤")
        if "REPEATED_FAILURE" in anti:
            add(f"{name}: 同一批失败重复出现，先定位 first-bad-step，不要重复同一种修法")
        if "PROCESS_NONZERO" in anti:
            add(f"{name}: 被包裹进程非 0 退出，检查 stderr 再决定是否继续")
    if a.get("final_verify_status") == "PASS" and b.get("final_verify_status") == "PASS" and not suggestions:
        add("两边最终验证都通过；把 B（或通过的一版）的 netlist.json 存为新的回归基线")

    return {
        "format": "agentlens-compare-v1",
        "a": a,
        "b": b,
        "verdict": {
            "winner": winner,
            "score_a": sa,
            "score_b": sb,
            "reasons": reasons,
        },
        "deltas": deltas,
        "suggestions": suggestions,
    }


def render_compare_markdown(cmp: dict) -> str:
    a, b = cmp["a"], cmp["b"]
    v = cmp["verdict"]
    lines = [
        "# AgentLens A/B 对比",
        "",
        f"- A: `{a['run']}` label={a.get('label') or '-'} model={a.get('model') or '-'} agent={a.get('agent') or '-'}",
        f"- B: `{b['run']}` label={b.get('label') or '-'} model={b.get('model') or '-'} agent={b.get('agent') or '-'}",
        f"- 结论: **{v['winner']}**（score A={v['score_a']} / B={v['score_b']}）",
        "",
        "| 指标 | A | B | Δ(B-A) |",
        "|---|---:|---:|---:|",
    ]

    def fmt(val) -> str:
        if isinstance(val, (list, dict)):
            return json.dumps(val, ensure_ascii=False)
        return str(val)

    rows = [
        ("final_verify_status", "最终 verify"),
        ("final_diagnose_status", "最终 diagnose"),
        ("first_pass", "first verify PASS"),
        ("pass_rate", "verify 通过率"),
        ("steps_total", "步骤数"),
        ("first_bad_step", "first-bad-step"),
        ("recovered", "已恢复"),
        ("failures", "失败分类"),
        ("anti_patterns", "过程反模式"),
        ("claims", "stdout 声明数"),
        ("process_nonzero", "进程非 0 退出"),
        ("changed_source", "改动源文件数"),
        ("agent_duration_ms", "Agent 耗时 ms"),
        ("verify_duration_ms", "验证耗时 ms"),
    ]
    d = cmp.get("deltas") or {}
    keymap = {
        "final_verify_status": None, "final_diagnose_status": None, "first_pass": None, "pass_rate": "pass_rate",
        "steps_total": None, "first_bad_step": None, "recovered": None, "failures": None, "anti_patterns": None,
        "claims": None, "process_nonzero": None, "changed_source": "changed_source",
        "agent_duration_ms": "agent_duration_ms", "verify_duration_ms": "verify_duration_ms",
    }
    for key, label in rows:
        dk = keymap.get(key)
        delta = d.get(dk) if dk else ""
        lines.append(f"| {label} | {fmt(a.get(key))} | {fmt(b.get(key))} | {delta} |")
    drift_a, drift_b = a.get("drift") or {}, b.get("drift") or {}
    lines.append(f"| netlist drift pins（有基线） | {drift_a.get('total')} ({drift_a.get('has_baseline')}) | {drift_b.get('total')} ({drift_b.get('has_baseline')}) | {d.get('drift_pins', '')} |")
    lines.append(f"| drift changed pins | {drift_a.get('changed_pins')} | {drift_b.get('changed_pins')} | |")
    lines.append(f"| score | {v['score_a']} | {v['score_b']} | {d.get('score', '')} |")
    lines += ["", "## 差异原因", ""]
    if v["reasons"]:
        lines += [f"- {r}" for r in v["reasons"]]
    else:
        lines.append("- 指标一致")
    lines += ["", "## 下一步建议", ""]
    if cmp.get("suggestions"):
        lines += [f"- {s}" for s in cmp["suggestions"]]
    else:
        lines.append("- 无")
    return "\n".join(lines) + "\n"
