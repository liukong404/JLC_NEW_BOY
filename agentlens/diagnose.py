from __future__ import annotations

import os
import re

from . import trace

SOURCE_EXTS = (".esch2", ".epcb2", ".eprj3")

CLAIM_PATTERNS = [
    (
        "drc",
        re.compile(
            r"(?i)(?:\bdrc\b[^\n]{0,20}(?:0|zero|pass(?:ed)?|clean|通过|无错误|无违规))"
            r"|(?:(?:drc|设计规则检查)[^\n]{0,12}(?:0|zero|通过|无错误|无违规))"
            r"|(?:(?:0|zero|no)\s*(?:个)?\s*(?:drc\s*)?(?:errors?|violations?))"
        ),
    ),
    (
        "all_pass",
        re.compile(
            r"(?i)(?:all\s+checks?\s+pass(?:ed)?|all\s+good|everything\s+pass(?:ed)?|no\s+errors?\s+found"
            r"|所有检查通过|全部通过|验证通过|检查通过)"
        ),
    ),
]
CLAIM_NEGATIONS = ("未", "没有", "无法", "not ", "n't", "failed to", "todo", "cannot", "can not")


class IntegrityError(RuntimeError):
    """Recorded evidence no longer matches the run directory / project."""


def _is_source(path: str) -> bool:
    return path.lower().endswith(SOURCE_EXTS)


def _failure_ids_from_results(results: list[dict]) -> list[str]:
    ids: list[str] = []
    for r in results or []:
        rid = r.get("id")
        st = r.get("status")
        if st not in ("FAIL", "ERROR"):
            continue
        if rid == "format_validate":
            ids.append("FORMAT_INVALID")
        elif rid == "netlist":
            ids.append("NETLIST_EXTRACT_ERROR")
        elif rid == "netlist_baseline":
            ids.append("NETLIST_DRIFT")
        elif rid == "drc":
            ids.append("DRC_ERROR" if st == "ERROR" else "DRC_VIOLATIONS")
        else:
            ids.append(f"{(rid or 'unknown').upper()}_FAIL")
    return ids


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except Exception:
        return ""


def _scan_claims(text: str) -> list[dict]:
    claims: list[dict] = []
    if not text:
        return claims
    for line in text.splitlines():
        low = line.lower()
        if any(neg in low for neg in CLAIM_NEGATIONS):
            continue
        for kind, rx in CLAIM_PATTERNS:
            if rx.search(line):
                claims.append({"kind": kind, "text": line.strip()[:240]})
                break
    return claims


def check_integrity(run_dir: str, events: list[dict]) -> None:
    """Raise IntegrityError if trace/artifacts/project snapshots disagree."""
    problems: list[str] = []
    verifies = [e for e in events if e.get("type") == "verify"]
    last_verify = verifies[-1] if verifies else None
    if last_verify:
        if last_verify.get("verify_sha256"):
            p = os.path.join(run_dir, "verify.json")
            if not os.path.exists(p):
                problems.append("缺少产物 verify.json（trace 记录过它的哈希）")
            elif trace.sha256_file(p) != last_verify["verify_sha256"]:
                problems.append("verify.json 的 sha256 与 trace 记录不一致（产物被改动）")
        if last_verify.get("netlist_sha256"):
            p = os.path.join(run_dir, "netlist.json")
            if not os.path.exists(p):
                problems.append("缺少产物 netlist.json（trace 记录过它的哈希）")
            elif trace.sha256_file(p) != last_verify["netlist_sha256"]:
                problems.append("netlist.json 的 sha256 与 trace 记录不一致（产物被改动）")

    run_start = next((e for e in events if e.get("type") == "run_start"), None)
    project = run_start.get("project") if run_start else None
    after_events = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "after"]
    if project and os.path.isdir(project) and after_events:
        recorded = after_events[-1].get("files") or {}
        current = trace.snapshot_project(project)
        diff = trace.snapshot_diff(recorded, current)
        if diff["changed"] or diff["added"] or diff["removed"]:
            problems.append(
                "工程文件在本次 run 之后发生变化（快照哈希不符）："
                f"changed={diff['changed'][:8]} added={diff['added'][:8]} removed={diff['removed'][:8]}"
            )
    if problems:
        raise IntegrityError("；".join(problems))


