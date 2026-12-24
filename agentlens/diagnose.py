from __future__ import annotations

from . import trace

SOURCE_EXTS = (".esch2", ".epcb2", ".eprj3")


def _is_source(path: str) -> bool:
    return path.lower().endswith(SOURCE_EXTS)


def diagnose_run(run_dir: str) -> dict:
    events = trace.read_trace(run_dir)
    verifies = [e for e in events if e.get("type") == "verify"]
    before_events = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "before"]
    after_events = [e for e in events if e.get("type") == "snapshot" and e.get("phase") == "after"]

    anti: list[dict] = []
    failures: list[dict] = []
    suggestions: list[str] = []
    changed_files: list[str] = []
    changed_source: list[str] = []

    if before_events and after_events:
        diff = trace.snapshot_diff(before_events[-1].get("files") or {}, after_events[-1].get("files") or {})
        changed_files = diff["changed"] + diff["added"] + diff["removed"]
        changed_source = [f for f in changed_files if _is_source(f)]
    else:
        anti.append({"code": "NO_SNAPSHOT", "severity": "warning", "message": "缺少工程前后快照，无法证明改了什么"})
        suggestions.append("用 `agentlens record` 运行（自动前后快照），或先运行 `agentlens snapshot`")

    if not verifies:
        anti.append({"code": "NO_VERIFY", "severity": "error", "message": "本次运行没有任何验证记录，不能声称完成"})
        suggestions.append("交付前运行 `agentlens verify`（至少 format validate + 网表重建）")
        return {
            "format": "agentlens-diagnose-v1",
            "status": "ISSUES",
            "verify_status": None,
            "changed_files": changed_files,
            "anti_patterns": anti,
            "failures": failures,
            "suggestions": suggestions,
        }

    last = verifies[-1]
    results = last.get("results") or []
    verifier_ids = {r.get("id") for r in results}

    if "format_validate" not in verifier_ids:
        anti.append({"code": "NO_FORMAT_VALIDATE", "severity": "warning", "message": "本次验证没有跑 format validate"})
        suggestions.append("加入 format validate（lenient 或 strict），避免旧字段/结构错误漏检")
    if "netlist" not in verifier_ids:
        anti.append({"code": "NO_NETLIST_CHECK", "severity": "warning", "message": "本次验证没有重建网表"})
        suggestions.append("加入网表重建（open + invoke），确认连接关系真的可读")
    if changed_source and "netlist_baseline" not in verifier_ids:
        anti.append(
            {
                "code": "UNVERIFIED_CHANGE",
                "severity": "warning",
                "message": "工程源文件有改动，但没有基线网表对比（无法判断是否改坏了网表）",
                "changed_files": changed_source,
            }
        )
        suggestions.append("传入 `--baseline-netlist` 或 `--baseline-project`，对比改动前后的网表")

    for r in results:
        rid = r.get("id")
        st = r.get("status")
        if rid == "format_validate" and st in ("FAIL", "ERROR"):
            failures.append({"id": "FORMAT_INVALID", "severity": "error", "message": "format validate 未通过", "detail": r.get("files")})
            suggestions.append("先修 .esch2/.epcb2 的格式错误，再谈网表/DRC")
        elif rid == "netlist" and st in ("FAIL", "ERROR"):
            failures.append({"id": "NETLIST_EXTRACT_ERROR", "severity": "error", "message": "网表重建失败", "detail": r.get("error")})
            suggestions.append("确认工程能被 lceda-pro open 打开、含至少一个原理图页")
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
                }
            )
            suggestions.append("检查 changed 引脚是否是有意修改；若无意，回滚该步骤后再验证")

    if len(verifies) >= 2:
        sigs = [
            tuple(sorted(r.get("id", "") for r in (v.get("results") or []) if r.get("status") in ("FAIL", "ERROR")))
            for v in verifies
        ]
        if sigs and all(s == sigs[0] and s for s in sigs):
            anti.append({"code": "REPEATED_FAILURE", "severity": "warning", "message": "多次验证都是同一批失败项，没有实质进展"})
            suggestions.append("先定位 first-bad-step，避免重复同一种修法")

    status = "ISSUES" if (anti or failures) else "CLEAN"
    return {
        "format": "agentlens-diagnose-v1",
        "status": status,
        "verify_status": last.get("status"),
        "changed_files": changed_files,
        "anti_patterns": anti,
        "failures": failures,
        "suggestions": suggestions,
    }


def exit_code_for(diagnosis: dict) -> int:
    return 0 if diagnosis.get("status") == "CLEAN" else 1
