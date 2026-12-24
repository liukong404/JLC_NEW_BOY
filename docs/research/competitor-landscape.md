# 嘉立创EDA AI生态热身赛 · 竞品/参赛作品画像（2026-12-24 快照）

> 数据由 `tools/contest-radar/contest_radar.py` 生成；明细见 `docs/research/contest-radar/contest-repos.md` / `contest-repos.json`。
> 注意：以下分类与赛道是基于 README/描述的启发式统计，仅供选方向参考；数量多 ≠ 质量高。

## 1. 总量与分布

- 候选仓库（三组查询合并去重）：**881**
- 验证命中参赛话题（README/描述/topics）：**458**
- 热度：≥10★ 仅 **10** 个；≥3★ **21** 个；0★ **359** 个 → 大量低星/早期作品，真正形成竞争力的头部很少
- 赛道自述：AI Agent **163** / 工具生态 **117** / 未标注 **177** / 两者提及 1
- 话题位置：仅 README 320 / README+描述 131 / 仅描述 7

### 功能分类（启发式、可多选）

| 分类 | 数量 | 怎么看 |
|---|---:|---|
| 验收/体检/审查/变更 | 223 | **最卷**：断言验收、doctor、preflight、审查、diff、ECO、改版 |
| 语义图/MCP/基建 | 157 | 工具赛道大量做 MCP/CLI/SDK/语义层 |
| DFM/制造 | 95 | 工艺检查、制造包核验、BOM/坐标一致性 |
| 许愿式/全流程 | 81 | “一句话需求 → 工程”，同质化最严重 |
| 布局布线/信号 | 77 | 布局布线、阻抗、叠层、DDR、天线 |
| 引脚/IO | 69 | 引脚契约/pinout/引脚映射/引脚体检 |
| 建库/手册/封装 | 64 | datasheet 提取、建库、引脚/符号/封装 |
| 联调/故障/测试 | 50 | 首板调试、故障反推、仪器联调 |
| 仿真 | 33 | ngspice/SPICE、电源/模拟/信号仿真、回流 |
| 底板/结构/外壳 | 22 | 板壳协同、装配净空、扩展底板、DFT 治具 |
| 电源/热/EMC | 21 | 电源树/预算/裕量/热/EMC（头部仅 4★） |
| 迁移/转换 | 16 | Altium/KiCad/PDF 迁移、子系统移植、固件迁移 |

## 2. 头部作品（按 Star）

