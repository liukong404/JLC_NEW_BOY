# 【教程】用 AI 调用嘉立创EDA专业版 CLI 设计 PCB

> 来源：<https://oshwhub.com/article/article_lbarnkya>（2026-12-04 更新，7.6w 阅读）
> 归档日期：2026-12-25
> 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>（含 `board/rev3-4layer/` 参考工程、`video-prompt.md` / `video-prompt-en.md`）
> 官方 CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
> 说明：正文按原文归档（保留外链图片与提示词），导航、评论、推荐位已剔除。

---

# 【教程】用 AI 调用嘉立创EDA专业版 CLI 设计 PCB

精选

7.6w

64

86

48

## 简介

### 一段提示词，从原理图做到出板文件。写给第一次上手的你。 本案例演示展示 AI Agent 调用嘉立创EDA专业版 CLI 能产生的效果：完成从 PCB 工程设计到下单的全流程自动化。

简介：一段提示词，从原理图做到出板文件。写给第一次上手的你。 本案例演示展示 AI Agent 调用嘉立创EDA专业版 CLI 能产生的效果：完成从 PCB 工程设计到下单的全流程自动化。

更新时间：2026-12-04 09:31:53

本教程将带你使用嘉立创EDA专业版 CLI，结合 AI Agent，从零完成原理图设计、PCB 布局布线、DRC 检查及生产文件导出。

---

## **01 你将做出什么**

这块板是一枚徽章：32×8 红色 LED 点阵由两颗 HT16K33A 驱动，主控 CH32V203C8T6，带六轴 IMU、三个按键、USB-C 供电兼通信，四层板 96.5 × 49.5 mm。

第 5 步的提示词会让 AI Agent 通过嘉立创EDA专业版命令行客户端（`lceda-pro`）从原理图一路做到布局布线、DRC 清零和文件导出。

`board/rev3-4layer/` 是用这套流程生成的一份参考工程。你的结果不会和它逐字节相同——器件位置和走线会有差别——但原理图、叠层、外形、DRC 结果和 BOM 要求应当一致。

### **项目核心参数**

项目

参数

产品类型

LED 点阵徽章

LED 点阵

32×8 红色 LED，共 256 颗

LED 驱动

HT16K33A × 2

主控

CH32V203C8T6

传感器

六轴 IMU

交互

三个按键

接口

USB-C 供电兼通信

PCB 层数

四层板

PCB 尺寸

96.5 × 49.5 mm

### **PCB 3D 光追预览效果**

