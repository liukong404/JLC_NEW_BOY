# 会话交接（2026-12-25 夜）→ 当前题目：AgentLens

> 下一会话开场可直接说：“读 `docs/SESSION_HANDOFF.md`，继续 AgentLens 的演示视频 / 收尾。”
> 用户 2026-12-25 晚告知“睡觉，明早验收”，本轮为自主推进：M1 收尾 + M2/M3（观测→验证→归因→迭代闭环）+ MCP/Skill/CI + TC1–TC5 实测 + 文档回填。

## 0. 当前状态（一句话）

- **题目**：**AgentLens —— AI 硬件设计的可观测性与迭代闭环**（工具生态赛道：CLI / MCP / Agent Skill / CI；确定性内核、零第三方依赖、不依赖 LLM）。
- **阶段**：**M1 收尾 + M2/M3 + 前端控制台 + 演示 PPT/口播稿 已完成并实测通过**（30/30 检查；43 单测：42 通过 + 1 EDA 集成 skip，本机开启后 1/1 通过）。仅剩：**演示视频录制/上传**（PPT + 口播稿 + 录屏路线已备）、可选增强（DRC verifier、LLM 多厂商演示、并行/更快 verify）、最终提交。
- **仓库**：<https://github.com/liukong404/JLC_NEW_BOY>（main；见 `git log --oneline -15`）。
- **本地未入库物料**：`fixtures/_work/`（上游 ref4 参考板/网表/run_tc1，**上游无 LICENSE，不提交**）、`runs/`（TC 运行产物，已 gitignore；`docs/evidence/` 已归档摘要）。

## 1. 本轮新增/改动（都在仓库）

