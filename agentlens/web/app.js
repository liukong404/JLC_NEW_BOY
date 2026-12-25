/* AgentLens UI — zero-dependency SPA (reads /api/runs, /api/run/<id>, /api/compare). */
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const md = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
  const fmtMs = (ms) => {
    if (ms == null || isNaN(ms)) return "—";
    if (ms < 1000) return ms + " ms";
    return (ms / 1000).toFixed(ms < 10000 ? 2 : 1) + " s";
  };
  const pct = (v) => (v == null ? "—" : Math.round(v * 1000) / 10 + "%");
  const shortHash = (h) => (h ? String(h).slice(0, 16) + "…" : "—");
  const joinCmd = (cmd) => (Array.isArray(cmd) ? cmd.join(" ") : String(cmd || ""));

  const state = {
    runs: [],
    filter: "all",
    search: "",
    selected: null,
    tab: "overview",
    detail: null,
    detailFor: null,
    detailLoading: false,
    compare: { a: "", b: "" },
    cmp: null,
    cmpLoading: false,
    cmpSig: "",
    summarySig: "",
    error: null,
  };

  const TABS = [
    ["overview", "概览"],
    ["trace", "Trace 时间线"],
    ["netlist", "网表 Diff"],
    ["diag", "归因"],
    ["evidence", "证据"],
    ["compare", "A/B 对比"],
  ];

  function readURL() {
    const p = new URLSearchParams(location.search);
    if (p.get("run")) state.selected = p.get("run");
    if (p.get("tab") && TABS.some((t) => t[0] === p.get("tab"))) state.tab = p.get("tab");
    if (p.get("a")) state.compare.a = p.get("a");
    if (p.get("b")) state.compare.b = p.get("b");
  }
  function writeURL() {
    const p = new URLSearchParams();
    if (state.selected) p.set("run", state.selected);
    if (state.tab !== "overview") p.set("tab", state.tab);
    if (state.tab === "compare") {
      if (state.compare.a) p.set("a", state.compare.a);
      if (state.compare.b) p.set("b", state.compare.b);
    }
    history.replaceState(null, "", "?" + p.toString());
  }

  async function fetchJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    let j;
    try { j = await r.json(); } catch (e) { throw new Error("invalid JSON from " + url); }
    if (!r.ok || j.ok === false) throw new Error(j.error || ("HTTP " + r.status));
    return j;
  }

  function labelOf(id) {
    const r = state.runs.find((x) => x.id === id);
    return r ? (r.label || r.run || id) : id;
  }
  function statusOf(r) {
    if (r.error || r.verify === "ERROR") return "error";
    if (r.integrity_ok === false) return "integrity";
    return r.verify === "PASS" && r.diagnose === "CLEAN" ? "pass" : "fail";
  }
  function pickDefaultRun() {
    if (state.selected && state.runs.some((r) => r.id === state.selected)) return state.selected;
    const bad = state.runs.find((r) => !(r.verify === "PASS" && r.diagnose === "CLEAN"));
    return (bad || state.runs[0] || {}).id || null;
  }

  function renderSidebar() {
    const q = state.search.trim().toLowerCase();
    let list = state.runs.filter((r) => {
      const st = statusOf(r);
      if (state.filter === "pass" && st !== "pass") return false;
      if (state.filter === "issue" && st !== "fail") return false;
      if (state.filter === "error" && !(st === "integrity" || st === "error")) return false;
      if (!q) return true;
      return [r.id, r.label, r.model, r.agent, r.project, r.skill].filter(Boolean).join(" ").toLowerCase().includes(q);
    });
    $("#run-count").textContent = String(state.runs.length);
    const el = $("#run-list");
    if (!list.length) {
      el.innerHTML = '<div class="empty small">没有匹配的 run</div>';
      return;
    }
    el.innerHTML = list.map((r) => {
      const st = statusOf(r);
      const active = r.id === state.selected ? " active" : "";
      const dot = st === "pass" ? "pass" : (st === "fail" ? "fail" : "warn");
      const scoreTxt = st === "integrity" ? "证据校验失败" : (r.score != null ? ("score " + r.score) : "");
      const badge = st === "integrity" ? "INTEGRITY" : (r.verify || "—");
      return `<button class="run-item${active}" data-run="${esc(r.id)}">
        <span class="row1"><span class="dot ${dot}"></span><span class="label">${esc(r.label || r.run || r.id)}</span><span class="score-mini">${esc(badge)}</span></span>
        <span class="row2"><span class="id">${esc(r.id)}</span><span>${esc(scoreTxt)}</span></span>
      </button>`;
    }).join("");
    $$(".run-item", el).forEach((b) => b.addEventListener("click", () => selectRun(b.dataset.run)));
  }

  async function loadRuns(first) {
    try {
      const data = await fetchJSON("/api/runs");
      state.runs = data.runs || [];
      state.error = null;
      const sig = JSON.stringify(state.runs.map((r) => [r.id, r.verify, r.diagnose, r.score, r.steps_total, r.label]));
      const changed = sig !== state.summarySig;
      state.summarySig = sig;
      const exists = state.selected && state.runs.some((r) => r.id === state.selected);
      if (!exists) {
        state.selected = pickDefaultRun();
        state.detailFor = null;
        state.detail = null;
        writeURL();
      }
      if (state.selected && (state.detailFor !== state.selected || (changed && state.detail))) {
        await loadDetail(state.selected, true);
      }
      renderSidebar();
      if (state.tab === "compare") {
        ensureCompareDefaults();
        if (state.compare.a && state.compare.b) await loadCompare(true);
      }
      if (!state.detail) renderMain();
      const t = new Date();
      $("#live-text").textContent = "LIVE · " + t.toTimeString().slice(0, 8);
    } catch (e) {
      state.error = String(e.message || e);
      $("#live-text").textContent = "OFFLINE";
      renderMain();
    }
  }

  async function loadDetail(id, silent) {
    if (!id) return;
    if (!silent) { state.detailLoading = true; state.detail = null; renderMain(); }
    let nextDetail;
    try {
      nextDetail = await fetchJSON("/api/run/" + encodeURIComponent(id));
    } catch (e) {
      nextDetail = { id: id, error: String(e.message || e) };
    }
    if (state.selected !== id) return;
    state.detail = nextDetail;
    state.detailFor = id;
    state.detailLoading = false;
    renderSidebar();
    renderMain();
  }

  function selectRun(id, tab) {
    if (!id) return;
    state.selected = id;
    if (tab) state.tab = tab;
    state.detail = null;
    state.detailFor = null;
    state.cmp = null;
    state.cmpSig = "";
    writeURL();
    renderSidebar();
    loadDetail(id);
  }

  function ensureCompareDefaults() {
    const ids = state.runs.map((r) => r.id);
    if (!ids.length) return;
    if (!state.compare.a || !ids.includes(state.compare.a)) {
      const byText = (re) => state.runs.find((r) => re.test((r.id || "") + " " + (r.label || "")));
      const a = byText(/tc3_a|A-naive|naive/i) || state.runs.find((r) => r.verify !== "PASS") || state.runs[0];
      state.compare.a = a ? a.id : "";
    }
    if (!state.compare.b || !ids.includes(state.compare.b) || state.compare.b === state.compare.a) {
      const byText = (re) => state.runs.find((r) => r.id !== state.compare.a && re.test((r.id || "") + " " + (r.label || "")));
      const b = byText(/tc3_b|B-careful|careful/i) || state.runs.find((r) => r.id !== state.compare.a && r.verify === "PASS") || state.runs.find((r) => r.id !== state.compare.a);
      state.compare.b = b ? b.id : "";
    }
  }

  async function loadCompare(silent) {
    const { a, b } = state.compare;
    if (!a || !b) return;
    const sig = a + "|" + b;
    if (silent && state.cmp && state.cmpSig === sig) return;
    if (!silent) { state.cmpLoading = true; state.cmp = null; renderMain(); }
    try {
      const data = await fetchJSON("/api/compare?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b));
      if (state.compare.a !== a || state.compare.b !== b) return;
      state.cmp = data;
      state.cmpSig = sig;
    } catch (e) {
      state.cmp = { error: String(e.message || e) };
    }
    state.cmpLoading = false;
    writeURL();
    renderMain();
  }

  function pill(text, cls) { return `<span class="pill ${cls}">${esc(text)}</span>`; }
  function verifyPill(v) {
    if (v === "PASS") return pill("verify PASS", "pass");
    if (v === "FAIL") return pill("verify FAIL", "fail");
    if (v === "ERROR") return pill("verify ERROR", "fail");
    return pill("verify " + (v || "—"), "warn");
  }
  function diagPill(v) {
    if (v === "CLEAN") return pill("diagnose CLEAN", "pass");
    return pill("diagnose " + (v || "—"), "fail");
  }
  function scoreClass(n) { return n >= 90 ? "score-good" : (n >= 60 ? "score-mid" : "score-bad"); }

  function narrative(rep, m) {
    const dg = rep.diagnose || {};
    const anti = dg.anti_patterns || [];
    const fails = dg.failures || [];
    const parts = [];
    if (dg.first_bad_step && dg.recovered) {
      parts.push(`曾在本轮 first-bad-step \`${dg.first_bad_step.step}\` 失败，已在 \`${dg.recovery_step}\` 恢复。`);
    } else if (dg.first_bad_step) {
      parts.push(`first-bad-step 在 \`${dg.first_bad_step.step}\`（${dg.first_bad_step.reason || ""}）。`);
    }
    parts.push(`最终 verify ${dg.verify_status || "—"}，diagnose ${dg.status || "—"}。`);
    if (fails.length) parts.push(`失败分类：${fails.map((f) => f.id).join("、")}。`);
    if (anti.length) parts.push(`过程反模式：${anti.map((a) => a.code).join("、")}。`);
    if (!fails.length && !anti.length) parts.push("0 失败 / 0 反模式，证据链完整。");
    else if ((dg.suggestions || []).length) parts.push("下一步建议见下。");
    return parts.join("");
  }

  function heroHTML(d) {
    const rep = d.report || {};
    const meta = rep.meta || {};
    const m = d.metrics || {};
    const dg = rep.diagnose || {};
    const integOk = !d.integrity || d.integrity.ok;
    const score = integOk ? (m.score != null ? m.score : "—") : "—";
    const drift = m.drift || {};
    const anti = dg.anti_patterns || [];
    const dgAny = (dg.anti_patterns || []) && ((dg.anti_patterns || []).length || (dg.failures || []).length);
    const fbs = dg.first_bad_step;
    const supports = [];

    let pills = verifyPill(dg.verify_status) + diagPill(dg.status);
    if (d.integrity) pills += d.integrity.ok ? pill("证据校验通过", "pass") : pill("证据校验失败", "fail");
    if (fbs) {
      pills += pill("first-bad-step: " + fbs.step, "warn");
      if (dg.recovered) pills += pill("已恢复 @ " + dg.recovery_step, "pass");
    }

    const kpis = [
      { k: "First-pass", v: m.first_pass == null ? "—" : (m.first_pass ? "是" : "否"), cls: m.first_pass ? "pass" : "fail", d: "首个 verify 即通过" },
      { k: "Verify 通过率", v: m.verified_steps ? pct(m.pass_rate) : "—", cls: m.pass_rate === 1 ? "pass" : "warn", d: `${m.passed_steps || 0}/${m.verified_steps || 0} 步通过` },
      { k: "网表漂移 pins", v: drift.has_baseline ? String(drift.total) : "无基线", cls: drift.has_baseline ? (drift.total ? "fail" : "pass") : "warn", d: drift.has_baseline ? (drift.changed_pins || []).slice(0, 4).join(", ") || "与基线等价" : "未传 baseline" },
      { k: "步骤", v: String(m.steps_total != null ? m.steps_total : "—"), cls: "", d: fbs ? ("first-bad: " + fbs.step) : "全部通过" },
      { k: "反模式", v: String(anti.length), cls: anti.length ? "fail" : "pass", d: anti.map((a) => a.code).join(", ") || "无" },
      { k: "stdout 声明", v: String((dg.claims || []).length), cls: (dg.claims || []).length ? "warn" : "", d: (dg.claims || []).map((c) => c.kind).join(", ") || "未检测到声明" },
      { k: "改动源文件", v: String(m.changed_source || 0), cls: (m.changed_source || 0) ? "warn" : "", d: (dg.changed_source || []).slice(0, 3).join(", ") || "无源文件改动" },
      { k: "Agent / Verify 耗时", v: fmtMs(m.agent_duration_ms) + " / " + fmtMs(m.verify_duration_ms), cls: "small", d: "过程耗时 / 验证耗时" },
    ];

    return `<section class="hero">
      <div class="hero-top">
        <div>
          <div class="crumb">runs/${esc(d.id)}</div>
          <h1>${esc(meta.label || (rep && rep.run) || d.id)}</h1>
          <div class="sub">
            <span class="meta-chip">project <b>${esc(meta.project || "—")}</b></span>
            <span class="meta-chip">model <b>${esc(meta.model || "—")}</b></span>
            <span class="meta-chip">skill <b>${esc(meta.skill || "—")}</b></span>
            <span class="meta-chip">agent <b>${esc(meta.agent || "—")}</b></span>
            <span class="meta-chip">schema <b>${esc(meta.schema || "—")}</b></span>
          </div>
        </div>
        <div class="pills">
          ${pills}
          <div class="score-badge" title="AgentLens score">
            <span class="num ${scoreClass(score)}">${esc(score)}</span>
            <span class="lbl">score</span>
          </div>
        </div>
      </div>
      ${d.integrity && !d.integrity.ok ? `<div class="banner danger"><b>证据校验失败（INTEGRITY_ERROR）</b>：${esc(d.integrity.error)}</div>` : ""}
      <div class="kpis">${kpis.map((k) => `<div class="kpi"><div class="k">${esc(k.k)}</div><div class="v ${k.cls || ""}">${esc(k.v)}</div><div class="d">${esc(k.d || "")}</div></div>`).join("")}</div>
      <div class="banner info">${integOk ? md(narrative(rep, m)) : "<b>证据校验失败：</b>产物或工程与 trace 记录不一致，以下指标不可信；请先恢复产物或重跑。"}</div>
      <div class="row-actions">
        <a class="btn" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/report?format=html">打开静态报告 HTML ↗</a>
        <a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/report?format=md">Markdown</a>
        <button class="btn ghost" data-action="open-compare">A/B 对比 →</button>
        <a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/trace.jsonl">trace.jsonl ↗</a>
        <a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/verify.json">verify.json ↗</a>
      </div>
    </section>`;
  }

  function tabsHTML(d) {
    const dg = (d.report || {}).diagnose || {};
    const counts = {
      trace: (d.report.steps || []).length,
      diag: (dg.anti_patterns || []).length + (dg.failures || []).length,
      netlist: null,
      evidence: null,
    };
    return `<div class="tabs">${TABS.map(([id, name]) => {
      const n = counts[id] != null ? `<span class="n">${counts[id]}</span>` : "";
      return `<button class="tab${state.tab === id ? " active" : ""}" data-tab="${id}">${esc(name)}${n}</button>`;
    }).join("")}</div>`;
  }

  function antiHTML(anti) {
    if (!anti.length) return '<div class="ok-empty">✓ 0 个过程反模式</div>';
    return anti.map((a) => {
      const cls = a.severity === "warning" ? "anti warning" : "anti";
      const claims = (a.claims || []).map((c) => `<div class="claim">[${esc(c.kind)}] step <b>${esc(c.step)}</b> · ${esc(c.text)}</div>`).join("");
      return `<div class="${cls}">
        <div class="head"><span class="code">${esc(a.code)}</span><span class="sev">${esc(a.severity || "")}</span></div>
        <div class="msg">${esc(a.message || "")}</div>${claims}
      </div>`;
    }).join("");
  }
  function failuresHTML(fails) {
    if (!fails.length) return '<div class="ok-empty">✓ 0 个失败</div>';
    return fails.map((f) => {
      let extra = "";
      if (f.changed_pins && f.changed_pins.length) extra += `<div class="mt8"><span class="tag-bad">changed pins</span> <code>${esc(f.changed_pins.join(", "))}</code></div>`;
      if (f.counts) extra += `<div class="mt8 small muted">counts: <code>${esc(JSON.stringify(f.counts))}</code></div>`;
      if (f.message) extra += `<div class="small muted mt8">${esc(f.message)}</div>`;
      return `<div class="fail-card"><span class="code">${esc(f.id)}</span>${extra}</div>`;
    }).join("");
  }
  function suggestionsHTML(list) {
    if (!list || !list.length) return '<div class="ok-empty">✓ 无需额外建议</div>';
    return list.map((s, i) => `<div class="suggest"><span class="num">${i + 1}</span><div>${md(s)}</div></div>`).join("");
  }

  function overviewHTML(d) {
    const rep = d.report || {};
    const dg = rep.diagnose || {};
    const m = d.metrics || {};
    const drift = m.drift || {};
    const fbs = dg.first_bad_step;
    const flow = [
      { cls: "acc", stage: "1 · OBSERVE", title: "观测", body: `<span class="mono">${m.steps_total || 0}</span> 个步骤 · 改动 <span class="mono">${(dg.changed_files || []).length}</span> 文件（源文件 <span class="mono">${(dg.changed_source || []).length}</span>）` },
      { cls: dg.verify_status === "PASS" ? "ok" : "bad", stage: "2 · VERIFY", title: "验证", body: `最终 <b>${esc(dg.verify_status || "—")}</b> · ${rep.netlist_stats ? ("网表 " + rep.netlist_stats.components + " 器件 / " + rep.netlist_stats.pins + " 引脚 / " + rep.netlist_stats.nets + " 网") : "无网表"}` },
      { cls: (dg.anti_patterns || []).length || (dg.failures || []).length ? "bad" : "ok", stage: "3 · DIAGNOSE", title: "归因", body: `${(dg.failures || []).length} 失败 · ${(dg.anti_patterns || []).length} 反模式` + (fbs ? (` · first-bad <span class="mono">${esc(fbs.step)}</span>`) : "") + (dg.recovered ? ` · 已在 <span class="mono">${esc(dg.recovery_step)}</span> 恢复` : "") },
      { cls: (dg.suggestions || []).length ? "warn" : "ok", stage: "4 · ITERATE", title: "迭代", body: (dg.suggestions || []).length ? `${dg.suggestions.length} 条下一步建议 · 可用 A/B 对比验证改进` : "无待办建议 · 可作为新基线" },
    ];
    const driftCard = drift.has_baseline
      ? `<div class="stat-row">
          <div class="stat"><div class="l">changed</div><div class="n ${drift.changed ? "bad" : "good"}">${drift.changed}</div></div>
          <div class="stat"><div class="l">missing</div><div class="n ${drift.missing ? "bad" : "good"}">${drift.missing}</div></div>
          <div class="stat"><div class="l">extra</div><div class="n ${drift.extra ? "bad" : "good"}">${drift.extra}</div></div>
          <div class="stat"><div class="l">renamed</div><div class="n">${drift.renamed}</div></div>
        </div>
        ${(drift.changed_pins || []).length ? `<div class="small muted">changed pins：<code>${esc(drift.changed_pins.join(", "))}</code></div>` : '<div class="ok-empty">✓ 与基线网表等价</div>'}`
      : `<div class="small muted">本次 verify 未带 baseline（<code>--baseline-netlist</code> / <code>--baseline-project</code>），无法判断是否改坏网表。</div>`;
    return `<div class="flow mt12">
        ${flow.map((f) => `<div class="flow-step ${f.cls}"><div class="stage">${esc(f.stage)}</div><div class="title">${esc(f.title)}</div><div class="body">${f.body}</div></div>`).join("")}
      </div>
      <div class="grid-3 mt12">
        <div class="card"><h3>失败分类 <span class="hint">${(dg.failures || []).length}</span></h3>${failuresHTML(dg.failures || [])}</div>
        <div class="card"><h3>过程反模式 <span class="hint">${(dg.anti_patterns || []).length}</span></h3>${antiHTML(dg.anti_patterns || [])}</div>
        <div class="card"><h3>网表基线对比</h3>${driftCard}</div>
      </div>
      <div class="card mt12"><h3>下一步建议 <span class="hint">来自确定性诊断</span></h3>${suggestionsHTML(dg.suggestions || [])}</div>`;
  }

  function stepBadge(v) {
    if (v === "PASS") return '<span class="tag-good">PASS</span>';
    if (v === "FAIL") return '<span class="tag-bad">FAIL</span>';
    if (v === "ERROR") return '<span class="tag-bad">ERROR</span>';
    return `<span class="tag-warn">${esc(v || "—")}</span>`;
  }

  function traceHTML(d) {
    const rep = d.report || {};
    const dg = rep.diagnose || {};
    const steps = rep.steps || [];
    if (!steps.length) return '<div class="card muted">没有步骤记录</div>';
    const fbs = dg.first_bad_step ? dg.first_bad_step.step : null;
    const rec = dg.recovered ? dg.recovery_step : null;
    return `<div class="timeline">${steps.map((s) => {
      const cls = s.step === fbs ? " first-bad" : (s.step === rec ? " recovery" : "");
      const claims = (s.claims || []).map((c) => `<div class="claim">[${esc(c.kind)}] ${esc(c.text)}</div>`).join("");
      const fails = (s.failure_ids || []).map((f) => `<span class="tag-bad">${esc(f)}</span>`).join(" ");
      const out = (d.stdout_previews || {})[s.step];
      const tags = [];
      if (s.step === fbs) tags.push('<span class="tag-bad">first-bad-step</span>');
      if (s.step === rec) tags.push('<span class="tag-good">recovered here</span>');
      if (s.exit_code != null && s.exit_code !== 0) tags.push(`<span class="tag-warn">exit ${esc(s.exit_code)}</span>`);
      return `<div class="step-card${cls}">
        <div class="step-head"><span class="step-idx">${esc(s.index != null ? s.index : "·")}</span><span class="step-id">${esc(s.step)}</span><span class="step-name">${esc(s.name || "")}</span>${stepBadge(s.verify_status)}${fails}${tags.join(" ")}</div>
        <div class="step-meta"><span>exit <b>${esc(s.exit_code == null ? "—" : s.exit_code)}</b></span><span>耗时 <b>${esc(fmtMs(s.duration_ms))}</b></span><span>改动 <b>${esc((s.changed_files || []).join(", ") || "无")}</b></span></div>
        <div class="cmdline">${esc(joinCmd(s.cmd))}</div>
        ${claims}
        ${out ? `<details class="stdout"><summary>stdout（${esc(s.step)}）</summary><pre>${esc(out)}</pre></details>` : ""}
      </div>`;
    }).join("")}</div>
    <div class="card mt12"><h3>原始事件 <span class="hint">trace.jsonl</span></h3><div class="small muted">共 ${esc((d.events || []).length)} 条事件 · <a target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/trace.jsonl">打开 trace.jsonl ↗</a> · 每条事件带 ts/type；verify 事件记录产物 sha256。</div></div>`;
  }

  function netlistHTML(d) {
    const rep = d.report || {};
    const results = (rep.verify && rep.verify.results) || [];
    const fmtR = results.find((r) => r.id === "format_validate");
    const nl = results.find((r) => r.id === "netlist");
    const base = results.find((r) => r.id === "netlist_baseline");
    const stats = (nl && nl.stats) || rep.netlist_stats || null;
    const fmtCard = fmtR ? `<div class="card"><h3>format validate <span class="hint">${fmtR.status} · lenient=${esc(fmtR.lenient)}</span></h3>
      ${(fmtR.files || []).map((f) => `<div class="anti${f.status === "PASS" ? "" : " warning"}" style="${f.status === "PASS" ? "border-left-color:var(--green);background:rgba(52,211,153,.05)" : ""}">
        <div class="head"><span class="code">${esc(f.file)}</span><span class="tag-${f.status === "PASS" ? "good" : "bad"}">${esc(f.status)}</span><span class="small muted">errors ${esc(f.errors)} · warnings ${esc(f.warnings)}</span></div>
        ${(f.problems || []).map((p) => `<div class="small muted">[${esc(p.severity)}] ${esc(p.code)}: ${esc(p.message)}</div>`).join("")}
      </div>`).join("")}</div>` : "";
    const baseCard = base ? (() => {
      const diff = base.diff || {};
      const c = diff.counts || {};
      const changed = diff.changed || [];
      return `<div class="card mt12"><h3>基线网表 diff <span class="hint">${esc(base.status)}</span></h3>
        <div class="stat-row">
          <div class="stat"><div class="l">changed</div><div class="n ${c.changed ? "bad" : "good"}">${esc(c.changed || 0)}</div></div>
          <div class="stat"><div class="l">missing</div><div class="n ${c.missing ? "bad" : "good"}">${esc(c.missing || 0)}</div></div>
          <div class="stat"><div class="l">extra</div><div class="n ${c.extra ? "bad" : "good"}">${esc(c.extra || 0)}</div></div>
          <div class="stat"><div class="l">renamed nets</div><div class="n">${esc(c.renamed || 0)}</div></div>
        </div>
        ${changed.length ? `<table class="tbl"><thead><tr><th>pin</th><th>基线网络</th><th>当前网络</th></tr></thead><tbody>${changed.map((x) => `<tr><td><code>${esc(x.pin)}</code></td><td class="pin-change"><span class="net-old">${esc(x.base_net)}</span></td><td class="pin-change"><span class="arrow">→</span><span class="net-new">${esc(x.cand_net)}</span></td></tr>`).join("")}</tbody></table>` : '<div class="ok-empty mt8">✓ 与基线网表等价（重命名网络不算 drift）</div>'}
        ${(diff.missing_pins || []).length ? `<div class="small muted mt8">missing pins：<code>${esc(diff.missing_pins.join(", "))}</code></div>` : ""}
        ${(diff.extra_pins || []).length ? `<div class="small muted mt8">extra pins：<code>${esc(diff.extra_pins.join(", "))}</code></div>` : ""}
      </div>`;
    })() : `<div class="card mt12"><h3>基线网表 diff</h3><div class="small muted">本次 verify 未传 baseline，无基线对比。</div></div>`;
    return `${stats ? `<div class="stat-row">
        <div class="stat"><div class="l">components</div><div class="n">${esc(stats.components)}</div></div>
        <div class="stat"><div class="l">pins</div><div class="n">${esc(stats.pins)}</div></div>
        <div class="stat"><div class="l">nets</div><div class="n">${esc(stats.nets)}</div></div>
        <div class="stat"><div class="l">unnamed nets</div><div class="n">${esc(stats.unnamed_nets)}</div></div>
        ${nl && nl.probe_elapsed_ms != null ? `<div class="stat"><div class="l">EDA probe</div><div class="n">${esc(fmtMs(nl.probe_elapsed_ms))}</div></div>` : ""}
      </div>` : ""}
      ${baseCard}
      <div class="mt12">${fmtCard}</div>
      <div class="card mt12"><h3>网络摘要 <span class="hint">netlist.json</span></h3><div class="small muted">${nl ? `网表重建：<b>${esc(nl.status)}</b> · duplicates ${esc((nl.duplicates || []).length)}` : "无网表结果"} · <a target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/netlist.json">netlist.json ↗</a> · <a target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/verify.json">verify.json ↗</a></div></div>`;
  }

  function diagHTML(d) {
    const dg = (d.report || {}).diagnose || {};
    const claims = dg.claims || [];
    return `<div class="grid-2">
        <div class="card"><h3>失败分类 <span class="hint">${(dg.failures || []).length}</span></h3>${failuresHTML(dg.failures || [])}</div>
        <div class="card"><h3>过程反模式 <span class="hint">${(dg.anti_patterns || []).length}</span></h3>${antiHTML(dg.anti_patterns || [])}</div>
      </div>
      <div class="grid-2 mt12">
        <div class="card"><h3>stdout 声明核对 <span class="hint">CLAIM_WITHOUT_EVIDENCE</span></h3>${claims.length ? claims.map((c) => `<div class="claim">[${esc(c.kind)}] step <b>${esc(c.step)}</b> · ${esc(c.text)}</div>`).join("") : '<div class="ok-empty">✓ 未在 stdout 检测到“已完成/DRC 0/验证通过”之类声明</div>'}</div>
        <div class="card"><h3>first-bad-step</h3>${dg.first_bad_step ? `<div class="anti"><div class="head"><span class="code">${esc(dg.first_bad_step.step)}</span><span class="sev">${esc(dg.first_bad_step.reason || "")}</span></div><div class="msg">failure_ids: <code>${esc((dg.first_bad_step.failure_ids || []).join(", "))}</code></div><div class="cmdline">${esc(joinCmd(dg.first_bad_step.cmd))}</div>${dg.recovered ? `<div class="small muted mt8">已在 <code>${esc(dg.recovery_step)}</code> 恢复（最终 PASS）。</div>` : '<div class="small muted mt8">尚未恢复。</div>'}</div>` : '<div class="ok-empty">✓ 没有失败步骤</div>'}</div>
      </div>
      <div class="card mt12"><h3>下一步建议 <span class="hint">确定性规则，不含 LLM</span></h3>${suggestionsHTML(dg.suggestions || [])}</div>`;
  }

  function evidenceHTML(d) {
    const rep = d.report || {};
    const artifacts = rep.artifacts || {};
    const meta = rep.meta || {};
    const runEnd = rep.run_end || {};
    const desc = {
      "trace.jsonl": "完整事件流（步骤 / 快照 / 验证 / 产物哈希）",
      "verify.json": "最新验证报告（format / netlist / baseline）",
      "netlist.json": "最新 canonical 网表 + 统计",
      "diagnose.json": "最新归因结果",
    };
    const names = ["trace.jsonl", "verify.json", "netlist.json", "diagnose.json"];
    const rows = names.map((n) => {
      const cur = artifacts[n];
      const rec = artifacts["recorded:" + n];
      let match = "";
      if (rec) match = rec === cur ? '<span class="match">✓ 与 trace 记录一致</span>' : '<span class="mismatch">✗ 与 trace 记录不一致</span>';
      if (!cur) return `<tr><td><code>${esc(n)}</code></td><td class="small muted">${esc(desc[n] || "")}</td><td class="dim">缺失</td><td class="dim">${rec ? shortHash(rec) : "—"}</td><td class="mismatch">缺失</td></tr>`;
      return `<tr><td><code>${esc(n)}</code></td><td class="small muted">${esc(desc[n] || "")}</td><td class="hash">${esc(cur)}</td><td class="hash">${rec ? esc(rec) : '<span class="dim">—</span>'}</td><td>${match || '<span class="dim">—</span>'}</td></tr>`;
    }).join("");
    const steps = rep.steps || [];
    const cmds = steps.map((s) => `<div class="cmdline"><b>${esc(s.step)}</b> · ${esc(joinCmd(s.cmd))}</div>`).join("");
    return `<div class="card"><h3>证据完整性 <span class="hint">diagnose 默认校验</span></h3>
        ${d.integrity && d.integrity.ok ? '<div class="ok-empty">✓ 产物哈希与 trace 记录一致；工程最终快照与 run 时一致</div>' : `<div class="banner danger"><b>INTEGRITY_ERROR</b>：${esc((d.integrity || {}).error || "校验失败")}</div>`}
        <div class="small muted mt8">校验内容：verify.json / netlist.json 的 sha256 与 trace 记录一致；工程当前文件与最后一次 snapshot(after) 一致。</div>
      </div>
      <div class="card mt12"><h3>产物哈希</h3><table class="tbl"><thead><tr><th>产物</th><th>说明</th><th>当前 sha256</th><th>trace 记录</th><th>一致性</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="grid-2 mt12">
        <div class="card"><h3>基线 <span class="hint">run_start.baseline</span></h3><div class="small mono" style="white-space:pre-wrap;color:#9fb0cc">${esc(JSON.stringify(meta.baseline || {}, null, 2))}</div></div>
        <div class="card"><h3>run_end <span class="hint">收尾记录</span></h3><div class="small muted">status <b>${esc(runEnd.status || "—")}</b> · exit_code <b>${esc(runEnd.exit_code == null ? "—" : runEnd.exit_code)}</b> · duration <b>${esc(fmtMs(runEnd.duration_ms))}</b> · stopped_early <b>${esc(runEnd.stopped_early)}</b></div><div class="small muted mt8">产物清单：<code>trace.jsonl / verify.json / netlist.json / diagnose.json / stdout*.txt</code></div></div>
      </div>
      <div class="card mt12"><h3>复现命令</h3>
        <div class="small muted">cwd = 调用 agentlens 时所在目录；env 提供 <code>AGENTLENS_PROJECT</code> / <code>AGENTLENS_RUN</code> / <code>AGENTLENS_STEP</code>；plan 支持 <code>{project}</code> / <code>{run}</code> / <code>{python}</code> 占位。</div>
        ${cmds || '<div class="muted">无步骤</div>'}
        <div class="row-actions"><a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/trace.jsonl">trace.jsonl ↗</a><a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/diagnose.json">diagnose.json ↗</a><a class="btn ghost" target="_blank" rel="noreferrer" href="/api/run/${encodeURIComponent(d.id)}/artifact/verify.json">verify.json ↗</a></div>
      </div>`;
  }

  function compareHTML(d) {
    const opts = state.runs.map((r) => `<option value="${esc(r.id)}">${esc((r.label || r.run || r.id) + " — " + r.id + " (" + (r.verify || "?") + ", score " + (r.score != null ? r.score : "?" ) + ")")}</option>`).join("");
    const launch = `<div class="card"><h3>A/B 对比 <span class="hint">同一 fixture / 同一 baseline 下比较两种 Agent 策略</span></h3>
      <div class="cmp-launch">
        <div class="field"><label for="cmp-a">A（基线策略）</label><select id="cmp-a">${opts}</select></div>
        <div class="field"><label for="cmp-b">B（候选策略）</label><select id="cmp-b">${opts}</select></div>
        <button class="btn ghost" id="cmp-swap" title="交换 A/B">⇄ 交换</button>
        <button class="btn" id="cmp-run">运行对比</button>
      </div>
      <div class="small muted mt8">判据：最终 verify/diagnose、first-pass、pass rate、drift pins、失败分类、过程反模式、是否恢复；分数为确定性规则（非 LLM）。</div>
    </div>`;
    const setSel = () => {
      const a = $("#cmp-a"), b = $("#cmp-b");
      if (a) a.value = state.compare.a || "";
      if (b) b.value = state.compare.b || "";
    };
    if (!state.compare.a || !state.compare.b) return launch;
    if (state.cmpLoading) return launch + '<div class="loading mt12"><span class="spinner"></span>对比中…</div>';
    if (!state.cmp) return launch + '<div class="card mt12 muted">点“运行对比”生成结果</div>';
    if (state.cmp.error) return launch + `<div class="banner danger mt12">${esc(state.cmp.error)}</div>`;
    const c = state.cmp;
    const a = c.a || {}, b = c.b || {}, v = c.verdict || {}, dd = c.deltas || {};
    const sa = v.score_a != null ? v.score_a : 0, sb = v.score_b != null ? v.score_b : 0;
    const rows = [
      ["最终 verify", a.final_verify_status, b.final_verify_status, ""],
      ["最终 diagnose", a.final_diagnose_status, b.final_diagnose_status, ""],
      ["first verify PASS", a.first_pass, b.first_pass, ""],
      ["verify 通过率", a.pass_rate, b.pass_rate, dd.pass_rate],
      ["步骤数", a.steps_total, b.steps_total, ""],
      ["first-bad-step", a.first_bad_step, b.first_bad_step, ""],
      ["已恢复", a.recovered, b.recovered, ""],
      ["失败分类", JSON.stringify(a.failures || {}), JSON.stringify(b.failures || {}), ""],
      ["过程反模式", JSON.stringify(a.anti_patterns || []), JSON.stringify(b.anti_patterns || []), ""],
      ["stdout 声明数", a.claims, b.claims, ""],
      ["改动源文件数", a.changed_source, b.changed_source, dd.changed_source],
      ["netlist drift pins", (a.drift || {}).total, (b.drift || {}).total, dd.drift_pins],
      ["Agent 耗时", fmtMs(a.agent_duration_ms), fmtMs(b.agent_duration_ms), dd.agent_duration_ms != null ? (dd.agent_duration_ms > 0 ? "+" : "") + fmtMs(Math.abs(dd.agent_duration_ms)) : ""],
      ["验证耗时", fmtMs(a.verify_duration_ms), fmtMs(b.verify_duration_ms), dd.verify_duration_ms != null ? (dd.verify_duration_ms > 0 ? "+" : "") + fmtMs(Math.abs(dd.verify_duration_ms)) : ""],
      ["score", sa, sb, dd.score],
    ];
    const metricsRows = rows.map((r) => `<tr><td>${esc(r[0])}</td><td>${esc(r[1] == null ? "—" : r[1])}</td><td>${esc(r[2] == null ? "—" : r[2])}</td><td class="r mono">${esc(r[3] == null ? "" : r[3])}</td></tr>`).join("");
    return launch + `
      <div class="card mt12">
        <div class="winner ${esc(v.winner || "tie")}">
          <span class="big">${esc(v.winner === "tie" ? "TIE" : ("Winner: " + v.winner))}</span>
          <span class="muted">score A <b>${esc(sa)}</b> · score B <b>${esc(sb)}</b></span>
          <a class="btn ghost" data-open-run="${esc(c.ids ? c.ids.a : state.compare.a)}">查看 A →</a>
          <a class="btn ghost" data-open-run="${esc(c.ids ? c.ids.b : state.compare.b)}">查看 B →</a>
        </div>
        <div class="bars">
          <div class="bar-row"><span>A · ${esc(a.label || a.run || state.compare.a)}</span><div class="bar-track"><div class="bar-fill a" style="width:${Math.max(0, Math.min(100, sa))}%"></div></div><span class="bar-val">${esc(sa)}</span></div>
          <div class="bar-row"><span>B · ${esc(b.label || b.run || state.compare.b)}</span><div class="bar-track"><div class="bar-fill b" style="width:${Math.max(0, Math.min(100, sb))}%"></div></div><span class="bar-val">${esc(sb)}</span></div>
        </div>
      </div>
      <div class="grid-2 mt12">
        <div class="card"><h3>差异原因 <span class="hint">${esc((v.reasons || []).length)}</span></h3>${(v.reasons || []).length ? `<ul class="reason-list">${v.reasons.map((r) => `<li>${md(r)}</li>`).join("")}</ul>` : '<div class="muted">指标一致</div>'}</div>
        <div class="card"><h3>下一步建议 <span class="hint">由 A/B 差异推导</span></h3>${suggestionsHTML(c.suggestions || [])}</div>
      </div>
      <div class="card mt12"><h3>指标明细</h3><table class="tbl"><thead><tr><th>指标</th><th>A</th><th>B</th><th class="r">Δ(B-A)</th></tr></thead><tbody>${metricsRows}</tbody></table></div>
      <div class="card mt12"><h3>Markdown <span class="hint">可直接贴进 PR / 周报</span></h3><details class="md-toggle"><summary class="muted small">展开 compare.md</summary><pre style="margin:8px 0 0;padding:10px;background:#070c18;border:1px solid var(--border-soft);border-radius:8px;font-family:var(--mono);font-size:11.5px;white-space:pre-wrap;color:#cbd5e1">${esc(c.markdown || "")}</pre></details></div>`;
  }

  function renderMain() {
    const main = $("#main");
    if (state.error) {
      main.innerHTML = `<div class="banner danger"><b>无法连接后端</b>：${esc(state.error)}<br>请确认 <code>python -m agentlens serve --runs runs</code> 正在运行。</div>`;
      return;
    }
    if (!state.runs.length) {
      main.innerHTML = `<div class="hero"><h1>还没有 run 记录</h1>
        <p class="muted">AgentLens UI 只读展示 <code>runs/</code> 下的 trace 证据。先在仓库根目录运行：</p>
        <div class="cmdline">python examples\\run_tc.py --with-ref4</div>
        <p class="muted small mt8">它会生成 TC1（好 run）、TC2（坏 run）、TC3（A/B + 恢复）、TC4（异常/篡改）、TC5（本地大板）等 run；页面会自动刷新。</p></div>`;
      return;
    }
    if (!state.selected) { main.innerHTML = '<div class="empty">选择左侧的一个 run</div>'; return; }
    const sum = state.runs.find((r) => r.id === state.selected) || { id: state.selected };
    if (state.detailLoading && !state.detail) {
      main.innerHTML = `<div class="hero"><div class="crumb">runs/${esc(sum.id)}</div><h1>${esc(sum.label || sum.id)}</h1><div class="pills">${verifyPill(sum.verify)}${diagPill(sum.diagnose)}</div></div><div class="loading"><span class="spinner"></span>加载 run 证据…</div>`;
      return;
    }
    const d = state.detail;
    if (!d) { main.innerHTML = '<div class="loading"><span class="spinner"></span>加载中…</div>'; return; }
    if (d.error) {
      main.innerHTML = `<div class="hero"><div class="crumb">runs/${esc(d.id)}</div><h1>${esc(sum.label || d.id)}</h1></div><div class="banner danger mt12"><b>无法读取 run</b>：${esc(d.error)}</div>`;
      return;
    }
    let content = "";
    if (state.tab === "overview") content = overviewHTML(d);
    else if (state.tab === "trace") content = traceHTML(d);
    else if (state.tab === "netlist") content = netlistHTML(d);
    else if (state.tab === "diag") content = diagHTML(d);
    else if (state.tab === "evidence") content = evidenceHTML(d);
    else if (state.tab === "compare") content = compareHTML(d);
    main.innerHTML = heroHTML(d) + tabsHTML(d) + content;
    bindMainEvents(d);
  }

  function bindMainEvents(d) {
    $$("#main .tab").forEach((b) => b.addEventListener("click", () => {
      state.tab = b.dataset.tab;
      if (state.tab === "compare") {
        ensureCompareDefaults();
        writeURL();
        renderMain();
        if (state.compare.a && state.compare.b) loadCompare(true);
      } else {
        writeURL();
        renderMain();
      }
    }));
    $$("#main [data-action='open-compare']").forEach((b) => b.addEventListener("click", () => {
      state.tab = "compare";
      ensureCompareDefaults();
      writeURL();
      renderMain();
      if (state.compare.a && state.compare.b) loadCompare(true);
    }));
    const a = $("#cmp-a"), b = $("#cmp-b");
    if (a) {
      a.value = state.compare.a || "";
      a.addEventListener("change", () => { state.compare.a = a.value; writeURL(); state.cmp = null; state.cmpSig = ""; if (state.compare.b && state.compare.a !== state.compare.b) loadCompare(); });
    }
    if (b) {
      b.value = state.compare.b || "";
      b.addEventListener("change", () => { state.compare.b = b.value; writeURL(); state.cmp = null; state.cmpSig = ""; if (state.compare.a && state.compare.a !== state.compare.b) loadCompare(); });
    }
    const runBtn = $("#cmp-run");
    if (runBtn) runBtn.addEventListener("click", () => {
      const na = ($("#cmp-a") || {}).value || "";
      const nb = ($("#cmp-b") || {}).value || "";
      state.compare.a = na; state.compare.b = nb; state.cmp = null; state.cmpSig = "";
      writeURL();
      if (na && nb) loadCompare();
    });
    const swap = $("#cmp-swap");
    if (swap) swap.addEventListener("click", () => {
      const t = state.compare.a; state.compare.a = state.compare.b; state.compare.b = t;
      state.cmp = null; state.cmpSig = "";
      writeURL();
      renderMain();
      if (state.compare.a && state.compare.b) loadCompare();
    });
    $$("#main [data-open-run]").forEach((el) => el.addEventListener("click", () => selectRun(el.dataset.openRun, "overview")));
  }

  function showFatal(msg) {
    const m = document.getElementById("main");
    if (m) m.innerHTML = '<div class="banner danger"><b>UI error</b><pre style="white-space:pre-wrap;margin:8px 0 0">' + esc(msg) + "</pre></div>";
    const lt = document.getElementById("live-text");
    if (lt) lt.textContent = "ERROR";
  }
  window.addEventListener("error", (e) => showFatal((e.error && (e.error.stack || e.error.message)) || e.message || "unknown error"));
  window.addEventListener("unhandledrejection", (e) => showFatal((e.reason && (e.reason.stack || e.reason.message)) || String(e.reason)));

  function init() {
    readURL();
    $("#search").addEventListener("input", (e) => { state.search = e.target.value; renderSidebar(); });
    $$("#filters .chip").forEach((c) => c.addEventListener("click", () => {
      state.filter = c.dataset.filter;
      $$("#filters .chip").forEach((x) => x.classList.toggle("active", x === c));
      renderSidebar();
    }));
    $("#refresh-btn").addEventListener("click", () => loadRuns(false));
    loadRuns(true);
    setInterval(() => loadRuns(false), 3000);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
