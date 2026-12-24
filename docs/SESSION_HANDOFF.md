# 会话交接（2026-12-24）→ 下一会话：选题

> 下一会话开场可直接说：**"读 docs/SESSION_HANDOFF.md，按议程继续选题。"**

## 0. 当前阶段

- 状态：**竞品调研已完成，尚未选题、尚未开始编码**
- 下一会话目标：**定参赛命题（方向 + 赛道）**，随后进入 M0 可行性验证与首发 commit
- 赛事：嘉立创EDA AI 驱动硬件开发工具生态热身赛
  - 报名/提交：2026-12-03 ~ **2027-02-12**（评审公示 2027-03-01 ~ 03-08）
  - 活动页：https://oshwhub.com/activities/ai-hardware-tool-ecosystem
  - 灵感库：https://oshwhub.com/article/article_lmecuseu
  - 官方教程：https://oshwhub.com/article/article_lbarnkya ｜ CLI 文档：https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md
- 仓库：https://github.com/liukong404/JLC_NEW_BOY （**已在 GitHub 建公开空仓；本地尚未 git init / 未推送**）
- 用户目标：本次参赛做一件**真实、做精**的硬件工具；**Agent Harness 放到后期**做（不是这次参赛命题）

## 1. 赛事硬要求（不许漏）

- 新立项、GitHub 公开仓库、**从启动起真实连续 commit**（不能临近截止一次性上传）
- 中文 README + 目标验收表；README 与视频都保留 `#嘉立创EDA AI生态热身赛`
- **≥3 个可运行测试案例**（写明命令、预期结果、实际结果）
- 演示视频：使用场景、真实操作、可核验结果、条件变化/异常处理、限界与复现
- 必须实质接入 `.eprj3` + `lceda-pro` CLI（不能预设假结果）
- 赛道二选一：
  - **AI Agent 赛道**：独立 Agent / Agent Skill / Workflow，**须接入 LLM**，给模型名+版本+测试样例+命令；**实测厂商越多加分越多**
  - **工具生态赛道**：EDA 插件 / CLI / SDK / MCP / CI 脚本 / 转换器（不强制接模型）
- 6 条不予立项红线：换皮/只加按钮；没真实场景；简单复刻无提升；未实质接 EDA/假结果；赛前成品改名；与已有作品高度雷同

## 2. 环境现状（下一会话直接用）

- 工作目录：`E:\AI\check_board`（只有 `docs/`、`tools/`、`.gitignore`；**无 .git**）
- Node v22.20.0（`npm.ps1` 被执行策略拦截，用 `npm.cmd` 或 `cmd /c npm`）
- Python 3.12.9（uv 环境 `E:\uv\ai`，无 pip；装包用 `uv pip install --python "E:\uv\ai\Scripts\python.exe" ...`）
- git 2.49.0
- **立创EDA 专业版 CLI：`E:\AI\lceda-pro\lceda-pro.exe` = v4.1.140**（已验证 `--help` 可用；>= 赛事要求 v4.1.70+ / 推荐 4.1.118+）
  - **不在 PATH**，用完整路径调用
  - 注意：此版本 `open` **默认 headless**（`--no-headless` 才显示窗口），命令以本机 `--help` / `doc api` 为准
  - 旧版 3.2.186 残留：`E:\AI\lceda-pro-windows-x64-3.2.186.exe`（**不要用**）
  - 常用：`& 'E:\AI\lceda-pro\lceda-pro.exe' doctor`、`... --help`、`... doc api --search <kw>`、`... doc format --search <kw>`
- **gh CLI v2.108.0**：`%LOCALAPPDATA%\Programs\gh\bin\gh.exe`（已加入用户 PATH；**未登录**，需 `gh auth login`）
- opencode 全局 skills（`~/.config/opencode/skills/`）已装：
  - `easyeda-api`、`hw-easyeda-lab`（原有）
  - `gh-search-repos`、`gh-search`、`gh-cli-setup`（新装，来源 `aaddrick/gh-cli-search` MIT；**需重启 opencode 生效**）
