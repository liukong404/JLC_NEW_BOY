"""SQLite index/query layer for AgentLens (Python standard library only).

Design:
- JSON/trace/ledger files remain the source of truth and keep their sha256
  evidence chain; SQLite is a rebuildable index/query layer (and optional
  primary store for derived rows). Every ingested file is recorded in
  `artifacts` with its path + sha256 so `db verify` can detect drift.
- Zero new dependencies: `sqlite3` from the Python standard library.
- Deterministic: no wall-clock timestamps are stored; `db sync` rebuilds the
  content tables and the search index (FTS5 + deterministic embeddings) from the
  evidence files, so the DB can be recreated from scratch at any time.

Tables:
  meta, artifacts, documents, knowledge_cards,
  handbooks, handbook_checks,
  skill_rules, skill_ledger,
  runs, run_steps, verifies, failures, anti_patterns,
  search_docs, search_fts (FTS5 trigram), embeddings
"""

from __future__ import annotations

import json
import os
import sqlite3

from . import compare, diagnose, docs as docs_mod, evolve, handbook as handbook_mod, trace, web as web_mod

SCHEMA_VERSION = "1"
DB_FORMAT = "agentlens-db-v1"
VERIFY_FORMAT = "agentlens-db-verify-v1"
QUERY_FORMAT = "agentlens-db-query-v1"
SYNC_FORMAT = "agentlens-db-sync-v1"

CONTENT_TABLES = [
    "artifacts",
    "documents",
    "knowledge_cards",
    "handbooks",
    "handbook_checks",
    "skill_rules",
    "skill_ledger",
    "runs",
    "run_steps",
    "verifies",
    "failures",
    "anti_patterns",
    "search_docs",
    "embeddings",
]

