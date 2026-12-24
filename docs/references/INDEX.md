# 参考资料索引

| 日期 | 文档 | 主题 | 来源 |
|---|---|---|---|
| 2026-12-24 | [从0到1手搓一个 Agent Harness](./2026-12-24-agent-harness-from-0-to-1.md) | OpenAI 兼容对话、流式输出、多轮上下文、工具调用、agent loop、session JSONL 持久化、工具系统（插件/注册表/审批/pipeline）、对外协议、上下文压缩、MCP、subagent | [腾讯程序员 / xiangxxia](https://mp.weixin.qq.com/s/54tW3NQqVDbXWH-Xu6SxGg) |
| 2026-12-25 | [用 AI 调用嘉立创EDA专业版 CLI 设计 PCB（官方教程）](./2026-12-25-lceda-cli-ai-pcb-tutorial.md) | 官方端到端流程：准备提示词 → 设计提示词（提示符徽章 4 层板）→ DRC 清零 → 导出 Gerber/BOM/坐标 → 下单；验收清单、工程结构、已知问题、视频制作 prompt | [嘉立创EDA / oshwhub](https://oshwhub.com/article/article_lbarnkya) |

> 备注：
> - Agent Harness 文作为后续自研硬件 Agent Harness 的设计参考（tool pipeline、审批闸门、证据落盘、上下文压缩、subagent、MCP）。
> - 官方教程确认的 CLI 边界：**不支持直接 SPICE 仿真、不做 PCB 电磁/热仿真、3D 光追需手动**；AI 生成的原理图/网表需人工核对。参考仓库 `easyeda/using-easyeda-cli-to-design-pcb-with-ai` 含可复用的 `board/rev3-4layer/` 真实工程与 `video-prompt.md`。
