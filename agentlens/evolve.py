"""Skill self-evolution for AgentLens (deterministic, no LLM required).

Closed loop:
    failure evidence snapshot
      -> generate candidate rules from manual knowledge cards (or SKILL.md clauses)
      -> citation gate (every new rule must quote a real source verbatim)
      -> regression A/B on the "mistake notebook" (expected codes per case)
      -> adopt only if target codes are newly covered, coverage improves and there
         are ZERO regressions (no lost coverage, no new false positives)
      -> write rules.json + rules/<ID>.md + SKILL.md block + CHANGELOG + evidence
      -> append a hash-chained ledger entry (verifiable with `skill verify`)

A candidate without a citation is always rejected (no fabrication).  Skills are
plain directories: rules.json (source of truth), SKILL.md (+ generated rules
block), rules/*.md (progressive disclosure pages), CHANGELOG.md, ledger.jsonl,
evidence/*.json.
"""

from __future__ import annotations

import copy
import json
import os
import re

from . import docs as docs_mod
from . import handbook as handbook_mod

RULES_FORMAT = "agentlens-skill-rules-v1"
REGRESSION_FORMAT = "agentlens-skill-regression-v1"
EVIDENCE_FORMAT = "agentlens-evidence-v1"
EVOLUTION_FORMAT = "agentlens-evolution-evidence-v1"
VERIFY_FORMAT = "agentlens-skill-verify-v1"
REPORT_FORMAT = "agentlens-evolve-report-v1"
GENESIS = "GENESIS"
BLOCK_BEGIN = "<!-- agentlens:rules:begin -->"
BLOCK_END = "<!-- agentlens:rules:end -->"

sha256_json = handbook_mod.sha256_json
sha256_text = docs_mod.sha256_text
sha256_file = docs_mod.sha256_file

PROCESS_TEMPLATES = {
    "NETLIST_DRIFT": {
        "title": "网表漂移：先回滚、再核对、再重验",
        "advice": "发现 NETLIST_DRIFT 时：不要继续叠改；先回滚到 first-bad-step 之前的状态，核对 changed pins 是否有意修改，再带 --baseline-netlist 重新 verify。",
        "citation": {
            "kind": "skill",
            "section": "Non-negotiable rules #4",
            "quote": "On FAIL: roll back to the first-bad-step, fix, re-verify.",
        },
    },
    "REPEATED_FAILURE": {
        "title": "重复失败：停止叠改并回滚",
        "advice": "多次验证都是同一批失败项时：停止继续叠改，回滚到失败前状态，定位 first-bad-step。",
        "citation": {
            "kind": "skill",
            "section": "Non-negotiable rules #4",
            "quote": "repeated identical failures are flagged as",
        },
    },
}


def _rel(path: str, root: str) -> str:
    ap = os.path.abspath(path)
    ar = os.path.abspath(root)
    try:
        return os.path.relpath(ap, ar).replace(os.sep, "/")
    except ValueError:
        return ap.replace(os.sep, "/")


def _resolve(path: str, root: str) -> str:
    if os.path.isabs(path):
        return path
    p = os.path.join(root, path)
    return p if os.path.exists(p) else os.path.abspath(path)


# --------------------------------------------------------------------------- #
# loaders
# --------------------------------------------------------------------------- #


def load_skill(skill_dir: str) -> dict:
    path = os.path.join(skill_dir, "rules.json")
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or data.get("format") != RULES_FORMAT:
        raise ValueError(f"not an agentlens skill rules file: {path}")
    if not isinstance(data.get("rules"), list):
        raise ValueError(f"rules.json has no rules list: {path}")
    return data


def load_cards(cards_path: str | None) -> dict:
    if not cards_path:
        return {"format": "agentlens-cards-v1", "docs": [], "cards": []}
    return docs_mod.load_cards(cards_path)