QUERY_TABLES = {
    "meta": ["key", "value"],
    "artifacts": ["path", "kind", "sha256", "bytes", "root"],
    "documents": ["doc_id", "title", "type", "component", "model", "path", "sha256", "cards_count", "status"],
    "knowledge_cards": [
        "card_id", "doc", "doc_path", "doc_sha256", "component", "component_type", "model", "category", "title",
        "page", "section", "heading", "quote", "quote_sha256", "quote_verified", "fact", "rule",
        "params_json", "tags_json", "pins_json", "power_pins_json", "ft_pins_json", "cards_sha256",
    ],
    "handbooks": [
        "project", "dir", "title", "status", "evidence_hash", "summary_json", "manifest_sha256",
        "handbook_sha256", "cards_sha256", "netlist_sha256", "bom_sha256", "sources_json",
    ],
    "handbook_checks": [
        "project", "check_id", "code", "title", "status", "message", "evidence_sha256",
        "citations_json", "evidence_json",
    ],
    "skill_rules": ["skill", "rule_id", "code", "title", "advice", "when_json", "citation_json", "provenance_json", "enabled", "version"],
    "skill_ledger": [
        "skill", "seq", "decision", "reason", "from_version", "to_version", "target_case",
        "target_evidence_sha256", "adopted_rules_json", "rejected_json", "evidence", "evidence_sha256",
        "prev_hash", "hash", "entry_json",
    ],
    "runs": [
        "run_id", "run_dir", "label", "project", "model", "skill", "agent", "verify_status", "diagnose_status",
        "first_bad_step", "recovered", "steps_total", "failures_json", "anti_patterns_json",
        "integrity_ok", "integrity_error", "trace_sha256", "diagnose_sha256", "verify_sha256", "summary_json",
    ],
    "run_steps": ["run_id", "step_index", "step_id", "name", "verify_status", "exit_code", "duration_ms", "failure_ids_json", "claims_json"],
    "verifies": ["run_id", "status", "results_json", "sha256"],
    "failures": ["run_id", "seq", "failure_id", "message", "severity", "changed_pins_json", "details_json"],
    "anti_patterns": ["run_id", "seq", "code", "severity", "message", "claims_json", "missing_evidence_json"],
    "search_docs": [
        "id", "kind", "source", "title", "text", "doc_path", "doc_sha256", "page", "section", "heading",
        "quote", "quote_sha256", "ref_id", "meta_json",
    ],
    "embeddings": ["item_id", "kind", "model", "dim", "doc_sha256", "quote_sha256", "chunk_hash", "content_sha256", "vector"],
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS artifacts (
    path TEXT PRIMARY KEY, kind TEXT, sha256 TEXT, bytes INTEGER, root TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY, title TEXT, type TEXT, component TEXT, model TEXT, path TEXT, sha256 TEXT,
    cards_count INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_cards (
    card_id TEXT PRIMARY KEY, doc TEXT, doc_path TEXT, doc_sha256 TEXT, component TEXT, component_type TEXT,
    model TEXT, category TEXT, title TEXT, page INTEGER, section TEXT, heading TEXT, quote TEXT, quote_sha256 TEXT,
    quote_verified INTEGER, fact TEXT, rule TEXT, params_json TEXT, tags_json TEXT, pins_json TEXT,
    power_pins_json TEXT, ft_pins_json TEXT, cards_sha256 TEXT
);
CREATE TABLE IF NOT EXISTS handbooks (
    project TEXT PRIMARY KEY, dir TEXT, title TEXT, status TEXT, evidence_hash TEXT, summary_json TEXT,
    manifest_sha256 TEXT, handbook_sha256 TEXT, cards_sha256 TEXT, netlist_sha256 TEXT, bom_sha256 TEXT, sources_json TEXT
);
CREATE TABLE IF NOT EXISTS handbook_checks (
    project TEXT, check_id TEXT, code TEXT, title TEXT, status TEXT, message TEXT, evidence_sha256 TEXT,
    citations_json TEXT, evidence_json TEXT, PRIMARY KEY (project, check_id)
);
CREATE TABLE IF NOT EXISTS skill_rules (
    skill TEXT, rule_id TEXT, code TEXT, title TEXT, advice TEXT, when_json TEXT, citation_json TEXT,
    provenance_json TEXT, enabled INTEGER, version TEXT, PRIMARY KEY (skill, rule_id)
);
CREATE TABLE IF NOT EXISTS skill_ledger (
    skill TEXT, seq INTEGER, decision TEXT, reason TEXT, from_version TEXT, to_version TEXT, target_case TEXT,
    target_evidence_sha256 TEXT, adopted_rules_json TEXT, rejected_json TEXT, evidence TEXT, evidence_sha256 TEXT,
    prev_hash TEXT, hash TEXT, entry_json TEXT, PRIMARY KEY (skill, seq)
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, run_dir TEXT, label TEXT, project TEXT, model TEXT, skill TEXT, agent TEXT,
    verify_status TEXT, diagnose_status TEXT, first_bad_step TEXT, recovered INTEGER, steps_total INTEGER,
    failures_json TEXT, anti_patterns_json TEXT, integrity_ok INTEGER, integrity_error TEXT,
    trace_sha256 TEXT, diagnose_sha256 TEXT, verify_sha256 TEXT, summary_json TEXT
);
CREATE TABLE IF NOT EXISTS run_steps (
    run_id TEXT, step_index INTEGER, step_id TEXT, name TEXT, verify_status TEXT, exit_code INTEGER,
    duration_ms REAL, failure_ids_json TEXT, claims_json TEXT, PRIMARY KEY (run_id, step_index)
);
CREATE TABLE IF NOT EXISTS verifies (
    run_id TEXT PRIMARY KEY, status TEXT, results_json TEXT, sha256 TEXT
);
CREATE TABLE IF NOT EXISTS failures (
    run_id TEXT, seq INTEGER, failure_id TEXT, message TEXT, severity TEXT, changed_pins_json TEXT,
    details_json TEXT, PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS anti_patterns (
    run_id TEXT, seq INTEGER, code TEXT, severity TEXT, message TEXT, claims_json TEXT, missing_evidence_json TEXT,
    PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS search_docs (
    id TEXT PRIMARY KEY, kind TEXT, source TEXT, title TEXT, text TEXT, doc_path TEXT, doc_sha256 TEXT,
    page INTEGER, section TEXT, heading TEXT, quote TEXT, quote_sha256 TEXT, ref_id TEXT, meta_json TEXT
);
CREATE TABLE IF NOT EXISTS embeddings (
    item_id TEXT, kind TEXT, model TEXT, dim INTEGER, doc_sha256 TEXT, quote_sha256 TEXT, chunk_hash TEXT,
    content_sha256 TEXT, vector BLOB, PRIMARY KEY (item_id, model)
);
CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
    id UNINDEXED, title, text, tokenize='trigram'
);
"""


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _rel(path: str, root: str) -> str:
    ap = os.path.abspath(path)
    ar = os.path.abspath(root)
    try:
        rel = os.path.relpath(ap, ar).replace(os.sep, "/")
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return ap.replace(os.sep, "/")


def connect(db_path: str) -> sqlite3.Connection:
    db_path = os.path.abspath(db_path)
    d = os.path.dirname(db_path)
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=DELETE")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("schema_version", SCHEMA_VERSION))
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("format", DB_FORMAT))
    conn.commit()


def _reset_content(conn: sqlite3.Connection) -> None:
    for t in CONTENT_TABLES:
        conn.execute(f"DELETE FROM {t}")
    try:
        conn.execute("DELETE FROM search_fts")
    except sqlite3.Error:
        pass
    conn.commit()


def _artifact(conn: sqlite3.Connection, path: str, kind: str, root: str) -> dict:
    ap = os.path.abspath(path)
    sha = docs_mod.sha256_file(ap) if os.path.exists(ap) else None
    size = os.path.getsize(ap) if os.path.exists(ap) else None
    rel = _rel(ap, root)
    conn.execute(
        "INSERT OR REPLACE INTO artifacts(path, kind, sha256, bytes, root) VALUES (?, ?, ?, ?, ?)",
        (rel, kind, sha, size, _rel(root, root)),
    )
    return {"path": rel, "kind": kind, "sha256": sha, "bytes": size}


# --------------------------------------------------------------------------- #
# discovery
# --------------------------------------------------------------------------- #


def discover_handbook_dirs(path: str, max_depth: int = 4) -> list[str]:
    path = os.path.abspath(path)
    found: list[str] = []
    if os.path.exists(os.path.join(path, "handbook.json")):
        return [path]
    if not os.path.isdir(path):
        return []
    base_depth = path.rstrip(os.sep).count(os.sep)
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        depth = base.rstrip(os.sep).count(os.sep) - base_depth
        if "handbook.json" in names:
            found.append(base)
            dirs[:] = []
        elif depth >= max_depth:
            dirs[:] = []
    return sorted(found)


def discover_cards_files(path: str, max_depth: int = 4) -> list[str]:
    path = os.path.abspath(path)
    if os.path.isfile(path):
        return [path]
    found: list[str] = []
    if not os.path.isdir(path):
        return []
    base_depth = path.rstrip(os.sep).count(os.sep)
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        depth = base.rstrip(os.sep).count(os.sep) - base_depth
        for n in sorted(names):
            if n == "cards.json":
                found.append(os.path.join(base, n))
        if depth >= max_depth:
            dirs[:] = []
    return sorted(found)


def discover_skill_dirs(path: str, max_depth: int = 3) -> list[str]:
    path = os.path.abspath(path)
    if os.path.isfile(os.path.join(path, "rules.json")):
        return [path]
    found: list[str] = []
    if not os.path.isdir(path):
        return []
    base_depth = path.rstrip(os.sep).count(os.sep)
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        depth = base.rstrip(os.sep).count(os.sep) - base_depth
        if "rules.json" in names:
            found.append(base)
            dirs[:] = []
        elif depth >= max_depth:
            dirs[:] = []
    return sorted(found)


# --------------------------------------------------------------------------- #
# ingest
# --------------------------------------------------------------------------- #


def _ingest_cards(conn: sqlite3.Connection, cards_path: str, root: str) -> dict:
    cards_doc = docs_mod.load_cards(cards_path)
    csha = docs_mod.cards_sha256(cards_doc)
    art = _artifact(conn, cards_path, "cards", root)
    for doc in cards_doc.get("docs") or []:
        conn.execute(
            "INSERT OR REPLACE INTO documents(doc_id, title, type, component, model, path, sha256, cards_count, status) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                doc.get("id"), doc.get("title"), doc.get("type"), doc.get("component"), doc.get("model"),
                doc.get("path"), doc.get("sha256"), len(doc.get("cards") or []), cards_doc.get("status"),
            ),
        )
        if doc.get("path"):
            src = doc["path"]
            if not os.path.isabs(src):
                src = os.path.join(root, src)
            if os.path.exists(src):
                _artifact(conn, src, "manual", root)
    for card in cards_doc.get("cards") or []:
        conn.execute(
            """INSERT OR REPLACE INTO knowledge_cards(
                card_id, doc, doc_path, doc_sha256, component, component_type, model, category, title, page, section,
                heading, quote, quote_sha256, quote_verified, fact, rule, params_json, tags_json, pins_json,
                power_pins_json, ft_pins_json, cards_sha256
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                card.get("id"), card.get("doc"), card.get("doc_path"), card.get("doc_sha256"), card.get("component"),
                card.get("component_type"), card.get("model"), card.get("category"), card.get("title"),
                card.get("page"), card.get("section"), card.get("heading"), card.get("quote"),
                card.get("quote_sha256"), 1 if card.get("quote_verified") else 0, card.get("fact"), card.get("rule"),
                _j(card.get("params") or {}), _j(card.get("tags") or []), _j(card.get("pins") or []),
                _j(card.get("power_pins") or []), _j(card.get("ft_pins") or []), csha,
            ),
        )
    return {"cards": len(cards_doc.get("cards") or []), "docs": len(cards_doc.get("docs") or []), "sha256": csha, "artifact": art}


def _ingest_handbook(conn: sqlite3.Connection, hb_dir: str, root: str) -> dict:
    hp = os.path.join(hb_dir, "handbook.json")
    mp = os.path.join(hb_dir, "manifest.json")
    htmlp = os.path.join(hb_dir, "handbook.html")
    hb = json.load(open(hp, "r", encoding="utf-8"))
    manifest = json.load(open(mp, "r", encoding="utf-8")) if os.path.exists(mp) else {}
    arts = [_artifact(conn, hp, "handbook", root)]
    if os.path.exists(mp):
        arts.append(_artifact(conn, mp, "handbook_manifest", root))
    if os.path.exists(htmlp):
        arts.append(_artifact(conn, htmlp, "handbook_html", root))
    sources = hb.get("sources") or {}
    conn.execute(
        """INSERT OR REPLACE INTO handbooks(
            project, dir, title, status, evidence_hash, summary_json, manifest_sha256, handbook_sha256,
            cards_sha256, netlist_sha256, bom_sha256, sources_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            hb.get("project"), _rel(hb_dir, root), hb.get("title"), hb.get("status"), hb.get("evidence_hash"),
            _j(hb.get("summary") or {}), arsha(arts, "handbook_manifest"), arsha(arts, "handbook"),
            sources.get("cards_sha256"), sources.get("netlist_sha256"), sources.get("bom_sha256"), _j(sources),
        ),
    )
    n = 0
    for c in hb.get("checks") or []:
        conn.execute(
            """INSERT OR REPLACE INTO handbook_checks(
                project, check_id, code, title, status, message, evidence_sha256, citations_json, evidence_json
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                hb.get("project"), c.get("id"), c.get("code"), c.get("title"), c.get("status"), c.get("message"),
                c.get("evidence_sha256"), _j(c.get("citations") or []), _j(c.get("evidence") or {}),
            ),
        )
        n += 1
    return {"project": hb.get("project"), "status": hb.get("status"), "checks": n, "artifacts": len(arts)}


def arsha(arts: list[dict], kind: str):
    for a in arts:
        if a.get("kind") == kind:
            return a.get("sha256")
    return None


def _ingest_skill(conn: sqlite3.Connection, skill_dir: str, root: str) -> dict:
    rules_doc = evolve.load_skill(skill_dir)
    skill = rules_doc.get("skill") or os.path.basename(skill_dir)
    version = rules_doc.get("version")
    arts = [_artifact(conn, os.path.join(skill_dir, "rules.json"), "skill_rules", root)]
    for rel in ("SKILL.md", "CHANGELOG.md", "ledger.jsonl"):
        p = os.path.join(skill_dir, rel)
        if os.path.exists(p):
            arts.append(_artifact(conn, p, "skill_file", root))
    for r in rules_doc.get("rules") or []:
        conn.execute(
            "INSERT OR REPLACE INTO skill_rules(skill, rule_id, code, title, advice, when_json, citation_json, provenance_json, enabled, version) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                skill, r.get("id"), r.get("code"), r.get("title"), r.get("advice"), _j(r.get("when") or {}),
                _j(r.get("citation") or {}), _j(r.get("provenance") or {}), 1 if r.get("enabled", True) is not False else 0,
                version,
            ),
        )
    entries = evolve.load_ledger(skill_dir)
    for e in entries:
        conn.execute(
            """INSERT OR REPLACE INTO skill_ledger(
                skill, seq, decision, reason, from_version, to_version, target_case, target_evidence_sha256,
                adopted_rules_json, rejected_json, evidence, evidence_sha256, prev_hash, hash, entry_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                skill, e.get("seq"), e.get("decision"), e.get("reason"), e.get("from_version"), e.get("to_version"),
                e.get("target_case"), e.get("target_evidence_sha256"), _j(e.get("adopted_rules") or []),
                _j(e.get("rejected_candidates") or []), e.get("evidence"), e.get("evidence_sha256"),
                e.get("prev_hash"), e.get("hash"), _j(e),
            ),
        )
        ev = e.get("evidence")
        if ev:
            p = os.path.join(skill_dir, ev)
            if os.path.exists(p):
                arts.append(_artifact(conn, p, "skill_evidence", root))
    rdir = os.path.join(skill_dir, "rules")
    if os.path.isdir(rdir):
        for n in sorted(os.listdir(rdir)):
            if n.endswith(".md"):
                arts.append(_artifact(conn, os.path.join(rdir, n), "skill_rule_page", root))
    return {"skill": skill, "version": version, "rules": len(rules_doc.get("rules") or []), "ledger": len(entries)}


def _ingest_run(conn: sqlite3.Connection, run_dir: str, run_id: str, root: str) -> dict:
    run_dir = os.path.abspath(run_dir)
    trace_path = os.path.join(run_dir, "trace.jsonl")
    verify_path = os.path.join(run_dir, "verify.json")
    diag_path = os.path.join(run_dir, "diagnose.json")
    arts = []
    if os.path.exists(trace_path):
        arts.append(_artifact(conn, trace_path, "run_trace", root))
    if os.path.exists(verify_path):
        arts.append(_artifact(conn, verify_path, "run_verify", root))
    if os.path.exists(diag_path):
        arts.append(_artifact(conn, diag_path, "run_diagnose", root))
    for name in sorted(os.listdir(run_dir)):
        if name.startswith(("stdout", "stderr")) and name.endswith(".txt"):
            arts.append(_artifact(conn, os.path.join(run_dir, name), "run_output", root))
        if name == "netlist.json":
            arts.append(_artifact(conn, os.path.join(run_dir, name), "run_netlist", root))

    header = {}
    if os.path.exists(trace_path):
        with open(trace_path, "r", encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
            if first:
                try:
                    header = json.loads(first)
                except Exception:
                    header = {}
    verify_doc = json.load(open(verify_path, "r", encoding="utf-8")) if os.path.exists(verify_path) else {}
    if os.path.exists(diag_path):
        diag = json.load(open(diag_path, "r", encoding="utf-8"))
    else:
        try:
            diag = diagnose.diagnose_run(run_dir, check_files=False)
        except Exception as exc:
            diag = {"format": "agentlens-diagnose-v1", "status": "ERROR", "error": str(exc), "failures": [], "anti_patterns": [], "steps": []}
    integrity_ok = 1
    integrity_error = None
    try:
        diagnose.check_integrity(run_dir, trace.read_trace(run_dir))
    except diagnose.IntegrityError as exc:
        integrity_ok = 0
        integrity_error = str(exc)
    except Exception:
        pass
    failures = diag.get("failures") or []
    anti = diag.get("anti_patterns") or []
    steps = diag.get("steps") or []
    fbs = diag.get("first_bad_step") or {}
    failures_compact = [{"id": f.get("id"), "severity": f.get("severity"), "changed_pins": f.get("changed_pins") or []} for f in failures]
    anti_compact = [{"code": a.get("code"), "severity": a.get("severity")} for a in anti]
    trace_rel = _rel(trace_path, root)
    diag_rel = _rel(diag_path, root) if os.path.exists(diag_path) else None
    verify_rel = _rel(verify_path, root) if os.path.exists(verify_path) else None
    conn.execute(
        """INSERT OR REPLACE INTO runs(
            run_id, run_dir, label, project, model, skill, agent, verify_status, diagnose_status, first_bad_step,
            recovered, steps_total, failures_json, anti_patterns_json, integrity_ok, integrity_error,
            trace_sha256, diagnose_sha256, verify_sha256, summary_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            run_id, _rel(run_dir, root), header.get("label"), header.get("project_name") or header.get("project"),
            header.get("model"), header.get("skill"), header.get("agent"),
            diag.get("verify_status") or verify_doc.get("status"), diag.get("status"), fbs.get("step") if isinstance(fbs, dict) else fbs,
            1 if diag.get("recovered") else 0, len(steps), _j(failures_compact), _j(anti_compact),
            integrity_ok, integrity_error,
            _sha(trace_path), _sha(diag_path) if diag_rel else None, _sha(verify_path) if verify_rel else None,
            _j({"score": compare.score_metrics(compare.run_metrics(run_dir)) if os.path.exists(trace_path) else None}),
        ),
    )
    for i, st in enumerate(steps):
        conn.execute(
            "INSERT OR REPLACE INTO run_steps(run_id, step_index, step_id, name, verify_status, exit_code, duration_ms, failure_ids_json, claims_json) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                run_id, st.get("index", i + 1), st.get("step") or st.get("step_id"), st.get("name"), st.get("verify_status"),
                st.get("exit_code"), st.get("duration_ms"), _j(st.get("failure_ids") or []), _j(st.get("claims") or []),
            ),
        )
    if verify_doc:
        conn.execute(
            "INSERT OR REPLACE INTO verifies(run_id, status, results_json, sha256) VALUES (?,?,?,?)",
            (run_id, verify_doc.get("status"), _j(verify_doc.get("results") or []), _sha(verify_path)),
        )
    for i, f in enumerate(failures):
        conn.execute(
            "INSERT OR REPLACE INTO failures(run_id, seq, failure_id, message, severity, changed_pins_json, details_json) VALUES (?,?,?,?,?,?,?)",
            (
                run_id, i, f.get("id"), f.get("message"), f.get("severity"), _j(f.get("changed_pins") or []),
                _j({k: f.get(k) for k in ("changed", "extra_pins", "missing_pins", "counts") if k in f}),
            ),
        )
    for i, a in enumerate(anti):
        conn.execute(
            "INSERT OR REPLACE INTO anti_patterns(run_id, seq, code, severity, message, claims_json, missing_evidence_json) VALUES (?,?,?,?,?,?,?)",
            (
                run_id, i, a.get("code"), a.get("severity"), a.get("message"), _j(a.get("claims") or []),
                _j(a.get("missing_evidence") or []),
            ),
        )
    return {"run_id": run_id, "verify": diag.get("verify_status"), "diagnose": diag.get("status"), "failures": len(failures), "anti_patterns": len(anti), "steps": len(steps)}


