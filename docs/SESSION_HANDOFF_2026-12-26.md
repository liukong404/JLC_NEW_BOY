# AgentLens 新会话交接（2026-12-26）

> 开场直接说：“读 `docs/SESSION_HANDOFF_2026-12-26.md`，继续 3+5 方向（手册驱动的 Agent 进化 + 板子自述/交接手册）。”
> 本文件记录：① 本轮完成的事；② 对 458 个参赛仓库的重复性复核结论；③ 新方向（3+5）设计；④ 待确认问题；⑤ 环境与遗留状态。

## 0. 当前状态速览

- 仓库：`E:\AI\check_board`，分支 `main`，`origin/main` 已同步到 **`41ee868`**（本轮用本地转发代理成功 push 了 `31c569b` + `41ee868`）。
- 工作区有未提交改动（本轮改的 PPT/口播稿，把单测数从 35 修正为 43）：
  - `tools/build_slides.py`（43 tests；去掉“下一步：录演示视频”）
  - `docs/slides/AgentLens-演示文稿.pptx`（已用 python-pptx 重建）+ `docs/slides/preview/slide10/13/14.png`（PowerPoint 重新导出）
  - `docs/slides/talk-track.md`（同步 43 tests / 下一步措辞）
  - 尚未 commit。
- 旧视频流水线（半成品，在 `%TEMP%\opencode\video\`）：`build_video.py`、音频（旁白压到 5:39）、`slides_hi/`、`clips/`（已录 `ui_tc2.webm`、`ui_ab_iter.webm`，未录完）、`segments/`。**方向已改，旧视频叙事会过时；技术/素材可复用，但预计要重做。**
- 后台进程（新会话可能已结束）：`agentlens ui --runs runs` 在 8765（PID 31004）；本地 github 转发代理在 18080（PID 28652，脚本 `%TEMP%\opencode\gh_proxy.py`）。

## 1. 重复性复核结论（本轮最重要）

用 `docs/research/contest-radar/contest-repos.json`（2026-12-24 快照，458 个已验证仓库）+ **实际拉取约 20 个最接近仓库的 README**（存 `%TEMP%\opencode\readmes\`）复核：

- 关键词统计（描述层）：验收/断言/体检/审查/doctor/CI gate ~99（宽口径 171）；diff/改版/ECO/回归 107；证据/哈希 12；声明/claim 8；评测/对照 12；可观测/trace 8。
- **读 README 后发现描述层严重低估了竞品深度**，之前想的“空位”基本都被占了：

| 方向 | 实际占位（读 README 确认） | 结论 |
|---|---|---|
| 上电安全 / 电压域 / 耐压 / 防烧 | `Dong-naihua/lceda-safety-audit`（跨电压域直连、DC-Bias、MOS SOA，注入隐患评测集、手册出处）；`Benben-111X/easyeda-healthcheck`（27 规则含 EL001–006 电气安全、耐压/载流、修复+复检、双语双模式）；`Wyy3119/lceda-bringup`（电源树、接口防呆、上电防冒烟工单、故障反查、DFT、MCP、10 厂商）；`minrbook/boardproof-agent`（ERC/DRC、ngspice、降额、间隙/爬电、I²R、变异自证、SHA-256 证据包）；`LeoLin990405/lceda-eda-bench`（耐压降额/载流/SI-PI 等 L1–L5） | 红海，不做 |
| 反事实回放 / 最小致坏改动 | `YZYY95K/PinTrace`（逐项撤回、最小失效改动、按版本回放、HTML/JSON 报告）；`shangww1/schematic-revision-skill`（每步留证、ROLLBACK、四哈希三证、确定性 eval）；`ztztzt6666/boardpilot`（重复运行审计、写入事务回滚、SHA-256 清单） | 撞车，不单做 |
| 跨板 / 插错防呆 | `Z9630/misplug`（550 注入检出 99.6%、2.4 万焊盘/1038 连接器/6591 错插一致性校验、25 模块、插件/网页/CLI/CI）；`LinkGuard`、`PinWeave`、`BoardLink`、`DupontZero` | 红海，放弃 |
| 安规 / 爬电 / 载流 | `BoardProof` L4、`CopperSafe`、`flyback` skill | 不是空位 |
| 声明核对 + 证据哈希 | `liyufuxin/dfm-guard`（Bridgeguard `verify` = “AI 有没有说实话”）、`xiaohaili357-png/gai-bi-you-zheng`、`Delta`（四哈希+三证）、`EDA-Bench`（SHA-256 哈希链账本 + verify-ledger + audit-certificate）、`BoardProof`（证据包）、`easyeda-healthcheck` | 不再独特 |
| 多模型评测 / benchmark | `EDA-Bench`（40 题、17 厂商、五层四态裁判、BYO-agent、排行榜、Failure Taxonomy）、`lceda-bringup`（10 厂商）、`easyeda-healthcheck`、`pcb-knowledge-agent`(212★，同模型 A/B)、`boardpilot` | 撞车 |
| 改版 diff / 审阅 / CI | `eda-diff-mcp`(30★)、`eprj3-lens`、`eprj3-doctor`、`preflight`、`assertboard`、`eprj3-ci-gate`、`HardwareCI`、`PCBGuard` 等 | 红海 |
| 数据手册抽取 / 知识库 | `pcb-knowledge-agent`(212★)、`chipspec-auditor`、`libforge`、`ChipContext`、`lceda-safety-audit`（手册数据库） | 红海；手册只作输入不卖抽取 |
| 点读 / 测量引导 / 上电工单 | `见微 jianwei-eda`(49★)、`PCB 解剖台`、`lceda-bringup` 2D 点测 | 部分覆盖，需差异化 |

**结论**：不能继续把自己定位/做成“确定性检查器/验收器/证据工具/benchmark”，必须换“被服务对象/产物形态”，并借鉴（拿来主义）这些强项目的工程做法。

## 2. 用户已选方向：**3 + 5**（尤其看重“数据手册、用户手册”）

- **5 = 板子自述 / 交接手册（Board Handbook + 维修模式）**
- **3 = Agent Skill 自进化（Trace → 手册依据 → Skill 补丁 → 确定性门禁）**
- 用户原话：“3+5我觉得好，尤其是把数据手册、用户手册这里给出之后这里”；要求“学会拿来主义，借鉴别人比别人做得更好”。
- **默认理解（待新会话开场确认）**：把“数据手册 + 用户手册/需求说明”作为**输入**喂给工具，产出 ① 板级用户/维修手册 ② 手册依据的 Skill 规则；若用户意思是“产出数据手册/用户手册”，则两手都做（读器件手册 → 出板级用户手册）。

### 2.1 架构

```text
数据手册 / 用户手册 / 需求说明
   │ ① Doc Compiler：抽成「工程知识卡」（引脚功能、绝对最大额定、典型应用、
   │    上拉/去耦/时序/用法/已知坑；每条带出处：文档+页/节+原文引用）
   ▼
