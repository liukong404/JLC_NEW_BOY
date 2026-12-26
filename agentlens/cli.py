from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, compare, db as db_mod, diagnose, docs as docs_mod, evolve, handbook, lceda, mcp, netlist, report, runner, search as search_mod, trace, verify, web


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)


def _load_baseline(cli: str, baseline_netlist: str | None, baseline_project: str | None) -> tuple[dict | None, str | None]:
    if baseline_netlist and baseline_project:
        raise ValueError("use only one of --baseline-netlist / --baseline-project")
    if baseline_netlist:
        with open(baseline_netlist, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ValueError(f"not an agentlens netlist: {baseline_netlist}")
        return data, "netlist:" + os.path.abspath(baseline_netlist)
    if baseline_project:
        probe = lceda.extract_netlist_probe(cli, baseline_project)
        return netlist.canonicalize(probe, project=os.path.basename(os.path.abspath(baseline_project))), "project:" + os.path.abspath(baseline_project)
    return None, None


def _load_netlists_from_paths(paths: list[str]) -> list[dict]:
    out = []
    for p in paths:
        with open(p, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ValueError(f"not an agentlens netlist: {p}")
        out.append(data)
    return out


def _cmd_doctor(args) -> int:
    try:
        info = lceda.doctor(args.cli)
        info["agentlens"] = __version__
        _print_json(info)
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_snapshot(args) -> int:
    try:
        files = trace.snapshot_project(args.project)
        out = {"format": "agentlens-snapshot-v1", "project": os.path.basename(os.path.abspath(args.project)), "files": files}
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True)
        _print_json({"files": len(files), "out": args.out})
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_verify(args) -> int:
    try:
        cli = lceda.find_cli(args.cli)
        baseline, _ = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        report_, nl = verify.verify_project(
            cli,
            args.project,
            baseline=baseline,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
        )
        if args.save_netlist and nl is not None:
            with open(args.save_netlist, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(nl, fh, ensure_ascii=False, indent=2, sort_keys=True)
        if args.json:
            _print_json(report_)
        else:
            print(f"verify: {report_['status']}  project={report_['project']}")
            for r in report_["results"]:
                extra = ""
                if r.get("id") == "netlist" and r.get("stats"):
                    extra = f" stats={r['stats']}"
                if r.get("id") == "netlist_baseline":
                    extra = f" counts={(r.get('diff') or {}).get('counts')}"
                if r.get("id") == "format_validate":
                    extra = f" files={len(r.get('files') or [])}"
                print(f"  - {r.get('id')}: {r.get('status')}{extra}")
        return verify.exit_code_for(report_["status"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _print_diagnose_text(diag: dict) -> None:
    print(f"diagnose: {diag['status']}  verify={diag.get('verify_status')}")
    fbs = diag.get("first_bad_step")
    if fbs:
        print(f"  first-bad-step: {fbs.get('step')} ({fbs.get('reason')}) failures={fbs.get('failure_ids')}")
        if diag.get("recovered"):
            print(f"  recovered at: {diag.get('recovery_step')}")
    for a in diag.get("anti_patterns", []):
        print(f"  ! [{a.get('severity')}] {a.get('code')}: {a.get('message')}")
        for c in (a.get("claims") or [])[:3]:
            print(f"      claim[{c.get('kind')}]: {c.get('text')}")
    for f in diag.get("failures", []):
        extra = f" pins={f.get('changed_pins')}" if f.get("changed_pins") else ""
        print(f"  x {f.get('id')}: {f.get('message')}{extra}")
    for s in diag.get("suggestions", []):
        print(f"  -> {s}")


def _cmd_diagnose(args) -> int:
    try:
        diag = diagnose.diagnose_run(args.run, check_files=not args.no_integrity)
        if args.json:
            _print_json(diag)
        else:
            _print_diagnose_text(diag)
        return diagnose.exit_code_for(diag)
    except diagnose.IntegrityError as exc:
        _print_json({"ok": False, "code": "INTEGRITY_ERROR", "error": str(exc)})
        return 2
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _print_run_summary(result: dict, echo: bool = False) -> None:
    if echo:
        return
    v = result.get("verify") or {}
    d = result.get("diagnose") or {}
    print(f"[agentlens] run={result['run']}")
    print(f"[agentlens] steps={len(result.get('steps') or [])} exit_code={result['exit_code']}")
    print(f"[agentlens] verify={v.get('status')} diagnose={d.get('status')}")
    fbs = d.get("first_bad_step")
    if fbs:
        print(f"[agentlens] first-bad-step={fbs.get('step')} recovered={d.get('recovered')} recovery_step={d.get('recovery_step')}")
    for f in d.get("failures") or []:
        print(f"[agentlens] failure={f.get('id')} pins={f.get('changed_pins')}")
    for a in d.get("anti_patterns") or []:
        print(f"[agentlens] anti-pattern={a.get('code')}")
    for s in d.get("suggestions") or []:
        print(f"[agentlens] next: {s}")


def _cmd_record(args) -> int:
    cmd = list(args.command or [])
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        _print_json({"ok": False, "error": "no command given; usage: agentlens record --run DIR --project PATH -- <command...>"})
        return 2
    try:
        cli = lceda.find_cli(args.cli)
        project = os.path.abspath(args.project)
        baseline, bsource = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        steps = [{"id": "command", "name": "agent-command", "cmd": cmd}]
        result = runner.execute_steps(
            args.run,
            project,
            steps,
            cli,
            baseline=baseline,
            baseline_source=bsource,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
            model=args.model,
            skill=args.skill,
            label=args.label,
            agent=args.agent,
            echo=True,
            overwrite=args.overwrite,
        )
        if args.json:
            summary = {k: result[k] for k in ("format", "run", "exit_code", "verify", "diagnose", "steps", "duration_ms")}
            _print_json(summary)
        else:
            _print_run_summary(result, echo=False)
        return int(result["exit_code"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_run(args) -> int:
    try:
        cli = lceda.find_cli(args.cli)
        project = os.path.abspath(args.project)
        plan = runner.load_plan(args.plan)
        baseline, bsource = _load_baseline(cli, args.baseline_netlist, args.baseline_project)
        result = runner.execute_steps(
            args.run,
            project,
            plan["steps"],
            cli,
            baseline=baseline,
            baseline_source=bsource,
            lenient=not args.strict,
            do_format=not args.no_format,
            do_netlist=not args.no_netlist,
            model=args.model or plan.get("model"),
            skill=args.skill or plan.get("skill"),
            label=args.label or plan.get("name"),
            agent=args.agent or plan.get("agent"),
            stop_on_fail=args.stop_on_fail,
            echo=False,
            overwrite=args.overwrite,
        )
        if args.json:
            summary = {k: result[k] for k in ("format", "run", "exit_code", "verify", "diagnose", "steps", "duration_ms", "stopped_early")}
            _print_json(summary)
        else:
            _print_run_summary(result)
        return int(result["exit_code"])
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_compare(args) -> int:
    try:
        cmp = compare.compare_runs(args.run_a, args.run_b)
        md = compare.render_compare_markdown(cmp)
        if args.out:
            out = os.path.abspath(args.out)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(_dumps(cmp) + "\n" if out.lower().endswith(".json") else md)
            if args.json:
                _print_json(cmp)
            else:
                print(f"compare: winner={cmp['verdict']['winner']} score A={cmp['verdict']['score_a']} B={cmp['verdict']['score_b']} -> {out}")
        elif args.json:
            _print_json(cmp)
        else:
            sys.stdout.write(md)
        if args.require_b_better and cmp["verdict"]["winner"] != "B":
            return 1
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_drift(args) -> int:
    try:
        paths: list[str] = list(args.netlist or [])
        for run_dir in args.run or []:
            paths.append(os.path.join(os.path.abspath(run_dir), "netlist.json"))
        if len(paths) < 2:
            raise ValueError("drift needs at least 2 netlists (--netlist f1 --netlist f2 ... or --run dir1 --run dir2 ...)")
        netlists = _load_netlists_from_paths(paths)
        result = netlist.drift(netlists)
        result = {"format": "agentlens-drift-v1", "sources": paths, **result}
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2, sort_keys=True)
        if args.json:
            _print_json(result)
        else:
            print(
                f"drift: runs={result['runs']} pins_total={result['pins_total']} stable={result['stable_count']} unstable={result['unstable_count']}"
            )
            for u in result["unstable"][:20]:
                print(f"  ~ {u['pin']}: values={u['values']} support={u['support']} missing={u['missing']}")
        return 0 if result["unstable_count"] == 0 else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_report(args) -> int:
    try:
        rep = report.build_report(args.run)
        fmt = (args.format or "md").lower()
        if fmt in ("md", "markdown"):
            text = report.render_markdown(rep)
        elif fmt == "html":
            text = report.render_html(rep)
        elif fmt == "json":
            text = report.render_json(rep)
        else:
            raise ValueError(f"unsupported format: {args.format}")
        if args.out:
            out = os.path.abspath(args.out)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            print(f"report: {fmt} -> {out}")
        else:
            sys.stdout.write(text)
        return 0
    except diagnose.IntegrityError as exc:
        _print_json({"ok": False, "code": "INTEGRITY_ERROR", "error": str(exc)})
        return 2
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_mcp(args) -> int:
    try:
        cli = lceda.find_cli(args.cli) if args.cli else args.cli
    except Exception:
        cli = None
    return mcp.serve(cli=cli)


def _cmd_serve(args) -> int:
    try:
        db_path = args.db
        if db_path is None:
            cand = os.path.join(os.path.abspath(args.runs), "agentlens.db")
            db_path = cand if os.path.exists(cand) else None
        return web.serve(args.runs, host=args.host, port=args.port, open_browser=args.open, db_path=db_path)
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _write_json(path: str, obj) -> None:
    out = os.path.abspath(path)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _cmd_docs_compile(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        rep = docs_mod.compile_manuals(args.manuals, root=root)
        if args.out:
            _write_json(args.out, rep)
        if args.json:
            _print_json(rep)
        else:
            s = rep["stats"]
            print(f"docs compile: {rep['status']}  docs={s['docs']} cards={s['cards']} quotes_verified={s['quotes_verified']}/{s['quotes_total']}")
            for d in rep["docs"]:
                print(f"  - {d['id']} [{d['type']}] {d['component']} {d['model'] or ''} cards={len(d['cards'])} sha256={d['sha256'][:16]}…")
            for err in rep.get("errors") or []:
                print(f"  ! {err}")
            if args.out:
                print(f"cards -> {os.path.abspath(args.out)}")
        return 0 if rep["status"] == "PASS" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_handbook(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        project = os.path.abspath(args.project) if args.project else None
        if args.netlist:
            nl = handbook.load_netlist(args.netlist)
            netlist_file = os.path.relpath(os.path.abspath(args.netlist), root).replace(os.sep, "/")
        else:
            if not project:
                raise ValueError("provide --netlist FILE or --project DIR (live EDA probe)")
            cli = lceda.find_cli(args.cli)
            probe = lceda.extract_netlist_probe(cli, project)
            nl = netlist.canonicalize(probe, project=os.path.basename(project))
            netlist_file = "live-probe"
        if not project:
            raise ValueError("--project DIR is required (BOM/component values are parsed from .esch2)")
        bom = handbook.bom_from_project(project)
        if args.manuals:
            cards_doc = docs_mod.compile_manuals(args.manuals, root=root)
            if cards_doc["status"] != "PASS":
                raise ValueError("manuals compile failed: " + "; ".join((cards_doc.get("errors") or [])[:3]))
        elif args.cards:
            cards_doc = docs_mod.load_cards(args.cards)
        else:
            raise ValueError("provide --manuals DIR or --cards FILE")
        project_name = os.path.basename(project.rstrip("\\/")) or "board"
        hb = handbook.build_handbook(
            nl, cards_doc, bom, project_name, title=args.title,
            sources_extra={"project": project_name, "netlist_file": netlist_file},
        )
        manifest = handbook.write_handbook(hb, args.out, command="agentlens handbook")
        if args.json:
            _print_json(
                {
                    "format": hb["format"],
                    "status": hb["status"],
                    "summary": hb["summary"],
                    "evidence_hash": hb["evidence_hash"],
                    "out": os.path.abspath(args.out),
                    "html": os.path.join(os.path.abspath(args.out), "handbook.html"),
                    "manifest": manifest,
                }
            )
        else:
            s = hb["summary"]
            print(f"handbook: {hb['status']}  {project_name}  checks={s['checks_total']} PASS={s['pass']} FAIL={s['fail']} INCONCLUSIVE={s['inconclusive']}")
            print(f"  evidence_hash={hb['evidence_hash']}")
            for c in hb["discrepancies"]:
                print(f"  x [{c['code']}] {c['message']}")
            for c in hb["checks"]:
                if c["status"] == "INCONCLUSIVE":
                    print(f"  ? [{c['code']}] {c['message']}")
            out = os.path.abspath(args.out)
            print(f"  json -> {os.path.join(out, 'handbook.json')}")
            print(f"  html -> {os.path.join(out, 'handbook.html')}")
            print(f"  manifest -> {os.path.join(out, 'manifest.json')}")
        if hb["status"] == "PASS":
            return 0
        return 2 if hb["status"] == "ERROR" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_handbook_verify(args) -> int:
    try:
        res = handbook.verify_handbook_dir(args.dir)
        if args.json:
            _print_json(res)
        else:
            print(f"handbook verify: {res['status']}  checks={len(res.get('checked') or [])}")
            for issue in res.get("issues") or []:
                print(f"  ! {issue}")
        return 0 if res["status"] == "PASS" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_skill_eval(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        rules_doc = evolve.load_skill(args.skill)
        cases = evolve.load_regression(args.regression, root=root)
        res = evolve.evaluate_cases(rules_doc, cases)
        out = {"format": "agentlens-skill-eval-v1", "skill": rules_doc.get("skill"), "version": rules_doc.get("version"), **res}
        if args.json:
            _print_json(out)
        else:
            m = res["metrics"]
            print(
                f"skill eval: {rules_doc.get('skill')} v{rules_doc.get('version')}  coverage={m['covered_total']}/{m['expected_total']} "
                f"false_positives={m['false_positives']} cases_ok={m['cases_ok']}/{m['cases']}"
            )
            for c in res["cases"]:
                if not c["ok"]:
                    print(f"  - {c['id']}: uncovered={c['uncovered']} false_positives={c['false_positive_codes']}")
        return 0 if res["metrics"]["all_ok"] else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_skill_evolve(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        rep = evolve.evolve(
            args.skill,
            args.target_snapshot,
            args.regression,
            cards_path=args.cards,
            apply=args.apply,
            root=root,
        )
        if args.json:
            _print_json(rep)
        else:
            b, a = rep["regression"]["before"], rep["regression"]["after"]
            print(f"skill evolve: {rep['decision']}  {rep['from_version']} -> {rep['to_version']}  target={rep['target']['case']}")
            if rep.get("reason"):
                print(f"  reason: {rep['reason']}")
            for cand in rep["candidates"]:
                if cand.get("rule"):
                    verb = "ADOPT candidate" if rep["decision"] == "ADOPT" else "proposed candidate (not adopted)"
                    print(f"  + {verb} {cand['rule']['id']} <- {cand['code']}  (citation gate: {cand['citation_gate']['reason']})")
                elif cand.get("rejection"):
                    print(f"  - REJECT candidate {cand['code']}: {cand['rejection']}")
            print(
                f"  regression: coverage {b['covered_total']}/{b['expected_total']} -> {a['covered_total']}/{a['expected_total']}  "
                f"false positives {b['false_positives']} -> {a['false_positives']}  no_regression={rep['gates']['regression_gate']['no_regression']}"
            )
            if rep.get("applied"):
                print(f"  evidence -> {rep.get('evidence')}  ledger seq={rep.get('ledger_entry', {}).get('seq')}")
        return 0 if rep["decision"] == "ADOPT" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_skill_verify(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        res = evolve.verify_skill(args.skill, root=root)
        if args.json:
            _print_json(res)
        else:
            print(f"skill verify: {res['status']}  skill={res.get('skill')} v{res.get('version')} rules={res.get('rules')} ledger_entries={res.get('ledger_entries')}")
            for issue in res.get("issues") or []:
                print(f"  ! {issue}")
        return 0 if res["status"] == "PASS" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_skill_snapshot(args) -> int:
    try:
        root = os.path.abspath(args.root or os.getcwd())
        if args.run:
            snap = evolve.snapshot_from_run(args.run, args.case, root=root)
        elif args.handbook:
            snap = evolve.snapshot_from_handbook(args.handbook, args.case, root=root)
        else:
            raise ValueError("provide --run DIR or --handbook DIR")
        out = evolve.write_snapshot(snap, args.out)
        if args.json:
            _print_json({"out": out, "case": snap["case"], "codes": snap["codes"], "snapshot": snap})
        else:
            print(f"skill snapshot: {snap['case']}  codes={snap['codes']}  -> {out}")
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _parse_filters(items: list[str] | None) -> dict:
    out: dict = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--where expects COL=VALUE, got: {item}")
        k, v = item.split("=", 1)
        out[k.strip()] = v
    return out


def _cmd_db_sync(args) -> int:
    try:
        rep = db_mod.sync_db(
            args.db,
            runs=args.runs,
            handbooks=args.handbooks,
            cards=args.cards,
            skills=args.skills,
            root=os.path.abspath(args.root or os.getcwd()),
            embedder=args.embedder,
        )
        if args.json:
            _print_json(rep)
        else:
            t = rep.get("tables") or {}
            print(
                f"db sync: {rep['db']}  cards={len(rep['cards'])} handbooks={len(rep['handbooks'])} "
                f"skills={len(rep['skills'])} runs={len(rep['runs'])}"
            )
            s = rep.get("search") or {}
            if s:
                print(f"  search: docs={s['docs']} by_kind={s['by_kind']} embeddings={s['embeddings']} model={s.get('embed_model')}")
            print("  tables: " + " ".join(f"{k}={v}" for k, v in sorted(t.items())))
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_db_query(args) -> int:
    try:
        rep = db_mod.query_db(args.db, args.table, filters=_parse_filters(args.where), limit=args.limit, offset=args.offset)
        if args.json:
            _print_json(rep)
        else:
            print(f"db query: {rep['table']} rows={rep['count']}")
            for row in rep["rows"]:
                line = json.dumps(row, ensure_ascii=False, sort_keys=True)
                print("  " + (line[:260] + "…" if len(line) > 260 else line))
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_db_verify(args) -> int:
    try:
        res = db_mod.verify_db(args.db, root=os.path.abspath(args.root or os.getcwd()))
        if args.json:
            _print_json(res)
        else:
            print(f"db verify: {res['status']}  checked={len(res.get('checked') or [])} issues={len(res.get('issues') or [])}")
            for issue in res.get("issues") or []:
                print(f"  ! {issue}")
        return 0 if res["status"] == "PASS" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_db_stats(args) -> int:
    try:
        conn = db_mod.connect(args.db)
        db_mod.init_db(conn)
        counts = db_mod.table_counts(conn)
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        conn.close()
        out = {"format": "agentlens-db-stats-v1", "db": os.path.abspath(args.db), "meta": meta, "counts": counts}
        if args.json:
            _print_json(out)
        else:
            print(f"db stats: {out['db']}  format={meta.get('format')} schema={meta.get('schema_version')} embedder={meta.get('embedder')}")
            for k, v in sorted(counts.items()):
                print(f"  {k}: {v}")
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_search_query(args) -> int:
    try:
        res = search_mod.search_db(
            args.db, args.q, kind=args.kind, top_k=args.top_k, mode=args.mode,
            root=os.path.abspath(args.root or os.getcwd()),
        )
        if args.json:
            _print_json(res)
        else:
            b = res["backend"]
            print(f"search: {res['count']} hits  mode={b['mode']} lexical={b['lexical']} vector={b['vector']} model={b.get('embed_model')}")
            for i, h in enumerate(res["hits"], 1):
                cg = h.get("citation_gate") or {}
                gate = "n/a" if cg.get("ok") is None else ("ok" if cg.get("ok") else f"FAIL({cg.get('reason')})")
                loc = ""
                if h.get("doc_path"):
                    loc = f" {h.get('doc_path')}:p.{h.get('page')} {h.get('section') or ''}"
                print(f"  {i}. [{h['kind']}] {h['title']}  score={h['score']} lex={h['lexical_rank']} vec={h['vector_score']} cite={gate}{loc}")
                if h.get("quote"):
                    print(f"       > {str(h['quote']).replace(chr(10), ' ')[:140]}")
        return 0
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def _cmd_search_propose(args) -> int:
    try:
        res = search_mod.propose(
            args.db, args.code, query=args.q, cards_path=args.cards, skill_dir=args.skill,
            regression_manifest=args.regression, root=os.path.abspath(args.root or os.getcwd()), top_k=args.top_k,
        )
        if args.json:
            _print_json(res)
        else:
            print(f"search propose: {res['verdict']}  code={res['code']} query={res['query']}")
            for p in res["proposals"]:
                r = p["recall"]
                cg = p["citation_gate"]
                rg = p["regression_gate"]
                print(
                    f"  - recall [{r['id']}] {r['title']} score={r['score']} -> rule {p['rule']['id']}  "
                    f"citation={cg['ok']} ({cg['reason']})  regression={rg.get('ok')} ({rg.get('reason')})  verdict={p['verdict']}"
                )
        return 0 if res["verdict"] == "ADOPT_CANDIDATE" else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agentlens",
        description="AgentLens: observe -> verify -> diagnose -> iterate for AI-generated hardware projects.",
    )
    p.add_argument("--version", action="version", version=f"agentlens {__version__}")
    sub = p.add_subparsers(dest="cmd")

    d = sub.add_parser("doctor", help="check lceda-pro CLI availability")
    d.add_argument("--cli", default=None)
    d.set_defaults(func=_cmd_doctor)

    s = sub.add_parser("snapshot", help="hash every file in a project directory")
    s.add_argument("--project", required=True)
    s.add_argument("--out", default=None)
    s.set_defaults(func=_cmd_snapshot)

    v = sub.add_parser("verify", help="run deterministic verifiers (format validate + netlist + baseline diff)")
    v.add_argument("--project", required=True)
    v.add_argument("--baseline-netlist", default=None)
    v.add_argument("--baseline-project", default=None)
    v.add_argument("--cli", default=None)
    v.add_argument("--strict", action="store_true", help="format validate without --lenient")
    v.add_argument("--no-format", action="store_true")
    v.add_argument("--no-netlist", action="store_true")
    v.add_argument("--save-netlist", default=None)
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=_cmd_verify)

    dg = sub.add_parser("diagnose", help="read a recorded run and diagnose process anti-patterns / failures")
    dg.add_argument("--run", required=True)
    dg.add_argument("--no-integrity", action="store_true", help="skip artifact hash / project snapshot integrity checks")
    dg.add_argument("--json", action="store_true")
    dg.set_defaults(func=_cmd_diagnose)

    r = sub.add_parser("record", help="wrap a command, snapshot project before/after, verify, diagnose")
    r.add_argument("--run", required=True)
    r.add_argument("--project", required=True)
    r.add_argument("--baseline-netlist", default=None)
    r.add_argument("--baseline-project", default=None)
    r.add_argument("--cli", default=None)
    r.add_argument("--model", default=None)
    r.add_argument("--skill", default=None)
    r.add_argument("--agent", default=None)
    r.add_argument("--label", default=None)
    r.add_argument("--strict", action="store_true")
    r.add_argument("--no-format", action="store_true")
    r.add_argument("--no-netlist", action="store_true")
    r.add_argument("--overwrite", action="store_true")
    r.add_argument("--json", action="store_true")
    r.add_argument("command", nargs=argparse.REMAINDER)
    r.set_defaults(func=_cmd_record)

    rn = sub.add_parser("run", help="multi-step harness: execute a plan of agent steps, verifying after each step")
    rn.add_argument("--run", required=True)
    rn.add_argument("--project", required=True)
    rn.add_argument("--plan", required=True, help="JSON plan: {name, agent, steps:[{id, cmd:[...]}]}")
    rn.add_argument("--baseline-netlist", default=None)
    rn.add_argument("--baseline-project", default=None)
    rn.add_argument("--cli", default=None)
    rn.add_argument("--model", default=None)
    rn.add_argument("--skill", default=None)
    rn.add_argument("--agent", default=None)
    rn.add_argument("--label", default=None)
    rn.add_argument("--strict", action="store_true")
    rn.add_argument("--no-format", action="store_true")
    rn.add_argument("--no-netlist", action="store_true")
    rn.add_argument("--stop-on-fail", action="store_true", help="stop after first step whose process or verify fails")
    rn.add_argument("--overwrite", action="store_true")
    rn.add_argument("--json", action="store_true")
    rn.set_defaults(func=_cmd_run)

    cp = sub.add_parser("compare", help="A/B compare two recorded runs (metrics, verdict, next-step suggestions)")
    cp.add_argument("run_a")
    cp.add_argument("run_b")
    cp.add_argument("--out", default=None, help="write markdown (or JSON if *.json)")
    cp.add_argument("--json", action="store_true")
    cp.add_argument("--require-b-better", action="store_true", help="exit 1 unless B wins")
    cp.set_defaults(func=_cmd_compare)

    dr = sub.add_parser("drift", help="N-way netlist drift: pins that get different nets across netlists")
    dr.add_argument("--netlist", action="append", default=None)
    dr.add_argument("--run", action="append", default=None, help="run directory containing netlist.json")
    dr.add_argument("--out", default=None)
    dr.add_argument("--json", action="store_true")
    dr.set_defaults(func=_cmd_drift)

    rp = sub.add_parser("report", help="render a deterministic report (md/html/json) for a recorded run")
    rp.add_argument("--run", required=True)
    rp.add_argument("--format", default="md", choices=["md", "markdown", "html", "json"])
    rp.add_argument("--out", default=None)
    rp.set_defaults(func=_cmd_report)

    mc = sub.add_parser("mcp", help="run an MCP stdio server exposing AgentLens tools to AI agents")
    mc.add_argument("--cli", default=None)
    mc.set_defaults(func=_cmd_mcp)

    sv = sub.add_parser("ui", aliases=["serve"], help="start the local read-only web dashboard for recorded runs")
    sv.add_argument("--runs", default="runs", help="directory containing recorded run folders (default: runs)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--open", action="store_true", help="open the dashboard in the default browser")
    sv.add_argument("--db", default=None, help="optional SQLite DB path (default: runs/agentlens.db if present) for /api/db/* endpoints")
    sv.set_defaults(func=_cmd_serve)

    dc = sub.add_parser("docs", help="doc compiler: structured manual summaries -> citable knowledge cards")
    dsub = dc.add_subparsers(dest="docs_cmd")
    dcc = dsub.add_parser("compile", help="compile manuals/*.md into knowledge cards (verbatim quote verification)")
    dcc.add_argument("--manuals", required=True)
    dcc.add_argument("--root", default=None)
    dcc.add_argument("--out", default=None)
    dcc.add_argument("--json", action="store_true")
    dcc.set_defaults(func=_cmd_docs_compile)

    hb = sub.add_parser("handbook", help="manual-grounded Board Handbook (JSON + offline interactive HTML + manifest)")
    hb.add_argument("--project", default=None, help="project dir (BOM/values parsed from .esch2; live netlist probe when --netlist omitted)")
    hb.add_argument("--netlist", default=None, help="saved canonical netlist.json (offline; skips EDA probe)")
    hb.add_argument("--manuals", default=None, help="manuals dir (compiled on the fly)")
    hb.add_argument("--cards", default=None, help="precompiled cards.json")
    hb.add_argument("--out", required=True, help="output directory (handbook.json / handbook.html / manifest.json)")
    hb.add_argument("--title", default=None)
    hb.add_argument("--cli", default=None)
    hb.add_argument("--root", default=None)
    hb.add_argument("--json", action="store_true")
    hb.set_defaults(func=_cmd_handbook)

    hbv = sub.add_parser("handbook-verify", help="verify handbook artifacts against manifest + per-check evidence hashes")
    hbv.add_argument("--dir", required=True)
    hbv.add_argument("--json", action="store_true")
    hbv.set_defaults(func=_cmd_handbook_verify)

    sk = sub.add_parser("skill", help="skill self-evolution: eval / evolve / verify / snapshot")
    ssub = sk.add_subparsers(dest="skill_cmd")
    ske = ssub.add_parser("eval", help="evaluate a skill's rules against the regression set")
    ske.add_argument("--skill", required=True)
    ske.add_argument("--regression", required=True)
    ske.add_argument("--root", default=None)
    ske.add_argument("--json", action="store_true")
    ske.set_defaults(func=_cmd_skill_eval)

    skv = ssub.add_parser("evolve", help="propose rules from failure evidence, gate with citation + regression, record ledger")
    skv.add_argument("--skill", required=True)
    skv.add_argument("--target-snapshot", required=True, help="evidence snapshot JSON of the failing case")
    skv.add_argument("--regression", required=True, help="regression manifest JSON")
    skv.add_argument("--cards", default=None, help="compiled knowledge cards JSON (manual grounding)")
    skv.add_argument("--root", default=None)
    skv.add_argument("--apply", action="store_true", help="write rules/SKILL.md/CHANGELOG/evidence/ledger")
    skv.add_argument("--json", action="store_true")
    skv.set_defaults(func=_cmd_skill_evolve)

    skf = ssub.add_parser("verify", help="verify skill ledger hash chain, artifacts and rule citations")
    skf.add_argument("--skill", required=True)
    skf.add_argument("--root", default=None)
    skf.add_argument("--json", action="store_true")
    skf.set_defaults(func=_cmd_skill_verify)

    sks = ssub.add_parser("snapshot", help="turn a recorded run or handbook output into an evidence snapshot")
    sks.add_argument("--run", default=None)
    sks.add_argument("--handbook", default=None)
    sks.add_argument("--case", required=True)
    sks.add_argument("--out", required=True)
    sks.add_argument("--root", default=None)
    sks.add_argument("--json", action="store_true")
    sks.set_defaults(func=_cmd_skill_snapshot)

    dbb = sub.add_parser("db", help="SQLite index/query layer (stdlib sqlite3): sync / query / verify / stats / search")
    dbsub = dbb.add_subparsers(dest="db_cmd")
    dbs = dbsub.add_parser("sync", help="rebuild the SQLite index from runs/handbooks/cards/skills (files remain source of truth)")
    dbs.add_argument("--db", default="runs/agentlens.db")
    dbs.add_argument("--runs", action="append", default=None, help="runs dir (recursively finds trace.jsonl dirs); repeatable")
    dbs.add_argument("--handbooks", action="append", default=None, help="handbook dir or parent dir; repeatable")
    dbs.add_argument("--cards", action="append", default=None, help="cards.json file or dir containing it; repeatable")
    dbs.add_argument("--skills", action="append", default=None, help="skill dir (rules.json) or parent; repeatable")
    dbs.add_argument("--root", default=None)
    dbs.add_argument("--embedder", default="hashed", choices=["hashed", "none"], help="hashed = deterministic offline n-gram vectors + FTS5; none = FTS5 only")
    dbs.add_argument("--json", action="store_true")
    dbs.set_defaults(func=_cmd_db_sync)

    dbq = dbsub.add_parser("query", help="query a table (whitelisted tables/columns)")
    dbq.add_argument("--db", required=True)
    dbq.add_argument("--table", required=True)
    dbq.add_argument("--where", action="append", default=None, help="COL=VALUE filter; repeatable")
    dbq.add_argument("--limit", type=int, default=50)
    dbq.add_argument("--offset", type=int, default=0)
    dbq.add_argument("--json", action="store_true")
    dbq.set_defaults(func=_cmd_db_query)

    dbv = dbsub.add_parser("verify", help="verify artifacts sha256, card quote hashes, check evidence hashes, skill ledger chain, FTS/embedding sync")
    dbv.add_argument("--db", required=True)
    dbv.add_argument("--root", default=None)
    dbv.add_argument("--json", action="store_true")
    dbv.set_defaults(func=_cmd_db_verify)

    dbst = dbsub.add_parser("stats", help="show schema/meta and table row counts")
    dbst.add_argument("--db", default="runs/agentlens.db")
    dbst.add_argument("--json", action="store_true")
    dbst.set_defaults(func=_cmd_db_stats)

    dbse = dbsub.add_parser("search", help="semantic/lexical search over cards, handbook checks, rules, failures (citations re-verified)")
    dbse.add_argument("--db", default="runs/agentlens.db")
    dbse.add_argument("--q", required=True)
    dbse.add_argument("--kind", default=None, help="card|handbook_check|skill_rule|run|failure|anti_pattern")
    dbse.add_argument("--mode", default="hybrid", choices=["hybrid", "fts", "vector"])
    dbse.add_argument("--top-k", type=int, default=5)
    dbse.add_argument("--root", default=None)
    dbse.add_argument("--json", action="store_true")
    dbse.set_defaults(func=_cmd_search_query)

    se = sub.add_parser("search", help="semantic retrieval over the SQLite index: query / propose (gated rule proposals)")
    sesub = se.add_subparsers(dest="search_cmd")
    seq = sesub.add_parser("query", help="hybrid FTS5 + deterministic vector search; every manual hit re-verified by the citation gate")
    seq.add_argument("--db", default="runs/agentlens.db")
    seq.add_argument("--q", required=True)
    seq.add_argument("--kind", default=None)
    seq.add_argument("--mode", default="hybrid", choices=["hybrid", "fts", "vector"])
    seq.add_argument("--top-k", type=int, default=5)
    seq.add_argument("--root", default=None)
    seq.add_argument("--json", action="store_true")
    seq.set_defaults(func=_cmd_search_query)

    sep = sesub.add_parser("propose", help="recall cards for a failure code and gate the candidate rule (citation + regression)")
    sep.add_argument("--db", default="runs/agentlens.db")
    sep.add_argument("--code", required=True)
    sep.add_argument("--q", default=None, help="semantic recall query (default: humanized code)")
    sep.add_argument("--cards", default=None, help="cards.json for building the candidate rule")
    sep.add_argument("--skill", default=None, help="skill dir for the regression gate")
    sep.add_argument("--regression", default=None, help="regression manifest for the regression gate")
    sep.add_argument("--top-k", type=int, default=3)
    sep.add_argument("--root", default=None)
    sep.add_argument("--json", action="store_true")
    sep.set_defaults(func=_cmd_search_propose)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        return 130