def _sha(path: str):
    return docs_mod.sha256_file(path) if os.path.exists(path) else None


# --------------------------------------------------------------------------- #
# sync
# --------------------------------------------------------------------------- #


def default_sources(root: str) -> dict:
    root = os.path.abspath(root)
    out = {"runs": [], "handbooks": [], "cards": [], "skills": []}
    for k, p in (
        ("runs", os.path.join(root, "runs")),
        ("handbooks", os.path.join(root, "docs", "handbook")),
        ("cards", os.path.join(root, "fixtures", "handbook_board", "cards.json")),
        ("skills", os.path.join(root, "skills", "agentlens")),
    ):
        if os.path.exists(p):
            out[k].append(p)
    return out


def sync_db(
    db_path: str,
    runs: list[str] | None = None,
    handbooks: list[str] | None = None,
    cards: list[str] | None = None,
    skills: list[str] | None = None,
    root: str = ".",
    embedder: str = "hashed",
    rebuild_search: bool = True,
) -> dict:
    root = os.path.abspath(root)
    explicit = any([runs, handbooks, cards, skills])
    if not explicit:
        d = default_sources(root)
        runs, handbooks, cards, skills = d["runs"], d["handbooks"], d["cards"], d["skills"]
    runs = runs or []
    handbooks = handbooks or []
    cards = cards or []
    skills = skills or []
    conn = connect(db_path)
    init_db(conn)
    _reset_content(conn)
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("embedder", embedder))
    rep: dict = {"format": SYNC_FORMAT, "db": os.path.abspath(db_path), "root": root, "embedder": embedder, "cards": [], "handbooks": [], "skills": [], "runs": []}
    for cp in cards:
        for f in discover_cards_files(cp):
            rep["cards"].append(_ingest_cards(conn, f, root))
    for hp in handbooks:
        for d in discover_handbook_dirs(hp):
            rep["handbooks"].append(_ingest_handbook(conn, d, root))
    for sp in skills:
        for d in discover_skill_dirs(sp):
            rep["skills"].append(_ingest_skill(conn, d, root))
    seen_runs: set[str] = set()
    for rd in runs:
        for ref in web_mod.discover_runs(rd):
            rid = ref["id"] if ref["id"] not in seen_runs else _rel(ref["path"], root)
            if rid in seen_runs:
                rid = rid + "#" + str(len(seen_runs))
            seen_runs.add(rid)
            rep["runs"].append(_ingest_run(conn, ref["path"], rid, root))
    conn.commit()
    if rebuild_search:
        from . import search as search_mod

        rep["search"] = search_mod.rebuild_index(conn, root=root, embedder=embedder)
        conn.commit()
    rep["tables"] = table_counts(conn)
    conn.close()
    return rep