def load_regression(manifest_path: str, root: str = ".") -> list[dict]:
    manifest_path = os.path.abspath(manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or data.get("format") != REGRESSION_FORMAT:
        raise ValueError(f"not an agentlens skill regression manifest: {manifest_path}")
    cases = []
    for i, item in enumerate(data.get("cases") or [], 1):
        cid = item.get("id") or f"case-{i}"
        expected = list(item.get("expected_codes") or [])
        snap_path = item.get("snapshot")
        if not snap_path:
            raise ValueError(f"case `{cid}` has no snapshot")
        sp = _resolve(snap_path, root)
        with open(sp, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
        if snap.get("format") != EVIDENCE_FORMAT:
            raise ValueError(f"case `{cid}` snapshot is not {EVIDENCE_FORMAT}: {sp}")
        observed = sorted(set(snap.get("codes") or []))
        if observed != sorted(set(expected)):
            raise ValueError(f"case `{cid}` label drift: expected={sorted(set(expected))} snapshot.codes={observed}")
        cases.append(
            {
                "id": cid,
                "kind": item.get("kind") or snap.get("kind") or "unknown",
                "note": item.get("note") or "",
                "expected_codes": sorted(set(expected)),
                "snapshot": snap,
                "snapshot_path": _rel(sp, root),
                "snapshot_sha256": sha256_file(sp),
            }
        )
    if not cases:
        raise ValueError("regression manifest has no cases")
    return cases


# --------------------------------------------------------------------------- #
# evidence snapshots
# --------------------------------------------------------------------------- #


def snapshot_from_run(run_dir: str, case: str, root: str = ".") -> dict:
    run_dir = os.path.abspath(run_dir)
    diag_path = os.path.join(run_dir, "diagnose.json")
    verify_path = os.path.join(run_dir, "verify.json")
    trace_path = os.path.join(run_dir, "trace.jsonl")
    if not os.path.exists(diag_path):
        raise ValueError(f"diagnose.json not found in {run_dir}")
    diag = json.load(open(diag_path, "r", encoding="utf-8"))
    verify = json.load(open(verify_path, "r", encoding="utf-8")) if os.path.exists(verify_path) else {}
    failures = [{"id": f.get("id"), "changed_pins": f.get("changed_pins") or []} for f in diag.get("failures") or []]
    anti = [{"code": a.get("code"), "severity": a.get("severity")} for a in diag.get("anti_patterns") or []]
    codes = sorted({f.get("id") for f in failures if f.get("id")} | {a.get("code") for a in anti if a.get("code")})
    source = {
        "kind": "run",
        "run": _rel(run_dir, root),
        "diagnose_sha256": sha256_file(diag_path),
        "verify_sha256": sha256_file(verify_path) if os.path.exists(verify_path) else None,
        "trace_sha256": sha256_file(trace_path) if os.path.exists(trace_path) else None,
    }
    return {
        "format": EVIDENCE_FORMAT,
        "kind": "run",
        "case": case,
        "source": source,
        "verify_status": diag.get("verify_status") or verify.get("status"),
        "diagnose_status": diag.get("status"),
        "codes": codes,
        "details": {
            "failures": failures,
            "anti_patterns": anti,
            "first_bad_step": (diag.get("first_bad_step") or {}).get("step") if diag.get("first_bad_step") else None,
            "recovered": diag.get("recovered"),
        },
    }


def snapshot_from_handbook(handbook_dir: str, case: str, root: str = ".") -> dict:
    handbook_dir = os.path.abspath(handbook_dir)
    hp = os.path.join(handbook_dir, "handbook.json")
    mp = os.path.join(handbook_dir, "manifest.json")
    if not os.path.exists(hp):
        raise ValueError(f"handbook.json not found in {handbook_dir}")
    hb = json.load(open(hp, "r", encoding="utf-8"))
    checks = hb.get("checks") or []
    failed = [c for c in checks if c.get("status") == "FAIL"]
    inconclusive = [c for c in checks if c.get("status") == "INCONCLUSIVE"]
    codes = sorted({c["code"] for c in failed if c.get("code")})
    source = {
        "kind": "handbook",
        "handbook": _rel(hp, root),
        "handbook_sha256": sha256_file(hp),
        "manifest_sha256": sha256_file(mp) if os.path.exists(mp) else None,
        "evidence_hash": hb.get("evidence_hash"),
        "netlist_sha256": (hb.get("sources") or {}).get("netlist_sha256"),
        "cards_sha256": (hb.get("sources") or {}).get("cards_sha256"),
    }
    return {
        "format": EVIDENCE_FORMAT,
        "kind": "handbook",
        "case": case,
        "source": source,
        "verify_status": hb.get("status"),
        "diagnose_status": None,
        "handbook_status": hb.get("status"),
        "codes": codes,
        "inconclusive_codes": sorted({c["code"] for c in inconclusive if c.get("code")}),
        "details": {
            "failed_checks": [
                {"id": c["id"], "code": c["code"], "message": c["message"], "evidence_sha256": c.get("evidence_sha256")}
                for c in failed
            ],
            "inconclusive_checks": [{"id": c["id"], "code": c["code"]} for c in inconclusive],
            "summary": hb.get("summary"),
        },
    }


def write_snapshot(snap: dict, out_path: str) -> str:
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(snap, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return out_path


# --------------------------------------------------------------------------- #
# rule evaluation
# --------------------------------------------------------------------------- #


def rule_matches(rule: dict, case: dict) -> bool:
    when = rule.get("when") or {}
    codes = set(case.get("codes") or [])
    snap = case.get("snapshot") or case
    if "codes_any" in when:
        return bool(codes & set(when.get("codes_any") or []))
    if "codes_all" in when:
        return set(when.get("codes_all") or []) <= codes
    if "codes_not" in when:
        return not bool(codes & set(when.get("codes_not") or []))
    if "facts_all" in when:
        facts = snap.get("facts") or {}
        return all(str(facts.get(k)) == str(v) for k, v in (when.get("facts_all") or {}).items())
    return False


def evaluate_cases(rules_doc: dict, cases: list[dict]) -> dict:
    rows = []
    total_expected = 0
    total_covered = 0
    total_fp = 0
    for case in cases:
        expected = sorted(set(case.get("expected_codes") or []))
        snapshot = case.get("snapshot") or {}
        fired = []
        for rule in rules_doc.get("rules") or []:
            if rule.get("enabled", True) is False:
                continue
            if rule_matches(rule, {"codes": snapshot.get("codes") or [], "snapshot": snapshot}):
                fired.append({"rule": rule.get("id"), "code": rule.get("code")})
        fired_codes = sorted({f["code"] for f in fired if f.get("code")})
        covered = sorted(set(expected) & set(fired_codes))
        uncovered = sorted(set(expected) - set(fired_codes))
        fp = sorted(set(fired_codes) - set(expected))
        total_expected += len(expected)
        total_covered += len(covered)
        total_fp += len(fp)
        rows.append(
            {
                "id": case.get("id"),
                "kind": case.get("kind"),
                "expected_codes": expected,
                "fired_rules": fired,
                "fired_codes": fired_codes,
                "covered": covered,
                "uncovered": uncovered,
                "false_positive_codes": fp,
                "ok": (not uncovered and not fp),
            }
        )
    metrics = {
        "cases": len(cases),
        "expected_total": total_expected,
        "covered_total": total_covered,
        "coverage": round(total_covered / total_expected, 4) if total_expected else 1.0,
        "false_positives": total_fp,
        "false_positive_cases": [r["id"] for r in rows if r["false_positive_codes"]],
        "cases_ok": sum(1 for r in rows if r["ok"]),
        "all_ok": all(r["ok"] for r in rows),
    }
    return {"metrics": metrics, "cases": rows}


def compare_evaluations(before: dict, after: dict) -> dict:
    b_by = {r["id"]: r for r in before["cases"]}
    rows = []
    regressions = []
    for a in after["cases"]:
        b = b_by.get(a["id"]) or {}
        new_fp = sorted(set(a["false_positive_codes"]) - set(b.get("false_positive_codes") or []))
        lost = sorted(set(b.get("covered") or []) - set(a.get("covered") or []))
        row = {
            "id": a["id"],
            "expected_codes": a["expected_codes"],
            "before_covered": b.get("covered") or [],
            "before_uncovered": b.get("uncovered") or [],
            "before_false_positives": b.get("false_positive_codes") or [],
            "after_covered": a["covered"],
            "after_uncovered": a["uncovered"],
            "after_false_positive_codes": a["false_positive_codes"],
            "after_fired_rules": a["fired_rules"],
            "new_false_positives": new_fp,
            "lost_coverage": lost,
        }
        rows.append(row)
        if new_fp or lost:
            regressions.append({"id": a["id"], "new_false_positives": new_fp, "lost_coverage": lost})
    improved = after["metrics"]["covered_total"] > before["metrics"]["covered_total"] and not regressions
    return {
        "before": before["metrics"],
        "after": after["metrics"],
        "cases": rows,
        "no_regression": not regressions,
        "regressions": regressions,
        "improved": improved,
    }


# --------------------------------------------------------------------------- #
# citations + candidates
# --------------------------------------------------------------------------- #


def validate_citation(rule: dict, root: str = ".", skill_dir: str | None = None) -> tuple[bool, str]:
    c = rule.get("citation") or {}
    kind = c.get("kind")
    quote = c.get("quote") or ""
    if not quote:
        return False, "缺少引用原文（quote 为空）"
    if c.get("quote_sha256") and c["quote_sha256"] != sha256_text(quote):
        return False, "quote_sha256 与 quote 不一致"
    if kind == "manual":
        candidates = []
        if c.get("doc_path"):
            candidates.append(os.path.join(root, c["doc_path"]))
        if not candidates or not any(os.path.exists(p) for p in candidates):
            return False, f"引用文档不存在: {c.get('doc_path')}"
        p = next(p for p in candidates if os.path.exists(p))
        raw = open(p, "r", encoding="utf-8", errors="replace").read()
        if c.get("doc_sha256") and sha256_file(p) != c["doc_sha256"]:
            return False, "doc_sha256 与当前文档不一致（文档已变更）"
        if quote not in docs_mod.narrative_text(raw):
            return False, "引用原文未在文档正文中逐字出现"
        return True, "ok (manual quote verified verbatim)"
    if kind == "skill":
        p = None
        if c.get("doc"):
            p = os.path.join(root, c["doc"])
        if (not p or not os.path.exists(p)) and skill_dir:
            cand = os.path.join(skill_dir, "SKILL.md")
            if os.path.exists(cand):
                p = cand
        if not p or not os.path.exists(p):
            return False, f"技能条款文档不存在: {c.get('doc')}"
        text = open(p, "r", encoding="utf-8", errors="replace").read()
        if quote not in text:
            return False, "引用条款未在 SKILL.md 中逐字出现"
        return True, "ok (skill clause verified verbatim)"
    return False, f"未知引用类型: {kind}"


def build_candidate(code: str, snapshot: dict, cards_doc: dict, target_case: str, target_sha: str, skill_dir: str, root: str) -> dict:
    rid = "R-" + code.replace("_", "-")
    provenance = {
        "origin": "evolve",
        "from_case": target_case,
        "evidence_sha256": target_sha,
        "cards_sha256": docs_mod.cards_sha256(cards_doc) if cards_doc.get("cards") else None,
        "generator": "agentlens-evolve-v1",
    }
    if code in handbook_mod.CODE_TO_CARD_FILTER:
        cards = handbook_mod._cards_for(cards_doc.get("cards") or [], **handbook_mod.CODE_TO_CARD_FILTER[code])
        if not cards:
            return {"code": code, "rule": None, "rejection": f"NO_CARD: 知识卡中没有与 {code} 对应的手册条款"}
        card = cards[0]
        cite = {
            "kind": "manual",
            "card_id": card.get("id"),
            "doc": card.get("doc"),
            "doc_path": card.get("doc_path"),
            "doc_sha256": card.get("doc_sha256"),
            "page": card.get("page"),
            "section": card.get("section"),
            "heading": card.get("heading"),
            "quote": card.get("quote"),
            "quote_sha256": card.get("quote_sha256"),
            "quote_verified": card.get("quote_verified"),
        }
        rule = {
            "id": rid,
            "code": code,
            "title": f"{card.get('component')} · {card.get('heading') or card.get('category')}",
            "advice": f"核对项 `{code}` 触发时：{card.get('rule')}",
            "when": {"codes_any": [code]},
            "citation": cite,
            "provenance": provenance,
        }
        return {"code": code, "rule": rule, "rejection": None, "source_card": card.get("id")}
    if code in PROCESS_TEMPLATES:
        tpl = PROCESS_TEMPLATES[code]
        cite = {
            "kind": "skill",
            "doc": "skills/agentlens/SKILL.md",
            "section": tpl["citation"]["section"],
            "quote": tpl["citation"]["quote"],
        }
        rule = {
            "id": rid,
            "code": code,
            "title": tpl["title"],
            "advice": tpl["advice"],
            "when": {"codes_any": [code]},
            "citation": cite,
            "provenance": provenance,
        }
        return {"code": code, "rule": rule, "rejection": None, "source_card": None}
    return {
        "code": code,
        "rule": None,
        "rejection": f"NO_CITATION: 手册知识卡与 SKILL.md 既有条款都未覆盖 {code}，拒绝编造规则",
    }


# --------------------------------------------------------------------------- #
# rendering + ledger
# --------------------------------------------------------------------------- #


def _bump_minor(version: str) -> str:
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", str(version or "0.1.0"))
    if not m:
        return "0.2.0"
    return f"{m.group(1)}.{int(m.group(2)) + 1}.0"


def _when_text(when: dict) -> str:
    if "codes_any" in when:
        return ", ".join(when["codes_any"])
    if "codes_all" in when:
        return " & ".join(when["codes_all"])
    if "codes_not" in when:
        return "not " + ", ".join(when["codes_not"])
    return json.dumps(when, ensure_ascii=False, sort_keys=True)


def _source_text(rule: dict) -> str:
    c = rule.get("citation") or {}
    if c.get("kind") == "manual":
        return f"manual `{c.get('card_id')}` {c.get('doc')} p.{c.get('page')} {c.get('section')}"
    if c.get("kind") == "skill":
        return f"skill clause: {c.get('section') or ''}"
    return "?"


def render_rules_block(rules_doc: dict) -> str:
    lines = [
        BLOCK_BEGIN,
        f"## Rules (evolved; generated from rules.json v{rules_doc.get('version')})",
        "",
        "| Rule | Triggers on | Action | Source |",
        "|---|---|---|---|",
    ]
    for r in rules_doc.get("rules") or []:
        if r.get("enabled", True) is False:
            continue
        action = str(r.get("advice") or "").replace("|", "\\|").replace("\n", " ")
        if len(action) > 150:
            action = action[:149] + "…"
        lines.append(f"| `{r.get('id')}` | `{_when_text(r.get('when') or {})}` | {action} | {_source_text(r).replace('|', '/')} |")
    lines += [
        "",
        "Each rule has a detailed page under `rules/<RULE_ID>.md` (citation quote, evidence hash, provenance).",
        "Rules are added only after passing the citation gate and the regression gate; see `ledger.jsonl` and `evidence/`.",
        "",
        BLOCK_END,
    ]
    return "\n".join(lines) + "\n"


def extract_rules_block(skill_md_text: str) -> str | None:
    if BLOCK_BEGIN not in skill_md_text or BLOCK_END not in skill_md_text:
        return None
    start = skill_md_text.index(BLOCK_BEGIN)
    end = skill_md_text.index(BLOCK_END, start) + len(BLOCK_END)
    return skill_md_text[start:end]


def apply_rules_block(skill_md_text: str, rules_doc: dict) -> str:
    block = render_rules_block(rules_doc).rstrip("\n")
    existing = extract_rules_block(skill_md_text)
    if existing is not None:
        return skill_md_text.replace(existing, block)
    return skill_md_text.rstrip("\n") + "\n\n" + block + "\n"


def rule_page_markdown(rule: dict, version: str, ledger_seq: int | None = None) -> str:
    c = rule.get("citation") or {}
    p = rule.get("provenance") or {}
    lines = [
        f"# {rule.get('id')}",
        "",
        f"- code: `{rule.get('code')}`",
        f"- trigger: `{_when_text(rule.get('when') or {})}`",
        f"- title: {rule.get('title') or ''}",
        f"- added in skill version: {version}",
    ]
    if ledger_seq is not None:
        lines.append(f"- ledger entry: `ledger.jsonl` seq {ledger_seq}")
    lines += [
        "",
        "## Action",
        "",
        str(rule.get("advice") or ""),
        "",
        "## Citation",
        "",
        f"- kind: {c.get('kind')}",
        f"- document: {c.get('doc')}",
    ]
    if c.get("kind") == "manual":
        lines.append(f"- location: p.{c.get('page')} {c.get('section')} {c.get('heading') or ''}".rstrip())
        lines.append(f"- card: `{c.get('card_id')}`")
        lines.append(f"- doc_sha256: `{c.get('doc_sha256')}`")
    else:
        lines.append(f"- location: {c.get('section') or ''}")
    lines += [
        f"- quote_sha256: `{c.get('quote_sha256') or sha256_text(c.get('quote') or '')}`",
        "",
        f"> {c.get('quote') or ''}",
        "",
        "## Provenance",
        "",
        f"- origin: {p.get('origin')}",
        f"- from_case: `{p.get('from_case')}`",
        f"- evidence_sha256: `{p.get('evidence_sha256')}`",
        f"- generator: {p.get('generator')}",
        "",
    ]
    return "\n".join(lines)


def load_ledger(skill_dir: str) -> list[dict]:
    path = os.path.join(skill_dir, "ledger.jsonl")
    if not os.path.exists(path):
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except Exception as exc:
                raise ValueError(f"bad ledger line {i}: {exc}") from exc
    return entries


def _ledger_entry_hash(entry: dict) -> str:
    return sha256_json({k: v for k, v in entry.items() if k != "hash"})


def _append_ledger(skill_dir: str, entry: dict) -> dict:
    entries = load_ledger(skill_dir)
    prev = entries[-1]["hash"] if entries else GENESIS
    full = {"seq": len(entries) + 1, **entry, "prev_hash": prev}
    full["hash"] = _ledger_entry_hash(full)
    path = os.path.join(skill_dir, "ledger.jsonl")
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(full, ensure_ascii=False, sort_keys=True) + "\n")
    return full


# --------------------------------------------------------------------------- #
# evolve
# --------------------------------------------------------------------------- #


def evolve(
    skill_dir: str,
    target_snapshot_path: str,
    regression_manifest: str,
    cards_path: str | None = None,
    apply: bool = False,
    root: str = ".",
) -> dict:
    skill_dir = os.path.abspath(skill_dir)
    root = os.path.abspath(root)
    rules_doc = load_skill(skill_dir)
    cases = load_regression(regression_manifest, root=root)
    cards_doc = load_cards(cards_path)
    target_snapshot_path = os.path.abspath(target_snapshot_path)
    target = json.load(open(target_snapshot_path, "r", encoding="utf-8"))
    if target.get("format") != EVIDENCE_FORMAT:
        raise ValueError(f"target snapshot is not {EVIDENCE_FORMAT}: {target_snapshot_path}")
    target_case = target.get("case") or target.get("case_id") or os.path.splitext(os.path.basename(target_snapshot_path))[0]
    target_sha = sha256_file(target_snapshot_path)

    before = evaluate_cases(rules_doc, cases)
    existing_codes = {r.get("code") for r in rules_doc.get("rules") or [] if r.get("enabled", True) is not False}
    target_codes = sorted(set(target.get("codes") or []))
    candidates: list[dict] = []
    for code in target_codes:
        if code in existing_codes:
            candidates.append({"code": code, "rule": None, "rejection": None, "already_covered": True})
            continue
        cand = build_candidate(code, target, cards_doc, target_case, target_sha, skill_dir, root)
        rule = cand.get("rule")
        if rule is not None:
            ok, reason = validate_citation(rule, root, skill_dir=skill_dir)
            cand["citation_gate"] = {"ok": ok, "reason": reason}
            if not ok:
                cand["rule"] = None
                cand["rejection"] = f"CITATION_GATE: {reason}"
        else:
            cand["citation_gate"] = {"ok": False, "reason": cand.get("rejection") or "no citation"}
        candidates.append(cand)

    legal_rules = [c["rule"] for c in candidates if c.get("rule")]
    rejected = [{"code": c["code"], "reason": c["rejection"]} for c in candidates if c.get("rejection")]
    tentative = copy.deepcopy(rules_doc)
    tentative["rules"] = list(tentative.get("rules") or []) + legal_rules
    after = evaluate_cases(tentative, cases)
    diff = compare_evaluations(before, after)

    target_legal_codes = {r["code"] for r in legal_rules}
    after_by = {r["id"]: r for r in after["cases"]}
    target_row_after = next((r for r in after["cases"] if r["id"] == target_case), None)
    target_unresolved = sorted(set(c for c in target_codes if c not in existing_codes) - target_legal_codes)
    if target_row_after is not None:
        target_covered = sorted(set(target_codes) & set(target_row_after["covered"]))
        target_uncovered = sorted(set(target_codes) - set(target_row_after["covered"]))
    else:
        # target is not a regression case: it can only be judged by the generated rules
        target_covered = sorted(target_legal_codes)
        target_uncovered = sorted(set(target_codes) - set(target_legal_codes))
    target_gate_ok = bool(target_legal_codes) and not target_unresolved
    decision = "ADOPT" if (legal_rules and target_gate_ok and diff["no_regression"] and diff["improved"]) else "REJECT"
    reason = None
    if decision == "REJECT":
        if not legal_rules:
            reason = "NO_LEGAL_CANDIDATE: 没有通过引用门禁的候选规则（不编造）"
        elif not target_gate_ok:
            reason = "TARGET_NOT_COVERED: 目标失败未被候选规则覆盖"
        elif not diff["no_regression"]:
            reason = "REGRESSION: 候选规则引入回归（丢失覆盖或产生误报）"
        elif not diff["improved"]:
            reason = "NO_IMPROVEMENT: 覆盖度未提升"

    report = {
        "format": REPORT_FORMAT,
        "decision": decision,
        "applied": False,
        "reason": reason,
        "skill": rules_doc.get("skill") or "agentlens",
        "from_version": rules_doc.get("version"),
        "to_version": _bump_minor(rules_doc.get("version")) if decision == "ADOPT" else rules_doc.get("version"),
        "target": {"case": target_case, "snapshot": _rel(target_snapshot_path, root), "evidence_sha256": target_sha, "codes": target_codes},
        "candidates": [
            {
                "code": c["code"],
                "rule": c.get("rule"),
                "source_card": c.get("source_card"),
                "citation_gate": c.get("citation_gate"),
                "rejection": c.get("rejection"),
                "already_covered": c.get("already_covered", False),
            }
            for c in candidates
        ],
        "adopted_rules": [r["id"] for r in legal_rules] if decision == "ADOPT" else [],
        "rejected": rejected,
        "gates": {
            "citation_gate": {"ok": all(c.get("citation_gate", {}).get("ok") for c in candidates if c.get("rule") or c.get("rejection")), "admitted": len(legal_rules), "rejected": len(rejected)},
            "target_gate": {"ok": target_gate_ok, "target_covered": target_covered, "target_uncovered": target_uncovered},
            "regression_gate": {"ok": diff["no_regression"], "no_regression": diff["no_regression"], "improved": diff["improved"], "regressions": diff["regressions"]},
        },
        "regression": diff,
    }
    if not apply:
        return report

    seq = len(load_ledger(skill_dir)) + 1
    artifacts: dict[str, dict] = {}
    if decision == "ADOPT":
        new_version = report["to_version"]
        new_rules_doc = copy.deepcopy(rules_doc)
        new_rules_doc["version"] = new_version
        new_rules_doc["rules"] = list(new_rules_doc.get("rules") or []) + legal_rules
        # rules.json
        rules_path = os.path.join(skill_dir, "rules.json")
        with open(rules_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(new_rules_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        artifacts["rules.json"] = {"sha256": sha256_file(rules_path)}
        # rule pages
        rdir = os.path.join(skill_dir, "rules")
        os.makedirs(rdir, exist_ok=True)
        for r in legal_rules:
            rp = os.path.join(rdir, f"{r['id']}.md")
            with open(rp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(rule_page_markdown(r, new_version, ledger_seq=seq))
            artifacts[f"rules/{r['id']}.md"] = {"sha256": sha256_file(rp)}
        # SKILL.md block
        skill_md_path = os.path.join(skill_dir, "SKILL.md")
        text = open(skill_md_path, "r", encoding="utf-8").read() if os.path.exists(skill_md_path) else "---\nname: agentlens\ndescription: AgentLens skill\n---\n"
        new_text = apply_rules_block(text, new_rules_doc)
        with open(skill_md_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new_text)
        artifacts["SKILL.md"] = {"sha256": sha256_file(skill_md_path)}
        # CHANGELOG.md
        cl_path = os.path.join(skill_dir, "CHANGELOG.md")
        lines = ["## v" + new_version + f" (evolve seq {seq}; target `{target_case}`)", ""]
        for r in legal_rules:
            c = r.get("citation") or {}
            lines.append(
                f"- ADOPT `{r['id']}` ← `{r['code']}` — {_source_text(r)} (from {r['provenance']['from_case']}, evidence `{r['provenance']['evidence_sha256'][:16]}…`)"
            )
        for rj in rejected:
            lines.append(f"- REJECT `{rj['code']}` — {rj['reason']}")
        m = diff["after"]
        b = diff["before"]
        lines.append(
            f"- regression: coverage {b['covered_total']}/{b['expected_total']} → {m['covered_total']}/{m['expected_total']}, "
            f"false positives {b['false_positives']} → {m['false_positives']}, no regression across {m['cases']} cases."
        )
        lines.append("")
        with open(cl_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        report["applied"] = True
    else:
        report["applied"] = False

    # evidence file
    ev_dir = os.path.join(skill_dir, "evidence")
    os.makedirs(ev_dir, exist_ok=True)
    ev_name = f"evolution-{seq:04d}.json"
    ev_path = os.path.join(ev_dir, ev_name)
    evidence = {
        "format": EVOLUTION_FORMAT,
        "seq": seq,
        "decision": decision,
        "reason": reason,
        "skill": report["skill"],
        "from_version": report["from_version"],
        "to_version": report["to_version"],
        "target": report["target"],
        "candidates": report["candidates"],
        "adopted_rules": report["adopted_rules"],
        "rejected": rejected,
        "gates": report["gates"],
        "regression": diff,
        "artifacts": artifacts,
    }
    with open(ev_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    entry = {
        "kind": "evolve",
        "skill": report["skill"],
        "decision": decision,
        "reason": reason,
        "from_version": report["from_version"],
        "to_version": report["to_version"],
        "target_case": target_case,
        "target_evidence_sha256": target_sha,
        "adopted_rules": report["adopted_rules"],
        "rejected_candidates": rejected,
        "evidence": f"evidence/{ev_name}",
        "evidence_sha256": sha256_file(ev_path),
        "artifacts": {k: v["sha256"] for k, v in artifacts.items()},
    }
    ledger_entry = _append_ledger(skill_dir, entry)
    report["applied"] = True
    report["ledger_entry"] = ledger_entry
    report["evidence"] = f"evidence/{ev_name}"
    report["artifacts"] = artifacts
    return report


# --------------------------------------------------------------------------- #
# verify
# --------------------------------------------------------------------------- #


def verify_skill(skill_dir: str, root: str = ".") -> dict:
    skill_dir = os.path.abspath(skill_dir)
    root = os.path.abspath(root)
    issues: list[str] = []
    checks: list[dict] = []
    try:
        rules_doc = load_skill(skill_dir)
    except Exception as exc:
        return {"format": VERIFY_FORMAT, "status": "FAIL", "issues": [str(exc)], "checks": [], "ledger_entries": 0, "rules": 0}
    rules = rules_doc.get("rules") or []
    ids = [r.get("id") for r in rules]
    if len(ids) != len(set(ids)):
        issues.append("rules.json 中存在重复的 rule id")
    for r in rules:
        ok, reason = validate_citation(r, root, skill_dir=skill_dir)
        checks.append({"rule": r.get("id"), "kind": "citation", "ok": ok, "detail": reason})
        if not ok:
            issues.append(f"规则 {r.get('id')} 引用校验失败: {reason}")
        w = r.get("when") or {}
        if not any(k in w for k in ("codes_any", "codes_all", "codes_not", "facts_all")):
            issues.append(f"规则 {r.get('id')} 缺少可判定的触发条件 when")

    entries = load_ledger(skill_dir)
    prev = GENESIS
    for e in entries:
        seq = e.get("seq")
        chain_ok = e.get("prev_hash") == prev
        hash_ok = _ledger_entry_hash(e) == e.get("hash")
        ev_rel = e.get("evidence") or ""
        ev_path = os.path.join(skill_dir, ev_rel)
        ev_exists = bool(ev_rel) and os.path.exists(ev_path)
        ev_sha_ok = ev_exists and sha256_file(ev_path) == e.get("evidence_sha256")
        checks.append({"ledger": seq, "kind": "ledger", "ok": chain_ok and hash_ok, "detail": f"prev={'ok' if chain_ok else 'BAD'} hash={'ok' if hash_ok else 'BAD'}"})
        checks.append({"ledger": seq, "kind": "evidence", "ok": ev_exists and ev_sha_ok, "detail": ev_rel if ev_exists and ev_sha_ok else f"missing/mismatch: {ev_rel}"})
        if not (chain_ok and hash_ok):
            issues.append(f"ledger seq {seq} 哈希链校验失败")
        if not (ev_exists and ev_sha_ok):
            issues.append(f"ledger seq {seq} 的证据文件缺失或哈希不一致: {ev_rel}")
        if ev_exists:
            try:
                ev = json.load(open(ev_path, "r", encoding="utf-8"))
                if ev.get("seq") != seq or ev.get("decision") != e.get("decision"):
                    issues.append(f"ledger seq {seq} 与证据文件内容不一致")
            except Exception as exc:
                issues.append(f"ledger seq {seq} 证据文件无法解析: {exc}")
        prev = e.get("hash")

    adopt_entries = [e for e in entries if e.get("decision") == "ADOPT"]
    if adopt_entries:
        last = adopt_entries[-1]
        if rules_doc.get("version") != last.get("to_version"):
            issues.append(f"rules.json version={rules_doc.get('version')} 与最后一次 ADOPT 的 to_version={last.get('to_version')} 不一致")
        for rel, sha in (last.get("artifacts") or {}).items():
            p = os.path.join(skill_dir, rel)
            ok = os.path.exists(p) and sha256_file(p) == sha
            checks.append({"rule": rel, "kind": "artifact", "ok": ok, "detail": "sha256 match" if ok else "missing/mismatch"})
            if not ok:
                issues.append(f"产物 {rel} 与最后一次 ADOPT 记录的 sha256 不一致")
    elif rules_doc.get("version") not in (None, "0.1.0"):
        checks.append({"rule": "version", "kind": "info", "ok": True, "detail": "no ledger adopt entries yet"})

    skill_md_path = os.path.join(skill_dir, "SKILL.md")
    if not os.path.exists(skill_md_path):
        issues.append("缺少 SKILL.md")
    else:
        text = open(skill_md_path, "r", encoding="utf-8", errors="replace").read()
        block = extract_rules_block(text)
        if block is None:
            if adopt_entries:
                issues.append("SKILL.md 缺少生成的 rules block（<!-- agentlens:rules:begin --> … end）")
            else:
                checks.append({"rule": "SKILL.md", "kind": "block", "ok": True, "detail": "no adopted rules yet (no generated block)"})
        else:
            expected = render_rules_block(rules_doc).rstrip("\n")
            sync_ok = block.rstrip("\n") == expected
            checks.append({"rule": "SKILL.md", "kind": "block", "ok": sync_ok, "detail": "in sync with rules.json" if sync_ok else "out of sync with rules.json"})
            if not sync_ok:
                issues.append("SKILL.md 的 rules block 与 rules.json 不同步")
        if not text.startswith("---"):
            issues.append("SKILL.md 缺少 YAML frontmatter（name/description）")

    return {
        "format": VERIFY_FORMAT,
        "status": "PASS" if not issues else "FAIL",
        "skill": rules_doc.get("skill"),
        "version": rules_doc.get("version"),
        "rules": len(rules),
        "ledger_entries": len(entries),
        "checks": checks,
        "issues": issues,
    }