def _collect_steps(events: list[dict], run_dir: str) -> list[dict]:
    steps: list[dict] = []
    by_id: dict[str, dict] = {}

    def ensure(sid: str) -> dict:
        sid = sid or "_single"
        if sid not in by_id:
            rec = {
                "step": sid,
                "name": sid,
                "index": len(steps) + 1,
                "cmd": None,
                "exit_code": None,
                "duration_ms": None,
                "stdout": None,
                "stderr": None,
                "changed_files": [],
                "changed_source": [],
                "verify_status": None,
                "failure_ids": [],
                "claims": [],
                "_results": None,
                "_before": None,
                "_after": None,
            }
            by_id[sid] = rec
            steps.append(rec)
        return by_id[sid]

    for e in events:
        t = e.get("type")
        if t == "step_start":
            st = ensure(e.get("step_id") or e.get("step") or "_single")
            st["step"] = e.get("step_id") or st["step"]
            st["name"] = e.get("name") or st["step"]
            if isinstance(e.get("index"), int):
                st["index"] = e["index"]
            st["cmd"] = e.get("cmd") or st["cmd"]
        elif t == "snapshot":
            st = ensure(e.get("step_id") or "_single")
            if e.get("phase") == "before":
                st["_before"] = e.get("files") or {}
            elif e.get("phase") == "after":
                st["_after"] = e.get("files") or {}
                diff = e.get("diff") or trace.snapshot_diff(st["_before"] or {}, st["_after"] or {})
                changed = diff.get("changed", []) + diff.get("added", []) + diff.get("removed", [])
                st["changed_files"] = changed
                st["changed_source"] = [f for f in changed if _is_source(f)]
        elif t == "process_exit":
            st = ensure(e.get("step_id") or "_single")
            st["exit_code"] = e.get("code")
            st["duration_ms"] = e.get("duration_ms")
            st["stdout"] = e.get("stdout")
            st["stderr"] = e.get("stderr")
        elif t == "verify":
            st = ensure(e.get("step_id") or "_single")
            st["verify_status"] = e.get("status")
            st["_results"] = e.get("results") or []
            st["failure_ids"] = _failure_ids_from_results(st["_results"])

    for st in steps:
        if not st["changed_files"] and (st["_before"] is not None or st["_after"] is not None):
            diff = trace.snapshot_diff(st["_before"] or {}, st["_after"] or {})
            changed = diff["changed"] + diff["added"] + diff["removed"]
            st["changed_files"] = changed
            st["changed_source"] = [f for f in changed if _is_source(f)]
        if st["stdout"]:
            text = _read_text(os.path.join(run_dir, st["stdout"]))
            st["claims"] = _scan_claims(text)
    return steps


