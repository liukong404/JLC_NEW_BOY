# 会话交接（2026-12-25）→ 当前题目：AgentLens

> **下一会话开场可直接说：**“读 `docs/SESSION_HANDOFF.md`，继续 AgentLens 的 M1 收尾 / M2。”
> 用户已于 2026-12-25 要求**暂停工作**；本文件是暂停时的完整快照（代码、文档、测试、环境、下一步）。

## 0. 当前状态（一句话）

- **已定题**：**AgentLens —— AI 硬件设计的可观测性与迭代闭环**（观测 → 验证 → 归因 → 迭代）。
  - 赛道：**工具生态（CLI / 插件）**；确定性内核、不依赖 LLM/API key；可加 Agent Skill（LLM 诊断解释/优化建议）。
  - 不是 Agent Harness（不生成、不编排），而是它的**可观测性 / 验证层**；NetDrift 降为其 verifier 模块。
  - 依据：ADR 0002（`docs/adr/0002-agentlens.md`）；方案（`docs/research/agentlens-direction.md`）；原 ADR 0001（NetDrift）已标 superseded。
- **仓库**：<https://github.com/liukong404/JLC_NEW_BOY>（main 已推送，最新 `a65cb7d`）
  - 最近提交：`a65cb7d feat: M1 骨架` / `3dd666e docs: 切换 AgentLens` / `e211575 docs: 综合收敛` / `3e9fa41` / `f6244d1` / `c3f829c..7c92da6`。
- **阶段**：**M1 骨架已跑通**（真实板验证通过 + 12 单测全绿）；M1 收尾（fixtures/compare/drift/报告/TC2-5/CI）未做。
- **本地未入库物料**：`fixtures/_work/ref4/`（官方参考板，gitignore；**上游无 LICENSE，不提交**）、`ref4_netlist.json`、`run_tc1/`（本地 M0/M1 证据）。

## 1. 赛事硬要求（不许漏）

- 新立项、GitHub 公开仓、**从启动起真实连续 commit**（不能临近截止一次性上传）
- 中文 README + 目标验收表；README 与视频保留 `#嘉立创EDA AI生态热身赛`
- **≥3 个可运行测试案例**（写明命令、预期结果、实际结果）
- 演示视频：使用场景、真实操作、可核验结果、条件变化/异常处理、限界与复现
- 必须实质接入 `.eprj3` + `lceda-pro` CLI（不能预设假结果）
- 赛道二选一：AI Agent（须接 LLM，多厂商实测加分）/ 工具生态（EDI 插件/CLI/SDK/MCP/CI/转换器）
- 6 条不予立项红线：换皮/只加按钮；没真实场景；简单复刻无提升；未实质接 EDA/假结果；赛前成品改名；与已有作品高度雷同
- 报名/提交：2026-12-03 ~ 2027-02-12；评审公示 2027-03-01 ~ 03-08
- 活动页：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem> ｜ 灵感库：<https://oshwhub.com/article/article_lmecuseu> ｜ 官方教程：<https://oshwhub.com/article/article_lbarnkya>

## 2. 环境现状

- 工作目录：`E:\AI\check_board`（已是 git 仓库；`fixtures/_work/`、`reports/`、雷达 cache 被 gitignore）
- **立创EDA专业版 CLI**：`E:\AI\lceda-pro\lceda-pro.exe` = **v4.1.140.8cc86230**（不在 PATH；用完整路径或 `LCEDA_CLI` 环境变量）
  - `doctor` → `connected:true, versionMatch:true`；**有一个用户 GUI 打开的会话**（`origin:user`, `headless:false`, `mode:ONLINE`）——不要碰它。
  - `open --path <xxx.eprj3>`（**要传 .eprj3 文件路径，不是目录**；默认 headless，返回 sessionId；项目**异步加载**，约需等 8s 才 `getCurrentProjectInfo()!=null`）
  - `invoke --session <id> --code-file x.js`：在编辑器命令空间跑 `eda` API（async 函数体 + `return`）；M0 关键验证。
  - `format validate --file <f> [--lenient] [--max-problems N]`；`--fail-on-problem` 可做门禁。
  - 自建 CLI session 用完 `session close --session <id>`（仍会留在 list 为 closed；可 `session abort` 清掉）。
  - 工程路径尽量**短纯英文**（避免中文用户名路径）。