| 仓库 | ★ | 赛道 | 做了什么 | 值得学/注意 |
|---|---:|---|---|---|
| [pyl312/pcb-knowledge-agent](https://github.com/pyl312/pcb-knowledge-agent) | 212 | AI Agent | 知识库增强 PCB 设计 Agent：34 条规范 + 同模型 A/B 对照 + lceda-pro 建板到 DRC 0 | 把“规范”做成可检索/可复核知识并量化提升 |
| [staystrongluo-eng/lceda-layout-skill](https://github.com/staystrongluo-eng/lceda-layout-skill) | 185 | — | 工程级绘板 Skill/规范/CLI 闭环/量化验收；FOC_LL 六层板案例 | 真板案例 + 版本化 + CI |
| [shangww1/schematic-revision-skill](https://github.com/shangww1/schematic-revision-skill) | 67 | — | 原理图改版 Agent：Mode A 电气等价布局改版（网表 diff=0）+ Mode B 受控 ECO 换料 | 证据链、只动 U2 的诚实边界声明 |
| [lllzz6767676/jianwei-eda](https://github.com/lllzz6767676/jianwei-eda) | 49 | 工具生态 | EDA 扩展「见微」：原理图/PCB 点读、引脚↔焊盘双向定位、布局建议、联合体检 | 与“引脚/元件点读”类需求正面撞车 |
| [gjjjjjjjjjy/easyboard](https://github.com/gjjjjjjjjjy/easyboard) | 46 | 工具生态 | 全流程 Agent：需求→原理图/PCB/ngspice/DRC/制造文件；固件烧录开发中 | 在线 demo，边界诚实 |
| [yakiooo/eda-diff-mcp](https://github.com/yakiooo/eda-diff-mcp) | 30 | 工具生态 | `.eprj3` 版本结构化 diff + 高风险变更审查 MCP/CLI | 直接解析 `.esch2/.epcb2` 源文件 |
| [minrbook/boardproof-agent](https://github.com/minrbook/boardproof-agent) | 17 | AI Agent | BoardProof：AI/人工 PCB 的可信验证；规格→证据→改版复验（案例：DRC 过但 LED 过流 21.8 倍） | “DRC 之外”的验证叙事非常完整，含 demo 视频 |
| [linxi27667/agent-eda-flow](https://github.com/linxi27667/agent-eda-flow) | 15 | 工具生态 | 50 CLI/53 MCP：排版/叠层 SI-PI/布局布线/实铜 LVS/ngspice/模块契约 | 体量巨大，工具生态头部 |
| [ztztzt6666/boardpilot](https://github.com/ztztzt6666/boardpilot) | 12 | — | 约束锁定式设计 Agent：8 案例、增量 ECO、写入事务/回滚、3D 预览 | 案例与回滚机制扎实 |
| [yihazui6/EDA-Pilot](https://github.com/yihazui6/EDA-Pilot) | 10 | AI Agent | 可验证原理图设计、自动排版、原生工程回读 | 离线 demo 命令设计清晰 |
| [LeitingZ/board-debug-agent](https://github.com/LeitingZ/board-debug-agent) | 8 | — | 板卡调试助手：网表 + 实物通信测试（RP2040+AHT20 实测数据） | 有真实硬件实测证据 |
| [Kananosa/eprj3-lens](https://github.com/Kananosa/eprj3-lens) | 6 | — | 语义 Diff + AI 评审（CLI/网页/桌面/Git/PR/Skill/HTML 报告） | 对“改了什么”的完整表达 |
| [HAJImi0507/jlceda-board-agent](https://github.com/HAJImi0507/jlceda-board-agent) | 5 | AI Agent | 首板故障反推与软硬联合诊断（灵感库 #13） | 官方方向已有落地 |
| [noshijiu/jlc-ddr-tuner](https://github.com/noshijiu/jlc-ddr-tuner) | 5 | 工具生态 | DDR3/4 飞行时间建模、蛇形绕线、MCP + `.eext` | 硬核垂类 |
| [VinChan-Hi/Power-Budget](https://github.com/VinChan-Hi/Power-Budget) | 4 | — | 电源树驱动的硬件开发（Power Budget） | 电源类最高星，但热度仍低 |
| [X-NB-C/ProbePilot-](https://github.com/X-NB-C/ProbePilot-) | 3 | AI Agent | 桌面 Agent：EDA 双屏联动 + 万用表/示波器实时数据（防反接/防短路） | 硬件在环思路 |

## 3. 用户点名的作品：许愿式硬件流水线驾驶舱

仓库：[zhangshaohua113/jlc-ai-contest](https://github.com/zhangshaohua113/jlc-ai-contest)（0★，但内容量/完整度很高；默认分支 `master`）

- **定位**：一段话需求 → AI 确认/方案 → 自动生成原理图 → 人工卡点审核 → PCB 辅助 → DFM 检查，全流程可追溯
- **六个工位**：需求出方案 → 器件选型 → 原理图绘制 → 仿真验证 → 阻抗/走线计算 → DFM 检查复盘；三处强制人工卡点，全程台账
- **知识库供血**：模块卡、踩坑复盘、走线规则卡
- **落地证据**：555 练习板闭环（14 元件/41 连线/NC 全读回校验）；RK3588 42 页整板桥接抽取；42 步进驱动板 V1.2（75 器件、双面、DRC 0）；PCB 打磨 v1~v8 记录；一键许愿 `wish_pipeline.mjs --auto`；3 个可运行测试案例
- **边界诚实**：没有 EDA 连接就标“阻塞”，不假绿；`eda-bridge/data` 不复制第三方工程完整数据
- **判断**：属于最拥挤的“许愿式/全流程”赛道，但胜在流程台账、人工卡点、知识库与真实案例密度；单看技术点并不唯一

## 4. 我们之前考虑过的方向 → 撞车情况

| 曾考虑方向 | 已有作品（举例） | 结论 |
|---|---|---|
| PinGuard（引脚签核/换脚） | `wuyandesign/pin-guard`、`konggu2077/PinCheck`、`liuzexin088-design/PinWeave`、`tangyu2005/pinpact`、`wdfdsyhb/pincontract`、`mirotic-A/pin2code`、`baku` 多个 PinBridge… | **69 个引脚/IO 类，撞名+撞题**，不建议 |
| NetProof（需求→网表断言验收） | `hyr106/assertboard`（断言式板级验收，README 196KB、CI、cases）、`minrbook/boardproof-agent`（17★）、`naixi000777/eprj3-doctor`、`xianjuanzi/eda-inspector`、`YS-makera/zhuomo`、`shizhexin252/eprj3-ci-gate` | 验收/审查类 223 个，**红海**，不建议 |
| BoardDiff（改版影响分析） | `yakiooo/eda-diff-mcp`（30★）、`Kananosa/eprj3-lens`（6★）、`klein4861/boarddiff`、`thisisneymar123/HardwareCI`、`shangww1/schematic-revision-skill`（67★） | 撞车多，不建议 |
| PinAtlas / 引脚图展示 | `lllzz6767676/jianwei-eda`（49★，见微点读）、`zhang-6cmd/eda-pcb-anatomy`、`Ibook000/jlc-easyeda-design`、`konggu2077/PinCheck` | 已有成熟竞品，不建议做纯展示 |
| 通用“工程体检/doctor” | `hongls68/eprj3-doctor`、`naixi000777/eprj3-doctor`、`zhuomo`、`ada-inspector`、`preflight` 多个 | 极度拥挤 |
| 许愿式全流程 | `easyboard`(46★)、`boardpilot`(12★)、`EDA-Pilot`(10★)、wishboard/wish2pcb/wish-eda/wishcraft 等数十个 | 拥挤，需极强差异化才有机会 |
| 布局布线 | `lceda-layout-skill`(185★)、`agent-eda-flow`(15★)、`jlc-ddr-tuner`(5★)、`layout-polish-agent` 等 | 头部太强，不建议 |
| 建库/手册 | `libforge-eda-agent`、`chip2lib`、`chipspec-auditor`、`datasheet-radar`、`SheetLens-EDA`、`ChipContext` | 64 个，较卷但仍有细分空间 |

## 5. 相对空位（供选方向，需再验证技术可行性）

1. **安规/隔离爬电距离审查**（220V AC / 隔离 DC-DC 板）：本次快照未见独立项目（只在少量 DFM 描述中提及“高压隔离/挖槽”）。难点=从 `.eprj3`/制造文件提取铜皮、板框、开槽几何 + IEC 60664 clearance/creepage 计算；专家评审加分。
2. **电源树 / 上电时序 / 功耗预算 + 上电防呆工单**：仅 21 个分类项，头部 `Power-Budget` 4★；真实痛点（烧板/冒烟/上电顺序），可结合器件手册做裕量/顺序/背灌风险检查。
3. **DFT / 生产测试治具 / 针床点位**：只有 `aqw240/ProbeBridge`、`dzsyyds/eprj3-jigcraft` 等少数；偏硬件制造场景，差异化强，但几何与夹具建模成本高。
4. **BOM 降本 / 替代料 / 一板多版装配包**：`bomguard`、`bom-substitute-agent`、`one-less-reel`、`liaobisanjia`、`variantpack`、`libforge` 少数；业务价值直接，依赖立创库存/价格数据可得性。
5. **板壳协同 / 装配净空**：22 个但头部仅 3★；`Shell2Eprj-JLCEDA-MCAD`、`product-enclosure-design`、`casefit`、`pcb-enclosure-clearance` 等；STEP/OCP 几何是门槛，也意味着护城河。
6. **板级文档的“可执行化”之外**：如可焊性/装配顺序/手焊维修指引、教学面包板映射（`BreadMap` 仅 0★）等偏用户侧方向，热度低但可作为大众评审差异化。

> 建议：无论选哪个，都避开“许愿式/验收/体检/diff/pin 契约/布局布线”正面红海；优先选**细分痛点 + 可注入故障验证 + 真实 EDA 数据闭环 + 3 个可运行测试 + 演示视频**。
