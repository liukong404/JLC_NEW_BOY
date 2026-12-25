# AgentLens

> **AI 硬件设计的可观测性与迭代闭环 —— 给 AI Agent 画板过程装上“黑匣子 + 裁判 + 归因 + 迭代教练”：观测 → 验证 → 归因 → 迭代**

`#嘉立创EDA AI生态热身赛` · **工具生态赛道（CLI / MCP / Agent Skill / CI / 本地控制台）** · 确定性内核、零第三方依赖、不依赖 LLM 或 API key

- 仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 目标验收表：[docs/ACCEPTANCE.md](./docs/ACCEPTANCE.md) ｜ Trace 规范：[docs/TRACE_SCHEMA.md](./docs/TRACE_SCHEMA.md) ｜ 演示材料（PPT + 口播稿）：[docs/slides/](./docs/slides/README.md) ｜ 演示脚本：[docs/DEMO_SCRIPT.md](./docs/DEMO_SCRIPT.md)

---

## 1. 为什么是 AgentLens

GPT-Astra / Gemini / Claude 等强模型已经能通过 `lceda-pro` CLI 画板，**“生成”不再稀缺**；真正稀缺的是：

- **验证**：它说的“DRC 0 / 接对了 / 已完成”真的对吗？
- **过程可信**：它有没有跳过检查、静默改网表、失败后继续叠改、把没跑过的验证写进汇报？
- **迭代优化**：上一版为什么失败？改了什么有效？怎么证明改完变好了？
- **可复现**：评委/同事拿到一条 run，能不能远离模型、用确定性证据复核？

**AgentLens 不是另一个生成器**，而是任意 AI Agent（含自研 harness、Claude Code / Codex / Gemini CLI / OpenCode 等）在嘉立创EDA专业版上工作时的**可观测性 / 验证层**：包裹命令 → 快照 + 哈希 → 用 `lceda-pro` 真实验证 `.eprj3` → 定位 first-bad-step 与过程反模式 → A/B 对比与下一步建议。

## 2. 它怎么工作

```text
Agent（任意模型 / 任意 harness）
   │  lceda-pro CLI / invoke / 文件改动
   ▼
[1 Observe 观测]   agentlens record / run
   trace.jsonl：每步命令、耗时、stdout/stderr、工程前后 sha256 快照、verify 证据哈希
   ▼
[2 Verify 验证]    agentlens verify
   format validate（默认 lenient / 可 --strict）
   网表重建：lceda-pro open + invoke（几何并查集，含未连接引脚）
   baseline netlist diff（重命名网络不算 drift）
   → PASS / FAIL / INCONCLUSIVE / ERROR + 证据
   ▼
[3 Diagnose 归因]  agentlens diagnose
   first-bad-step / recovered / recovery_step
   过程反模式：NO_VERIFY、UNVERIFIED_CHANGE、REPEATED_FAILURE、PROCESS_NONZERO、
               CLAIM_WITHOUT_EVIDENCE（stdout 声称 DRC 0/通过但无证据）…
   失败分类：FORMAT_INVALID / NETLIST_EXTRACT_ERROR / NETLIST_DRIFT / DRC_VIOLATIONS
   证据完整性：verify.json / netlist.json 哈希、run 后工程快照哈希（不符 → exit 2）
   ▼
[4 Iterate 迭代]   agentlens compare / drift / report
   指标：first-pass、verify 通过率、drift pins、失败分类、反模式、耗时
   A/B：同工程/同基线两策略对比 → winner、score、差异原因、下一步建议
   报告：确定性 Markdown / HTML / JSON
```

核心卖点不是日志，而是**步骤级归因 + 证据化迭代**：哪个 step、哪条 pin、从什么网变成什么网、下一步改什么、改完是否真的变好。

## 3. 安装与准备

**前置**：Python 3.10+（仅标准库，无 `pip install` 依赖）；本机安装并能够运行嘉立创EDA专业版 CLI `lceda-pro`（`lceda-pro doctor` 返回 `connected:true`；若未在 PATH，可用环境变量 `LCEDA_CLI` 或 `--cli` 指定）。