![PCB 3D光追预览效果](https://image.lceda.cn/oshwhub/pullImage/0139b7c8d8d04fc69e6cc56e2b0d530f.jpg)

### **PCB 实物效果**

![PCB实物效果图1](https://image.lceda.cn/oshwhub/pullImage/daec4e69c7624fb58a46d84a99eb6fa9.jpg)

![PCB实物效果图2](https://image.lceda.cn/oshwhub/pullImage/b906466c895a48778fe24dc3f9961e91.jpg)

### **完整演示视频**

[《这块板，没有人碰过鼠标》](https://www.bilibili.com/video/BV1ihk6zaEys/)

---

## **02 准备工作**

### **硬件与账号**

-   一台 Windows 10（19041 及以上）/ 11、macOS 或 Linux 电脑。本文以 Windows 11 为例。
-   内存 8 GB 以上（建议 16 GB），磁盘预留几个 GB。
-   能访问嘉立创器件库的网络。Agent 需要查询立创编号。
-   AI Agent 的账号和预算。大多数能力强的 Agent 都需要付费套餐或 API Key，费用由服务商收取。

**模型能力建议**

目前用 AI 生成的工程强依赖与大模型自身能力，最强的大模型生成的准确性和效果最好，比如 Claude Opus 5.5，Fable 5.2，GPT 6.2 sol 等。

### **需要安装的软件**

软件

用途

获取方式

嘉立创EDA专业版客户端

编辑器和内置的 `lceda-pro` CLI

[lceda.cn/page/download](https://lceda.cn/page/download)

AI Agent（Claude Code、DeepSeek Harness、WorkBuddy、Codex CLI 等）

执行 CLI、读写工程文件

按所选工具的官方文档安装

---

## **03 安装嘉立创EDA专业版**

从 [嘉立创EDA官方下载页面](https://lceda.cn/page/download) 下载并安装嘉立创EDA专业版**桌面客户端**（4.1.70 及以上，CLI 已内置，默认半离线模式，无需登录）。

**注意**

只有专业版桌面客户端才有 CLI。

---

## **04 准备 AI Agent**

### **4.1 需要什么样的 Agent**

只要能做三件事：

-   执行命令行；
-   读写文件夹里的文件；
-   执行危险操作前先问你。

就足够了。常见的工具有海外的 Claude Code、Codex、Gemini CLI、Cursor、Cline、OpenCode 等，国内的 DeepSeek Harness、WorkBuddy、Zcode、Trae、Qoder 等。

本文只是拿 Claude Code 当具体例子，下面的 EDA 步骤和提示词换成任何一款都能用。

### **4.2 安装 Agent**

从所选 Agent 的**官方文档或官网**安装，不要用来路不明的二次打包安装包。大致流程：

1.  安装命令行工具或桌面客户端。
2.  按厂商要求登录账号，或创建 API Key。
3.  确认 Agent 能在工程目录里执行命令行。

### **4.3 购买并配置访问权限**

大多数能力强的 Agent 都是付费的。具体步骤取决于厂商，但流程大同小异：

1.  在 Agent 厂商或模型厂商注册账号。
2.  购买套餐或充值。
3.  如果工具用 API Key，就创建一个。
4.  按它的文档把 Key 放进环境变量或工具自己的凭据存储。

**API Key 安全提醒**

不要把 Key 写进提示词、工程文件、本 README 或 git 提交。只放在环境变量或 Agent 自己的凭据存储里。

**费用提醒**

完整复刻一次是很长的 Agent 任务，会消耗不少 token。留意服务商后台的用量；预算紧张时可以把原理图和 PCB 分两步做，中间检查后再继续。

---

## **05 运行提示词**

### **操作流程**

1.  手动创建一个纯英文短路径的空目录（不要中文和空格）。进入该目录后启动 Agent，或者打开 Agent 的 GUI 客户端，把工作目录设置到该目录。如果它询问是否信任该目录，选「是」。
2.  先发送下面的**准备提示词**。它会要求 Agent 阅读官方 CLI 文档、确认端点状态，并和你确认工程名称。
3.  当它问工程名称时，用短的纯英文名，例如 `prompt-badge`。
4.  发送下面的**设计提示词**。
5.  Agent 执行命令、写文件前会请求确认，逐条看过后再批准。不要在有重要数据的机器上直接开「跳过所有权限」。
6.  Agent 工作期间嘉立创EDA窗口开不开都可以。工程生成后，可以让 AI Agent 用 CLI 打开工程，也可以自己双击 `.eprj3` 文件打开。
7.  不要重命名或移动工程目录，也不要手动改工程文件——文件夹工程和编辑器是双向同步的。
8.  Agent 提问时，按提示词里的要求回答。意外停下时，让它继续即可。

### **一次典型流程**

```text
检查 CLI
   ↓
新建 / 打开工程
   ↓
原理图设计
   ↓
PCB 布局布线
   ↓
DRC 清零
   ↓
导出 Gerber、BOM、坐标文件
```

### **5.1 第一步：准备提示词**

将以下内容发送给 AI Agent：

```text
请协助我通过嘉立创EDA专业版客户端的命令行（lceda-pro）完成设计任务，要求如下：
1.严格遵循https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md中的步骤执行；
2.动手前先通过lceda-pro doctor确认端点连接状态，并向我确认工程名称等信息;
3.关键命令执行后需检查返回值的ok字段与磁盘产物，
完成后汇报工程目录、导出产物路径与会话关闭情况。
```

![准备提示词示例](https://image.lceda.cn/oshwhub/pullImage/e81a1959af2e4ae988792a593b4c3ef8.jpg)

### **5.2 第二步：设计提示词（中文）**

将以下设计要求发送给 AI Agent：

```text
用嘉立创EDA 专业版的命令行 lceda-pro，从零做一块「提示符徽章」：
1. 32×8 红色 LED 点阵（0402，256 颗），两颗 HT16K33A 各管半屏，各走一路 I²C，上拉接 5V
2. 主控 CH32V203C8T6 + 12 MHz 晶振；USB-C 供电兼通信，0.75 A 自恢复保险丝，ME6211 出 3V3
3. LSM6DS3TR-C 六轴 IMU 走 SPI；RESET、BOOT、MODE 三个按键；1×4 SWD 排针
4. 四层板 96.5 × 49.5 mm：L1 信号 / In1 GND / In2 5V / L4 信号
5. 每颗料都要有立创编号，选嘉立创贴片库有货的
6. 大体流程：工程创建 → 原理图创建 → 器件选型 → 原理图布局布线 → PCB创建 → 导入变更 → PCB布局布线 → DRC 清零 → 导出 Gerber、BOM、坐标文件 → PCB下单
```

![设计提示词示例](https://image.lceda.cn/oshwhub/pullImage/e0940b673c024399b8ae8f0bea6b7902.jpg)

**已知限制**

当前 CLI 不支持直接进行 SPICE 仿真，详见[已知问题](https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai#zh-known-issues)。

---

## **06 验收成果**

让 Agent 列出生成的文件，或自己打开工程目录。

### **工程文件结构**

文件夹工程大致是：

```text
prompt-badge/
├── prompt-badge.eprj3
├── sch/
├── pcb/
└── panel/        # 可选
```

![工程输出文件示例](https://image.lceda.cn/oshwhub/pullImage/e8e52db5ad3f43d5a6ff960a4d1fb2e6.jpg)

### **验收检查清单**

检查项目

验收要求

**DRC**

打开 PCB 跑一遍设计规则检查，报告应为 0 个错误。

**叠层**

L1 信号 / In1 GND / In2 5V / L4 信号。

**外形**

96.5 × 49.5 mm（3800 × 1950 mil）。

**BOM**

每颗料都有立创编号，并且嘉立创贴片库有货。参考工程是 294 个器件；BOM 导出 295 行，多出来的是只放在 PCB 上的 U6 嘉立创二维码。

**导出**

Gerber（通常是压缩包）、BOM（CSV/XLSX）和坐标文件都要存在且非空。

**原理图**

256 颗 LED、两颗 HT16K33A、CH32V203C8T6、12 MHz 晶振、USB-C、保险丝、ME6211、LSM6DS3TR-C、三个按键、1×4 SWD 排针。

**网表**

人工核对网表是否正确；AI 生成的原理图可能有连接错误，每次生成的网表也可能不同。

### **和参考工程对照**

1.  在嘉立创EDA专业版里选择 **文件 → 打开**，选中 `board/rev3-4layer/prompt-badge-4layer.eprj3`。
2.  把 `sch/`、`pcb/`、`panel/` 和 `.eprj3` 放在一起，它是文件夹工程。
3.  对比原理图模块、叠层、外形、器件表和网表。器件位置、走线和 BOM 也可能有差别，这是正常的。

### **PCB 下单**

把 Gerber 压缩包、BOM 和坐标文件上传到嘉立创下单页面，付款前确认贴片器件有货。

---

## **07 已知问题**

-   **AI 生成的原理图需要人工检查。** 请人工核对网表是否正确；每次生成的网表和 BOM 可能不一样。
-   **CLI 目前不支持直接进行 SPICE 仿真。** 当前 `lceda-pro` CLI 没有直接执行 SPICE 仿真的命令。仿真需要在编辑器里手动完成，或配合外部工具。
-   **嘉立创EDA目前不支持 PCB 的电磁热仿真。** 需要做电磁或热分析时，请导出设计后使用外部仿真工具，例如 KiPI 等。
-   **演示视频里的仿真不是 CLI 自动完成的。** 视频中的电路仿真和 PCB 仿真为手动操作和使用 KiPI 的演示效果，不是 CLI 工作流自动生成的。
-   **PCB 3D 光追渲染需要手动打开。** 需要在嘉立创EDA客户端里手动打开 3D 光追预览；CLI 不支持直接输出 3D 光追图片。

---

## **08 常见问题**

现象

处理

`lceda-pro: command not found`

用完整路径或重开终端；确认装的是专业版。

`doctor` 返回 `connected:false`

打开嘉立创EDA，或运行 `lceda-pro open`。

Agent 找不到器件

检查网络和器件库。

DRC 不是 0

让 Agent 修完违规项再跑 DRC。

AI 会话卡住

发送继续，如果不行关闭会话再打开。

路径乱码或写入失败

把工程移到短的纯英文路径，不要有空格。

---

## **09 对照工程**

`board/rev3-4layer/` 是四层、可直接下单的参考结果。本文里的数字都取自这块板：

### **参考工程参数**

项目

参考数据

器件数量

294 个器件

BOM 导出

295 行（多出来的是只放在 PCB 上的 U6 嘉立创二维码）

叠层

L1 / In1 GND / In2 5V / L4

外形

3800 × 1950 mil（96.5 × 49.5 mm）

Agent 每次的走法不会完全一样，器件数量、位置、走线、网表和 BOM 都可能有差别；以 DRC 清零和 BOM 有货为准。

---

## **10 演示视频**

这里整理了一套用 AI 制作产品介绍视频的通用流程，示例片是《这块板，没有人碰过鼠标》（嘉立创EDA专业版 CLI 宣发片，144 秒，1920×1080，30 fps）。

把 [video-prompt.md](https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai/blob/main/video-prompt.md)（中文版）交给一个能跑命令行的 AI 编程助手（如 Claude Code），它会按流程完成分镜、真实 CLI 实操、画面采集、Remotion 合成、配乐和渲染，做出同类的宣传片。

英文版见 [video-prompt-en.md](https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai/blob/main/video-prompt-en.md)。

### **使用说明**

**给人看：**

填好第 1 节的项目参数，看一眼第 2 节要你配合的事，再把下面的「起手提示词」发给 AI。

**给 AI 看：**

第 3 节是硬规则，先读完；然后按第 6 节的阶段执行。每个阶段写了产物和验收标准，遇到「⏸」就停下来等用户确认。

### **起手提示词（复制给 AI）**

```text
请完整阅读 video-prompt.md，按它的流程给我做一支宣发片。项目参数在第 1 节（我已填好）。
先做第 6 节阶段 0 的环境探测，把结果和你对第 1 节的疑问一起告诉我，再开始。每个「⏸」检查点都停下来等我确认。
```

AI Agent 会自动读取这个文档，安装工具进行生成。