| 路径 | 内容 |
|---|---|
| `fixtures/mini_board/` | **自建最小 `.eprj3` 工程**（2 电阻、3 网 VCC/MID/GND、4 引脚）；`tools/build_fixtures.py` 确定性生成；**严格 format validate 0 error / 0 warning**；`lceda-pro` 可打开、网表探针 2 器件/4 引脚/3 网 |
| `agentlens/runner.py` | `record`/`run` 共用执行器：多步 plan（`{project}/{run}/{python}` 占位）、每步快照 + verify + 证据哈希、`stop_on_fail`、trace v1（step_start/process_exit/snapshot/verify/run_end） |
| `agentlens/compare.py` | 运行指标、A/B 对比（score/winner/reasons/deltas）、下一步建议、compare markdown |
| `agentlens/diagnose.py` | **first-bad-step / recovered / recovery_step**、过程反模式（含 `PROCESS_NONZERO`、`REPEATED_FAILURE`、`UNVERIFIED_CHANGE`）、**`CLAIM_WITHOUT_EVIDENCE`**（扫描 stdout 的 “DRC 0 / all checks passed / 验证通过” 等声明并与验证证据核对）、失败分类、建议、**证据完整性**（verify/netlist sha256 + 工程快照；不符 `IntegrityError` → exit 2） |
| `agentlens/trace.py` | sha256_text/json、write_trace、TRACE_SCHEMA 等 |
| `agentlens/report.py` | 确定性 Markdown / HTML / JSON 报告（步骤表、验证详情、归因、证据哈希、复现命令） |
| `agentlens/mcp.py` | **MCP stdio server**：`agentlens_doctor/snapshot/verify/diagnose/compare/report/drift` |
| `agentlens/web.py` + `agentlens/web/` | **本地可观测性控制台（前端）**：`agentlens ui/serve --runs runs` → <http://127.0.0.1:8765/>；零前端依赖 SPA（原生 HTML/CSS/JS），只读 `runs/`，3 秒自动刷新；6 视图（概览/Trace/网表 Diff/归因/证据/A/B 对比）；侧栏 + 搜索 + 过滤 + 证据完整性 INTEGRITY 标记；JSON API `/api/runs` `/api/run/<id>` `/api/compare` `/api/run/<id>/report` `/artifact/<name>`（白名单防穿越） |
| `tests/test_web.py` | 前端 API/静态资源/完整性/路径白名单/404 测试 |
| `docs/slides/` | **演示材料**：`AgentLens-演示文稿.pptx`（14 页 16:9，含备注）· `talk-track.md`（逐页口播稿 + 时间线 + 控制台录屏路线 + 剪辑建议）· `preview/slide01..14.png` · `assets/ui-*.png`（真实控制台截图）· `README.md` |
| `tools/build_slides.py` | PPT 生成脚本（可选，需 `python-pptx` + `Pillow`；运行时不需要） |
| `agentlens/cli.py` | 新命令：`run`、`compare`、`drift`、`report`、`mcp`；`diagnose --no-integrity/--json`；`record` 改为走 runner；退出码 0/1/2 统一 |
| `agentlens/js/netlist_probe.js` | 增加 `elapsedMs`（EDA 进程内探针耗时） |
| `agentlens/verify.py` | `netlist` 结果带 `probe_elapsed_ms` |
| `agentlens/lceda.py` | `find_cli` 增加常见安装路径；`wait_for_project` 轮询 0.4s |
| `examples/mock_agents.py` | 确定性 mock agent：`inspect` / `careful_fix` / `naive_fix [--claim]` / `restore` |
| `examples/plans/iterate_recovery.json` | 4 步恢复计划：inspect → naive_fix → restore → careful_fix |
| `examples/run_tc.py` | **TC1–TC5 一键运行器**（真实调用 lceda-pro；断言 30 项；写 `runs/tc_summary.json`；`--with-ref4` 含 TC5） |
| `skills/agentlens/SKILL.md` | Agent Skill（先验证再声明、命令、MCP 工具、字段含义、边界） |
| `bin/agentlens.js` + `package.json` | Node 薄启动器（可选；`node bin/agentlens.js ...`；核心仍 Python） |
| `pyproject.toml` + `LICENSE` | 可选 `pip install -e .`（console script `agentlens`，零依赖）；MIT |
| `.github/workflows/ci.yml` | Ubuntu/Windows × Py3.10/3.12 单测 + Node 启动器 smoke（EDA 测试自动 skip） |
| `tests/test_diagnose_extra.py` / `test_compare.py` / `test_runner.py` / `test_mcp.py` / `test_eda_integration.py` / `test_web.py` | 新增 31 个测试（总 43） |
| `docs/research/agent-observability-landscape.md` | 外部对标（Langfuse / LangSmith / Arize Phoenix / Weave / AgentOps 论文 / OTel GenAI semconv）与 AgentLens 取舍（含同名 Weave “Agent Lens” 提示） |
| `docs/TRACE_SCHEMA.md` / `docs/DEMO_SCRIPT.md` | trace v1 + 完整性规范；视频分镜脚本（待录制） |
| `docs/evidence/` | `tc_summary_2026-12-25.json`（30/30）、`tc5_ref4_evidence_2026-12-25.json`、`tc1_report`、`tc3_compare`、`tc3_iter_report.html` |
| `README.md` / `docs/ACCEPTANCE.md` | 已按实测全面重写/回填（安装、命令、MCP/Skill/CI、TC1–TC5 实际结果、限界） |

## 2. 本轮实测结果（可复核）

- **一键 TC**：`python examples\run_tc.py --with-ref4` → **30/30 PASS**（2026-12-25；`docs/evidence/tc_summary_2026-12-25.json`）
  - TC1 好 run：exit 0，verify PASS，diagnose CLEAN，md/html 报告。
  - TC2 坏 run：exit 1，`NETLIST_DRIFT` pins `R1.2,R2.1`（MID→VCC），`CLAIM_WITHOUT_EVIDENCE`；`drift` 3 网表 → 2 unstable、exit 1。
  - TC3 A/B + 恢复：A exit1(score 21) vs B exit0(score 100)，winner=B，drift Δ=-2；iterate 4 步 `inspect PASS→naive_fix FAIL→restore PASS→careful_fix PASS`，`first-bad-step=naive_fix`、`recovery=restore`、exit 0。
  - TC4 异常：缺工程/坏 baseline/缺 trace/篡改 verify.json/缺 netlist.json/run 后改工程 → 全 exit 2（`INTEGRITY_ERROR` 等）；坏 `.esch2` → format FAIL（exit 1）。
  - TC5 本地 ref4：294 器件 / 717 引脚 / 98 网（24 未命名）；**EDA 进程内探针 4.3s ≤ 15s**；端到端 verify 24.1s；record 24.5s；diagnose CLEAN；exit 0。