- 目前未 `git init`；选好题后第一件事：初始化 + 首发 commit + 推到 `liukong404/JLC_NEW_BOY`

## 3. 已有产出（已落盘）

| 路径 | 内容 |
|---|---|
| `docs/references/2026-12-24-agent-harness-from-0-to-1.md`（+ `INDEX.md`） | 腾讯程序员《从0到1手搓一个 Agent Harness》全文存档（12 节：agent loop / session JSONL / 工具 pipeline+审批 / 上下文压缩 / MCP / subagent）→ **后期 harness 参考** |
| `tools/contest-radar/contest_radar.py` | 扫描 GitHub 带 `#嘉立创EDA AI生态热身赛` 的仓库 → JSON+Markdown；可 `--no-cache`、`GH_TOKEN` |
| `tools/contest-radar/build_viewer.py` + `viewer_template.html` | 由 `contest-repos.json` 生成自包含 HTML（搜索/筛选/分页/链接） |
| `docs/research/contest-radar/contest-repos.json` / `.md` / `index.html` | 快照 **2026-12-24 22:05 +0800**：候选 881 → **已验证 458 个**；`index.html` 已在浏览器打开过 |
| `docs/research/competitor-landscape.md` | 竞品画像：分类统计、Top 作品、撞车表、相对空位 |
| `docs/research/contest-radar/cache/readmes/` | 881 份 README 缓存（**gitignore，不要提交**；可用于继续深挖） |

重跑命令：
```powershell
python tools\contest-radar\contest_radar.py --no-cache
python tools\contest-radar\build_viewer.py
```

## 4. 竞品快照结论（选题必须参考）

- 总量：已验证 **458**；≥10★ 仅 **10** 个，≥3★ **21**，0★ **359** → 数量多但头部少；靠"数量"吓人不成立，靠"做精 + 可验证"胜出
- 赛道自述：AI Agent 163 / 工具生态 117 / 未标注 177
- 分类（启发式、可多选）：验收/体检/审查/变更 **223**、语义图/MCP/基建 157、DFM/制造 95、许愿式/全流程 81、布局布线/信号 77、引脚/IO 69、建库/手册/封装 64、联调/故障/测试 50、仿真 33、底板/结构/外壳 22、电源/热/EMC 21、迁移/转换 16
- 头部参考：`pyl312/pcb-knowledge-agent`(212★)、`staystrongluo-eng/lceda-layout-skill`(185★)、`shangww1/schematic-revision-skill`(67★)、`lllzz6767676/jianwei-eda`(49★)、`gjjjjjjjjjy/easyboard`(46★)、`yakiooo/eda-diff-mcp`(30★)、`minrbook/boardproof-agent`(17★)、`linxi27667/agent-eda-flow`(15★)、`ztztzt6666/boardpilot`(12★)、`yihazui6/EDA-Pilot`(10★)
- **红海（不要正面碰）**：许愿式全流程 / 验收断言 / 工程体检 doctor / 改版 diff & ECO / 引脚契约 & pinout 点读 / 布局布线 / DFM 制造包等价
- **相对空位（下一会话重点评估，需先验证可行性）**：
  1. **安规 / 隔离爬电距离审查**（220V AC、隔离电源板）——快照里未见独立项目；难点：铜皮/板框/开槽几何提取 + IEC 60664 clearance/creepage
  2. **电源树 / 上电时序 / 功耗预算 + 上电防呆**——仅 21 个，最高 4★；需器件参数/手册
  3. **DFT / 针床测试治具 / 产测点位**——仅见 `ProbeBridge`、`eprj3-jigcraft` 等极少数
  4. **BOM 降本 / 替代料 / 一板多版装配包**——少数（`bomguard`、`bom-substitute-agent`、`one-less-reel`、`liaobisanjia`、`variantpack`）；依赖立创库存/价格数据可得性
  5. **板壳协同 / 装配净空**——22 个但头部仅 3★；STEP/OCP 几何是门槛也是护城河

