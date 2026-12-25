---
name: context-budget
description: 当任务涉及大范围代码勘查、处理长日志或大输出、长会话接近上下文水位，或用户提到上下文、token、压缩、compact 时使用。提供 1000 token 实时压缩闸门、节流规则、落盘方法、子代理委派、50% 自动压缩线与六段交接模板。
---

# Context Budget

目标是让上下文里只留「结论 + 指针」，把原文放进文件。**按需只读一份参考，不要全部读取。**

## 按情况选一份参考

- 出现长日志、大 JSON、整页文件、测试刷屏 → 读 [references/output.md](references/output.md)
- 要搜索/定位/梳理多文件、范围不明的勘查 → 读 [references/exploration.md](references/exploration.md)
- 会话变长、准备 `/compact`、准备切换子任务 → 读 [references/handoff.md](references/handoff.md)

## 通用规则（始终有效）

0. **实时压缩闸门（总闸门）**：本轮输入 + 输出 ≤ 1000 token 时直接回答，不加载本 skill、不读 references、不写交接摘要。超过 1000 token 时，先估算压缩后的长度；只有压缩后至少省 50 token 且省 20%，才落盘/摘要/交接，否则按原文回答，不做无效压缩。
1. **先定位再读**：先用 `rg -n --max-count` 找到行号，再只读命中的片段（单次 ≤ 200 行），不整篇读大文件。
2. **大输出落盘**：超过约 300 行或 20KB 的输出，重定向到 `.codex/tmp/ctx/<name>.log`（Codex 插件的自动落盘在存储目录 `spill/`，默认 `~/.codex/context-budget`，可在 config.toml 用 `context_budget_data_dir` 或 `install.py --data-dir D:\\你的目录` 改到非系统盘），上下文只留「路径 + 3 行以内摘要 + 行数」。
3. **要结论不要原文**：工具结果不整段复述给用户；回答给结论、证据 `path:line` 和下一步。
4. **脏活外派**：范围明确的只读探查优先交给子代理（若本会话可用），只收「结论 / 证据 / 未决」三行回执。
5. **自然节点压缩**：完成一个子任务或准备换题时执行 `/compact`；先写好六段摘要，不要等自动压缩在任务中途触发。
6. **50% 自动压缩**：上下文用量达到窗口的 50% 时（v0.3 自动压缩线，`install.py` 已设 `model_auto_compact_token_limit`），先写六段交接摘要，再继续或 `/compact`。
7. **指路不搬运**：同一文件/同一结果本会话已读过，只给路径或引用，不重复粘贴。

## 查询用量（可选）

用户问「上下文用了多少 / 都花在哪」时，运行插件自带脚本（把 `<plugin>` 换成插件根目录）：

```bash
python3 "<plugin>/scripts/report.py"
```

它读取本机存储目录（默认 `~/.codex/context-budget/`，可用 `context_budget_data_dir` / `CONTEXT_BUDGET_DATA_DIR` 指向非系统盘）下的日志，打印最近工具输出排行与压缩次数，输出控制在 15 行以内；`--dir` 只打印当前存储目录。