- **单测**：`python -m unittest discover -s tests -v` → 43 tests，42 OK + 1 skip（EDA 集成）；本机 `$env:AGENTLENS_EDA_TESTS='1'; python -m unittest discover -s tests -p "test_eda_integration.py" -v` → 1/1 OK（16s）。
- **Fixture**：`python tools\build_fixtures.py` 重新生成 `fixtures/mini_board/`；严格 `format validate --fail-on-problem` 0 error/0 warning（1 info REF_UNVERIFIABLE）。
- **MCP**：`tests/test_mcp.py` 覆盖 initialize/tools/list/tools/call/serve；`python -m agentlens mcp --help` 可用。

## 3. 环境/命令速查

```powershell
cd E:\AI\check_board
$py = 'E:\uv\ai\Scripts\python.exe'
& $py -m unittest discover -s tests -v
& $py examples\run_tc.py --with-ref4        # 清空 runs/ 后跑 TC1–TC5（约 2–3 分钟）
& $py examples\run_tc.py --only tc1         # 只跑某例
& $py tools\build_fixtures.py               # 重新生成 mini_board fixture
& $py -m agentlens doctor
& $py -m agentlens report --run runs\tc1\run --format md
& $py -m agentlens compare runs\tc3_a\run runs\tc3_b\run --out runs\compare.md
& $py -m agentlens ui --runs runs             # 前端控制台 → http://127.0.0.1:8765/ （改完 app.js 需重启进程）
# PPT 重建（可选，需 python-pptx）：
# & "$env:TEMP\opencode\pptxvenv\Scripts\python.exe" tools\build_slides.py
# 本机 EDA 集成测试：
$env:AGENTLENS_EDA_TESTS='1'; & $py -m unittest discover -s tests -p "test_eda_integration.py" -v
# git push（全局代理失效时）：
git -c http.proxy= -c https.proxy= push origin main
```

## 3.5 前端与演示材料（本轮追加）

- **前端**：`python -m agentlens ui --runs runs`（别名 `serve`）；默认 127.0.0.1:8765；只读 `runs/`；3 秒自动刷新；截图见 `docs/slides/assets/`。
  - 截图地址示例：`/?run=tc2%2Frun&tab=overview|netlist|diag|evidence&a=tc3_a%2Frun&b=tc3_b%2Frun`。
  - 已修：URL 直选 run 时 detail 不加载的 bug；JS 语法错误（模板字符串反引号）；MCP/UI UTF-8；侧栏完整性标记（tc4 copies 显示 INTEGRITY、不计 100 分）。
  - 注意：`agentlens/web/` 是纯静态资源，改完 app.js 刷新即可；改 `web.py` 需重启 UI 进程；PowerShell `Invoke-WebRequest` 可能返回缓存旧 app.js，用 `curl.exe` 校验。
- **PPT/口播稿**：`docs/slides/AgentLens-演示文稿.pptx`（14 页；PowerPoint 已导出预览到 `preview/slide01..14.png` 核对无版式溢出）+ `talk-track.md`（时间线、逐页口播、录屏路线、剪辑高光镜头）。重新生成：`tools/build_slides.py`（用临时 venv 安装 python-pptx/pillow，跑完不污染项目依赖）。
- **回答用户“确定性检查很多项目都有，本项目了？”**：见 README §9 / ADR §3 / 幻灯片 03+12 —— 确定性检查是基线、不是全部；差异在**步骤级过程可观测 + first-bad-step 归因 + 反模式/声明核对 + 证据完整性 + A/B 迭代闭环 + 生成器无关 + CLI/MCP/Skill/UI**；已有项目多是生成器内部门禁 / DFM 规则 / 固定题集裁判 / 自家生成器审计。

## 4. 用户本轮提醒（重要）

- **“不是画板子，这里是做的 agent harness/CLI，注意官方活动要求”** → 产品是 Agent 可观测性/验证 harness/CLI；fixture 只是最小测试数据（`mini_board`），不做板级设计展示。官方硬要求已核对活动页：
  - GitHub 公开仓 + 真实连续 commit；中文 README + 目标验收表；≥3 可运行测试案例（README 写安装/命令/预期结果）；演示视频（使用场景、真实操作、可核验结果、异常处理、限界与复现）；README 与视频保留 `#嘉立创EDA AI生态热身赛`；工具生态赛道 LLM 按需（不强制）；不得假结果。
