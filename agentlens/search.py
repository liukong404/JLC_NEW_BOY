"""Semantic retrieval layer for AgentLens (offline, deterministic, zero new deps).

Two complementary signals live in the same SQLite file (see `agentlens/db.py`):
- FTS5 (trigram tokenizer) -> BM25-style lexical recall (with LIKE fallback for
  very short CJK queries, where trigram tokens do not exist);
- deterministic hashed character-n-gram embeddings (model
  `agentlens-hash-ngram-v1`, 256-dim, stored as float32 BLOBs in `embeddings`),
  scored by exact cosine in Python. No model download, no API key, no server.
  The embedder is pluggable: swap `embed_text`/model name to use a local neural
  model or an API later; `--embedder none` keeps FTS5 only.

Hard rule: vectors only RECALL / PROPOSE. Every manual/skill citation hit keeps
its doc/page/section/quote + doc_sha256 + quote_sha256, and `verify_hit` re-runs
the verbatim citation gate against the source file. `propose` refuses adoption
unless BOTH the citation gate and the regression gate pass.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import unicodedata
from collections import Counter

from . import docs as docs_mod
from . import evolve
from . import handbook as handbook_mod

EMBED_MODEL = "agentlens-hash-ngram-v1"
EMBED_DIM = 256
SEARCH_FORMAT = "agentlens-search-v1"
PROPOSE_FORMAT = "agentlens-propose-v1"
RRF_K = 60


# --------------------------------------------------------------------------- #
# deterministic embedding (hashed char/word n-grams)
# --------------------------------------------------------------------------- #


def _features(text: str) -> Counter:
    s = unicodedata.normalize("NFKC", text or "").lower()
    feats: Counter = Counter()
    for m in re.finditer(r"[a-z0-9]+(?:[._+-][a-z0-9]+)*", s):
        tok = m.group(0)
        feats["w:" + tok] += 1.0
        for part in re.split(r"[._+-]+", tok):
            if part and part != tok:
                feats["w:" + part] += 0.7
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                feats["g:" + tok[i:i + 3]] += 0.3
    for m in re.finditer(r"[\u3400-\u9fff]+", s):
        run = m.group(0)
        for ch in run:
            feats["c:" + ch] += 0.5
        for i in range(len(run) - 1):
            feats["b:" + run[i:i + 2]] += 1.5
        for i in range(len(run) - 2):
            feats["t:" + run[i:i + 3]] += 1.0
    return feats


def embed_text(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Deterministic signed hashing embedding (L2-normalized or zero vector)."""
    vec = [0.0] * dim
    for feat, weight in _features(text).items():
        h = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign * float(weight)
    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [x / norm for x in vec]
    return vec


def pack_vector(vec: list[float]) -> bytes:
    return struct.pack("<" + "f" * len(vec), *vec)


def unpack_vector(blob: bytes | None, dim: int | None = None) -> list[float] | None:
    if not blob:
        return None
    if dim is None:
        if len(blob) % 4 != 0:
            return None
        dim = len(blob) // 4
    if len(blob) != dim * 4:
        return None
    return list(struct.unpack("<" + "f" * dim, blob))


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b)))