```powershell
git clone https://github.com/liukong404/JLC_NEW_BOY.git
cd JLC_NEW_BOY

# 可选：安装 agentlens 命令（不安装也可用 python -m agentlens）
python -m pip install -e .

# 自检 EDA 桥
python -m agentlens doctor
# 可选：Node 宿主用薄启动器（核心仍是 Python；AgentLens 不要求 Node）
node bin\agentlens.js --version

# 单元测试（EDA 用例默认 skip，CI 无依赖）
python -m unittest discover -s tests -v
```

> 说明：`lceda-pro open/invoke/format validate` 是真实调用，不使用任何预设结果。EDA 集成测试默认跳过；本机可开启：
> `$env:AGENTLENS_EDA_TESTS='1'; python -m unittest discover -s tests -p "test_eda_integration.py" -v`。

## 4. 快速开始

```powershell
# 基线（好工程，严格 format validate）
python -m agentlens verify --project fixtures\mini_board --strict --save-netlist baseline.json

# 包裹一次 Agent 命令（命令 cwd 不变；env 提供 AGENTLENS_PROJECT / AGENTLENS_RUN / AGENTLENS_STEP）
python -m agentlens record --run runs\my-run --project fixtures\mini_board `
  --baseline-netlist baseline.json --model mock --skill none --agent read-only `
  -- python examples\mock_agents.py inspect --project "{project}"

# 多步 harness（plan.json 支持 {project} / {run} / {python} 占位符）
python -m agentlens run --run runs\iter --project fixtures\mini_board `
  --plan examples\plans\iterate_recovery.json --baseline-netlist baseline.json

python -m agentlens diagnose --run runs\my-run
python -m agentlens report --run runs\my-run --format html --out runs\my-run\report.html
python -m agentlens compare runs\A runs\B --out runs\compare.md
python -m agentlens drift --netlist a.json --netlist b.json --netlist c.json