## 5. 已讨论但**未采纳**的方向（防止回退）

| 方向 | 为什么不选 |
|---|---|
| PinAtlas：交互引脚图 + 作品集 | 偏展示、工程深度弱；撞 `jianwei-eda`(49★ 见微点读)、`eda-pcb-anatomy` 等 |
| PinGuard：引脚分配签核 + 换脚 | 撞名撞题：`wuyandesign/pin-guard`、`PinCheck`、`PinPact`、`PinContract`、`PinBridge` 等；且用户明确"不做" |
| NetProof：需求→网表断言验收 | 撞 `hyr106/assertboard`（先到）、`minrbook/boardproof-agent`(17★)、`eprj3-doctor`、`eda-inspector` 等 223 个验收/审查类 |
| BoardDiff：改版影响分析 | 撞 `yakiooo/eda-diff-mcp`(30★)、`Kananosa/eprj3-lens`(6★)、`shangww1/schematic-revision-skill`(67★) |
| 许愿式全流程（如用户点名的 `zhangshaohua113/jlc-ai-contest` 风格） | 81 个同类 + `easyboard`(46★) 等头部；`zhangshaohua113/jlc-ai-contest` 本身做得很完整（六工位/人工卡点/知识库/台账/555+42 步进板真闭环）但赛道最挤 |
| 通用 Agent Harness | 用户定：**后期做**，本次不做；文中机制（多模型/审批/session 证据/上下文压缩/subagent/MCP）只作为将来底座 |

用户最后明确的话：**"后期肯定做 harness"**；要求"结合灵感库、切入痛点、做精"。

## 6. 下一会话议程（建议）

1. **选题**（先做）
   - 从第 4 节空位（或新灵感）里提 2~3 个候选，逐项打分：真实痛点 / `.eprj3`+CLI 数据可得性 / 7 周能否做精 / 可注入故障验证 / 演示画面 / 与 458 个作品差异
   - 明确赛道：接 LLM/Skill → AI Agent 赛道（可做多模型实测加分）；纯确定性 → 工具生态赛道
   - 产出：`docs/adr/0001-topic.md`（选题与放弃理由）
2. **M0 可行性 spike（选定后 1~2 天）**
   - `lceda-pro doctor` → `open --help` → 打开/生成一块 fixture `.eprj3` → `doc api --search pad/net/...` + 导出 netlist/BOM/STEP/截图等
   - 把 v4.1.140 实际可用命令、返回结构、坑写进 `docs/research/lceda-cli-notes.md`
   - 若关键数据取不到 → 果断换题，不硬撑
3. **仓库启动**
   - `git init` → 首发 commit：README（含 `#嘉立创EDA AI生态热身赛` 与一句话定位）、目标验收表、`.gitignore`、`docs/adr/`、skills 骨架 → push 到 `liukong404/JLC_NEW_BOY`
   - 之后每步真实 commit，保持连续
4. **开发 SOP**
   - 建项目级 skill（如 `skills/<project>-dev/`）：测试先行、验收表更新、ADR、每轮复盘回写、红线自检
   - 3 个正向测试 + 1 个异常测试；若 AI Agent 赛道再加多模型矩阵与运行记录
5. **待用户配合**
   - `gh auth login`（gh 目前未登录；登录后 radar 扫描更快，gh skills 可用）
   - 报名立项（用户本人嘉立创账号）；确认 GitHub 推送方式；MVP 先本地、后上线

## 7. 关键链接

- 参赛活动：https://oshwhub.com/activities/ai-hardware-tool-ecosystem
- 灵感库 23 方向：https://oshwhub.com/article/article_lmecuseu
- CLI for AI 文档：https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md
- 格式文档：https://prodocs.lceda.cn/cn/format/index/
- 本仓库：https://github.com/liukong404/JLC_NEW_BOY
- 作品雷达浏览页（本地）：`docs/research/contest-radar/index.html`
- 竞品画像：`docs/research/competitor-landscape.md`
