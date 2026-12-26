"""Doc Compiler: turn structured manual summaries into citable knowledge cards.

A manual summary is a Markdown file with deterministic conventions:

    # Document title

    > 文档 ID: mcu-datasheet
    > 类型: mcu
    > 适用器件: U1
    > 型号: XM32F103
    > 说明: ...

    ## [p.2] §5.1 绝对最大额定值

    - **card `mcu-io-voltage`** — 分类 io-voltage · 标签 io-voltage, overvoltage
      - 事实: ...
      - 规则: ...
      - 参数: VIO_MAX=3.6V
      - 依据原文:
        > exact quote that must appear verbatim in the document

Every card carries provenance (document id, sha256, page, section, heading,
verbatim quote, quote_sha256).  A quote that is not found verbatim in the source
document is reported as an error and never silently accepted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter

CARD_RE = re.compile(r"^-\s+\*\*card\s+`([^`]+)`\*\*\s*(?:—|-)?\s*(.*)$")
FIELD_RE = re.compile(r"^\s+-\s*([^:：]+?)\s*[:：]\s*(.*)$")
HEAD_RE = re.compile(r"^##\s*\[p\.(\d+)\]\s*(§\S+)\s*(.*)$")
QUOTE_RE = re.compile(r"^\s+>\s?(.*)$")
META_RE = re.compile(r"^>\s*([^:：]+?)\s*[:：]\s*(.*)$")
H1_RE = re.compile(r"^#\s+(.*)$")

DOC_META_KEYS = {
    "文档 ID": "id",
    "文档ID": "id",
    "id": "id",
    "类型": "type",
    "适用器件": "component",
    "型号": "model",
    "说明": "description",
}

FIELD_KEYS = {
    "事实": "fact",
    "规则": "rule",
    "引脚": "pins",
    "参数": "params",
    "电源引脚": "power_pins",
    "步骤": "steps",
    "耐受引脚": "ft_pins",
    "FT引脚": "ft_pins",
    "依据原文": "_quote",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def plain_text(raw: str) -> str:
    """Strip blockquote markers so quotes can be checked verbatim against source text."""
    return "\n".join(re.sub(r"^\s*>\s?", "", line) for line in (raw or "").splitlines())


def narrative_text(raw: str) -> str:
    """Source text with blockquote (card quote) lines removed.

    Quotes are verified against this narrative text, so a card quote must match a
    sentence that actually appears in the document body (e.g. `原文摘录：...`), not
    merely repeat itself inside its own blockquote.
    """
    return "\n".join(line for line in (raw or "").splitlines() if not re.match(r"^\s*>\s?", line))


def _split_list(value: str) -> list[str]:
    parts = re.split(r"[,，、]", value or "")
    return [p.strip() for p in parts if p.strip()]


def _parse_params(value: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in re.split(r"[,，]", value or ""):
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            k, v = item.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[item] = ""
    return out


def _parse_meta(line: str, meta: dict) -> None:
    m = META_RE.match(line)
    if not m:
        return
    key = m.group(1).strip()
    val = m.group(2).strip()
    if key in DOC_META_KEYS:
        meta[DOC_META_KEYS[key]] = val


def parse_manual(path: str, root: str | None = None) -> tuple[dict, list[dict], list[str]]:
    raw = open(path, "r", encoding="utf-8").read()
    plain = narrative_text(raw)
    doc_sha = sha256_file(path)
    root = os.path.abspath(root or os.getcwd())
    ap = os.path.abspath(path)
    try:
        rel = os.path.relpath(ap, root).replace(os.sep, "/")
    except ValueError:
        rel = ap.replace(os.sep, "/")

    errors: list[str] = []
    meta: dict = {"title": None, "id": None, "type": None, "component": None, "model": None, "description": ""}
    cards: list[dict] = []
    current: dict | None = None
    quote_mode = False
    heading = {"page": None, "section": None, "heading": None}
    in_header = True

    def close_card() -> None:
        nonlocal current
        if current is None:
            return
        if current["_quote_lines"]:
            current["quote"] = "\n".join(current["_quote_lines"])
        else:
            current["quote"] = ""
        del current["_quote_lines"]
        current.pop("_quote", None)
        cards.append(current)
        current = None

    def close_quote() -> None:
        nonlocal quote_mode
        quote_mode = False

    lines = raw.splitlines()
    for lineno, line in enumerate(lines, 1):
        if in_header:
            hm = H1_RE.match(line)
            if hm and not meta["title"]:
                meta["title"] = hm.group(1).strip()
                continue
            if line.startswith("## "):
                in_header = False
            elif line.startswith(">"):
                _parse_meta(line, meta)
                continue
            else:
                continue
        h = HEAD_RE.match(line)
        if h:
            close_card()
            close_quote()
            heading = {"page": int(h.group(1)), "section": h.group(2), "heading": h.group(3).strip()}
            continue
        if line.startswith("## "):
            close_card()
            close_quote()
            heading = {"page": None, "section": None, "heading": None}
            continue
        if quote_mode:
            qm = QUOTE_RE.match(line)
            if qm:
                if current is not None:
                    current["_quote_lines"].append(qm.group(1))
                continue
            close_quote()
            if not line.strip():
                continue
        cm = CARD_RE.match(line)
        if cm:
            close_card()
            card_id = cm.group(1).strip()
            rest = cm.group(2).strip()
            category = ""
            tags: list[str] = []
            for token in [t.strip() for t in rest.split("·") if t.strip()]:
                if token.startswith("分类"):
                    category = token[len("分类"):].strip()
                elif token.startswith("标签"):
                    tags = [t.strip() for t in re.split(r"[,，]", token[len("标签"):]) if t.strip()]
                else:
                    errors.append(f"{rel}:{lineno}: 无法识别的 card 元数据: {token!r}")
            current = {
                "id": card_id,
                "doc": meta.get("id"),
                "doc_path": rel,
                "doc_sha256": doc_sha,
                "component": meta.get("component"),
                "component_type": meta.get("type"),
                "model": meta.get("model"),
                "category": category,
                "tags": tags,
                "pins": [],
                "params": {},
                "power_pins": [],
                "steps": [],
                "fact": "",
                "rule": "",
                "quote": "",
                "page": heading["page"],
                "section": heading["section"],
                "heading": heading["heading"],
                "line": lineno,
                "_quote_lines": [],
            }
            if heading["page"] is None:
                errors.append(f"{rel}:{lineno}: card `{card_id}` 不在 [p.N] §x 标题下")
            continue
        fm = FIELD_RE.match(line)
        if fm and current is not None:
            raw_key = fm.group(1).strip()
            value = fm.group(2).strip()
            key = FIELD_KEYS.get(raw_key)
            if key is None:
                current.setdefault("extra", {})[raw_key] = value
                continue
            if key == "_quote":
                quote_mode = True
                if value:
                    current["_quote_lines"].append(value)
            elif key == "pins":
                current["pins"] = _split_list(value)
            elif key == "ft_pins":
                current["ft_pins"] = _split_list(value)
            elif key == "power_pins":
                current["power_pins"] = _split_list(value)
            elif key == "params":
                current["params"].update(_parse_params(value))
            elif key == "steps":
                current["steps"] = [s.strip() for s in re.split(r"[；;]", value) if s.strip()]
            else:
                current[key] = value
            continue
    close_card()

    if not meta.get("id"):
        errors.append(f"{rel}: 缺少文档头 `> 文档 ID: ...`")
    if not meta.get("type"):
        errors.append(f"{rel}: 缺少文档头 `> 类型: ...`")
    if not meta.get("component"):
        errors.append(f"{rel}: 缺少文档头 `> 适用器件: ...`")
    if not meta.get("title"):
        meta["title"] = os.path.basename(path)

    seen: set[str] = set()
    for card in cards:
        cid = card.get("id") or ""
        if not cid:
            errors.append(f"{rel}: card 缺少 id")
        elif cid in seen:
            errors.append(f"{rel}: card id 重复: {cid}")
        seen.add(cid)
        if not card.get("fact") and not card.get("rule") and not card.get("steps"):
            errors.append(f"{rel}:{card.get('line')}: card `{cid}` 缺少事实/规则/步骤")
        quote = card.get("quote") or ""
        card["quote_sha256"] = sha256_text(quote)
        card["quote_verified"] = bool(quote) and quote in plain
        if not quote:
            errors.append(f"{rel}:{card.get('line')}: card `{cid}` 缺少“依据原文”引用")
        elif not card["quote_verified"]:
            errors.append(f"{rel}:{card.get('line')}: card `{cid}` 的引用未在原文中逐字出现")
        if card.get("doc") != meta.get("id"):
            card["doc"] = meta.get("id")
        card["title"] = f"{card.get('component')} · {card.get('heading') or card.get('category')}"

    doc = {
        "id": meta.get("id"),
        "title": meta.get("title"),
        "type": meta.get("type"),
        "component": meta.get("component"),
        "model": meta.get("model"),
        "description": meta.get("description") or "",
        "path": rel,
        "sha256": doc_sha,
        "cards": [c["id"] for c in cards],
    }
    return doc, cards, errors


def compile_manuals(manuals_dir: str, root: str | None = None) -> dict:
    manuals_dir = os.path.abspath(manuals_dir)
    if not os.path.isdir(manuals_dir):
        raise ValueError(f"manuals directory not found: {manuals_dir}")
    files: list[str] = []
    for base, dirs, names in os.walk(manuals_dir):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__"))
        for name in sorted(names):
            if name.lower().endswith((".md", ".markdown")):
                files.append(os.path.join(base, name))
    files.sort()
    docs: list[dict] = []
    cards: list[dict] = []
    errors: list[str] = []
    for f in files:
        doc, doc_cards, doc_errors = parse_manual(f, root=root)
        docs.append(doc)
        cards.extend(doc_cards)
        errors.extend(doc_errors)
    # global duplicate id check
    counts = Counter(c["id"] for c in cards)
    for cid, n in sorted(counts.items()):
        if n > 1:
            errors.append(f"card id 在多个文档中重复: {cid} (x{n})")
    stats = {
        "docs": len(docs),
        "cards": len(cards),
        "quotes_total": len(cards),
        "quotes_verified": sum(1 for c in cards if c.get("quote_verified")),
        "by_category": dict(sorted(Counter(c.get("category") or "" for c in cards).items())),
        "by_component": dict(sorted(Counter(c.get("component") or "" for c in cards).items())),
    }
    try:
        manuals_rel = os.path.relpath(manuals_dir, os.path.abspath(root or os.getcwd())).replace(os.sep, "/")
    except ValueError:
        manuals_rel = manuals_dir.replace(os.sep, "/")
    return {
        "format": "agentlens-cards-v1",
        "status": "PASS" if not errors else "FAIL",
        "manuals_dir": manuals_rel,
        "docs": docs,
        "cards": cards,
        "stats": stats,
        "errors": errors,
    }


def cards_sha256(cards_doc: dict) -> str:
    payload = {
        "docs": [{k: d.get(k) for k in ("id", "path", "sha256")} for d in cards_doc.get("docs") or []],
        "cards": cards_doc.get("cards") or [],
    }
    return sha256_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def load_cards(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or data.get("format") != "agentlens-cards-v1":
        raise ValueError(f"not an agentlens cards file: {path}")
    return data


def find_cards(cards_doc: dict, **filters) -> list[dict]:
    out = []
    for c in cards_doc.get("cards") or []:
        ok = True
        for k, v in filters.items():
            if isinstance(v, (list, tuple, set)):
                if c.get(k) not in v:
                    ok = False
                    break
            elif c.get(k) != v:
                ok = False
                break
        if ok:
            out.append(c)
    return out
