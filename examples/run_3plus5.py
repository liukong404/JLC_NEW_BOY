"""AgentLens 3+5 end-to-end acceptance runner (offline, deterministic, no LLM/EDA needed).

Runs:
  5) doc compiler: manuals -> knowledge cards (14 cards, verbatim quotes)
     Board Handbook: clean board (6 PASS / 1 INCONCLUSIVE) and injected-flaw board
     (5 FAIL = 5/5 injected flaws, 0 false positives on clean board), offline HTML
     + manifest verification + determinism
  3) skill self-evolution: committed skill eval/verify (9 rules, 3 ledger entries),
     plus a live evolution from the baseline rules in a temp copy that must
     reproduce the committed skill byte-for-byte (ADOPT, ADOPT, REJECT), then eval
     and ledger verify.

Usage:
    python examples/run_3plus5.py
    python examples/run_3plus5.py --out runs/3plus5
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agentlens import db, docs, evolve, handbook, search  # noqa: E402

FIX = os.path.join(ROOT, "fixtures")
MANUALS = os.path.join(FIX, "handbook_board", "manuals")
CARDS = os.path.join(FIX, "handbook_board", "cards.json")
NETLISTS = os.path.join(FIX, "netlists")
SKILL = os.path.join(ROOT, "skills", "agentlens")
REG = os.path.join(ROOT, "examples", "skill_regression.json")
REG_REJECT = os.path.join(ROOT, "examples", "skill_regression_reject.json")
CASES = os.path.join(ROOT, "examples", "skill_regression", "cases")
FLAW_CODES = {
    "I2C_PULLUP_MISSING",
    "LDO_ENABLE_FLOATING",
    "LDO_OUTPUT_CAP_MISSING",
    "MCU_DECOUPLING_MISSING",
    "MCU_IO_OVER_VOLTAGE",
}


class Checker:
    def __init__(self) -> None:
        self.results: list[dict] = []

    def check(self, area: str, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append({"area": area, "check": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {area}: {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)


def _cards_json_hash(cards: dict) -> str:
    return docs.cards_sha256(cards)


def _build_handbook(project_name: str, netlist_name: str, cards: dict, out_dir: str, title: str):
    nl = handbook.load_netlist(os.path.join(NETLISTS, netlist_name))
    bom = handbook.bom_from_project(os.path.join(FIX, project_name))
    netlist_file = "fixtures/netlists/" + netlist_name
    hb = handbook.build_handbook(
        nl, cards, bom, project_name, title=title,
        sources_extra={"project": project_name, "netlist_file": netlist_file},
    )
    man = handbook.write_handbook(hb, out_dir, command="agentlens handbook")
    return hb, man


def _baseline_skill(work: str) -> str:
    rules = json.load(open(os.path.join(SKILL, "rules.json"), encoding="utf-8"))
    base = [copy.deepcopy(r) for r in rules["rules"] if (r.get("provenance") or {}).get("origin") == "baseline"]
    sd = os.path.join(work, "live_skill")
    os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, "rules.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"format": evolve.RULES_FORMAT, "skill": "agentlens", "version": "0.1.0", "rules": base}, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    text = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    block = evolve.extract_rules_block(text)
    if block:
        text = text.replace(block, "").rstrip() + "\n"
    with open(os.path.join(sd, "SKILL.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return sd


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AgentLens 3+5 acceptance runner")
    ap.add_argument("--out", default=os.path.join(ROOT, "runs", "3plus5"))
    ap.add_argument("--evidence-out", default=os.path.join(ROOT, "docs", "evidence", "3plus5_summary.json"))
    args = ap.parse_args(argv)
    work = os.path.abspath(args.out)
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work, exist_ok=True)
    chk = Checker()
    base_rules = json.load(open(os.path.join(SKILL, "rules.json"), encoding="utf-8"))
    art = {"work": work}

    # ------------------------- 5: Doc Compiler ------------------------- #
    compiled = docs.compile_manuals(MANUALS, root=ROOT)
    committed_cards = docs.load_cards(CARDS)
    chk.check("DOC", "manuals compile PASS (4 docs / 14 cards)", compiled["status"] == "PASS" and compiled["stats"]["docs"] == 4 and compiled["stats"]["cards"] == 14, json.dumps(compiled["stats"], ensure_ascii=False))
    chk.check("DOC", "all 14 quotes verified verbatim in document narrative", compiled["stats"]["quotes_verified"] == 14, f"{compiled['stats']['quotes_verified']}/{compiled['stats']['quotes_total']}")
    chk.check("DOC", "cards.json is reproducible (same cards_sha256 as committed)", _cards_json_hash(compiled) == _cards_json_hash(committed_cards), _cards_json_hash(compiled)[:16])

    # ------------------------- 5: Board Handbook ------------------------- #
    clean_dir = os.path.join(work, "handbook_clean")
    flawed_dir = os.path.join(work, "handbook_flawed")
    hb_c, man_c = _build_handbook("handbook_board", "handbook_board.json", compiled, clean_dir, "温控节点板 · 用户/维修手册（干净板）")
    hb_f, man_f = _build_handbook("handbook_board_flawed", "handbook_board_flawed.json", compiled, flawed_dir, "温控节点板 · 用户/维修手册（注入 5 处缺陷）")
    cs, fs = hb_c["summary"], hb_f["summary"]
    chk.check("HB", "clean board: 6 PASS / 0 FAIL / 1 INCONCLUSIVE (honest manual gap)", hb_c["status"] == "PASS" and (cs["pass"], cs["fail"], cs["inconclusive"]) == (6, 0, 1), f"status={hb_c['status']} {cs['pass']}/{cs['fail']}/{cs['inconclusive']}")
    failed_codes = {c["code"] for c in hb_f["checks"] if c["status"] == "FAIL"}
    clean_failed = {c["code"] for c in hb_c["checks"] if c["status"] == "FAIL"}
    chk.check("HB", "flawed board: injected flaws caught 5/5 (recall)", hb_f["status"] == "FAIL" and failed_codes == FLAW_CODES, ",".join(sorted(failed_codes)))
    chk.check("HB", "clean board false positives = 0", clean_failed == set(), ",".join(sorted(clean_failed)) or "none")
    chk.check("HB", "honest INCONCLUSIVE stays INCONCLUSIVE on both boards", [c["status"] for c in hb_c["checks"] if c["code"] == "MCU_RESET_FILTER_UNVERIFIED"] == ["INCONCLUSIVE"] and [c["status"] for c in hb_f["checks"] if c["code"] == "MCU_RESET_FILTER_UNVERIFIED"] == ["INCONCLUSIVE"])
    chk.check("HB", "every conclusion has manual citation + evidence hash", all(c["citations"] and c["evidence_sha256"] and all(ci.get("quote") and ci.get("page") is not None and ci.get("section") for ci in c["citations"]) for hb in (hb_c, hb_f) for c in hb["checks"]))
    # citation quotes still verbatim in the source docs
    quote_ok = True
    for hb in (hb_c, hb_f):
        for c in hb["checks"]:
            for ci in c["citations"]:
                raw = open(os.path.join(ROOT, ci["doc_path"]), encoding="utf-8").read()
                if ci["quote"] not in docs.narrative_text(raw) or docs.sha256_text(ci["quote"]) != ci["quote_sha256"]:
                    quote_ok = False
    chk.check("HB", "citations verify verbatim against source manuals", quote_ok)
    # evidence hash reproducibility vs committed outputs
    committed_c = json.load(open(os.path.join(ROOT, "docs", "handbook", "clean", "handbook.json"), encoding="utf-8"))
    committed_f = json.load(open(os.path.join(ROOT, "docs", "handbook", "flawed", "handbook.json"), encoding="utf-8"))
    chk.check("HB", "evidence_hash matches committed clean/flawed handbooks", hb_c["evidence_hash"] == committed_c["evidence_hash"] and hb_f["evidence_hash"] == committed_f["evidence_hash"], hb_c["evidence_hash"][:16] + " / " + hb_f["evidence_hash"][:16])
    vc, vf = handbook.verify_handbook_dir(clean_dir), handbook.verify_handbook_dir(flawed_dir)
    chk.check("HB", "manifest/HTML/check-hash verification PASS", vc["status"] == "PASS" and vf["status"] == "PASS", "; ".join(vc["issues"] + vf["issues"]) or "ok")
    html_f = open(os.path.join(flawed_dir, "handbook.html"), encoding="utf-8").read()
    chk.check("HB", "offline interactive HTML (single file, no external URLs, dialog + data)", all(x in html_f for x in ("手册核对与疑点", "与手册不一致的疑点（5）", "LDO_ENABLE_FLOATING", 'id="hb-data"', "<dialog", "测量点（点击行查看证据）")) and "<script src" not in html_f and "http://" not in html_f and "https://" not in html_f, f"{len(html_f)} bytes")
    hb_f2, _ = _build_handbook("handbook_board_flawed", "handbook_board_flawed.json", compiled, os.path.join(work, "handbook_flawed_2"), "温控节点板 · 用户/维修手册（注入 5 处缺陷）")
    same_json = open(os.path.join(flawed_dir, "handbook.json"), encoding="utf-8").read() == open(os.path.join(work, "handbook_flawed_2", "handbook.json"), encoding="utf-8").read()
    chk.check("HB", "deterministic rebuild (identical handbook.json + evidence_hash)", hb_f2["evidence_hash"] == hb_f["evidence_hash"] and same_json)
    art["handbook"] = {"clean": {"status": hb_c["status"], "summary": cs, "evidence_hash": hb_c["evidence_hash"]}, "flawed": {"status": hb_f["status"], "summary": fs, "evidence_hash": hb_f["evidence_hash"], "failed_codes": sorted(failed_codes)}, "recall": "5/5", "false_positives_clean": 0}

    # ------------------------- 3: committed skill ------------------------- #
    rules_doc = evolve.load_skill(SKILL)
    cases = evolve.load_regression(REG, root=ROOT)
    ev = evolve.evaluate_cases(rules_doc, cases)
    m = ev["metrics"]
    chk.check("SKILL", "committed skill eval: 7/7 expected codes covered, 0 false positives", ev["metrics"]["all_ok"] and (m["covered_total"], m["expected_total"], m["false_positives"]) == (7, 7, 0), f"v{rules_doc['version']} rules={len(rules_doc['rules'])} coverage={m['covered_total']}/{m['expected_total']} fp={m['false_positives']}")
    ver = evolve.verify_skill(SKILL, root=ROOT)
    chk.check("SKILL", "committed skill verify: rules/citations/ledger/artifacts PASS", ver["status"] == "PASS", "; ".join(ver["issues"]) or f"ledger={ver['ledger_entries']} rules={ver['rules']}")
    entries = evolve.load_ledger(SKILL)
    chk.check("SKILL", "ledger history: ADOPT t2 + ADOPT manual rules + REJECT no-citation", [e["decision"] for e in entries] == ["ADOPT", "ADOPT", "REJECT"] and entries[2]["adopted_rules"] == [] and entries[2]["rejected_candidates"][0]["reason"].startswith("NO_CITATION"), " | ".join(f"seq{e['seq']}:{e['decision']} {e['to_version']}" for e in entries))
    art["committed_skill"] = {"version": rules_doc["version"], "rules": len(rules_doc["rules"]), "ledger_entries": len(entries), "eval": m, "verify": ver["status"], "decisions": [e["decision"] for e in entries]}

    # ------------------------- 3: live evolution reproduces committed skill ------------------------- #
    live = _baseline_skill(work)
    r0 = evolve.evaluate_cases(evolve.load_skill(live), cases)
    chk.check("LIVE", "baseline v0.1.0 coverage starts at 1/7 (only CLAIM rule)", r0["metrics"]["covered_total"] == 1 and r0["metrics"]["false_positives"] == 0, f"{r0['metrics']['covered_total']}/{r0['metrics']['expected_total']}")
    rep1 = evolve.evolve(live, os.path.join(CASES, "tc2_naive.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
    chk.check("LIVE", "evolve #1 (tc2 naive run) -> ADOPT R-NETLIST-DRIFT, 1/7 -> 2/7", rep1["decision"] == "ADOPT" and rep1["adopted_rules"] == ["R-NETLIST-DRIFT"] and (rep1["regression"]["before"]["covered_total"], rep1["regression"]["after"]["covered_total"]) == (1, 2), f"v{rep1['from_version']}->v{rep1['to_version']} fp {rep1['regression']['before']['false_positives']}->{rep1['regression']['after']['false_positives']}")
    rep2 = evolve.evolve(live, os.path.join(CASES, "flawed_board.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
    chk.check("LIVE", "evolve #2 (flawed board, manual cards) -> ADOPT 5 doc-grounded rules, 2/7 -> 7/7, 0 FP", rep2["decision"] == "ADOPT" and sorted(rep2["adopted_rules"]) == sorted("R-" + c.replace("_", "-") for c in FLAW_CODES) and rep2["gates"]["regression_gate"]["no_regression"] and rep2["regression"]["after"]["false_positives"] == 0, f"v{rep2['from_version']}->v{rep2['to_version']} adopted={len(rep2['adopted_rules'])}")
    rep3 = evolve.evolve(live, os.path.join(CASES, "format_invalid.json"), REG_REJECT, cards_path=CARDS, apply=True, root=ROOT)
    chk.check("LIVE", "evolve #3 (FORMAT_INVALID without citation) -> REJECT, skill unchanged", rep3["decision"] == "REJECT" and rep3["reason"].startswith("NO_LEGAL_CANDIDATE") and evolve.load_skill(live)["version"] == rep2["to_version"], rep3["reason"])
    live_eval = evolve.evaluate_cases(evolve.load_skill(live), cases)
    chk.check("LIVE", "live evolved skill eval: all_ok 7/7, 0 false positives", live_eval["metrics"]["all_ok"] and live_eval["metrics"]["false_positives"] == 0)
    live_ver = evolve.verify_skill(live, root=ROOT)
    chk.check("LIVE", "live evolved skill verify PASS (hash chain + citations + artifacts)", live_ver["status"] == "PASS", "; ".join(live_ver["issues"]) or f"ledger={live_ver['ledger_entries']}")
    # byte-for-byte reproduction of committed skill
    same_files = []
    for rel in ["rules.json", "SKILL.md", "CHANGELOG.md", "ledger.jsonl", "rules/R-NETLIST-DRIFT.md", "rules/R-LDO-ENABLE-FLOATING.md", "evidence/evolution-0001.json", "evidence/evolution-0002.json", "evidence/evolution-0003.json"]:
        a = os.path.join(SKILL, rel)
        b = os.path.join(live, rel)
        same_files.append(os.path.exists(b) and open(a, "rb").read() == open(b, "rb").read())
    chk.check("LIVE", "live evolution reproduces committed skill byte-for-byte (rules/SKILL/ledger/evidence)", all(same_files), f"{sum(same_files)}/{len(same_files)} files identical")
    # tamper detection on a copy
    tam = os.path.join(work, "live_skill_tampered")
    shutil.copytree(live, tam)
    with open(os.path.join(tam, "evidence", "evolution-0002.json"), "a", encoding="utf-8") as fh:
        fh.write(" ")
    chk.check("LIVE", "tampered evidence is detected (skill verify FAIL)", evolve.verify_skill(tam, root=ROOT)["status"] == "FAIL")
    art["live_evolution"] = {"decisions": [rep1["decision"], rep2["decision"], rep3["decision"]], "from_version": rep1["from_version"], "to_version": rep2["to_version"], "coverage": [r0["metrics"]["covered_total"], rep1["regression"]["after"]["covered_total"], rep2["regression"]["after"]["covered_total"]], "false_positives": rep2["regression"]["after"]["false_positives"], "byte_identical_files": f"{sum(same_files)}/{len(same_files)}"}

    # ------------------------- DB: SQLite index layer ------------------------- #
    db_path = os.path.join(work, "agentlens.db")
    synced = db.sync_db(
        db_path,
        runs=[os.path.join(ROOT, "examples", "skill_regression", "runs")],
        handbooks=[os.path.join(ROOT, "docs", "handbook")],
        cards=[CARDS],
        skills=[SKILL],
        root=ROOT,
        embedder="hashed",
    )
    chk.check(
        "DB",
        "db sync (stdlib sqlite3): artifacts/cards/checks/rules/runs + FTS5/embeddings",
        synced["tables"]["knowledge_cards"] == 14 and synced["tables"]["handbook_checks"] == 14 and synced["tables"]["skill_rules"] == 9 and synced["search"]["embeddings"] == synced["search"]["docs"] and synced["search"]["by_kind"]["card"] == 14,
        f"search_docs={synced['search']['docs']} embeddings={synced['search']['embeddings']} tables={synced['tables']['knowledge_cards']}/{synced['tables']['handbook_checks']}/{synced['tables']['skill_rules']}",
    )
    db_ver = db.verify_db(db_path, root=ROOT)
    chk.check("DB", "db verify PASS (artifact sha256 + card quote hash + check evidence hash + ledger chain + FTS/embedding sync)", db_ver["status"] == "PASS" and not db_ver["issues"], "; ".join(db_ver["issues"][:2]) or f"checked={len(db_ver['checked'])}")
    q_fails = db.query_db(db_path, "handbook_checks", filters={"status": "FAIL"})
    q_ledger = db.query_db(db_path, "skill_ledger")
    chk.check("DB", "db query whitelisted filters (FAIL checks = 5, ledger decisions)", q_fails["count"] == 5 and [r["decision"] for r in q_ledger["rows"]] == ["ADOPT", "ADOPT", "REJECT"], f"fail_checks={q_fails['count']} ledger={len(q_ledger['rows'])}")

    # ------------------------- SEARCH: hybrid FTS5 + deterministic vectors ------------------------- #
    sres = search.search_db(db_path, "I2C 上拉电阻 5V", kind="card", top_k=5, root=ROOT)
    top = sres["hits"][0] if sres["hits"] else {}
    chk.check(
        "SEARCH",
        "hybrid recall (FTS5 + hashed n-gram vectors): top card mcu-i2c-pullup with citation gate ok",
        top.get("ref_id") == "mcu-i2c-pullup" and bool((top.get("citation_gate") or {}).get("ok")) and top.get("vector_score") is not None,
        f"hits={sres['count']} top={top.get('ref_id')} score={top.get('score')} vec={top.get('vector_score')}",
    )
    fres = search.search_db(db_path, "网表漂移", kind="failure", top_k=3, root=ROOT)
    chk.check(
        "SEARCH",
        "similar failure trace recall (NETLIST_DRIFT) + non-manual hit marked n/a",
        bool(fres["hits"]) and fres["hits"][0]["meta"].get("failure_id") == "NETLIST_DRIFT" and fres["hits"][0]["citation_gate"]["applicable"] is False,
        f"top={fres['hits'][0]['title'] if fres['hits'] else None}",
    )
    base_prop = _baseline_skill(os.path.join(work, "propose_base"))
    prop = search.propose(db_path, "MCU_IO_OVER_VOLTAGE", query="IO 电压 过压 5V", cards_path=CARDS, skill_dir=base_prop, regression_manifest=REG, root=ROOT)
    chk.check(
        "SEARCH",
        "recall -> proposal passes BOTH citation gate and regression gate (ADOPT_CANDIDATE)",
        prop["verdict"] == "ADOPT_CANDIDATE" and prop["best"]["citation_gate"]["ok"] and prop["best"]["regression_gate"]["ok"] and prop["best"]["rule"]["id"] == "R-MCU-IO-OVER-VOLTAGE",
        f"verdict={prop['verdict']} recall={prop['best']['recall']['id'] if prop['best'] else None}",
    )
    prop_bad = search.propose(db_path, "FORMAT_INVALID", query="格式错误", cards_path=CARDS, skill_dir=base_prop, regression_manifest=REG_REJECT, root=ROOT)
    chk.check("SEARCH", "proposal fail-closed: unmapped code -> NO_CANDIDATE (no fabricated citation)", prop_bad["verdict"] == "NO_CANDIDATE", prop_bad.get("reason", ""))
    art["db"] = {"tables": synced["tables"], "search": synced["search"], "verify": db_ver["status"]}
    art["search"] = {"top_card": top.get("ref_id"), "top_score": top.get("score"), "vector_score": top.get("vector_score"), "propose_verdict": prop["verdict"], "propose_bad": prop_bad["verdict"]}

    failed = [r for r in chk.results if not r["ok"]]
    print("\n===== SUMMARY =====")
    print(f"checks: {len(chk.results)}  passed: {len(chk.results) - len(failed)}  failed: {len(failed)}")
    for r in failed:
        print(f"  FAILED {r['area']} :: {r['check']} :: {r['detail']}")
    summary = {"format": "agentlens-3plus5-summary-v1", "checks": chk.results, "failed": len(failed), "artifacts": art}
    ev_out = os.path.abspath(args.evidence_out)
    os.makedirs(os.path.dirname(ev_out), exist_ok=True)
    with open(ev_out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(f"summary -> {ev_out}")
    print(f"handbook html (clean)  -> {os.path.join(clean_dir, 'handbook.html')}")
    print(f"handbook html (flawed) -> {os.path.join(flawed_dir, 'handbook.html')}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