- **代理**：全局 git 配置 `http.proxy=http://127.0.0.1:7890` 已失效；GitHub 直连可用 → 用 `git -c http.proxy= -c https.proxy= ...`。`gh` 未登录（`gh auth login` 待做；如用 gh 也要清代理）。
- **无任何 LLM API key**（env 中 `*_API_KEY/*_TOKEN/OPENAI/...` 为空）→ 当前仅能做确定性内核；多模型实测需用户提供 key。
- Node v22.20.0（`npm.ps1` 被策略拦截，用 `npm.cmd`）；Python 3.12.9（`E:\uv\ai\Scripts\python.exe`，无 pip；`uv pip install --python ...`）。
- 官方参考仓库已克隆到本地：`E:\AI\check_board\fixtures\_work\ref4\`（来自 `easyeda/using-easyeda-cli-to-design-pcb-with-ai` 的 `board/rev3-4layer/`；**无 LICENSE，不提交/不分发**）。

## 3. 已有产出（已在仓库）

| 路径 | 内容 |
|---|---|
| `agentlens/` | **M1 代码**：`lceda.py`（CLI 包装 open/invoke/format）、`netlist.py`（canonicalize/diff/drift）、`trace.py`（快照/轨迹）、`verify.py`（format+netlist+baseline）、`diagnose.py`（反模式/失败归因）、`cli.py`（doctor/snapshot/verify/diagnose/record）、`js/netlist_probe.js`（几何重建网表） |
| `tests/` | 12 个 unittest：`test_netlist.py`、`test_diagnose.py`、`test_snapshot.py`（全绿） |
| `docs/adr/0002-agentlens.md` | 现选题 ADR（范围/边界/测试/里程碑/红线） |
| `docs/adr/0001-topic.md` | 原选题 NetDrift（superseded） |
| `docs/ACCEPTANCE.md` | AgentLens 目标验收表（A/B/C/D/E；实际列多待回填） |
| `docs/research/agentlens-direction.md` | AgentLens 完整方案（闭环/边界/吸收关系/测试/M0/M 里程碑） |
| `docs/research/topic-evaluation-2026-12-25.md` | 4 批方向 + 官方视角 + 综合再评估 + §13 AgentLens（共 13 节） |
| `docs/research/topic-scores-2026-12-25.json` | 机器可读分数卡（含各批、agentlens_synthesis） |
| `docs/research/lceda-cli-notes.md` | v4.1.140 CLI 实测笔记（open/invoke/网表重建/format validate 坑） |
| `docs/research/competitor-landscape.md` + `contest-radar/*` | 458 个已验证作品雷达、竞品画像 |
| `docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md` | 官方教程归档（+ INDEX） |
| `docs/references/2026-12-24-agent-harness-from-0-to-1.md` | Agent Harness 参考（后期用） |
| `tools/contest-radar/` | 雷达脚本（8 个文件；cache 已 gitignore） |
| `README.md` | AgentLens 中文 README（含 tag、工作流、边界、目标验收摘要、测试计划） |

## 4. 本轮实测结果（M0/M1，可复核）

- **网表重建（`lceda-pro open + invoke`）** 官方 294 器件参考板：
  - `parts 294`；**pins 717**（已排除 41 个 netflag）；**nets 98**（74 命名 + 24 未命名）；3–6s。
  - 典型网：`GND:62`、`3V3:29`、`5V:25`、`LROW0..7:17`、`RROW0..7:17`、`COL0..31:9`。
  - 关键算法：wire 线段并查集 + pin 点到线段距离≤0.51 连到线段端点 + 重合 pin + 同名网络（netflag/wire.net）合并。
  - 坑：pin 常落在 wire **中段**（不只端点）；不 union 中段会误报 164 个孤立脚。
- **`format validate --file P1.esch2`**：严格 `ok:false`（7 个 `SCHEMA_REQUIRED: TEXT.strikeout` + CRLF）；**`--lenient` → `ok:true`**（7 warning）。`PCB1.epcb2` lenient PASS（19 warnings，缺 preferenceConfig/display 等）。→ 默认 `--lenient`。
- **`agentlens verify`**（ref4，lenient）：`format_validate PASS` + `netlist PASS`（stats 294/717/98/24 unnamed）→ **PASS**，exit 0；`--baseline-netlist` 同板 → `netlist_baseline PASS`（changed 0）。
- **`agentlens record`**（ref4 + baseline + `cmd /c echo ok`）：`changed=[]`，`verify PASS`，`diagnose CLEAN`，exit 0；产出 `trace.jsonl/verify.json/netlist.json/diagnose.json/stdout.txt/stderr.txt`。
- 单元测试：`python -m unittest discover -s tests -v` → **12 tests OK**。

## 5. 选题结论与竞品边界（为什么 AgentLens）

- 快照：458 个已验证作品；头部 10 个 ≥10★；红海：验收/审查/变更 223、语义图/MCP 157、DFM 95、许愿式 81、布局布线 77、引脚 69、建库 64。
- **核心判断（用户确认）**：GPT-Astra/Gemini 越强，“生成”越不稀缺；稀缺的是 **验证、风格化、过程可信、教学闭环**；**模型可观测**才能继续优化迭代。
- AgentLens 综合分 **81.25**（官方 9/重复 8/完成 7.5/验证 8.5/工程 8/深度 7.5）——所有方向最高。
- 边界（详见 ADR 0002 §3）：
  - `LeoLin990405/lceda-eda-bench`：固定题集×多厂商×最终产物五层裁判+账本+榜单（**benchmark 已被占**）；AgentLens 是**你自己 Agent/工程**的全程记录、步骤归因、迭代建议、A/B。
  - `ztztzt6666/boardpilot`(12★)：自家 spec 生成器 + 重复运行审计；AgentLens 生成器无关，可审计任意 Agent。
  - `NetDrift`：原选题 → 现为 verifier（netlist drift）。
  - `SessionDVR` / `AgentLint`：只录像 / 过程 lint → 成为 observe / diagnose 模块。
  - `Wangueli/circuit-tutor`、`chiyan712/breadmap`、`cfzwt1116/code2board`、`EDA-Pilot`(10★)、`jianwei-eda`(49★)：小白/讲图/面包板/固件→板已被占 → 教学只作为 trace 下游。
  - `shiro-yume-hoshi/pcb-artboard`、`cneuropa/art-pcb-eda-toolkit`：艺术板已被占 → 风格化只作可选 verifier。
- 已否决/淘汰（保留记录，不要回退）：安规爬电（用户否决，虽综合 76.75–88）；电源树/时序、SPICE、电热/EMC、DFT 治具、BOM、板壳（已有强手）；可布通性/拥塞（`haik-d/pRoute`、`ZhiSHui` 已占）；BGA 扇出、参考设计核对、评测 benchmark（已占）；IntentAlign（撞 assertboard/boardproof）；JLCGate（95 DFM+gate 红海）；LcedaBench（EDA-Bench 已占）。
- 备选方向（若用户后续改主意）：FlexGuard（FPC，76.5）、MotorGuard（电机功率级，74.25）、ProtectionGuard（保护器件，76.75）、BoardMerge（三路合并，73.25）、MagneticDesigner（磁性元件，73）、StyleBoard（个人风格，70.75）、AgentLint（过程审计，73.75，已吸收进 AgentLens）。详见 topic-evaluation §7–§13。

## 6. 下一步（按优先级）

**M1 收尾（下一步先做）**
1. 自建**可提交的 fixtures**（不要提交上游 ref4）：用 `.eprj3` 小工程/或 handcraft 最小 `mock` 夹具；至少 TC1 好 run、TC2 注入网表漂移（可复制 ref4 改一个 net 名/删一个连接）、TC4 坏输入；把 ACCEPTANCE §C 的「实际结果」回填。
2. CLI 补 `compare`（A/B 指标：first-pass yield、漂移、失败分类）与 `drift`（`netlist.drift` 已实现，未接 CLI）；`report`（MD/HTML，确定性输出）。
3. `record`/`diagnose` 增强：多步 verify 的 first-bad-step；`--baseline-project` 实测；命令退出码与 verify 分离；trace 里记录 model/skill 版本。
4. 可选 DRC/ERC verifier：`invoke` 调 `eda.sch_Drc.check` / `eda.pcb_Drc.check`（先探针确认返回结构，注意可能弹 UI/卡死风险，参考 `hw-easyeda-lab` 坑）。
5. CI（GitHub Actions 仅跑 `unittest`；EDA 相关测试标 skip/本地）；`docs/ACCEPTANCE.md` 状态更新；README 状态更新（M1→M2）。

**之后**：M2 归因完善（过程反模式/失败分类/建议）；M3 compare/A-B/回归 + TC1–TC4；M4 真实/半真实 agent run 录制、可选 style check/教学视图、演示视频、验收表填实测；M5 缓冲/边界声明/提交。

**待用户配合**：`gh auth login`（如要用 gh）；若要 AI Agent 赛道/多模型实测 → 提供 API key；是否补 `README` 的 `#嘉立创EDA AI生态热身赛`（已有）；是否打样/实物验证（非必需）。

## 7. 常用命令

```powershell
cd E:\AI\check_board
$py = 'E:\uv\ai\Scripts\python.exe'
& $py -m unittest discover -s tests -v
& $py -m agentlens doctor
& $py -m agentlens snapshot --project fixtures\_work\ref4
& $py -m agentlens verify --project fixtures\_work\ref4 --save-netlist fixtures\_work\ref4_netlist.json --json
& $py -m agentlens record --run fixtures\_work\run_tc1 --project fixtures\_work\ref4 --baseline-netlist fixtures\_work\ref4_netlist.json -- cmd /c echo ok
& $py -m agentlens diagnose --run fixtures\_work\run_tc1 --json
# git push（代理失效时）：
git -c http.proxy= -c https.proxy= push origin main
```

## 8. 已知坑/TODO

- `lceda-pro open --path` 传**文件**不传目录（`lceda.py` 的 `resolve_project_file` 已兼容目录，但 CLI 原生只认 `.eprj3`）。
- 项目异步加载：open 后直接 invoke 会 `project:null`；需轮询（`wait_for_project` 约 8s）。
- 严格 `format validate` 对上游旧参考板失败（7 个 `strikeout` 必填）；默认 `--lenient`，自建夹具必须严格过。
- 网表探针**排除了 netflag 引脚**（294 器件 / 717 引脚 / 98 网），与 M0 最初含 netflag 的 758 不同；文档以此为准。
- 多页原理图：JS 逐页提取；跨页同名网络未做二次合并（v1 限制，待测）；未命名网络按页隔离。
- `record` 目前只支持命令行 + 文件快照级记录；没有 CLI 代理 hook / 没有 LLM 解释；`diagnose` 以单次 verify 为主。
- 官方参考仓库无 LICENSE → **不提交 `fixtures/_work/ref4`**，仅本地基准；提交用自建 fixture。
- `gh` 未登录；全局 git 代理 https://127.0.0.1:7890 失效（用 `-c http.proxy= -c https.proxy=`）。
- 系统里有残留的 closed CLI sessions（已 abort 清理）；用户 GUI 会话 `f05f...` 保持不动。
- `docs/SESSION_HANDOFF.md` 旧版（NetDrift）已被本文件覆盖；如需历史见 git log。

## 9. 关键链接

- 参赛活动：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem>
- 灵感库 23 方向：<https://oshwhub.com/article/article_lmecuseu>
- 官方教程：<https://oshwhub.com/article/article_lbarnkya>
- 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>
- CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
- 本仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 本地方案：`docs/research/agentlens-direction.md`；ADR：`docs/adr/0002-agentlens.md`
