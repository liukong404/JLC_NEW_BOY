---
name: agentlens
description: Use AgentLens to observe, verify, diagnose and iterate on EasyEDA Pro (嘉立创EDA专业版) hardware design runs driven by AI agents through the lceda-pro CLI. Trigger when an agent creates or edits an .eprj3 project, claims "DRC 0 / wired correctly / done", needs to prove a netlist did not drift, wants first-bad-step attribution from a recorded run, or wants an A/B comparison between two agent strategies.
---

# AgentLens Skill — verify before you claim

AgentLens is the observability / verification layer for AI agents working on EasyEDA Pro
projects. It wraps agent commands, rebuilds the netlist via `lceda-pro open + invoke`, compares
against a baseline, diagnoses process anti-patterns, and compares runs (A/B).

Zero-dependency Python 3.10+. Install (optional): `pip install -e .` from the repo root.
Run from the repo root as `python -m agentlens ...` (or `agentlens` after install, or
`node bin/agentlens.js ...`).

## Non-negotiable rules for agents

1. **Never claim "done / wired correctly / DRC 0" without evidence.** Run verify first; stdout
   claims are checked against verifier evidence (`CLAIM_WITHOUT_EVIDENCE`).
2. **After changing any schematic source, run verify with a baseline netlist**:
   `agentlens verify --project <dir> --baseline-netlist <baseline.json> --json`
   (missing baseline on a source change is flagged as `UNVERIFIED_CHANGE`).
3. **Wrap multi-step work with `agentlens run --plan`** or `agentlens record -- <cmd>` so every
   step gets snapshots + verification and the first bad step can be attributed.
4. **On FAIL: roll back to the first-bad-step, fix, re-verify.** Do not stack more edits on a
   failed state; repeated identical failures are flagged as `REPEATED_FAILURE`.
5. **Exit codes**: `0` clean / `1` issue detected / `2` input or runtime error. Do not ignore `2`.

## Typical loop

```bash
# 0) check the EDA bridge
python -m agentlens doctor

# 1) create a baseline from a known-good project (strict format validate)
python -m agentlens verify --project <project> --strict --save-netlist baseline.json

# 2) record one agent command (cwd unchanged; env AGENTLENS_PROJECT / AGENTLENS_RUN / AGENTLENS_STEP)
python -m agentlens record --run runs/my-run --project <project> \
  --baseline-netlist baseline.json --model <model> --skill <skill> -- <agent command...>

# or 2b) run a multi-step plan (steps[].cmd supports {project}, {run}, {python} placeholders)
python -m agentlens run --run runs/my-run --project <project> --plan plan.json \
  --baseline-netlist baseline.json

# 3) inspect the verdict; diagnose is also available standalone (checks artifact hashes + project snapshot)
python -m agentlens diagnose --run runs/my-run
python -m agentlens report --run runs/my-run --format md --out runs/my-run/report.md

# 4) compare two strategies (A/B) and get next-step suggestions
python -m agentlens compare runs/A runs/B --out runs/compare.md

# 5) multi-run netlist stability
python -m agentlens drift --netlist a.json --netlist b.json --netlist c.json
```

## MCP tools (for hosts that support MCP)

`python -m agentlens mcp` starts a stdio MCP server exposing:
`agentlens_doctor`, `agentlens_snapshot`, `agentlens_verify`, `agentlens_diagnose`,
`agentlens_compare`, `agentlens_report`, `agentlens_drift`.

Use MCP when you can call tools natively: before finishing a task call
`agentlens_verify` (with `baseline_netlist`) and, if a run was recorded, `agentlens_diagnose`.
Treat `exit_code != 0` or `isError: true` as blocking.

## What each diagnosis field means

- `first_bad_step` / `recovered` / `recovery_step`: first step whose verify failed and whether a
  later clean verify recovered it.
- `failures[].id`: `FORMAT_INVALID`, `NETLIST_EXTRACT_ERROR`, `NETLIST_DRIFT`, `DRC_VIOLATIONS`.
- `anti_patterns[].code`: `NO_VERIFY`, `NO_SNAPSHOT`, `NO_FORMAT_VALIDATE`, `NO_NETLIST_CHECK`,
  `UNVERIFIED_CHANGE`, `REPEATED_FAILURE`, `PROCESS_NONZERO`, `CLAIM_WITHOUT_EVIDENCE`.
- `suggestions`: evidence-based next actions; follow them before editing again.

## Boundaries

AgentLens verifies format, netlist connectivity, baseline drift, and process evidence. It does
**not** judge electrical correctness, generate boards, or call LLMs. LLM explanations are an
optional layer on top of the deterministic output.
