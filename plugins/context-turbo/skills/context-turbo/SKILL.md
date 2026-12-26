---
name: context-turbo
description: 当任务涉及大范围代码/文件勘查、处理长日志或大输出、长会话接近上下文水位，或用户提到上下文、token、压缩、compact、压缩统计时使用。Context Turbo（v0.3.4-beta）统一 skill，适用于任何 AI 助手：提供 1000 token 实时压缩闸门、节流规则、落盘方法、子代理委派、50% 自动压缩线、六段交接模板与本地压缩统计后台。
---

# Context Turbo（v0.3.4-beta）

> 只有一个 skill `context-turbo`，所有 AI 共用：Codex 插件会自动加载 `skills/context-turbo/`，其他 AI 直接拷走本目录即可，各平台安装见 [adapters.md](adapters.md)。

目标是让上下文里只留「结论 + 指针」，把原文放进文件。**按需只读一份参考，不要全部读取。**

## 按情况选一份参考

- 出现长日志、大 JSON、整页文件、测试刷屏 → 读 [references/output.md](references/output.md)
- 要搜索/定位/梳理多文件、范围不明的勘查 → 读 [references/exploration.md](references/exploration.md)
- 会话变长、准备 `/compact`、准备切换子任务 → 读 [references/handoff.md](references/handoff.md)

## 通用规则（始终有效）

0. **实时压缩闸门（总闸门）**：本轮输入 + 输出 ≤ 1000 token 时直接回答，不加载本 skill、不读 references、不写交接摘要。超过 1000 token 时，先估算压缩后的长度；只有压缩后至少省 50 token 且省 20%，才落盘/摘要/交接，否则按原文回答，不做无效压缩。
1. **先定位再读**：先用 `rg -n --max-count` / `grep -n` 找到行号，再只读命中的片段（单次 ≤ 200 行），不整篇读大文件。
2. **大输出落盘**：超过约 300 行或 20KB 的输出，重定向到 `.codex/tmp/ctx/<name>.log`（其他 AI 可用 `.tmp/ctx/<name>.log` 或 `%TEMP%/ctx/<name>.log`）。Codex 插件的自动落盘/日志/状态在存储目录的 `spill/`，默认在非系统盘（Windows 标准安装为 `D:\ContextTurbo`，D 不可写依次 `E:\…`；没有可用非系统盘、自定义 `CODEX_HOME` 或非 Windows 时为 `~/.codex/context-turbo`），可在 `config.toml` 写 `context_turbo_data_dir`（旧键 `context_budget_data_dir` 兼容）或 `install.py --data-dir D:\你的目录` 自定义（环境变量 `CONTEXT_TURBO_DATA_DIR` 优先，旧名 `CONTEXT_BUDGET_DATA_DIR` 兼容）。上下文只留「路径 + 3 行以内摘要 + 行数」。
3. **要结论不要原文**：工具结果不整段复述给用户；回答给结论、证据 `path:line` 和下一步。
4. **脏活外派**：若本会话/工具有子代理能力，范围明确的只读探查优先交给子代理，只收「结论 / 证据 / 未决」三行回执。
5. **自然节点压缩**：完成一个子任务或准备换题时，先写好六段交接摘要（模板见 `prompts/compact-6sec.md`），再执行 `/compact`（没有 `/compact` 的 AI 直接输出六段摘要），不要等自动压缩在任务中途触发。
6. **50% 自动压缩**：上下文用量达到窗口的 50% 时，立即停止扩展任务，先写六段交接摘要，再继续或 `/compact`。Codex 插件由 `install.py` 写入 `model_auto_compact_token_limit` 自动执行；其他 AI 按本规则主动执行。
7. **指路不搬运**：同一文件/同一结果本会话已读过，只给路径或引用，不重复粘贴。

## 查询用量（可选）

用户问「上下文用了多少 / 都花在哪」时，运行自带脚本（Codex 插件把 `<plugin>` 换成插件根目录；独立 skill 副本若同目录有 `scripts/` 则把 `<plugin>/scripts` 换成 `scripts`）：

```bash
python3 "<plugin>/scripts/report.py"
```

它读取本机存储目录（默认：Windows 标准安装为非系统盘 `D:\ContextTurbo`，否则 `~/.codex/context-turbo/`；可用 `context_turbo_data_dir` / `CONTEXT_TURBO_DATA_DIR` 另行指定；旧键 `context_budget_data_dir` / `CONTEXT_BUDGET_DATA_DIR` 仍兼容）下的日志，打印最近工具输出排行与压缩次数，输出控制在 15 行以内；`--dir` 只打印当前存储目录，`--json` 输出 JSON。

## 压缩统计后台（v0.3.4-beta 新增）

用户想看「压缩了多少 / 省了多少 token / 什么时候触发的自动压缩」时，用自带的本地统计后台（只监听 `127.0.0.1:8765`，数据不出本机）：

- **侧栏入口（Codex 桌面端）**：左侧导航栏「新聊天 / 插件 / 更多」下方常驻一个同款「统计后台」导航项（柱状图图标 + 运行状态圆点），点击即拉起本地后台并在浏览器打开 `http://127.0.0.1:8765/`；它由插件 `.mcp.json` 的本地 MCP 服务在 Codex 启动时注入（Windows、需启用本机调试端口）。
- **备用入口**：插件页 Context Turbo 的网站链接 `http://127.0.0.1:8765/`、默认提示词「打开 Context Turbo 统计后台」、MCP 工具 `context_turbo_dashboard`（`action: open/status`）。
- **命令行**：

```bash
python3 "<plugin>/scripts/dashboard.py" --open    # 确保后台服务在跑并打开浏览器
python3 "<plugin>/scripts/dashboard.py" --ensure  # 只确保服务在跑，打印 URL
python3 "<plugin>/scripts/dashboard.py" --json    # 直接打印统计 JSON
python3 "<plugin>/scripts/dashboard.py" --stop    # 停止后台服务
```

- 后台服务由 `SessionStart` 钩子 `dashboard_ensure.py` 自动拉起（静默、不占上下文）；不想自动启动可在 `settings.json` 写 `{"dashboard_auto_start": false}` 或设环境变量 `CONTEXT_TURBO_NO_DASHBOARD=1`。
- 页面指标：累计节省 tokens、实时压缩次数与平均节省率、自动压缩触发次数与水位表、压缩整理（PreCompact）次数与平均水位、落盘文件数与体积、近 14 天趋势、工具输出排行、最近压缩明细、最近事件、生效阈值与存储目录；空数据时有空态提示，每 5 秒自动刷新。
- 端口默认 8765；被占用时后台自动顺延到下一个可用端口（可用 `--port` 或环境变量 `CONTEXT_TURBO_DASHBOARD_PORT` 指定）。独立 skill 副本如果没有 `scripts/dashboard.py`，可忽略本节或从插件目录取用。

## 配套文件

- `prompts/compact-6sec.md`：六段交接提示词（Codex 插件根 `prompts/compact-6sec.md` 同款；`install.py` 会复制到 `~/.codex/prompts/compact-6sec.md` 并设置 `experimental_compact_prompt_file`）。
- `system-prompt.md`：任意 AI 常驻粘贴的 8 条规则（0 为总闸门，含 1000 token 实时压缩闸门与 50% 自动压缩线）。
- `adapters.md`：各平台安装方法（Codex 插件 / Cursor / Gemini CLI / 豆包办公 / 任意聊天窗口 / API）。
- `benchmarks/stream_summary.py <file>`：仓库自带的超大文件流式统计示例（4 MB 日志只输出约 110 字符）。