# 本地可观测性控制台（零前端依赖；只读 runs/，3 秒自动刷新）
python -m agentlens ui --runs runs      # → http://127.0.0.1:8765/
```

退出码统一为：`0` 干净 / `1` 检出问题或漂移 / `2` 输入或运行错误（缺失工程、坏 baseline、坏 trace、缺产物、哈希不符、EDA 桥不可用）。

## 5. 测试案例（可运行；命令 / 预期 / 实际）

> 实测日期 2026-12-25；本机 Windows 11 + 嘉立创EDA专业版 `4.1.140.8cc86230`。
> 一键运行全部：`python examples\run_tc.py --with-ref4`（TC1–TC4 约 1–2 分钟；TC5 为本地参考板可选）。
> 本仓库**不提交上游参考板**；`fixtures/mini_board` 由 `tools/build_fixtures.py` 确定性生成，全部自有。

| 编号 | 场景 | 命令 | 预期 | 实际结果（2026-12-25） |
|---|---|---|---|---|
| **TC1** | 好 run（只读分析，带基线） | `python examples\run_tc.py --only tc1` | verify PASS、0 反模式、exit 0、可出 md/html 报告 | **通过**：`verify=PASS`、`diagnose=CLEAN`、`exit 0`；`report.md` 2345 B / `report.html` 3600 B；fixture 严格 `format validate` 0 error / 0 warning |
| **TC2** | 坏 run（静默改网表 + 虚假声明 + 无证据） | `python examples\run_tc.py --only tc2` | 报 `NETLIST_DRIFT` 定位 pin、`CLAIM_WITHOUT_EVIDENCE`、exit 1；`drift` 找不稳定 pin | **通过**：`NETLIST_DRIFT` 定位 `R1.2 / R2.1`（MID→VCC）；`CLAIM_WITHOUT_EVIDENCE`（stdout: “DRC 0 errors, all checks passed. Done!”）；`drift` 报 2 个不稳定 pin、exit 1 |
| **TC3** | A/B 迭代 + 多步恢复 | `python examples\run_tc.py --only tc3` | A 失败 / B 通过；`compare` 判 B 胜并给下一步；多步 run 定位 first-bad-step 并恢复 | **通过**：A `exit 1` / B `exit 0`；`compare` winner **B**（score 21→100，drift Δ=-2，next-step 含“加 baseline netlist 门禁”）；`iter`: 4 步 `inspect(PASS)→naive_fix(FAIL)→restore(PASS)→careful_fix(PASS)`，`first-bad-step=naive_fix`、`recovered at restore`、`exit 0` |
| **TC4** | 异常输入与证据篡改 | `python examples\run_tc.py --only tc4` | 缺工程/坏 baseline/缺 trace/缺产物/篡改/工程被改 → exit 2 + 明确原因；坏源文件不静默通过 | **通过**：缺工程、坏 baseline、缺 trace → `exit 2`；篡改 `verify.json` → `INTEGRITY_ERROR`；删除 `netlist.json` → `exit 2`；run 后改工程 → 快照哈希不符 `exit 2`；坏 `.esch2` → `format_validate FAIL`（exit 1，不静默通过） |
| **TC5** | 真实大板（本地基准，不分发上游文件） | `python examples\run_tc.py --only tc5`（需本地 `fixtures/_work/ref4` + `ref4_netlist.json`） | 网表 294 器件 / 717 引脚 / 98 网；EDA 侧探针 ≤15s；diagnose CLEAN | **通过**：`294 components / 717 pins / 98 nets (24 unnamed)`；EDA 进程内探针 **4.3s**；端到端 verify **24.1s**（含 `format validate` 与 headless 会话启动）；`diagnose=CLEAN`、`exit 0` |

实测原始证据已归档到 [`docs/evidence/`](./docs/evidence)：

- `tc_summary_2026-12-25.json`：30/30 项检查通过（含每条实际值）
- `tc5_ref4_evidence_2026-12-25.json`：TC5 网表统计、耗时、产物哈希
- `tc1_report_2026-12-25.md`、`tc3_compare_2026-12-25.md`、`tc3_iter_report_2026-12-25.html`：真实报告样例

> 单测：`python -m unittest discover -s tests -v` → **43 tests，42 通过 + 1 EDA 集成 skip**（无 EDA 环境也能全绿）；本机开启 `AGENTLENS_EDA_TESTS=1` 后 EDA 集成测试 1/1 通过。
> 想手动复现 TC1 的单步命令见 `docs/ACCEPTANCE.md` §C。

## 5.5 前端控制台（让用户“看得见”）

`python -m agentlens ui --runs runs` 启动本地只读看板（默认 <http://127.0.0.1:8765/>，`--host/--port/--open` 可调；可用 `agentlens serve` 别名）：

- **侧栏**：自动发现 `runs/` 下所有含 `trace.jsonl` 的 run；搜索、过滤（全部 / 通过 / 有问题 / 校验失败）；证据被篡改或工程被改的 run 显示 `INTEGRITY` 标记。
- **Hero**：verify / diagnose / 证据校验 / first-bad-step / score + 一句话结论（确定性规则生成，非 LLM）+ KPI（first-pass、通过率、drift pins、步骤、反模式、stdout 声明、改动源文件、耗时）。
- **6 个视图**：概览（四步闭环 + 失败/反模式/建议）· Trace 时间线（每步命令、耗时、改动、声明、stdout 预览；first-bad-step 红框、恢复绿框）· 网表 Diff（统计 + changed pins 旧网→新网）· 归因 · 证据（产物哈希与 trace 记录逐项比对）· A/B 对比（选 A/B、score 条、差异原因、指标表、next steps、compare.md）。
- **零前端依赖**：原生 HTML + CSS + JS，随 CLI 分发，不引入 Node 构建链/CDN；只读 `runs/`，不重新跑 EDA；静态报告仍可 `report --format md|html|json` 导出。
- 截图与演示 PPT：[docs/slides/README.md](./docs/slides/README.md)（`AgentLens-演示文稿.pptx`、14 页预览、口播稿与剪辑建议）。

![AgentLens UI · TC2 坏 run 概览](docs/slides/assets/ui-tc2-overview.png)

## 6. 命令参考

| 命令 | 作用 |
|---|---|
| `doctor` | 检查 `lceda-pro` CLI 桥（connected / versionMatch） |
| `snapshot --project P [--out f]` | 工程目录逐文件 sha256 快照 |
| `verify --project P [--baseline-netlist f \| --baseline-project P0] [--strict] [--no-format] [--no-netlist] [--save-netlist f] [--json]` | 确定性验证套件：format validate + 网表重建 + 基线 diff |
| `record --run D --project P [--baseline-*] [--model --skill --agent --label] -- <cmd...>` | 包裹任意命令并记录 trace / 快照 / stdout/stderr / verify / diagnose |
| `run --run D --project P --plan plan.json [--baseline-*] [--stop-on-fail] [--overwrite]` | 多步 harness：按 plan 逐步执行并在每步后验证；定位 first-bad-step |
| `diagnose --run D [--no-integrity] [--json]` | 归因：first-bad-step、反模式、失败分类、建议、证据完整性 |
| `compare A B [--out f] [--json] [--require-b-better]` | A/B 指标对比、胜负与差异原因、下一步建议 |
| `drift --netlist f... / --run D... [--out f] [--json]` | N 次网表稳定性（不稳定 pin、support、missing） |
| `report --run D [--format md\|html\|json] [--out f]` | 确定性报告（含证据哈希与复现命令） |
| `mcp [--cli PATH]` | MCP stdio server（见下） |
| `ui / serve [--runs DIR] [--host 127.0.0.1] [--port 8765] [--open]` | 本地只读可观测性控制台（前端） |

`plan.json` 示例（`steps[].cmd` 为参数数组，也支持字符串 shell 命令）：

```json
{
  "name": "iterate-recovery",
  "agent": "mock-agent-v2",
  "skill": "netlist-gate",
  "steps": [
    {"id": "inspect", "cmd": ["{python}", "examples/mock_agents.py", "inspect", "--project", "{project}"]},
    {"id": "naive_fix", "cmd": ["{python}", "examples/mock_agents.py", "naive_fix", "--project", "{project}"]},
    {"id": "restore", "cmd": ["{python}", "examples/mock_agents.py", "restore", "--project", "{project}", "--pristine", "fixtures/mini_board"]},
    {"id": "careful_fix", "cmd": ["{python}", "examples/mock_agents.py", "careful_fix", "--project", "{project}"]}
  ]
}
```

## 7. 生态接入：MCP / Agent Skill / CI

- **MCP**：`python -m agentlens mcp` 启动 stdio MCP server，向任意支持 MCP 的 Agent 宿主暴露
  `agentlens_doctor`、`agentlens_snapshot`、`agentlens_verify`、`agentlens_diagnose`、`agentlens_compare`、
  `agentlens_report`、`agentlens_drift` 工具。Agent 在声明完成前应先调用 `agentlens_verify`（带 `baseline_netlist`）与 `agentlens_diagnose`。
- **Agent Skill**：[`skills/agentlens/SKILL.md`](./skills/agentlens/SKILL.md)，告诉 Agent “先验证再声明”、失败回滚、字段含义与边界。
- **Node 薄启动器**：`bin/agentlens.js` + `package.json`（`node bin/agentlens.js ...` 或 `npm link` 后 `agentlens ...`）；Node Agent 宿主也可直接走 MCP。核心是 Python 标准库：零依赖、离线可复现，JS 仅用于 `lceda-pro invoke` 内部脚本。
- **CI**：`.github/workflows/ci.yml` 在 Ubuntu/Windows × Python 3.10/3.12 跑单测与烟雾测试；EDA 相关测试自动 skip（本地用 `AGENTLENS_EDA_TESTS=1` 开启）。
- **演示材料**：[`docs/slides/AgentLens-演示文稿.pptx`](./docs/slides/AgentLens-演示文稿.pptx)（14 页 16:9，含备注）+ [`docs/slides/talk-track.md`](./docs/slides/talk-track.md)（逐页口播稿、控制台录屏路线、剪辑建议）+ `preview/` 预览图。

## 8. 设计要点与可信证据

- **零依赖**：Python 3.10+ 标准库（`argparse/json/hashlib/subprocess/unittest`）；不需要 `npm install`、不需要 API key。
- **真实接入**：`lceda-pro open --path <.eprj3>` + `invoke --code-file agentlens/js/netlist_probe.js` + `format validate`；自建 fixture 严格过 `format validate`，不依赖上游无 LICENSE 文件。
- **网表重建**：wire 线段并查集 + pin 到线段最近点（pin 常落在 wire 中段）+ 重合 pin + 同名网络合并；netflag 只提供网络名不计器件；未连接引脚以 `~unnamed~pX_i` 单脚网络保留（TC5：717 引脚 = 693 已连接 + 24 未连接，98 网 = 74 命名 + 24 未命名）。
- **重命名不变**：`netlist diff` 默认 `ignore_net_names`，同引脚集合的网络改名不算 drift；`changed / missing_pins / extra_pins / renamed_nets` 结构化输出。
- **证据链**：`trace.jsonl` 记录每个产物 sha256；`diagnose` 默认校验 `verify.json` / `netlist.json` 哈希与工程最终快照，篡改/缺失/run 后改工程 → `INTEGRITY_ERROR`（exit 2），绝不静默通过。
- **无 LLM 依赖**：内核全确定性；MCP/CLI 输出可直接喂给任意 LLM 做解释，或交给 Skill 使用。

## 9. 与相邻工具的边界

| 工具/方向 | 它做什么 | AgentLens 的不同 |
|---|---|---|
| `lceda-eda-bench` | 固定题集 × 多厂商 × 最终产物裁判 + 榜单 | 是“考试/榜单”；AgentLens 是**你自己的 Agent/工程**的全程记录、步骤归因、A/B 与回归 |
| `boardpilot` | 自家 spec 生成 Agent + 重复运行审计 | 绑定自家生成器；AgentLens 生成器无关，可审计任意 Agent |
| NetDrift（本仓原选题） | 多 run 网表漂移 | 吸收为 AgentLens 的 `netlist_baseline` / `drift` verifier |
| 通用 LLM 可观测性（Langfuse / LangSmith / Arize / Weave 等） | prompt/response/token/成本/trace + LLM-as-judge | 面向“回答质量”；AgentLens 面向**工程产物对不对**（`.eprj3` 可读、format 通过、网表不漂移），且零依赖离线可跑。调研见 [`docs/research/agent-observability-landscape.md`](./docs/research/agent-observability-landscape.md) |
| 教学/艺术板/DFM 工具 | 讲图、图案板、制造检查 | 教学是 trace 下游应用；风格/DFM 可作为后续 verifier，核心不做 |
| W&B Weave “Agent Lens”（同名近名） | 通用 LLM 应用观测 | 领域不同（AI 硬件设计 / 嘉立创EDA CLI），不冲突；本项目为独立开源仓库 |

## 10. 限界与已知问题

- 不生成板、不编排模型、不做固定题集榜单、不判断电路电气正确性（只跑确定性 verifier）。
- 网表重建依赖 `lceda-pro open + invoke`；EDA 桥不可用时 verify 走 `ERROR`（exit 2），不会假 PASS。
- 多页原理图：逐页提取；**未命名网络按页隔离**，跨页同名网络按名合并（v1 已在多页设计上保留逻辑，真实多页板未做大规模基准）。
- `format validate` 对上游旧参考板严格模式会因旧必填字段（`TEXT.strikeout`）失败 → 默认 lenient；自建 fixture 严格通过。
- DRC/ERC 尚未纳入确定性 verifier（`docs/research/` 有后续计划）；`CLAIM_WITHOUT_EVIDENCE` 会指出 stdout 声称 DRC 0 但无 drc 证据。
- 端到端 `verify` 耗时主要来自 EDA 项目异步加载与 headless 会话启动（TC5 实测：EDA 进程内探针 4.3s，端到端 24.1s）；重复 verify 可按需复用会话（后续优化）。
- 无 LLM API key 环境下不演示多模型实测（工具生态赛道不要求）；模型/技能版本通过 `--model/--skill` 写入 trace，可由使用方填写。

## 11. 仓库结构

```text
README.md                       # 本文件（含话题标签、安装、命令、测试案例）
LICENSE                         # MIT
pyproject.toml                  # 可选 pip install -e .（零依赖）
package.json / bin/agentlens.js # Node 薄启动器（可选）
agentlens/                      # 工具内核（Python 标准库）
  cli.py                        # doctor/snapshot/verify/record/run/diagnose/compare/drift/report/mcp
  lceda.py                      # lceda-pro CLI 包装（open/invoke/format validate）
  netlist.py                    # canonical / diff / N-way drift
  verify.py                     # format validate + 网表重建 + baseline diff
  runner.py                     # record/run 共用执行器（快照/trace/verify/诊断/证据哈希）
  diagnose.py                   # first-bad-step / 反模式 / 失败分类 / 声明核对 / 完整性
  compare.py                    # 指标 / A/B / 建议 / markdown
  report.py                     # 确定性 MD / HTML / JSON 报告
  trace.py                      # snapshot / trace 读写 / sha256
  mcp.py                        # MCP stdio server
  web.py                        # 本地只读控制台 HTTP server + JSON API（零依赖）
  web/                          # 控制台前端（index.html / app.js / styles.css）
  js/netlist_probe.js           # 在 EDA invoke 中运行的几何网表探针
