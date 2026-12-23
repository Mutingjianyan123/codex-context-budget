# Context Budget（Codex 插件 · v0.3.1）

给 Codex 用的「上下文节流」插件：一个按需披露的 skill + 4 类轻量 hooks + 1000 token 实时压缩闸门 + 50% 自动压缩阈值写入 + 一个统计脚本 + 一份六段压缩提示词。

v0.3.1 小更新：新增**实时压缩闸门**（规模闸门 + 有效性闸门）。小轮次（≤1000 token）零动作直通；超过阈值时，先算完整 hook stdout JSON 的 token，至少省 50 token 且省 20% 才落盘替换，否则原样放行。

## 包内容

| 路径 | 作用 |
|---|---|
| `skills/context-budget/SKILL.md` | 路由型 skill：规则 0 实时闸门；按需只读一份 references、先 `rg` 后读、大输出落盘、脏活外派、50% 自动压缩线与自然节点 `/compact` |
| `skills/context-budget/references/*.md` | `output.md`（落盘与瘦身写法）、`exploration.md`（勘查与子代理回执）、`handoff.md`（六段交接、闸门与压缩后自查） |
| `hooks/hooks.json` | 注册 4 类 hook 事件（5 条命令）：`PreCompact` 记录压缩与用量；`PostToolUse` 实时闸门 + 记工具输出大小 + 检测 50% 水位；`UserPromptSubmit` 兜底提醒；`SessionStart(compact)` 注入压缩后清单 |
| `hooks/scripts/post_tool_use.py` | 两道闸门：≤1000 token 保持原行为；>1000 且有效性通过才落盘/替换（宿主支持 `updatedToolOutput` 时） |
| `hooks/scripts/_common.py` | 公共工具：token 计数（`o200k_base` / `chars/4` 兜底）、`count_tokens_fast`、实时闸门阈值/收益设置、宿主能力判断、auto-compact 工具 |
| `hooks/scripts/auto_compact_guard.py` | 读取 transcript 最新 `token_usage_record`，超过 50% 记 `AutoCompact:trigger`；原生阈值未配置时才在 `UserPromptSubmit` 注入一次六段交接提醒 |
| `scripts/report.py` | 读取 `~/.codex/context-budget/` 日志，打印工具输出排行与压缩次数（≤15 行） |
| `scripts/install.py` | 复制六段压缩提示词；把 `model_auto_compact_token_limit` 设为窗口的 50%（备份 `config.toml.bak`）；写 `settings.json`（含实时闸门默认 1000 / 50 / 0.20） |
| `prompts/compact-6sec.md` | 六段压缩提示词，配合 `experimental_compact_prompt_file` 使用 |
| `config/config.toml.example` | 推荐配置片段（50% 阈值、实时闸门、工具输出上限等） |
| `tests/selftest.py` | 自测：用临时 `CODEX_HOME` 跑一遍所有 hook、自动压缩、实时闸门、install 与 report（50 项） |

## 安装

**方式 A：本地 marketplace（推荐）**

整个 `codex-context-budget/` 就是一个本地 marketplace 仓库（`.agents/plugins/marketplace.json` 指向 `./plugins/context-budget`）。

```bash
# 在 codex-context-budget 目录里启动 codex
codex
# 然后在会话里：
/plugins        # 找到 Context Budget → 安装 → 重启新会话
# 或直接命令行：
codex plugin add context-budget@context-budget-local
```

**方式 B：把插件并入你自己的仓库**

把 `plugins/context-budget/` 复制到 `<你的仓库>/plugins/context-budget/`，并在 `<你的仓库>/.agents/plugins/marketplace.json` 的 `plugins` 数组里加一条：

```json
{
  "name": "context-budget",
  "source": { "source": "local", "path": "./plugins/context-budget" },
  "policy": { "installation": "AVAILABLE", "authentication": "ON_INSTALL" },
  "category": "Productivity"
}
```

**安装后两步（必做）**

1. 打开 `/hooks`，审阅并信任 Context Budget 的 4 类 hook 事件（插件 hook 同样走信任审核；改动脚本后要重新信任）。
2. 运行 `python3 scripts/install.py`（默认 50% 自动压缩 + 1000 token 实时闸门）：复制压缩提示词，把 `~/.codex/config.toml` 里的 `model_auto_compact_token_limit` 设为 `model_context_window × 50%`，并写入 `~/.codex/context-budget/settings.json`。脚本改前备份 `config.toml.bak`，保留 CRLF 和 `[table]` 内原有键。可调：`--auto-compact-percent`、`--realtime-threshold N`、`--min-save-tokens N`、`--min-save-ratio R`、`--no-realtime-gate`、`--no-config`。其余推荐 key（`experimental_compact_prompt_file`、`tool_output_token_limit = 6000`）按 `config/config.toml.example` 合并。

