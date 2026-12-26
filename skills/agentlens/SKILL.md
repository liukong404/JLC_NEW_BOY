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

<!-- agentlens:rules:begin -->
## Rules (evolved; generated from rules.json v0.3.0)

| Rule | Triggers on | Action | Source |
|---|---|---|---|
| `R-VERIFY-FIRST` | `NO_VERIFY` | 交付前必须运行 `agentlens verify`（format validate + 网表重建）；没有验证证据不得声称完成。 | skill clause: Non-negotiable rules #1 |
| `R-CLAIM-EVIDENCE` | `CLAIM_WITHOUT_EVIDENCE` | stdout 声称 DRC 0 / 通过但验证结果缺少对应证据时：先跑对应验证，声明必须与验证证据一致，不得虚报。 | skill clause: Non-negotiable rules #1 |
| `R-BASELINE-GATE` | `UNVERIFIED_CHANGE` | 工程源文件有改动时必须带 `--baseline-netlist`（或 `--baseline-project`）做基线网表对比，确认没有改坏网表。 | skill clause: Non-negotiable rules #2 |
| `R-NETLIST-DRIFT` | `NETLIST_DRIFT` | 发现 NETLIST_DRIFT 时：不要继续叠改；先回滚到 first-bad-step 之前的状态，核对 changed pins 是否有意修改，再带 --baseline-netlist 重新 verify。 | skill clause: Non-negotiable rules #4 |
| `R-I2C-PULLUP-MISSING` | `I2C_PULLUP_MISSING` | 核对项 `I2C_PULLUP_MISSING` 触发时：I2C_SDA / I2C_SCL 必须通过 4.7kΩ 上拉电阻接到 3.3V（U1 的 VDD 域）。 | manual `mcu-i2c-pullup` mcu-datasheet p.3 §7.2 |
| `R-LDO-ENABLE-FLOATING` | `LDO_ENABLE_FLOATING` | 核对项 `LDO_ENABLE_FLOATING` 触发时：U2.EN 不得悬空；常开应用应将 EN 接到 VIN（5V）。 | manual `ldo-enable` ldo-datasheet p.2 §4 |
| `R-LDO-OUTPUT-CAP-MISSING` | `LDO_OUTPUT_CAP_MISSING` | 核对项 `LDO_OUTPUT_CAP_MISSING` 触发时：U2.VOUT（3V3 网络）对 GND 必须存在 ≥1µF 的输出电容。 | manual `ldo-output-cap` ldo-datasheet p.2 §5 |
| `R-MCU-DECOUPLING-MISSING` | `MCU_DECOUPLING_MISSING` | 核对项 `MCU_DECOUPLING_MISSING` 触发时：U1.VDD（3V3 网络）与 GND 之间必须存在 100nF 去耦电容，否则去耦不合格。 | manual `mcu-decouple` mcu-datasheet p.2 §4.1 |
| `R-MCU-IO-OVER-VOLTAGE` | `MCU_IO_OVER_VOLTAGE` | 核对项 `MCU_IO_OVER_VOLTAGE` 触发时：U1 的 IO 引脚不得直连 5V 网络；5V 信号必须经过电平转换后再接 GPIO。 | manual `mcu-io-voltage` mcu-datasheet p.2 §5.1 |

Each rule has a detailed page under `rules/<RULE_ID>.md` (citation quote, evidence hash, provenance).
Rules are added only after passing the citation gate and the regression gate; see `ledger.jsonl` and `evidence/`.

<!-- agentlens:rules:end -->