skills/agentlens/SKILL.md       # Agent Skill
examples/
  run_tc.py                     # TC1–TC5 一键运行器
  mock_agents.py                # 确定性 mock agent（好/坏/恢复）
  plans/iterate_recovery.json   # 多步恢复计划
fixtures/mini_board/            # 自建最小工程（严格 format validate；由 tools/build_fixtures.py 生成）
tools/build_fixtures.py         # fixture 生成器
tools/build_slides.py           # PPT 生成脚本（可选；需要 python-pptx + Pillow，运行时不需要）
tools/contest-radar/            # 前期竞品调研雷达（458 个已验证作品）
tests/                          # 43 个 unittest（含 UI / MCP / runner / EDA 集成测试；EDA 默认 skip）
docs/
  ACCEPTANCE.md                 # 目标验收表 + 测试案例（已回填实测）
  TRACE_SCHEMA.md               # trace / 证据完整性规范
  DEMO_SCRIPT.md                # 演示视频脚本（待录制）
  slides/                       # 演示 PPT + 口播稿 + 控制台截图 + 预览图
    AgentLens-演示文稿.pptx
    talk-track.md               # 视频口播稿与剪辑脚本
  evidence/                     # 本次实测证据（summary / 报告样例 / TC5 统计）
  adr/0002-agentlens.md         # 选题 ADR（0001 为原 NetDrift，superseded）
  research/                     # 方向评估、竞品边界、CLI 实测、外部对标
  evidence/                     # 本次实测证据（summary / 报告样例 / TC5 统计）
  references/                   # 官方教程、Agent Harness 参考归档
```

## 12. 参考

- 目标验收表：[docs/ACCEPTANCE.md](./docs/ACCEPTANCE.md)
- 完整方案：[docs/research/agentlens-direction.md](./docs/research/agentlens-direction.md)
- 外部对标（可观测性/评测迭代）：[docs/research/agent-observability-landscape.md](./docs/research/agent-observability-landscape.md)
- CLI 实测笔记：[docs/research/lceda-cli-notes.md](./docs/research/lceda-cli-notes.md)
- 官方教程归档：[docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md](./docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md)
- 官方 CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
- 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>（仅本地基准，不随本仓分发）
- 活动页：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem>

`#嘉立创EDA AI生态热身赛`