> **升级提示（v0.3.0 → v0.3.1）**：`post_tool_use.py` 与 `_common.py` 有改动，升级后请重新执行 `/hooks` 并信任；再运行一次 `install.py` 写入实时闸门默认设置。如果 `report.py` 显示 0 次或报告为空，先重跑 `/hooks`。

## 怎么用

平时不用管——安装后 Codex 会在上下文用到 50% 时自动压缩；小轮次（输入+输出 ≤1000 token）不触发任何 skill / 落盘。主动调用可以说：

- “用 Context Budget 压一下当前上下文再继续”
- “查一下这次会话的上下文用量 / 工具输出都花在哪”（Codex 会跑 `scripts/report.py`）

手动压缩仍然可用：`/compact`（生成六段交接摘要）。

## 自测

```bash
python3 tests/selftest.py     # 应输出 ALL PASS（50 项）
```

## 说明与边界（v0.3.1）

- **实时闸门两道判定**：① 规模闸门：`tool_input + tool_response` ≤1000 token → 原行为，仅记 metrics、stdout 0 字节、不落盘；② 有效性闸门：>1000 token 时，按**完整 hook stdout JSON**（含路径、头尾片段、字段名与转义）计算 `new_tok`，只有 `out_tok - new_tok >= max(50, 0.20*out_tok)` 才落盘替换；收益不足 → 不落盘、不输出、不记 `compressed`。
- **宿主差异**：Codex 的 `PostToolUse` 不支持 `updatedToolOutput`，默认保持 stdout 0 字节且不做无效落盘；支持该字段的 WorkBuddy CLI / CodeBuddy Code / IDE hooks 可设环境变量 `CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT=1`、`settings.json` 的 `"updated_tool_output": true` 或 payload `supports_updated_tool_output: true`，此时才返回 `hookSpecificOutput.updatedToolOutput` 替换工具输出。阈值设 0 / `--no-realtime-gate` 可关闭闸门。
- **自动压缩由谁执行**：hooks 文档没有「直接触发压缩」的输出接口，真正执行压缩的是 Codex 原生阈值 `model_auto_compact_token_limit`。`install.py` 把该阈值写成窗口的 50%；`auto_compact_guard.py` 读 transcript 最新 `token_usage_record` 做二次检测并记 `AutoCompact:trigger`（跨线只记一次）；若检测到原生阈值没配到 50%，才在下一次 `UserPromptSubmit` 注入一次六段交接兜底提醒（原生阈值已配置时不注入，零额外 token）。
- **职责边界**：Codex 下 `PostToolUse` 只记账，**不截断、不回写工具输出**；`PostToolUse` / `PreCompact` 的 stdout 均为 0 字节。真正限制/节省上下文的是 `tool_output_token_limit`、`project_doc_max_bytes`、渐进披露 / 落盘规则，以及支持 `updatedToolOutput` 宿主上的实时替换。
- `SessionStart(compact)` 清单 163 字符 ≈ 113 token（`o200k_base`）；压缩后会把自动压缩状态重置，下一次跨过 50% 可再次触发。
- `install.py` 会修改 `config.toml` 的 root key `model_auto_compact_token_limit`（若缺 `model_context_window` 且传了 `--context-window` 也会补上），改前备份 `config.toml.bak`；只在第一个 `[table]` 之前操作，不改表内键，保留 CRLF。`--no-config` 可完全跳过配置修改。
- **v0.2.0 修复保留**：`read_stdin_json` 分块读取、默认上限 64MB；解析失败返回 `{"_parse_error": true, "_bytes": n, "_truncated": bool}`，`PostToolUse` 记 `tool_use_parse_error` 而不是伪造 `chars=2`；告警只写 stderr。
- `.gitattributes` 固定 `*.py` / `*.json` / `*.md` / `*.toml` 为 LF，避免 Windows `core.autocrlf=true` 下 clone 后 hook 内容哈希变化、反复要求 `/hooks` 重新信任。
- 本版不包含 `on_mcp_tool_result`（那是 Codex 扩展 API，不是 `hooks.json` 事件）——MCP 输出请用 `config.toml` 里每个工具的 `output_token_limit` 收口。
- 自测 `tests/selftest.py`：50/50 通过（v0.3.0 的 37 项 + 实时闸门 13 项：低于/恰好阈值静默、Codex 宿主静默不落盘、5000 tok 压缩与 JSON ≤300 tok、收益阈值、原文落盘、metrics 字段、无效压缩跳过、turn gate 三项、install 闸门默认值）。