知识卡（可审阅 YAML/JSON，可复算）
   │
工程 .eprj3 ─▶ 网表/几何/BOM（现有 netlist probe）
   ├─▶ ② Board Handbook（5）：离线交互 HTML
   │      功能框图 / 信号流 / 上电顺序 / 测量点 / 故障树（现象→嫌疑器件→怎么测）/
   │      「与手册不一致的疑点」（缺去耦、EN 悬空、上拉不符…）
   │      每条结论标注 [手册 U1 p.X §Y] + [网表 U1.5→EN] + 证据哈希
   ├─▶ ③ Doc-grounded checks（少量，仅做能引用手册条款的判定；不做通用 DRC/DFM/安规）
   ▼
失败 trace / verify / diagnose（现有 AgentLens）
   └─▶ ④ Skill 自进化（3）：
        失败 trace 反模式 → 检索手册条款 → 生成候选 Skill 规则/补丁
        → 在「错题集」回归集上 A/B → 只采纳“提升且 0 回归”的补丁
        → 输出 Skill changelog（哪条 trace → 哪本手册哪页 → 回归对比）
```

### 2.2 原则（防“假结果”红线）

- 不编造：每条结论必须挂证据之一——手册出处（文档 + 页/节 + 原文引用）、工程证据（pin/网络/哈希）、验证结果；手册没写到的标「手册未覆盖 / 待人工确认」。
- 不做（避免撞车）：不做通用 DRC/ERC/DFM、上电安全规则库、安规/爬电、跨板错插、版本回放/最小失效、固定题库 benchmark、多模型排行榜、手册抽取/建库。
- 与最近竞品的差异一句话：
  - vs `lceda-safety-audit`：它出安全审查报告；我们出**使用/维修手册** + **Agent Skill 进化**（手册只作 ground truth）。
  - vs `见微/PCB 解剖台/lceda-bringup`：他们点读/测量引导；我们出**带手册出处与证据哈希的交接手册 + 与手册不一致疑点**。
  - vs `EDA-Bench`：它人工设题的模型评测/榜单；我们做**从真实失败 trace 自动挖规则、改 Skill、确定性门禁回归**。
  - vs `pcb-knowledge-agent/chipspec-auditor`：它们抽手册/建库；我们不卖抽取，产出是板级成品手册与技能补丁。
  - vs `BoardProof/Bridgeguard/改必有证`：不做验收/声明核对深度；它们的证据思想可借鉴（见 §3）。

### 2.3 “拿来主义”清单（借鉴点 → 我们怎么做得更好）

- `BoardProof`：八层证据、证据包 SHA-256 完整性校验、spec→verify→re-verify、变异自证（故障注入 kill rate）、证据可独立校验 → 我们：手册每条结论可溯源、Skill 补丁必须过确定性回归门禁、测试集用注入故障验证手册/规则是否真能查出。
- `EDA-Bench`：L1–L5 分层判定、PASS/FAIL/INCONCLUSIVE/ERROR 四态、SHA-256 哈希链账本 verify-ledger、audit-certificate HTML、Failure Taxonomy、BYO-agent、CI/单测 → 我们：四态/退出码一致、Skill 补丁与手册证据写哈希链账本、可校验。
- `lceda-bringup`：电源树/接口/启动脚/上电点测工单/故障反查/2D 交互看板/真实多板案例/零依赖/多模型实测 → 我们：Board Handbook 直接做成离线交互 HTML（测量点+故障树），测试用真实注入故障而非只跑 happy path。
- `easyeda-healthcheck`：规则带阈值/公式/证据；新手/老手双模式、中英双语；修复→复检；clean vs injected-flaw fixtures；评分/结论 → 我们：手册同样双 persona（用户版 vs 维修/工程版），每条 issues 带出处，注入缺陷 fixture 做召回/误报统计。
- `lceda-safety-audit`：手册数据库带型号/版本/章节/页号；注入 10 处已知隐患统计召回率/误报率；诚实边界（“无法判定”不猜） → 我们：知识卡同样带出处字段与“无法判定”分支；同样做注入缺陷评测。
- `misplug`：统计式严谨验证（24k 焊盘/550 注入/99.6%、JS/Python 双实现一致性）、多入口（插件/网页/CLI/CI）、清楚的口径声明 → 我们：手册/规则评测也公开口径与样例，不只演示一次。
- `PinTrace`：最小失效/逐项撤回、离线 HTML/JSON 报告、不确定性保守处理 → 我们：Skill 回归用最小失败用例；手册中不确定的标注不猜。
- `schematic-revision-skill`：每步留证、回滚验证、确定性 eval（5/5 参考解 + 41 负例） → 我们：Skill 补丁也做正/负例回归集。
- `pcb-knowledge-agent`(212★)：知识库+引用、A/B 对照 → 我们：手册条款引用 + Skill 补丁前后 A/B。
- `见微/PCB 解剖台`：点读/画布定位/测量步骤的交互体验 → 我们：Handbook 的交互与测量引导向它们看齐，但内容有手册出处与证据。

### 2.4 建议 MVP（M0–M3）

- **M0（开工确认）**：确认 §4 三个问题；定知识卡 schema（先 Markdown/YAML，PDF 可选）；选定 fixture（mini_board 太简单：建议自建 MCU + 3.3V LDO + I2C 传感器 + 上拉 + 按键/LED 的小板，自有、严格 format validate 0 error）。
- **M1（先做 A / Board Handbook）**：`Doc Compiler`（先吃结构化手册/README 摘要）→ 知识卡；基于现有网表探针/BOM 生成离线 HTML 手册（功能块、电源/信号、测量点、故障树、少量“手册不一致”），每条带出处。
- **M2（做 B 的骨架）**：Skill 规则 schema + 回归集 + `agentlens skill evolve`（先确定性/模板化规则生成，LLM 只做可选命名/解释）；接现有 runner/trace/diagnose/compare（A/B、回归门禁）与证据哈希链。
- **M3（真实失败 run 演示）**：mock 或真实 agent 跑坏（如 5V 接 3.3V IO、缺上拉、缺去耦）→ trace/verify 失败 → 手册条款 → 候选 Skill 规则 → 回归集 A/B 提升且 0 回归 → changelog + 报告 + UI 展示。
- **收尾**：README/PPT/视频改为“从手册到板子，再从板子回到手册”；A5 视频、验收表回填；commit+push。

## 3. 待确认问题（新会话开场先问）

1. “把数据手册、用户手册给出”= **输入**（喂手册）还是 **输出**（产出板级手册）？默认：读器件手册 + 用户手册/需求 → 产出板级用户/维修手册。
2. 手册素材：用户有指定板子/芯片/手册吗？还是自建 fixture + 公开数据手册摘要/自制手册摘要？完整 PDF 手册入仓有版权风险，倾向只存“知识卡 + 引用出处 + 链接”。
3. 3（Skill 自进化）需要真实 LLM 跑失败样例吗？有 API key 或本机 CLI Agent（Claude Code/Codex/OpenCode）吗？没有就先做确定性/mock 版。

## 4. 环境/工具备忘

```powershell
cd E:\AI\check_board
$py = 'E:\uv\ai\Scripts\python.exe'
& $py -m unittest discover -s tests -v          # 43 tests: 42 OK + 1 EDA skip
& $py examples\run_tc.py --with-ref4            # 30/30 checks（~2–3 分钟，清空 runs/）
& $py -m agentlens ui --runs runs               # http://127.0.0.1:8765/ （旧进程 PID 31004 可能已死）
& $py -m agentlens doctor
```

- 环境：Python 3.12.9（`E:\uv\ai\Scripts\python.exe`，**无 pip 模块**，用 `uv pip install --python <py> ...`）；`lceda-pro = E:\AI\lceda-pro\lceda-pro.exe`（v4.1.140.8cc86230）；本机 GUI 会话勿动。
- 本轮临时装进项目 env 的开发工具（非仓库依赖）：`playwright`（用 `channel="msedge"`，headless 截图/录屏已跑通；`python -m playwright install ffmpeg` 已装到 `%LOCALAPPDATA%\ms-playwright`）、`edge-tts`（zh-CN-YunxiNeural 可用）、`imageio-ffmpeg`（带 libx264/drawtext/subtitles 的静态 ffmpeg）。另有 `cv2`、`Pillow`、`numpy`。
- PowerPoint COM 可用；LibreOffice 可用；PPT 重建用 `%TEMP%\opencode\pptxvenv\Scripts\python.exe tools\build_slides.py`（已装 python-pptx/Pillow）。
- **GitHub 网络**：hosts 里 `ghx begin/end` 段把 `github.com` 等映射到 `127.0.0.1`（直连 DNS 正常 IP 为 `20.205.243.166`）。可用本地转发代理：`%TEMP%\opencode\gh_proxy.py`（监听 127.0.0.1:18080，CONNECT github.com→20.205.243.166），启动后：
  `git -c http.proxy=http://127.0.0.1:18080 -c https.proxy=http://127.0.0.1:18080 push origin main`
  raw.githubusercontent.com 可 `curl.exe --resolve raw.githubusercontent.com:443:185.199.108.133` 访问。
