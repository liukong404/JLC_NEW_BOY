from __future__ import annotations

import html
import json
import os

from . import diagnose, trace


def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def build_report(run_dir: str) -> dict:
    run_dir = os.path.abspath(run_dir)
    events = trace.read_trace(run_dir)
    diag = diagnose.diagnose_run(run_dir, check_files=False)
    verify_report = _read_json(os.path.join(run_dir, "verify.json"))
    netlist = _read_json(os.path.join(run_dir, "netlist.json"))
    run_start = next((e for e in events if e.get("type") == "run_start"), None) or {}
    run_end = next((e for e in reversed(events) if e.get("type") == "run_end"), None)

    artifacts = {
        "trace.jsonl": trace.sha256_file(os.path.join(run_dir, "trace.jsonl")),
    }
    for name in ("verify.json", "netlist.json", "diagnose.json"):
        p = os.path.join(run_dir, name)
        if os.path.exists(p):
            artifacts[name] = trace.sha256_file(p)
    if run_end and isinstance(run_end.get("artifacts"), dict):
        for name, digest in run_end["artifacts"].items():
            if digest:
                artifacts.setdefault(f"recorded:{name}", digest)

    return {
        "format": "agentlens-report-v1",
        "run": os.path.basename(run_dir),
        "run_dir": run_dir,
        "meta": {
            "label": run_start.get("label"),
            "model": run_start.get("model"),
            "skill": run_start.get("skill"),
            "agent": run_start.get("agent"),
            "project": run_start.get("project_name") or run_start.get("project"),
            "schema": run_start.get("schema") or "agentlens-trace-v0",
            "baseline": run_start.get("baseline"),
            "started": run_start.get("ts"),
        },
        "steps": diag.get("steps") or [],
        "verify": verify_report or {},
        "netlist_stats": (netlist or {}).get("stats") if netlist else None,
        "diagnose": {
            "status": diag.get("status"),
            "verify_status": diag.get("verify_status"),
            "first_bad_step": diag.get("first_bad_step"),
            "recovered": diag.get("recovered"),
            "recovery_step": diag.get("recovery_step"),
            "anti_patterns": diag.get("anti_patterns") or [],
            "failures": diag.get("failures") or [],
            "claims": diag.get("claims") or [],
            "suggestions": diag.get("suggestions") or [],
            "changed_files": diag.get("changed_files") or [],
            "changed_source": diag.get("changed_source") or [],
        },
        "artifacts": artifacts,
        "run_end": run_end,
    }