def content_hash(title: str, text: str) -> str:
    return hashlib.sha256(((title or "") + "\n" + (text or "")).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# index construction (uses tables created by agentlens.db)
# --------------------------------------------------------------------------- #


def _card_docs(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for r in conn.execute("SELECT * FROM knowledge_cards ORDER BY card_id"):
        params = json.loads(r["params_json"] or "{}")
        tags = json.loads(r["tags_json"] or "[]")
        pins = json.loads(r["pins_json"] or "[]")
        text = "\n".join(
            str(x)
            for x in [
                r["component"], r["model"], r["category"], " ".join(tags), r["fact"], r["rule"], r["quote"],
                " ".join(pins), " ".join(f"{k}={v}" for k, v in sorted(params.items())),
            ]
            if x
        )
        out.append(
            {
                "id": f"card:{r['card_id']}",
                "kind": "card",
                "source": r["doc_path"],
                "title": f"{r['component']} · {r['heading'] or r['category']}",
                "text": text,
                "doc_path": r["doc_path"],
                "doc_sha256": r["doc_sha256"],
                "page": r["page"],
                "section": r["section"],
                "heading": r["heading"],
                "quote": r["quote"],
                "quote_sha256": r["quote_sha256"],
                "ref_id": r["card_id"],
                "meta": {"component": r["component"], "category": r["category"], "tags": tags, "params": params, "pins": pins, "citation_kind": "manual"},
            }
        )
    return out


def _check_docs(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for r in conn.execute("SELECT * FROM handbook_checks ORDER BY project, check_id"):
        cites = json.loads(r["citations_json"] or "[]")
        cite = next((c for c in cites if c.get("quote")), cites[0] if cites else {})
        text = "\n".join(str(x) for x in [r["code"], r["title"], r["status"], r["message"], cite.get("quote"), cite.get("heading")] if x)
        out.append(
            {
                "id": f"check:{r['project']}:{r['check_id']}",
                "kind": "handbook_check",
                "source": f"handbook:{r['project']}",
                "title": f"{r['project']} · {r['title']} [{r['status']}]",
                "text": text,
                "doc_path": cite.get("doc_path"),
                "doc_sha256": cite.get("doc_sha256"),
                "page": cite.get("page"),
                "section": cite.get("section"),
                "heading": cite.get("heading"),
                "quote": cite.get("quote"),
                "quote_sha256": cite.get("quote_sha256"),
                "ref_id": f"{r['project']}:{r['check_id']}",
                "meta": {"project": r["project"], "check_id": r["check_id"], "code": r["code"], "status": r["status"], "citation_kind": "manual" if cite.get("quote") else None},
            }
        )
    return out


def _rule_docs(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for r in conn.execute("SELECT * FROM skill_rules ORDER BY skill, rule_id"):
        cite = json.loads(r["citation_json"] or "{}")
        when = json.loads(r["when_json"] or "{}")
        kind = cite.get("kind")
        doc_path = cite.get("doc_path") or cite.get("doc")
        if kind == "skill" and not doc_path:
            doc_path = f"skills/{r['skill']}/SKILL.md"
        text = "\n".join(str(x) for x in [r["code"], r["title"], r["advice"], json.dumps(when, ensure_ascii=False), cite.get("quote"), cite.get("heading")] if x)
        out.append(
            {
                "id": f"rule:{r['skill']}:{r['rule_id']}",
                "kind": "skill_rule",
                "source": f"skill:{r['skill']}",
                "title": f"{r['rule_id']} · {r['code']}",
                "text": text,
                "doc_path": doc_path,
                "doc_sha256": cite.get("doc_sha256"),
                "page": cite.get("page"),
                "section": cite.get("section"),
                "heading": cite.get("heading"),
                "quote": cite.get("quote"),
                "quote_sha256": cite.get("quote_sha256") or (docs_mod.sha256_text(cite.get("quote") or "") if cite.get("quote") else None),
                "ref_id": r["rule_id"],
                "meta": {"skill": r["skill"], "code": r["code"], "when": when, "card_id": cite.get("card_id"), "citation_kind": kind},
            }
        )
    return out


def _run_docs(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for r in conn.execute("SELECT * FROM runs ORDER BY run_id"):
        fails = json.loads(r["failures_json"] or "[]")
        anti = json.loads(r["anti_patterns_json"] or "[]")
        codes = sorted({f.get("id") for f in fails if f.get("id")} | {a.get("code") for a in anti if a.get("code")})
        text = " ".join(str(x) for x in [r["run_id"], r["label"], r["project"], r["model"], r["skill"], r["verify_status"], r["diagnose_status"], " ".join(codes)] if x)
        out.append(
            {
                "id": f"run:{r['run_id']}",
                "kind": "run",
                "source": r["run_dir"],
                "title": f"run {r['label'] or r['run_id']} [{r['verify_status'] or '?'}/{r['diagnose_status'] or '?'}]",
                "text": text,
                "doc_path": None,
                "doc_sha256": None,
                "page": None,
                "section": None,
                "heading": None,
                "quote": None,
                "quote_sha256": None,
                "ref_id": r["run_id"],
                "meta": {"codes": codes, "verify_status": r["verify_status"], "diagnose_status": r["diagnose_status"], "citation_kind": None},
            }
        )
    for r in conn.execute("SELECT * FROM failures ORDER BY run_id, seq"):
        pins = json.loads(r["changed_pins_json"] or "[]")
        text = " ".join(str(x) for x in [r["failure_id"], r["message"], r["severity"], " ".join(pins)] if x)
        out.append(
            {
                "id": f"failure:{r['run_id']}:{r['seq']}",
                "kind": "failure",
                "source": f"run:{r['run_id']}",
                "title": f"{r['failure_id']} @ {r['run_id']}",
                "text": text,
                "doc_path": None,
                "doc_sha256": None,
                "page": None,
                "section": None,
                "heading": None,
                "quote": None,
                "quote_sha256": None,
                "ref_id": f"{r['run_id']}:{r['seq']}",
                "meta": {"run_id": r["run_id"], "failure_id": r["failure_id"], "changed_pins": pins, "citation_kind": None},
            }
        )
    for r in conn.execute("SELECT * FROM anti_patterns ORDER BY run_id, seq"):
        claims = json.loads(r["claims_json"] or "[]")
        missing = json.loads(r["missing_evidence_json"] or "[]")
        texts = [c.get("text") for c in claims if isinstance(c, dict)]
        text = " ".join(str(x) for x in [r["code"], r["message"], r["severity"], " ".join(str(t) for t in texts if t), " ".join(missing)] if x)
        out.append(
            {
                "id": f"anti:{r['run_id']}:{r['seq']}",
                "kind": "anti_pattern",
                "source": f"run:{r['run_id']}",
                "title": f"{r['code']} @ {r['run_id']}",
                "text": text,
                "doc_path": None,
                "doc_sha256": None,
                "page": None,
                "section": None,
                "heading": None,
                "quote": None,
                "quote_sha256": None,
                "ref_id": f"{r['run_id']}:{r['seq']}",
                "meta": {"run_id": r["run_id"], "code": r["code"], "missing_evidence": missing, "citation_kind": None},
            }
        )
    return out


def rebuild_index(conn: sqlite3.Connection, root: str = ".", embedder: str = "hashed") -> dict:
    docs = _card_docs(conn) + _check_docs(conn) + _rule_docs(conn) + _run_docs(conn)
    conn.execute("DELETE FROM search_docs")
    conn.execute("DELETE FROM embeddings")
    try:
        conn.execute("DELETE FROM search_fts")
    except sqlite3.Error:
        pass
    by_kind: Counter = Counter()
    emb_count = 0
    for d in docs:
        by_kind[d["kind"]] += 1
        conn.execute(
            """INSERT INTO search_docs(id, kind, source, title, text, doc_path, doc_sha256, page, section, heading, quote, quote_sha256, ref_id, meta_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                d["id"], d["kind"], d.get("source"), d["title"], d["text"], d.get("doc_path"), d.get("doc_sha256"),
                d.get("page"), d.get("section"), d.get("heading"), d.get("quote"), d.get("quote_sha256"), d.get("ref_id"),
                json.dumps(d.get("meta") or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            ),
        )
        conn.execute("INSERT INTO search_fts(id, title, text) VALUES (?, ?, ?)", (d["id"], d["title"], d["text"]))
        if embedder and embedder != "none":
            vec = embed_text(d["title"] + "\n" + d["text"], EMBED_DIM)
            ch = content_hash(d["title"], d["text"])
            conn.execute(
                "INSERT INTO embeddings(item_id, kind, model, dim, doc_sha256, quote_sha256, chunk_hash, content_sha256, vector) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    d["id"], d["kind"], EMBED_MODEL, EMBED_DIM, d.get("doc_sha256"), d.get("quote_sha256"), ch, ch,
                    pack_vector(vec),
                ),
            )
            emb_count += 1
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("embedder", embedder))
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("embed_model", EMBED_MODEL if embedder != "none" else ""))
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", ("embed_dim", str(EMBED_DIM if embedder != "none" else 0)))
    return {"docs": len(docs), "by_kind": dict(sorted(by_kind.items())), "embedder": embedder, "embed_model": EMBED_MODEL if embedder != "none" else None, "dim": EMBED_DIM if embedder != "none" else 0, "embeddings": emb_count}


# --------------------------------------------------------------------------- #
# citation gate on recalled hits
# --------------------------------------------------------------------------- #


def verify_hit(hit: dict, root: str = ".") -> dict:
    quote = hit.get("quote") or ""
    doc_path = hit.get("doc_path")
    meta = hit.get("meta") or {}
    kind = meta.get("citation_kind")
    if not quote:
        return {"applicable": False, "ok": None, "reason": "no citation on this item (non-manual/skill recall)"}
    if not doc_path:
        return {"applicable": True, "ok": False, "reason": "引用缺少文档路径", "doc_path": None, "page": hit.get("page"), "section": hit.get("section")}
    p = doc_path if os.path.isabs(doc_path) else os.path.join(os.path.abspath(root), doc_path)
    if not os.path.exists(p):
        return {"applicable": True, "ok": False, "reason": f"引用文档不存在: {doc_path}", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section")}
    if hit.get("quote_sha256") and docs_mod.sha256_text(quote) != hit.get("quote_sha256"):
        return {"applicable": True, "ok": False, "reason": "quote_sha256 与 quote 不一致", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section")}
    raw = open(p, "r", encoding="utf-8", errors="replace").read()
    if kind == "manual":
        if hit.get("doc_sha256") and docs_mod.sha256_file(p) != hit.get("doc_sha256"):
            return {"applicable": True, "ok": False, "reason": "doc_sha256 与当前文档不一致（文档已变更）", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section")}
        if quote not in docs_mod.narrative_text(raw):
            return {"applicable": True, "ok": False, "reason": "引用原文未在文档正文中逐字出现", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section")}
        return {"applicable": True, "ok": True, "reason": "ok (manual quote verified verbatim)", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section"), "heading": hit.get("heading"), "quote": quote, "quote_sha256": hit.get("quote_sha256"), "doc_sha256": hit.get("doc_sha256")}
    if kind == "skill":
        if quote not in raw:
            return {"applicable": True, "ok": False, "reason": "引用条款未在技能文档中逐字出现", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section")}
        return {"applicable": True, "ok": True, "reason": "ok (skill clause verified verbatim)", "doc_path": doc_path, "page": hit.get("page"), "section": hit.get("section"), "heading": hit.get("heading"), "quote": quote, "quote_sha256": hit.get("quote_sha256")}
    return {"applicable": True, "ok": False, "reason": f"未知引用类型: {kind}", "doc_path": doc_path}


# --------------------------------------------------------------------------- #
# query
# --------------------------------------------------------------------------- #


def _like_tokens(query: str) -> list[str]:
    s = unicodedata.normalize("NFKC", query or "").lower()
    toks = [t for t in re.split(r"[\s,，。；;：:、/()（）\"']+", s) if t]
    return toks or ([s] if s else [])


def _lexical_rank(conn: sqlite3.Connection, query: str, kind: str | None) -> list[tuple[str, float]]:
    q = (query or "").strip()
    if not q:
        return []
    docs = {
        r["id"]: r
        for r in conn.execute(
            "SELECT id, kind, title, text FROM search_docs" + (" WHERE kind=?" if kind else ""),
            ((kind,) if kind else ()),
        )
    }
    if not docs:
        return []
    fts_hits: list[tuple[str, float]] = []
    if len(q) >= 3:
        terms = [t for t in re.split(r"\s+", q) if t]
        match_expr = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
        try:
            rows = conn.execute(
                "SELECT id, bm25(search_fts) AS s FROM search_fts WHERE search_fts MATCH ? ORDER BY s LIMIT 200",
                (match_expr,),
            ).fetchall()
            for r in rows:
                if r["id"] in docs:
                    fts_hits.append((r["id"], float(-r["s"])))
        except sqlite3.Error:
            fts_hits = []
    if fts_hits:
        fts_hits.sort(key=lambda x: (-x[1], x[0]))
        return fts_hits
    # LIKE / token-overlap fallback (short CJK queries, punctuation, typos)
    toks = _like_tokens(q)
    scored: list[tuple[str, float]] = []
    for iid, r in docs.items():
        hay_t = (r["title"] or "").lower()
        hay_x = (r["text"] or "").lower()
        score = 0.0
        for t in toks:
            if not t:
                continue
            score += 3.0 * hay_t.count(t) + 1.0 * hay_x.count(t)
        if score <= 0 and len(q) >= 2:
            # character bigram overlap for Chinese/partial queries
            qn = re.sub(r"\s+", "", q.lower())
            hx = re.sub(r"\s+", "", hay_t + " " + hay_x)
            grams = [qn[i:i + 2] for i in range(len(qn) - 1)]
            overlap = sum(1 for g in grams if g in hx)
            score += 0.5 * overlap
        if score > 0:
            scored.append((iid, score))
    scored.sort(key=lambda x: (-x[1], x[0]))
    return scored[:200]


def _vector_rank(conn: sqlite3.Connection, query: str, kind: str | None, model: str = EMBED_MODEL) -> list[tuple[str, float]]:
    qvec = embed_text(query or "", EMBED_DIM)
    if not any(qvec):
        return []
    rows = conn.execute(
        "SELECT e.item_id, e.dim, e.vector, d.kind FROM embeddings e JOIN search_docs d ON d.id = e.item_id WHERE e.model=?" + (" AND d.kind=?" if kind else ""),
        ((model,) + ((kind,) if kind else ())),
    ).fetchall()
    out = []
    for r in rows:
        vec = unpack_vector(r["vector"], r["dim"])
        if vec is not None:
            out.append((r["item_id"], cosine(qvec, vec)))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out[:200]


def search_db(db_path: str, query: str, kind: str | None = None, top_k: int = 5, mode: str = "hybrid", root: str = ".", check_citation: bool = True) -> dict:
    if mode not in ("hybrid", "fts", "vector"):
        raise ValueError(f"unsupported mode: {mode} (hybrid|fts|vector)")
    if not os.path.exists(db_path):
        raise ValueError(f"db not found: {db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        lex = _lexical_rank(conn, query, kind) if mode in ("hybrid", "fts") else []
        vec = _vector_rank(conn, query, kind) if mode in ("hybrid", "vector") and meta.get("embedder") != "none" else []
        lex_rank = {iid: i + 1 for i, (iid, _) in enumerate(lex)}
        vec_rank = {iid: i + 1 for i, (iid, _) in enumerate(vec)}
        lex_score = dict(lex)
        vec_score = dict(vec)
        ids = set(lex_rank) | set(vec_rank)
        fused = []
        for iid in ids:
            score = 0.0
            if iid in lex_rank and mode in ("hybrid", "fts"):
                score += 1.0 / (RRF_K + lex_rank[iid])
            if iid in vec_rank and mode in ("hybrid", "vector"):
                score += 1.0 / (RRF_K + vec_rank[iid])
            fused.append((iid, score))
        fused.sort(key=lambda x: (-x[1], x[0]))
        top = fused[: top_k]
        hits = []
        for iid, score in top:
            r = conn.execute("SELECT * FROM search_docs WHERE id=?", (iid,)).fetchone()
            if not r:
                continue
            hit = {
                "id": r["id"],
                "kind": r["kind"],
                "source": r["source"],
                "title": r["title"],
                "text": r["text"],
                "doc_path": r["doc_path"],
                "doc_sha256": r["doc_sha256"],
                "page": r["page"],
                "section": r["section"],
                "heading": r["heading"],
                "quote": r["quote"],
                "quote_sha256": r["quote_sha256"],
                "ref_id": r["ref_id"],
                "meta": json.loads(r["meta_json"] or "{}"),
                "score": round(score, 6),
                "lexical_rank": lex_rank.get(iid),
                "lexical_score": round(lex_score.get(iid, 0.0), 6) if iid in lex_score else None,
                "vector_rank": vec_rank.get(iid),
                "vector_score": round(vec_score.get(iid, 0.0), 6) if iid in vec_score else None,
            }
            if check_citation:
                hit["citation_gate"] = verify_hit(hit, root=root)
            hits.append(hit)
        backend = {
            "mode": mode,
            "embedder": meta.get("embedder"),
            "embed_model": meta.get("embed_model") or (EMBED_MODEL if meta.get("embedder") != "none" else None),
            "lexical": "fts5-trigram/like",
            "vector": "sqlite-blob-cosine" if meta.get("embedder") != "none" else "disabled",
        }
        return {"format": SEARCH_FORMAT, "query": query, "kind": kind, "backend": backend, "count": len(hits), "hits": hits}
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# recall -> propose (must pass citation gate + regression gate)
# --------------------------------------------------------------------------- #


def _rule_from_card(code: str, card: dict, query: str, cards_sha: str | None, source_id: str | None = None) -> dict:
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
        "quote_verified": card.get("quote_verified", True),
    }
    return {
        "id": "R-" + code.replace("_", "-"),
        "code": code,
        "title": f"{card.get('component')} · {card.get('heading') or card.get('category')}",
        "advice": f"核对项 `{code}` 触发时：{card.get('rule') or card.get('fact')}",
        "when": {"codes_any": [code]},
        "citation": cite,
        "provenance": {
            "origin": "semantic-recall-proposal",
            "from_case": source_id or f"search:{query}",
            "evidence_sha256": card.get("quote_sha256"),
            "cards_sha256": cards_sha,
            "generator": "agentlens-search-propose-v1",
        },
    }


def _regression_gate(rule: dict, skill_dir: str, regression_manifest: str, root: str) -> dict:
    root = os.path.abspath(root)
    rules_doc = evolve.load_skill(skill_dir)
    cases = evolve.load_regression(regression_manifest, root=root)
    before = evolve.evaluate_cases(rules_doc, cases)
    tentative = json.loads(json.dumps(rules_doc))
    existing = {r.get("code") for r in tentative.get("rules") or []}
    if rule["code"] in existing:
        return {"evaluated": True, "ok": True, "reason": "already_covered", "before": before["metrics"], "after": before["metrics"], "no_regression": True, "improved": False, "regressions": []}
    tentative["rules"] = list(tentative.get("rules") or []) + [rule]
    after = evolve.evaluate_cases(tentative, cases)
    diff = evolve.compare_evaluations(before, after)
    target_cases = [c for c in cases if rule["code"] in (c.get("expected_codes") or [])]
    target_row_after = next((r for r in after["cases"] if target_cases and r["id"] == target_cases[0]["id"]), None)
    target_covered = bool(target_row_after and rule["code"] in (target_row_after.get("covered") or []))
    ok = bool(diff["no_regression"] and diff["improved"] and (target_covered or not target_cases))
    return {
        "evaluated": True,
        "ok": ok,
        "reason": "ok" if ok else ("regression" if not diff["no_regression"] else "no_improvement_or_target_uncovered"),
        "before": diff["before"],
        "after": diff["after"],
        "no_regression": diff["no_regression"],
        "improved": diff["improved"],
        "target_covered": target_covered,
        "regressions": diff["regressions"],
    }


def propose(
    db_path: str,
    code: str,
    query: str | None = None,
    cards_path: str | None = None,
    skill_dir: str | None = None,
    regression_manifest: str | None = None,
    root: str = ".",
    top_k: int = 3,
) -> dict:
    root = os.path.abspath(root)
    q = query or code.replace("_", " ")
    filter_ = handbook_mod.CODE_TO_CARD_FILTER.get(code)
    if not filter_:
        recalled = search_db(db_path, q, kind="card", top_k=max(top_k * 4, 12), mode="hybrid", root=root, check_citation=True)
        return {
            "format": PROPOSE_FORMAT,
            "code": code,
            "query": q,
            "note": "向量/FTS 只负责召回与提议；没有与该失败代码对应的手册条款类别时拒绝编造引用（NO_CARD）",
            "recalled": [{"id": h["id"], "kind": h["kind"], "title": h["title"], "score": h["score"], "ref_id": h["ref_id"], "meta": h.get("meta"), "citation_gate": h.get("citation_gate")} for h in recalled["hits"]],
            "proposals": [],
            "best": None,
            "verdict": "NO_CANDIDATE",
            "reason": f"NO_CARD: 没有与 {code} 对应的手册条款类别，拒绝用语义相近但无关的卡片编造规则",
        }
    recalled = search_db(db_path, q, kind="card", top_k=max(top_k * 4, 12), mode="hybrid", root=root, check_citation=True)
    candidates = []
    for h in recalled["hits"]:
        meta = h.get("meta") or {}
        if filter_.get("category") and meta.get("category") != filter_["category"]:
            continue
        candidates.append(h)
    if not candidates:
        candidates = recalled["hits"]
    cards_doc = docs_mod.load_cards(cards_path) if cards_path else None
    cards_sha = docs_mod.cards_sha256(cards_doc) if cards_doc else None
    cards_by_id = {c["id"]: c for c in (cards_doc or {}).get("cards") or []}
    proposals = []
    for h in candidates[:top_k]:
        card = cards_by_id.get(h.get("ref_id"))
        if card is None:
            continue
        rule = _rule_from_card(code, card, q, cards_sha, source_id=h.get("id"))
        cite_ok, cite_reason = evolve.validate_citation(rule, root, skill_dir=skill_dir)
        cite_gate = {"ok": cite_ok, "reason": cite_reason}
        if cite_ok and skill_dir and regression_manifest:
            reg_gate = _regression_gate(rule, skill_dir, regression_manifest, root)
        elif not cite_ok:
            reg_gate = {"evaluated": False, "ok": None, "reason": "citation gate failed first"}
        else:
            reg_gate = {"evaluated": False, "ok": None, "reason": "no skill/regression provided; fail-closed"}
        if not cite_ok:
            verdict = "REJECT_CITATION_GATE"
        elif reg_gate.get("ok") is True:
            verdict = "ADOPT_CANDIDATE"
        elif reg_gate.get("evaluated"):
            verdict = "REJECT_REGRESSION_GATE"
        else:
            verdict = "NEEDS_REGRESSION_GATE"
        proposals.append(
            {
                "recall": {
                    "id": h["id"],
                    "ref_id": h.get("ref_id"),
                    "title": h["title"],
                    "score": h["score"],
                    "lexical_rank": h["lexical_rank"],
                    "vector_score": h["vector_score"],
                    "doc_path": h.get("doc_path"),
                    "page": h.get("page"),
                    "section": h.get("section"),
                    "quote": h.get("quote"),
                    "citation_gate": h.get("citation_gate"),
                },
                "rule": rule,
                "citation_gate": cite_gate,
                "regression_gate": reg_gate,
                "verdict": verdict,
            }
        )
    best = next((p for p in proposals if p["verdict"] == "ADOPT_CANDIDATE"), proposals[0] if proposals else None)
    return {
        "format": PROPOSE_FORMAT,
        "code": code,
        "query": q,
        "note": "向量/FTS 只负责召回与提议；只有逐字引用门禁 + 回归门禁同时通过的候选才标记 ADOPT_CANDIDATE，实际演进仍由 skill evolve 落盘",
        "recalled": [{"id": h["id"], "kind": h["kind"], "title": h["title"], "score": h["score"], "lexical_rank": h["lexical_rank"], "vector_score": h["vector_score"], "ref_id": h["ref_id"], "meta": h.get("meta"), "citation_gate": h.get("citation_gate")} for h in recalled["hits"]],
        "proposals": proposals,
        "best": best,
        "verdict": best["verdict"] if best else "NO_CANDIDATE",
    }