- 旧视频流水线（如还要参考）：`%TEMP%\opencode\video\build_video.py`（stages: audio/console/assemble；需要 UI 在 8765 + ms-playwright ffmpeg）；已产 5:39 旁白音频、hi-res slides、2 段 UI 录屏。旧叙事已过时。

## 5. 现有可复用资产

- `agentlens/`：`verify`（format validate + 网表重建 + baseline diff）、`diagnose`（first-bad-step/recovered、反模式、声明核对、证据完整性）、`compare/drift/report`、`runner`（多步 trace + 快照 + 证据哈希）、`web.py + web/` 控制台、`mcp.py`、`cli.py`。
- `agentlens/js/netlist_probe.js`：几何并查集网表探针（`pin_name` 目前多为数字；真实板无符号引脚名，需要时扩展探针取器件值/属性）；`netlist.json` 结构：`{stats, nets: {name: [pins]}, pins: {"R1.1": {net, page, pin_name}}, format, duplicates, project}`。
- `fixtures/mini_board/` + `tools/build_fixtures.py`（严格 0 err/0 warn；2 器件/4 引脚/3 网；偏简单，新方向需更丰富 fixture）。
- `examples/run_tc.py`、`examples/mock_agents.py`、`examples/plans/iterate_recovery.json`；`skills/agentlens/SKILL.md`；`bin/agentlens.js`；CI；`docs/evidence/`；PPT/口播稿；`docs/research/...`（竞品库 + 对标）。

## 6. 关键参考文件

- 竞品库：`docs/research/contest-radar/contest-repos.json` / `.md`；画像：`docs/research/competitor-landscape.md`
- 方向/ADR：`docs/research/agentlens-direction.md`、`docs/adr/0002-agentlens.md`、`docs/research/agent-observability-landscape.md`
- 拉下来的竞品 README（临时，新会话可按需重取）：`%TEMP%\opencode\readmes\`（boardproof-agent、lceda-safety-audit、easyeda-healthcheck、lceda-bringup、misplug、PinTrace、lceda-eda-bench、dfm-guard、pcb-knowledge-agent、boardpilot、schematic-revision-skill、gai-bi-you-zheng 等）
- 旧交接：`docs/SESSION_HANDOFF.md`（旧计划：push→视频→收尾；push 已完成）
