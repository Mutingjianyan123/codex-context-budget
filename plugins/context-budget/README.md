# Context Budget（Codex 插件 · v0.2.0）

给 Codex 用的「上下文节流」插件：一个按需披露的 skill + 三个轻量 hooks + 一个统计脚本 + 一份六段压缩提示词。v0.2.0 修复了 >4MB 工具输出被截断导致统计失真的 bug，并校准了文档/配置口径。

## 包内容

| 路径 | 作用 |
|---|---|
| `skills/context-budget/SKILL.md` | 路由型 skill：按需只读一份 references，教 Codex 先 `rg` 后读、大输出落盘、脏活外派、自然节点 `/compact` |
| `skills/context-budget/references/*.md` | `output.md`（落盘与瘦身写法）、`exploration.md`（勘查与子代理回执）、`handoff.md`（六段交接与压缩后自查） |
| `hooks/hooks.json` | 注册 3 个 hook：`PreCompact` 记录压缩；`PostToolUse` 记每条工具输出大小；`SessionStart(compact)` 注入压缩后清单 |
| `hooks/scripts/*.py` | hook 实现（只用 Python 标准库，任何异常退出码都是 0，不会弄坏会话） |
| `scripts/report.py` | 读取 `~/.codex/context-budget/` 日志，打印工具输出排行与压缩次数（≤15 行） |
| `scripts/install.py` | 复制六段压缩提示词到 `$CODEX_HOME/prompts/`，打印配置步骤（不改你的 config.toml） |
| `prompts/compact-6sec.md` | 六段压缩提示词，配合 `experimental_compact_prompt_file` 使用 |
| `config/config.toml.example` | 推荐配置片段（逐项按需合并进 `~/.codex/config.toml`） |
| `tests/selftest.py` | 自测：用临时 `CODEX_HOME` 跑一遍所有 hook 与 report |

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

1. 打开 `/hooks`，审阅并信任 Context Budget 的三个 hook（插件 hook 同样走信任审核；改动脚本后要重新信任）。
2. 运行 `python3 scripts/install.py` 复制压缩提示词，然后按打印的提示把 `config/config.toml.example` 里你要的 key 合并到 `~/.codex/config.toml`（至少：`tool_output_token_limit = 6000` 与 `experimental_compact_prompt_file`；压缩阈值按窗口 65%–70% 设：272k 窗口约 170000–190000，1M 窗口约 650000–700000）。

> **升级提示（v0.1.0 → v0.2.0）**：hook 脚本有改动，升级后请重新执行 `/hooks` 并信任三个 hook；如果 `report.py` 显示 0 次或报告为空，先重跑 `/hooks`。

## 怎么用

平时不用管——skill 会在合适时机被触发。主动调用可以说：

- “用 Context Budget 压一下当前上下文再继续”
- “查一下这次会话的上下文用量 / 工具输出都花在哪”（Codex 会跑 `scripts/report.py`）

## 自测

```bash
python3 tests/selftest.py     # 应输出 ALL PASS
```

## 说明与边界（v0.2）

- **职责边界**：`PostToolUse` 只记账，**不截断、不回写工具输出**。真正限制/节省上下文的是 `tool_output_token_limit`、`project_doc_max_bytes` 以及 skill 的渐进披露 / 落盘规则；只装 hook 不会自动省 token。
- hook 输入/输出按 Codex hooks 的通用约定编写（stdin JSON；`SessionStart` 的 stdout 作为 developer context 注入），对字段缺失/异常做了容错；不同 Codex 版本字段若有差异，脚本只会「少记一点」，不会报错或阻塞。
- **v0.2.0 修复**：`read_stdin_json` 改为分块读取、默认上限 64MB（原 4MB 会在 JSON 中途截断，导致解析失败并退化成 `chars=2`）。现在解析失败返回 `{"_parse_error": true, "_bytes": n, "_truncated": bool}`，`PostToolUse` 记 `tool_use_parse_error` 而不是伪造工具调用；告警只写 stderr，stdout 仍为 0 字节。
- `PostToolUse` 只记日志、不向上下文输出任何内容（零 token 成本）；`SessionStart(compact)` 清单 164 字符 ≈ 113 token（`o200k_base`）。
- `.gitattributes` 固定 `*.py` / `*.json` / `*.md` / `*.toml` 为 LF，避免 Windows `core.autocrlf=true` 下 clone 后 hook 内容哈希变化、反复要求 `/hooks` 重新信任。
- 本版不包含 `on_mcp_tool_result`（那是 Codex 扩展 API，不是 `hooks.json` 事件）——MCP 输出请用 `config.toml` 里每个工具的 `output_token_limit` 收口。
- 插件不修改你的 `config.toml`，所有模型/压缩阈值配置需手动合并。
- 自测 `tests/selftest.py`：20/20 通过（含 >4MB payload、坏 JSON、CRLF、`.gitattributes`、report 行数）。