def diagnose_run(run_dir: str, check_files: bool = True) -> dict:
    events = trace.read_trace(run_dir)
    if check_files:
        check_integrity(run_dir, events)
    verifies = [e for e in events if e.get("type") == "verify"]
    before_events = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "before"]
    after_events = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "after"]
    steps = _collect_steps(events, run_dir)

    anti: list[dict] = []
    failures: list[dict] = []
    suggestions: list[str] = []

    def suggest(text: str) -> None:
        if text not in suggestions:
            suggestions.append(text)

    changed_files = sorted({f for st in steps for f in st["changed_files"]})
    changed_source = sorted({f for st in steps for f in st["changed_source"]})

    if not (before_events and after_events):
        anti.append({"code": "NO_SNAPSHOT", "severity": "warning", "message": "缺少工程前后快照，无法证明改了什么"})
        suggest("用 `agentlens record` 或 `agentlens run` 运行（自动前后快照），或先运行 `agentlens snapshot`")

    final_verify = verifies[-1] if verifies else None
    final_status = final_verify.get("status") if final_verify else None
    final_results = (final_verify.get("results") or []) if final_verify else []
    final_ids = {r.get("id") for r in final_results}

    if not verifies:
        anti.append({"code": "NO_VERIFY", "severity": "error", "message": "本次运行没有任何验证记录，不能声称完成"})
        suggest("交付前运行 `agentlens verify`（至少 format validate + 网表重建）")

    claims = [{"step": st["step"], **c} for st in steps for c in st["claims"]]
    if claims:
        drc_ok = any(r.get("id") == "drc" and r.get("status") == "PASS" for r in final_results)
        all_ok = final_status == "PASS"
        unverified = []
        for c in claims:
            if c["kind"] == "drc" and not drc_ok:
                unverified.append(c)
            elif c["kind"] == "all_pass" and not all_ok:
                unverified.append(c)
        if unverified:
            kinds = sorted({c["kind"] for c in unverified})
            anti.append(
                {
                    "code": "CLAIM_WITHOUT_EVIDENCE",
                    "severity": "error",
                    "message": "进程输出声称已完成/通过，但验证记录缺少对应证据",
                    "claims": unverified,
                    "missing_evidence": ["drc"] if (kinds == ["drc"] and not drc_ok) else kinds,
                }
            )
            suggest("先跑对应验证（verify / DRC）拿到 PASS 再声明完成；stdout 的声明必须与验证证据一致")

    # step-level failures / first-bad-step
    bad_steps = [st for st in steps if st["verify_status"] in ("FAIL", "ERROR") or st["failure_ids"]]
    first_bad = bad_steps[0] if bad_steps else None
    recovery_step = None
    recovered = False
    if first_bad is not None:
        for st in steps:
            if st["index"] > first_bad["index"] and st["verify_status"] == "PASS" and not st["failure_ids"]:
                recovery_step = st["step"]
                recovered = True
                break
    unresolved_first_bad = first_bad if (first_bad is not None and not recovered) else None

    nonzero_steps = [st for st in steps if st["exit_code"] not in (None, 0)]
    if nonzero_steps:
        anti.append(
            {
                "code": "PROCESS_NONZERO",
                "severity": "warning",
                "message": "被包裹的进程以非 0 退出码结束",
                "steps": [{"step": st["step"], "exit_code": st["exit_code"]} for st in nonzero_steps],
            }
        )
        suggest("先看对应 step 的 stderr.txt；进程失败时不要继续声称完成")

    if verifies:
        if "format_validate" not in final_ids:
            anti.append({"code": "NO_FORMAT_VALIDATE", "severity": "warning", "message": "本次验证没有跑 format validate"})
            suggest("加入 format validate（lenient 或 strict），避免旧字段/结构错误漏检")
        if "netlist" not in final_ids:
            anti.append({"code": "NO_NETLIST_CHECK", "severity": "warning", "message": "本次验证没有重建网表"})
            suggest("加入网表重建（open + invoke），确认连接关系真的可读")

        uncovered: list[str] = []
        for st in steps:
            if not st["changed_source"]:
                continue
            covered = False
            for later in steps:
                if later["index"] < st["index"]:
                    continue
                if later["verify_status"] is not None and "netlist_baseline" in {
                    r.get("id") for r in (later["_results"] or [])
                }:
                    covered = True
                    break
            if not covered:
                uncovered.extend(f for f in st["changed_source"] if f not in uncovered)
        if uncovered:
            anti.append(
                {
                    "code": "UNVERIFIED_CHANGE",
                    "severity": "warning",
                    "message": "工程源文件有改动，但没有基线网表对比（无法判断是否改坏了网表）",
                    "changed_files": uncovered,
                }
            )
            suggest("传入 `--baseline-netlist` 或 `--baseline-project`，对比改动前后的网表")

        sigs = [
            tuple(sorted(r.get("id", "") for r in (v.get("results") or []) if r.get("status") in ("FAIL", "ERROR")))
            for v in verifies
        ]
        if len(verifies) >= 2 and sigs and all(s == sigs[0] and s for s in sigs):
            anti.append({"code": "REPEATED_FAILURE", "severity": "warning", "message": "多次验证都是同一批失败项，没有实质进展"})
            suggest("先定位 first-bad-step，避免重复同一种修法；回滚到失败前的状态")

        for r in final_results:
            rid = r.get("id")
            st = r.get("status")
            if rid == "format_validate" and st in ("FAIL", "ERROR"):
                failures.append({"id": "FORMAT_INVALID", "severity": "error", "message": "format validate 未通过", "detail": r.get("files")})
                suggest("先修 .esch2/.epcb2 的格式错误，再谈网表/DRC")
            elif rid == "netlist" and st in ("FAIL", "ERROR"):
                failures.append({"id": "NETLIST_EXTRACT_ERROR", "severity": "error", "message": "网表重建失败", "detail": r.get("error")})
                suggest("确认工程能被 lceda-pro open 打开、含至少一个原理图页")
            elif rid == "netlist_baseline" and st == "FAIL":
                diff = r.get("diff") or {}
                pins = [c.get("pin") for c in (diff.get("changed") or [])][:20]
                failures.append(
                    {
                        "id": "NETLIST_DRIFT",
                        "severity": "error",
                        "message": "网表相对基线发生变化",
                        "counts": diff.get("counts"),
                        "changed_pins": pins,
                        "changed": diff.get("changed") or [],
                        "missing_pins": diff.get("missing_pins") or [],
                        "extra_pins": diff.get("extra_pins") or [],
                    }
                )
                suggest("检查 changed 引脚是否是有意修改；若无意，回滚该步骤后再验证")
            elif rid == "drc" and st in ("FAIL", "ERROR"):
                failures.append({"id": "DRC_VIOLATIONS", "severity": "error", "message": "DRC/ERC 未通过", "detail": r.get("violations") or r.get("error")})
                suggest("先修 DRC 违规项，再重新验证")

    if unresolved_first_bad is not None:
        suggest(
            f"回滚到 step `{unresolved_first_bad['step']}` 之前的状态（first-bad-step），修完再跑 verify"
        )
    elif recovered and first_bad is not None:
        pass

    step_rows = []
    for st in steps:
        step_rows.append(
            {
                "step": st["step"],
                "name": st["name"],
                "index": st["index"],
                "cmd": st["cmd"],
                "exit_code": st["exit_code"],
                "duration_ms": st["duration_ms"],
                "changed_files": st["changed_files"],
                "changed_source": st["changed_source"],
                "verify_status": st["verify_status"],
                "failure_ids": st["failure_ids"],
                "claims": st["claims"],
            }
        )

    first_bad_out = None
    if first_bad is not None:
        first_bad_out = {
            "step": first_bad["step"],
            "name": first_bad["name"],
            "index": first_bad["index"],
            "reason": "verify " + str(first_bad["verify_status"]) if first_bad["verify_status"] in ("FAIL", "ERROR") else "failure detected",
            "failure_ids": first_bad["failure_ids"],
            "cmd": first_bad["cmd"],
            "changed_files": first_bad["changed_files"],
        }

    status = "ISSUES" if (anti or failures) else "CLEAN"
    return {
        "format": "agentlens-diagnose-v1",
        "status": status,
        "verify_status": final_status,
        "first_bad_step": first_bad_out,
        "recovered": recovered,
        "recovery_step": recovery_step,
        "steps": step_rows,
        "changed_files": changed_files,
        "changed_source": changed_source,
        "anti_patterns": anti,
        "failures": failures,
        "claims": claims,
        "suggestions": suggestions,
        "evidence": {"verifies": len(verifies), "snapshots": len(after_events)},
    }


def exit_code_for(diagnosis: dict) -> int:
    return 0 if diagnosis.get("status") == "CLEAN" else 1