def table_counts(conn: sqlite3.Connection) -> dict:
    counts = {}
    for t in list(QUERY_TABLES.keys()) + ["search_fts"]:
        try:
            counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            counts[t] = None
    return counts


# --------------------------------------------------------------------------- #
# query / verify
# --------------------------------------------------------------------------- #


def query_db(db_path: str, table: str, filters: dict | None = None, limit: int = 50, offset: int = 0) -> dict:
    if table not in QUERY_TABLES and table != "search_fts":
        raise ValueError(f"unknown table: {table} (allowed: {', '.join(sorted(QUERY_TABLES))})")
    conn = connect(db_path)
    init_db(conn)
    cols = QUERY_TABLES.get(table) or []
    where = []
    params: list = []
    for k, v in (filters or {}).items():
        if k not in cols:
            conn.close()
            raise ValueError(f"unknown column {k!r} for table {table} (allowed: {', '.join(cols)})")
        where.append(f"{k} = ?")
        params.append(v)
    sql = f"SELECT * FROM {table}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if cols:
        sql += " ORDER BY " + ", ".join(cols[:2])
    sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for r in rows:
        for k, v in list(r.items()):
            if isinstance(v, bytes):
                r[k] = {"bytes": len(v)}
            elif isinstance(v, str) and k.endswith("_json"):
                try:
                    r[k[:-5]] = json.loads(v)
                    del r[k]
                except Exception:
                    pass
    conn.close()
    return {"format": QUERY_FORMAT, "table": table, "count": len(rows), "rows": rows}


