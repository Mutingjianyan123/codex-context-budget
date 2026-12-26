---
name: context-budget
description: 当任务涉及大范围代码/文件勘查、处理长日志或大输出、长会话接近上下文水位，或用户提到上下文、token、压缩、compact 时使用。提供 1000 token 实时压缩闸门、节流规则、落盘方法、子代理委派与六段交接模板，适用于任何 AI 助手。
---

# Context Turbo（AI 通用版）

目标：让上下文里只留「结论 + 指针」，把原文放进文件。**按需只读一份参考，不要全部读取。**

## 按情况选一份参考

- 出现长日志、大 JSON、整页文件、测试刷屏 → 读 [references/output.md](references/output.md)
- 要搜索/定位/梳理多文件、范围不明的勘查 → 读 [references/exploration.md](references/exploration.md)
- 会话变长、准备压缩/摘要、准备切换子任务 → 读 [references/handoff.md](references/handoff.md)

## 通用规则（始终有效）

0. **实时压缩闸门（总闸门）**：本轮输入 + 输出 ≤ 1000 token 时直接回答，不加载本 skill、不读 references、不写交接摘要。超过 1000 token 时，先估算压缩后的长度；只有压缩后至少省 50 token 且省 20%，才落盘/摘要/交接，否则按原文回答，不做无效压缩。
1. **先定位再读**：先用 `rg`/`grep` 找到行号，再只读命中的片段（单次 ≤ 200 行），不整篇读大文件。
2. **大输出落盘**：超过约 300 行或 20KB 的输出，重定向到 `.tmp/ctx/<name>.log`（Windows 可用 `%TEMP%/ctx/<name>.log`，或你环境里可写的目录），上下文只留「路径 + 3 行以内摘要 + 行数」。
3. **要结论不要原文**：工具结果不整段复述给用户；回答给结论、证据 `path:line` 和下一步。
4. **脏活外派**：范围明确的只读探查优先交给子代理（若本会话/工具有子代理能力），只收「结论 / 证据 / 未决」三行回执。
5. **自然节点压缩**：完成一个子任务或准备换题时，先写六段交接摘要（模板见 `prompts/compact-6sec.md`），不要等自动压缩/截断在任务中途触发。
6. **50% 自动压缩线**：上下文用量达到窗口的 50% 时，立即停止扩展任务，先输出六段交接摘要，再继续或压缩。Codex 插件 v0.3 已自动配置该阈值；其他 AI 按本规则执行。
7. **指路不搬运**：同一文件/同一结果本会话已读过，只给路径或引用，不重复粘贴。

## 配套脚本（可选）

- `benchmarks/stream_summary.py <file>`：超大文件流式统计示例（4 MB 日志只输出约 110 字符）。
- `plugins/context-turbo/scripts/report.py`：Codex 侧 hook 用量报告（默认 `.codex/context-turbo/*.jsonl`，可用 `context_turbo_data_dir` / `CONTEXT_TURBO_DATA_DIR` 指到非系统盘；旧名 `context-budget` / `context_budget_data_dir` 仍兼容）。
- `plugins/context-turbo/scripts/dashboard.py --open`：本地压缩统计后台（仅 `127.0.0.1:8765`，统计压缩次数、节省 token、自动压缩水位、落盘大小等）。
