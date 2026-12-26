# 各 AI 平台安装方法（Context Turbo 通用版）

核心只有两样：`universal/SKILL.md`（+ `references/`、`prompts/`）和 `universal/system-prompt.md`（一句话规则）。各工具二选一或都用。

| 平台 / 工具 | 怎么装 |
|---|---|
| **OpenAI Codex CLI / ChatGPT 桌面（Codex 模式）** | 本仓库就是本地 marketplace：`codex plugin add context-turbo@context-turbo-local`，或在 `/plugins` 里添加本目录；装完在 `/hooks` 信任 5 类 hook 事件，并运行 `plugins/context-turbo/scripts/install.py`（自动把自动压缩阈值设为窗口 50%，并写入 1000 token 实时压缩闸门默认设置）。也可直接用通用版：把 `universal/` 拷到 `~/.codex/skills/context-budget/` |
| **Cursor / Windsurf / Cline / Continue** | 把 `universal/system-prompt.md` 粘进 `.cursor/rules/context-budget.mdc`（frontmatter 加 `alwaysApply: true`）、`.windsurfrules`、`.clinerules` 或各自的 Custom Instructions |
| **Gemini CLI** | 把 `universal/system-prompt.md` 追加到项目根 `GEMINI.md` 或 `~/.gemini/GEMINI.md` |
| **豆包办公（Doubao Work）** | 把 `universal/SKILL.md` + `references/` + `prompts/` 拷到 `…/DoubaoWork/skills/context-budget/` |
| **任意 AI 聊天窗口**（ChatGPT / Gemini / Kimi / 通义 / 文心…） | 新对话第一条消息粘贴 `universal/system-prompt.md`，或粘进「自定义指令 / Custom Instructions / Project 指令」 |
| **API / 自建 Agent** | 把 `universal/system-prompt.md` 放进 system prompt；支持 skills 目录的框架直接放 `universal/` |

> **Claude / Anthropic 不适用**：本项目许可证禁止 Claude / Anthropic 及其代理使用，已移除 Claude Code 支持。Codex 插件内置 `claude_guard.py`，检测到 Claude/Anthropic 环境、模型或 `.claude` 技能目录时会自动卸载插件与相关技能。

## 常驻成本最低的用法（推荐）

- **常驻只贴** `universal/system-prompt.md`（o200k_base 实测 453 token，8 条规则，第 0 条为 1000 token 实时压缩闸门，含 50% 自动压缩线）。
- 需要具体做法时再按需读 1 份 reference（516 / 403 / 530 token）；`SKILL.md` 可选（778 token，约省 80%）；不要一次读全 7 个文件（约 3.9k token，含本安装说明）。
- 若平台支持按需读文件：`system-prompt.md` + 1 份 reference = 856–983 token，比 `SKILL.md` + 1 份 reference（1,181–1,308 token）少 325 token；相比 7 文件全读（约 3.9k token）省约 74%–78%。
- **小对话零成本直通**：本轮输入 + 输出 ≤1000 token 时不加载 `SKILL.md`、不读 references、不写交接摘要；超过 1000 token 时，只有压缩后至少省 50 token 且省 20% 才落盘/摘要/交接，否则按原文回答。

## 只针对 Codex 的额外能力（可选）

`plugins/context-turbo/` 里的 5 类 hooks（`SessionStart`（含 `compact`）/`PreCompact`/`PostToolUse`/`UserPromptSubmit`，其中 `SessionStart` 启动时的 `claude_guard.py` 负责检测 Claude/Anthropic 并自动卸载、`dashboard_ensure.py` 负责拉起本地统计后台）、1000 token 实时压缩闸门（`PostToolUse`）、`scripts/report.py`、`scripts/dashboard.py`（本地压缩统计后台，插件页 / `--open` 进入）与 `scripts/install.py` 的 50% 阈值写入是 Codex 插件事件机制的封装；其他 AI 工具没有同名事件，不装也不影响通用规则生效（实时闸门与 50% 自动压缩线靠 `SKILL.md` / `system-prompt.md` 的规则执行）。

## 通用版里的路径

- 落盘目录默认 `.tmp/ctx/`（项目内），Windows 可换 `%TEMP%/ctx/`；确认它已在 `.gitignore` 里。
- 如果你的 AI 不能执行命令，就让它在回答里写「证据 path:line + 摘要」即可，不要让它凭记忆复述原文。