- **“Node 写 agent 偏多，Python 合适吗？”** → 已答：核心是确定性验证/归因 CLI，Python 标准库零依赖、可离线复现；JS 只用于 EDA `invoke` 内部探针。为兼容 Node 宿主，已补 `bin/agentlens.js` 薄启动器 + `package.json`、`agentlens mcp`（Node/TS Agent 宿主可直接调用）、`skills/agentlens/SKILL.md`。

## 5. 下一步（按优先级）

1. **演示视频（A5，唯一未完成的硬要求）**：用 `docs/slides/AgentLens-演示文稿.pptx` 串讲 + 按 `docs/slides/talk-track.md` 的控制台录屏路线实录（`python -m agentlens ui --runs runs`，截图素材在 `docs/slides/assets/`）；也可参考 `docs/DEMO_SCRIPT.md`。发布时带 `#嘉立创EDA AI生态热身赛`，视频链接写进 README。
2. **可选增强**：
   - DRC/ERC verifier：`eda.sch_Drc.check(true, false, true)`（文档已给签名；注意先 open page + `waitForAllDocsConsistent`，探测 `violation` 结构与耗时；做成 `--drc` 可选 verifier，配合 `CLAIM_WITHOUT_EVIDENCE`）。本轮未做，避免引入不稳定/卡死风险。
   - 多页/未命名网络实测；离线/更快 verify（EDA 侧 `getAll` ~数秒、项目异步加载 ~8s 是端到端耗时主因；可复用会话或加 `getNetlistFile` 交叉校验）。
   - 真实 LLM Agent 对照 run（需要用户提供 API key；工具生态赛道非必需；可录 2 个模型/Skill 的 A/B 展示模型兼容性加分）。
   - `npx`/`npm link` 实测（Node 启动器目前仅用 `node bin/agentlens.js --version` 烟雾验证；本机 npm.ps1 被策略拦截）。
3. **最终提交前**：确认 README 视频链接、验收表 A5 改“通过”、`git log` 连续真实记录、公开仓可访问；清理本地 `runs/`、`fixtures/_work/`（均 gitignore，不影响仓库）。

## 6. 已知坑/TODO（保留）

- `lceda-pro open --path` 传 `.eprj3` 文件（`lceda.py` 已兼容目录）；项目异步加载约 8s，`wait_for_project` 轮询 0.4s。
- `lceda-pro` 输出中文在 PowerShell 管道可能乱码（文件/JSON 读回正常）；`PYTHONIOENCODING=utf-8` 有帮助。
- ref4 `format validate` 严格失败（旧必填字段 `strikeout`）→ 默认 lenient；自建 fixture 严格通过。
- 网表探针：pin 常落在 wire 中段（已用点到线段最近点）；netflag 只供名不计器件；未连接引脚为 `~unnamed~pX_i` 单脚网络（ref4：24 个），Protel 导出（`getNetlistFile` Protel2）会省略未连接引脚（693 pins vs 717），故仍以几何探针为准。
- `diagnose` 默认校验工程最终快照：run 之后若工程被有意修改会 `IntegrityError`（exit 2）；归档 run 用 `--no-integrity`。
- `run`/`record` 执行命令时 cwd = 调用 agentlens 的目录（不是工程目录）；用 `{project}` 占位 / env `AGENTLENS_PROJECT` 传工程路径。plan 支持 `{python}`。
- 上游参考板无 LICENSE → 不提交 `fixtures/_work/ref4`；`runs/` 已 gitignore；`docs/evidence/` 只含统计/哈希/报告，不含上游内容。
- `gh` 未登录；全局 git 代理失效（用 `-c http.proxy= -c https.proxy=`）。
- 用户 GUI 会话 `f05f...` 不要动；本轮清过 closed CLI sessions；`run_tc` 每个 verify 会 open/close 一个 headless 会话（耗时主要在此）。

## 7. 关键链接

- 本仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 活动页：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem>
- 官方 CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
- 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>
- 本地方案/ADR：`docs/research/agentlens-direction.md`、`docs/adr/0002-agentlens.md`
- 外部对标：`docs/research/agent-observability-landscape.md`