def verify_db(db_path: str, root: str = ".") -> dict:
    root = os.path.abspath(root)
    issues: list[str] = []
    checked: list[dict] = []
    if not os.path.exists(db_path):
        return {"format": VERIFY_FORMAT, "status": "FAIL", "issues": [f"db not found: {db_path}"], "checked": []}
    conn = connect(db_path)
    try:
        conn.execute("SELECT COUNT(*) FROM meta")
    except sqlite3.Error as exc:
        conn.close()
        return {"format": VERIFY_FORMAT, "status": "FAIL", "issues": [f"not an agentlens db: {exc}"], "checked": []}
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
    if meta.get("schema_version") != SCHEMA_VERSION:
        issues.append(f"schema_version={meta.get('schema_version')} (expected {SCHEMA_VERSION})")
    if meta.get("format") != DB_FORMAT:
        issues.append(f"format={meta.get('format')} (expected {DB_FORMAT})")
    # artifacts vs files
    for r in conn.execute("SELECT path, kind, sha256, bytes FROM artifacts ORDER BY path"):
        p = r["path"]
        ap = p if os.path.isabs(p) else os.path.join(root, p)
        ok = os.path.exists(ap) and _sha(ap) == r["sha256"]
        checked.append({"kind": "artifact", "path": p, "ok": ok})
        if not ok:
            issues.append(f"artifact hash mismatch/missing: {p}")
    # cards quote integrity
    for r in conn.execute("SELECT card_id, quote, quote_sha256, quote_verified FROM knowledge_cards ORDER BY card_id"):
        q = r["quote"] or ""
        ok = docs_mod.sha256_text(q) == r["quote_sha256"] and bool(r["quote_verified"])
        checked.append({"kind": "card", "card": r["card_id"], "ok": ok})
        if not ok:
            issues.append(f"card quote hash mismatch: {r['card_id']}")
    # handbook checks evidence hash
    for r in conn.execute("SELECT project, check_id, code, title, status, message, evidence_sha256, citations_json, evidence_json FROM handbook_checks ORDER BY project, check_id"):
        recomputed = handbook_mod.sha256_json(
            {
                "id": r["check_id"],
                "code": r["code"],
                "title": r["title"],
                "status": r["status"],
                "message": r["message"],
                "citations": json.loads(r["citations_json"] or "[]"),
                "evidence": json.loads(r["evidence_json"] or "{}"),
            }
        )
        ok = recomputed == r["evidence_sha256"]
        checked.append({"kind": "handbook_check", "project": r["project"], "check": r["check_id"], "ok": ok})
        if not ok:
            issues.append(f"handbook check evidence hash mismatch: {r['project']}/{r['check_id']}")
    # skill ledger chain (per skill)
    for (skill,) in conn.execute("SELECT DISTINCT skill FROM skill_ledger ORDER BY skill").fetchall():
        prev = evolve.GENESIS
        for r in conn.execute("SELECT seq, prev_hash, hash, entry_json FROM skill_ledger WHERE skill=? ORDER BY seq", (skill,)):
            entry = json.loads(r["entry_json"])
            chain_ok = r["prev_hash"] == prev
            hash_ok = evolve._ledger_entry_hash(entry) == r["hash"]
            ok = chain_ok and hash_ok
            checked.append({"kind": "skill_ledger", "skill": skill, "seq": r["seq"], "ok": ok})
            if not ok:
                issues.append(f"skill ledger chain mismatch: {skill} seq {r['seq']}")
            prev = r["hash"]
    # search docs / FTS / embeddings consistency
    from . import search as search_mod

    sdoc = {r["id"]: r for r in conn.execute("SELECT id, kind, title, text, doc_path, doc_sha256, quote, quote_sha256 FROM search_docs")}
    fts_ids = {r[0] for r in conn.execute("SELECT id FROM search_fts")}
    if set(sdoc) != fts_ids:
        issues.append(f"search_fts out of sync with search_docs (fts={len(fts_ids)} docs={len(sdoc)})")
    emb_model = meta.get("embedder")
    if emb_model and emb_model != "none":
        emb = {r["item_id"]: r for r in conn.execute("SELECT item_id, model, dim, doc_sha256, quote_sha256, chunk_hash, content_sha256, vector FROM embeddings")}
        ok_ids = set(emb) == set(sdoc)
        checked.append({"kind": "embeddings", "count": len(emb), "ok": ok_ids})
        if not ok_ids:
            issues.append(f"embeddings out of sync with search_docs (emb={len(emb)} docs={len(sdoc)})")
        for iid, e in emb.items():
            row = sdoc.get(iid)
            if not row:
                continue
            ch = search_mod.content_hash(row["title"] or "", row["text"] or "")
            ok = e["content_sha256"] == ch and search_mod.unpack_vector(e["vector"], e["dim"]) is not None
            if not ok:
                issues.append(f"embedding content hash/vector invalid: {iid}")
                checked.append({"kind": "embedding", "item": iid, "ok": False})
    conn.close()
    return {"format": VERIFY_FORMAT, "status": "PASS" if not issues else "FAIL", "issues": issues, "checked": checked, "summary": {"checked": len(checked), "issues": len(issues)}}
