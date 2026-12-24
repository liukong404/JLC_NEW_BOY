#!/usr/bin/env python3
"""Contest Radar - 扫描 GitHub 上带 `#嘉立创EDA AI生态热身赛` 标签的参赛作品。

用法:
  python tools/contest-radar/contest_radar.py
  python tools/contest-radar/contest_radar.py --refresh
  GH_TOKEN=... python tools/contest-radar/contest_radar.py --max-pages 10

特性:
  - 搜索多个查询并合并去重
  - 拉取 README（raw.githubusercontent，绕过 API 限流）并校验话题标签
  - 推断赛道（AI Agent / 工具生态）与功能分类
  - 输出 JSON + Markdown 报告
  - 本地缓存 README，便于复查与二次分析（--no-cache 强制刷新）
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"

DEFAULT_QUERIES = [
    "嘉立创EDA AI生态热身赛 in:readme",
    "AI驱动硬件开发工具生态热身赛 in:readme",
    "嘉立创EDA AI生态热身赛",
]

TAG_RE = re.compile(
    r"(?:#\s*)?嘉立创\s*EDA\s*AI\s*生态\s*热身赛|AI\s*驱动硬件开发工具生态\s*热身赛",
    re.IGNORECASE,
)

TRACK_AGENT_RE = re.compile(r"AI\s*Agent\s*赛道|Agent\s*赛道|AI\s*Agent\s*track", re.I)
TRACK_TOOL_RE = re.compile(r"工具生态\s*赛道|工具生态\s*track", re.I)
TRACK_TOOL_LOOSE_RE = re.compile(r"工具生态", re.I)

# 分类只基于「仓库名 + 描述 + README 开头」，避免赛事模板段落（验收表/复现说明等）污染统计。
CATEGORIES: dict[str, re.Pattern[str]] = {
    "许愿式/全流程": re.compile(r"许愿|wish|全流程|端到端|一句话|从需求|自动设计|idea2pcb|wish2|from.*idea", re.I),
    "验收/体检/审查/变更": re.compile(r"断言|assert|体检|doctor|preflight|审查|审计|门禁|等价|改版|变更|ECO|rev(?:iew|diff|check)|contract|契约|diff", re.I),
    "建库/手册/封装": re.compile(r"datasheet|手册|建库|符号|封装|library|libforge", re.I),
    "DFM/制造": re.compile(r"DFM|制造|gerber|生产包|可制造|钢网|贴片|投板|生产文件", re.I),
    "布局布线/信号": re.compile(r"布局|布线|layout|routing|阻抗|impedance|天线|叠层|DDR|\bSI\b|\bPI\b|等长|扇出", re.I),
    "仿真": re.compile(r"仿真|simulat|SPICE|ngspice|openems", re.I),
    "联调/故障/测试": re.compile(r"示波器|万用表|联调|probe|故障|诊断|bring-?up|fault|上电调试", re.I),
    "迁移/转换": re.compile(r"迁移|转换|migrat|portproof|Altium|移植", re.I),
    "语义图/MCP/基建": re.compile(r"\bMCP\b|语义图|semantic|knowledge.?graph|\bDSL\b|\bSDK\b|\bCLI\b|benchmark|评测|基准", re.I),
    "引脚/IO": re.compile(r"引脚|pinout|pin\s*mux|pinbridge|pincontract|pinpact|pin2code|GPIO", re.I),
    "电源/热/EMC": re.compile(r"电源树|电源预算|power.?tree|power.?budget|热设计|thermal|\bEMC\b|\bEMI\b|PDN|压降|裕量", re.I),
    "底板/结构/外壳": re.compile(r"底板|扩展板|排母|板壳|外壳|enclosure|shell2", re.I),
}

README_NAMES = [
    "README.md",
    "README.MD",
    "readme.md",
    "README.zh-CN.md",
    "README_zh.md",
    "README_CN.md",
    "README.rst",
    "README.txt",
    "README",
]


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def find_token(explicit: str | None) -> str | None:
    if explicit:
        return explicit.strip()
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(key)
        if val and val.strip():
            return val.strip()
    gh = shutil.which("gh")
    if not gh:
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidate = Path(local) / "Programs" / "gh" / "bin" / "gh.exe"
            if candidate.exists():
                gh = str(candidate)
    if gh:
        try:
            res = subprocess.run(
                [gh, "auth", "token"], capture_output=True, text=True, timeout=10
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    return None


def http_json(url: str, token: str | None, retries: int = 4) -> dict[str, Any]:
    headers = {
        "User-Agent": "contest-radar/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (403, 429):
                reset = exc.headers.get("x-ratelimit-reset")
                try:
                    wait = max(5, min(70, int(reset) - int(time.time()) + 2))
                except Exception:
                    wait = 15
                log(f"[rate-limit] HTTP {exc.code} on {url}; sleeping {wait}s")
                time.sleep(wait)
                continue
            if exc.code >= 500:
                time.sleep(4)
                continue
            raise
        except Exception as exc:  # network hiccups
            last_err = exc
            time.sleep(3)
    raise RuntimeError(f"request failed: {url}: {last_err!r}")


def search(query: str, token: str | None, max_pages: int) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    per_page = 100
    for page in range(1, max_pages + 1):
        url = f"{API}/search/repositories?" + urllib.parse.urlencode(
            {"q": query, "sort": "updated", "order": "desc", "per_page": per_page, "page": page}
        )
        data = http_json(url, token)
        batch = data.get("items") or []
        total = data.get("total_count") or 0
        log(f"[search] q={query!r} page={page} got={len(batch)} total={total}")
        items.extend(batch)
        if len(batch) < per_page or page * per_page >= min(total, 1000):
            break
        time.sleep(2.2 if token else 6.5)
    return items


def slim(item: dict[str, Any]) -> dict[str, Any]:
    license_obj = item.get("license") or {}
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "full_name": item.get("full_name"),
        "html_url": item.get("html_url"),
        "description": item.get("description") or "",
        "stars": item.get("stargazers_count", 0),
        "forks": item.get("forks_count", 0),
        "language": item.get("language"),
        "topics": item.get("topics") or [],
        "default_branch": item.get("default_branch") or "main",
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "pushed_at": item.get("pushed_at"),
        "archived": item.get("archived", False),
        "fork": item.get("fork", False),
        "homepage": item.get("homepage"),
        "license": license_obj.get("spdx_id") if license_obj else None,
    }


def cache_name(full_name: str) -> str:
    return full_name.replace("/", "__") + ".md"


def fetch_readme(full_name: str, branch: str, cache_dir: Path, use_cache: bool) -> tuple[str, str]:
    cache_file = cache_dir / cache_name(full_name)
    if use_cache and cache_file.exists():
        cached = cache_file.read_text(encoding="utf-8", errors="ignore")
        if cached:
            return cached, "cached"
    branches: list[str] = []
    for b in (branch, "main", "master"):
        if b and b not in branches:
            branches.append(b)
    for b in branches:
        for name in README_NAMES:
            url = f"{RAW}/{full_name}/{b}/{name}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "contest-radar/1.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    raw = resp.read(400_000)
                    text = raw.decode("utf-8", errors="ignore")
                    cache_file.write_text(text, encoding="utf-8")
                    return text, "fetched"
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    continue
                time.sleep(1)
            except Exception:
                time.sleep(1)
    cache_file.write_text("", encoding="utf-8")
    return "", "missing"


def classify_track(text: str) -> str:
    agent = bool(TRACK_AGENT_RE.search(text))
    tool = bool(TRACK_TOOL_RE.search(text))
    if not tool and not agent:
        tool = bool(TRACK_TOOL_LOOSE_RE.search(text))
    if agent and tool:
        return "两者提及"
    if agent:
        return "AI Agent"
    if tool:
        return "工具生态"
    return "未标注"


def classify_categories(text: str) -> list[str]:
    return [name for name, pattern in CATEGORIES.items() if pattern.search(text)]


def render_markdown(verified: list[dict[str, Any]], unverified_count: int, scanned_at: str) -> str:
    lines: list[str] = []
    lines.append("# 嘉立创EDA AI生态热身赛 · 参赛作品雷达")
    lines.append("")
    lines.append(f"- 扫描时间：{scanned_at}")
    lines.append(f"- 已验证参赛仓库：**{len(verified)}**")
    lines.append(f"- 候选但未在 README/描述中命中标签：{unverified_count}")
    lines.append("")

    track_counts: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    for r in verified:
        track_counts[r["track"]] = track_counts.get(r["track"], 0) + 1
        for cat in r["categories"]:
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

    lines.append("## 赛道分布")
    lines.append("")
    lines.append("| 赛道 | 数量 |")
    lines.append("|---|---:|")
    for k, v in sorted(track_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append("## 功能分类（可多选）")
    lines.append("")
    lines.append("| 分类 | 数量 |")
    lines.append("|---|---:|")
    for k, v in sorted(cat_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append("## 作品列表（按 Star 降序）")
    lines.append("")
    lines.append("| 仓库 | ★ | 赛道 | 分类 | 更新 | 简介 |")
    lines.append("|---|---:|---|---|---|---|")
    for r in verified:
        desc = (r["description"] or "").replace("|", "\\|").replace("\n", " ").strip()
        if len(desc) > 90:
            desc = desc[:88] + "…"
        cats = "、".join(r["categories"]) or "-"
        pushed = (r["pushed_at"] or "")[:10]
        lines.append(
            f"| [{r['full_name']}]({r['html_url']}) | {r['stars']} | {r['track']} | {cats} | {pushed} | {desc} |"
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan contest repos tagged #嘉立创EDA AI生态热身赛")
    parser.add_argument("--out-dir", default="docs/research/contest-radar")
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--token", default=None, help="GitHub token (default: GH_TOKEN/GITHUB_TOKEN or gh auth token)")
    parser.add_argument("--query", action="append", default=None, help="override search query (repeatable)")
    parser.add_argument("--max-pages", type=int, default=5)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--no-cache", action="store_true", help="ignore cached READMEs and refetch")
    parser.add_argument("--include-unverified", action="store_true", help="also write unverified candidates")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(args.cache_dir) if args.cache_dir else out_dir / "cache"
    readme_dir = cache_dir / "readmes"
    readme_dir.mkdir(parents=True, exist_ok=True)

    token = find_token(args.token)
    log(f"[auth] {'token in use (authenticated)' if token else 'no token (unauthenticated, slower search rate limit)'}")

    queries = args.query or DEFAULT_QUERIES
    candidates: dict[str, dict[str, Any]] = {}
    for q in queries:
        for item in search(q, token, args.max_pages):
            s = slim(item)
            if s["full_name"]:
                candidates[s["full_name"]] = s
        time.sleep(2.2 if token else 5.0)

    log(f"[candidates] unique repos: {len(candidates)}")

    def work(repo: dict[str, Any]) -> tuple[dict[str, Any], str]:
        text, _status = fetch_readme(repo["full_name"], repo["default_branch"], readme_dir, not args.no_cache)
        return repo, text

    results: list[tuple[dict[str, Any], str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, pair in enumerate(pool.map(work, candidates.values()), 1):
            results.append(pair)
            if i % 50 == 0:
                log(f"[readme] {i}/{len(candidates)}")

    verified: list[dict[str, Any]] = []
    unverified: list[dict[str, Any]] = []
    for repo, readme in results:
        desc = repo["description"] or ""
        topics = " ".join(repo.get("topics") or [])
        in_readme = bool(TAG_RE.search(readme))
        in_desc = bool(TAG_RE.search(desc))
        in_topics = bool(TAG_RE.search(topics))
        combined = "\n".join([desc, topics, readme])
        # 分类文本：优先描述；无描述时用 README 开头，避开模板化的验收表/赛事说明段落
        if desc.strip():
            cat_text = f"{repo['name']}\n{desc}"
        else:
            cat_text = f"{repo['name']}\n{readme[:1500]}"
        record = dict(repo)
        record["hashtag_in"] = [x for x, ok in (("readme", in_readme), ("description", in_desc), ("topics", in_topics)) if ok]
        record["track"] = classify_track(combined)
        record["categories"] = classify_categories(cat_text)
        record["readme_chars"] = len(readme)
        record["homepage"] = repo.get("homepage")
        record["license"] = repo.get("license")
        if in_readme or in_desc or in_topics:
            verified.append(record)
        else:
            unverified.append(record)

    verified.sort(key=lambda r: (-int(r.get("stars") or 0), r.get("pushed_at") or ""), reverse=False)
    verified.sort(key=lambda r: (int(r.get("stars") or 0), r.get("pushed_at") or ""), reverse=True)
    scanned_at = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")

    (out_dir / "contest-repos.json").write_text(
        json.dumps(
            {"scanned_at": scanned_at, "count": len(verified), "repos": verified},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (out_dir / "contest-repos.md").write_text(
        render_markdown(verified, len(unverified), scanned_at), encoding="utf-8"
    )
    if args.include_unverified:
        (out_dir / "candidates-unverified.json").write_text(
            json.dumps(unverified, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(f"verified={len(verified)} unverified={len(unverified)} out={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