def render_markdown(report: dict) -> str:
    m = report.get("meta") or {}
    d = report.get("diagnose") or {}
    lines = [
        f"# AgentLens Run Report — `{report.get('run')}`",
        "",
        "## 摘要",
        "",
        f"- 项目: `{m.get('project')}`  ·  schema: `{m.get('schema')}`",
        f"- label: `{m.get('label') or '-'}`  ·  model: `{m.get('model') or '-'}`  ·  skill: `{m.get('skill') or '-'}`  ·  agent: `{m.get('agent') or '-'}`",
        f"- 最终 verify: **{d.get('verify_status')}**  ·  diagnose: **{d.get('status')}**",
    ]
    fbs = d.get("first_bad_step")
    if fbs:
        lines.append(
            f"- first-bad-step: `{fbs.get('step')}`（{fbs.get('reason')} {fbs.get('failure_ids')}）"
            + (f"，已在 `{d.get('recovery_step')}` 恢复" if d.get("recovered") else "，未恢复")
        )
    else:
        lines.append("- first-bad-step: 无")
    lines += [
        f"- 改动文件: {len(d.get('changed_files') or [])} 个（其中源文件 {len(d.get('changed_source') or [])} 个）",
        "",
        "## 步骤（观测）",
        "",
        "| # | step | 命令 | exit | 耗时 ms | 改动文件 | verify | failures |",
        "|---:|---|---|---:|---:|---|---|---|",
    ]
    for s in report.get("steps") or []:
        cmd = " ".join(s.get("cmd") or [])
        changed = ", ".join(s.get("changed_files") or []) or "-"
        lines.append(
            f"| {s.get('index')} | `{s.get('step')}` | `{cmd}` | {s.get('exit_code')} | {s.get('duration_ms')} | {changed} | {s.get('verify_status')} | {', '.join(s.get('failure_ids') or []) or '-'} |"
        )
    if not report.get("steps"):
        lines.append("| - | - | - | - | - | - | - | - |")

    lines += ["", "## 验证（Verify）", ""]
    v = report.get("verify") or {}
    if v.get("results"):
        for r in v["results"]:
            rid = r.get("id")
            if rid == "format_validate":
                lines.append(f"- `format_validate`（lenient={r.get('lenient')}）: **{r.get('status')}**")
                for f in r.get("files") or []:
                    lines.append(f"  - `{f.get('file')}`: {f.get('status')}（errors={f.get('errors')}, warnings={f.get('warnings')}）")
                    for p in (f.get("problems") or [])[:5]:
                        lines.append(f"    - [{p.get('severity')}] {p.get('code')}: {p.get('message')}")
            elif rid == "netlist":
                lines.append(f"- `netlist`: **{r.get('status')}** stats={r.get('stats')}")
            elif rid == "netlist_baseline":
                diff = r.get("diff") or {}
                lines.append(f"- `netlist_baseline`: **{r.get('status')}** counts={diff.get('counts')}")
                for c in (diff.get("changed") or [])[:20]:
                    lines.append(f"  - `{c.get('pin')}`: {c.get('base_net')} → {c.get('cand_net')}")
                if diff.get("missing_pins"):
                    lines.append(f"  - missing_pins: {diff.get('missing_pins')[:20]}")
                if diff.get("extra_pins"):
                    lines.append(f"  - extra_pins: {diff.get('extra_pins')[:20]}")
            else:
                lines.append(f"- `{rid}`: **{r.get('status')}**")
    else:
        lines.append("- 无 verify 记录")
    if report.get("netlist_stats"):
        lines.append(f"- 最终网表 stats: {report['netlist_stats']}")

    lines += ["", "## 归因（Diagnose）", ""]
    if d.get("anti_patterns"):
        lines.append("### 过程反模式")
        lines.append("")
        for a in d["anti_patterns"]:
            lines.append(f"- **{a.get('code')}** [{a.get('severity')}]: {a.get('message')}")
            if a.get("claims"):
                for c in a["claims"][:5]:
                    lines.append(f"  - 声明（{c.get('kind')}，step `{c.get('step')}`）: `{c.get('text')}`")
    if d.get("failures"):
        lines.append("")
        lines.append("### 失败分类")
        lines.append("")
        for f in d["failures"]:
            lines.append(f"- **{f.get('id')}** [{f.get('severity')}]: {f.get('message')}")
            if f.get("changed_pins"):
                lines.append(f"  - changed_pins: {f['changed_pins']}")
            if f.get("counts"):
                lines.append(f"  - counts: {f['counts']}")
    if not d.get("anti_patterns") and not d.get("failures"):
        lines.append("- 干净：0 反模式 / 0 失败")
    if d.get("suggestions"):
        lines.append("")
        lines.append("### 下一步建议")
        lines.append("")
        for s in d["suggestions"]:
            lines.append(f"- {s}")

    lines += ["", "## 证据与复现", ""]
    if m.get("baseline"):
        lines.append(f"- baseline: {json.dumps(m['baseline'], ensure_ascii=False)}")
    lines.append("- 命令（cwd=调用 agentlens 时所在目录；env 含 `AGENTLENS_PROJECT`/`AGENTLENS_RUN`/`AGENTLENS_STEP`）：")
    for s in report.get("steps") or []:
        lines.append(f"  - `{s.get('step')}`: `{' '.join(s.get('cmd') or [])}`")
    lines.append("- 产物 sha256：")
    for name, digest in sorted((report.get("artifacts") or {}).items()):
        lines.append(f"  - `{name}`: `{digest}`")
    return "\n".join(lines) + "\n"


def render_html(report: dict) -> str:
    m = report.get("meta") or {}
    d = report.get("diagnose") or {}
    e = html.escape

    def esc(val) -> str:
        if isinstance(val, (list, dict)):
            return e(json.dumps(val, ensure_ascii=False))
        return e(str(val))

    rows = []
    for s in report.get("steps") or []:
        rows.append(
            "<tr>"
            f"<td>{esc(s.get('index'))}</td><td><code>{esc(s.get('step'))}</code></td>"
            f"<td><code>{esc(' '.join(s.get('cmd') or []))}</code></td><td>{esc(s.get('exit_code'))}</td>"
            f"<td>{esc(s.get('duration_ms'))}</td><td>{esc(', '.join(s.get('changed_files') or []) or '-')}</td>"
            f"<td>{esc(s.get('verify_status'))}</td><td>{esc(', '.join(s.get('failure_ids') or []) or '-')}</td>"
            "</tr>"
        )
    verify_html = []
    for r in (report.get("verify") or {}).get("results") or []:
        if r.get("id") == "format_validate":
            files = "".join(f"<li><code>{esc(f.get('file'))}</code>: {esc(f.get('status'))} (errors={esc(f.get('errors'))}, warnings={esc(f.get('warnings'))})</li>" for f in (r.get("files") or []))
            verify_html.append(f"<li><code>format_validate</code> (lenient={esc(r.get('lenient'))}): <b>{esc(r.get('status'))}</b><ul>{files}</ul></li>")
        elif r.get("id") == "netlist":
            verify_html.append(f"<li><code>netlist</code>: <b>{esc(r.get('status'))}</b> stats={esc(r.get('stats'))}</li>")
        elif r.get("id") == "netlist_baseline":
            diff = r.get("diff") or {}
            changed = "".join(f"<li><code>{esc(c.get('pin'))}</code>: {esc(c.get('base_net'))} → {esc(c.get('cand_net'))}</li>" for c in (diff.get("changed") or [])[:20])
            verify_html.append(f"<li><code>netlist_baseline</code>: <b>{esc(r.get('status'))}</b> counts={esc(diff.get('counts'))}<ul>{changed}</ul></li>")
        else:
            verify_html.append(f"<li><code>{esc(r.get('id'))}</code>: <b>{esc(r.get('status'))}</b></li>")
    anti = "".join(f"<li><b>{esc(a.get('code'))}</b> [{esc(a.get('severity'))}]: {esc(a.get('message'))}</li>" for a in (d.get("anti_patterns") or []))
    fails = "".join(f"<li><b>{esc(f.get('id'))}</b>: {esc(f.get('message'))}</li>" for f in (d.get("failures") or []))
    sugg = "".join(f"<li>{esc(s)}</li>" for s in (d.get("suggestions") or []))
    arts = "".join(f"<li><code>{esc(k)}</code>: <code>{esc(v)}</code></li>" for k, v in sorted((report.get("artifacts") or {}).items()))
    cmds = "".join(f"<li><code>{esc(s.get('step'))}</code>: <code>{esc(' '.join(s.get('cmd') or []))}</code></li>" for s in (report.get("steps") or []))
    fbs = d.get("first_bad_step")
    fbs_text = f"{fbs.get('step')} ({fbs.get('reason')})" if fbs else "无"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>AgentLens Report — {e(report.get('run') or '')}</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#1f2937;line-height:1.5}}
h1,h2{{color:#111827}} code{{background:#f3f4f6;padding:1px 4px;border-radius:4px}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border:1px solid #e5e7eb;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f9fafb}} .pill{{display:inline-block;padding:2px 8px;border-radius:999px;background:#eef2ff;font-size:12px;margin-right:6px}}
</style></head><body>
<h1>AgentLens Run Report — <code>{e(report.get('run') or '')}</code></h1>
<p><span class="pill">verify: {e(d.get('verify_status'))}</span><span class="pill">diagnose: {e(d.get('status'))}</span><span class="pill">first-bad-step: {e(fbs_text)}</span></p>
<h2>摘要</h2>
<ul>
<li>项目: <code>{e(m.get('project') or '')}</code> · schema: <code>{e(m.get('schema') or '')}</code></li>
<li>label: <code>{e(m.get('label') or '-')}</code> · model: <code>{e(m.get('model') or '-')}</code> · skill: <code>{e(m.get('skill') or '-')}</code> · agent: <code>{e(m.get('agent') or '-')}</code></li>
<li>改动文件: {len(d.get('changed_files') or [])}（源文件 {len(d.get('changed_source') or [])}）</li>
</ul>
<h2>步骤（观测）</h2>
<table><thead><tr><th>#</th><th>step</th><th>命令</th><th>exit</th><th>耗时 ms</th><th>改动文件</th><th>verify</th><th>failures</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<h2>验证（Verify）</h2><ul>{''.join(verify_html) or '<li>无 verify 记录</li>'}</ul>
<h2>归因（Diagnose）</h2>
<h3>过程反模式</h3><ul>{anti or '<li>无</li>'}</ul>
<h3>失败分类</h3><ul>{fails or '<li>无</li>'}</ul>
<h3>下一步建议</h3><ul>{sugg or '<li>无</li>'}</ul>
<h2>证据与复现</h2>
<p>baseline: <code>{esc(m.get('baseline'))}</code></p>
<ul>{cmds}</ul>
<ul>{arts}</ul>
</body></html>
"""


def render_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
