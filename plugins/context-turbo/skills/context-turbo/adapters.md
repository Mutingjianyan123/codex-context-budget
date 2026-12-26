# Context Turbo v0.3.4-beta · 各 AI 平台安装方法

只有一个 skill：`plugins/context-turbo/skills/context-turbo/`（`SKILL.md`、`references/`、`prompts/`、`system-prompt.md`、`adapters.md`，Name `context-turbo`，版本 0.3.4-beta），Codex 与其他 AI 共用，不区分版本。核心只有两样：`plugins/context-turbo/skills/context-turbo/SKILL.md`（+ `references/`、`prompts/`）和 `plugins/context-turbo/skills/context-turbo/system-prompt.md`（一句话规则）。Codex 插件会自动加载它；其他工具照下表复制或粘贴即可。

| 平台 / 工具 | 怎么装 |
|---|---|
| **OpenAI Codex CLI / ChatGPT 桌面（Codex 模式）** | 本仓库就是本地 marketplace：`codex plugin add context-turbo@context-turbo-local`，或在 `/plugins` 里添加本目录（插件已自动加载 `plugins/context-turbo/skills/context-turbo/`）；装完在 `/hooks` 信任 5 类 hook 事件，并运行 `plugins/context-turbo/scripts/install.py`（自动把自动压缩阈值设为窗口 50%，并写入 1000 token 实时压缩闸门默认设置）。也可以不装插件：把 `plugins/context-turbo/skills/context-turbo/` 拷到 `~/.codex/skills/context-turbo/` |
| **Cursor / Windsurf / Cline / Continue** | 把 `plugins/context-turbo/skills/context-turbo/system-prompt.md` 粘进 `.cursor/rules/context-turbo.mdc`（frontmatter 加 `alwaysApply: true`）、`.windsurfrules`、`.clinerules` 或各自的 Custom Instructions |
| **Gemini CLI** | 把 `plugins/context-turbo/skills/context-turbo/system-prompt.md` 追加到项目根 `GEMINI.md` 或 `~/.gemini/GEMINI.md` |
| **豆包办公（Doubao Work）** | 把 `plugins/context-turbo/skills/context-turbo/` 整个目录拷到 `…/DoubaoWork/skills/context-turbo/`（目录名与 `SKILL.md` 的 `name: context-turbo` 保持一致） |
| **任意 AI 聊天窗口**（ChatGPT / Gemini / Kimi / 通义 / 文心…） | 新对话第一条消息粘贴 `plugins/context-turbo/skills/context-turbo/system-prompt.md`，或粘进「自定义指令 / Custom Instructions / Project 指令」 |
| **API / 自建 Agent** | 把 `plugins/context-turbo/skills/context-turbo/system-prompt.md` 放进 system prompt；支持 skills 目录的框架直接放 `plugins/context-turbo/skills/context-turbo/` |

> **Claude / Anthropic 不适用**：本项目许可证禁止 Claude / Anthropic 及其代理使用，已移除 Claude Code 支持。Codex 插件内置 `claude_guard.py`，检测到 Claude/Anthropic 环境、模型或 `.claude` 技能目录时会自动卸载插件与相关技能。

## 常驻成本最低的用法（推荐）

- **常驻只贴** `plugins/context-turbo/skills/context-turbo/system-prompt.md`（o200k_base 实测 453 token，8 条规则，第 0 条为 1000 token 实时压缩闸门，含 50% 自动压缩线）。
- 需要具体做法时再按需读 1 份 reference（516 / 403 / 530 token）；`SKILL.md` 可选（约省 80%）；不要一次读全 skill 目录的所有文件（约 4k token，含本安装说明）。
- 若平台支持按需读文件：`system-prompt.md` + 1 份 reference = 856–983 token，比 `SKILL.md` + 1 份 reference（约 1.2k token）少约 330 token；相比全读省约 70% 以上。
- **小对话零成本直通**：本轮输入 + 输出 ≤1000 token 时不加载 `SKILL.md`、不读 references、不写交接摘要；超过 1000 token 时，只有压缩后至少省 50 token 且省 20% 才落盘/摘要/交接，否则按原文回答。

## 只针对 Codex 的额外能力（可选）

`plugins/context-turbo/` 里的 5 类 hooks（`SessionStart`（含 `compact`）/`PreCompact`/`PostToolUse`/`UserPromptSubmit`，其中 `SessionStart` 启动时的 `claude_guard.py` 负责检测 Claude/Anthropic 并自动卸载、`dashboard_ensure.py` 负责拉起本地统计后台）、1000 token 实时压缩闸门（`PostToolUse`）、`scripts/report.py`、`scripts/dashboard.py`（本地压缩统计后台，插件页 / `--open` 进入）与 `scripts/install.py` 的 50% 阈值写入是 Codex 插件事件机制的封装；其他 AI 工具没有同名事件，不装也不影响通用规则生效（实时闸门与 50% 自动压缩线靠 `SKILL.md` / `system-prompt.md` 的规则执行）。

## 通用版里的路径

- 落盘目录：Codex 用 `.codex/tmp/ctx/`，其他 AI 默认 `.tmp/ctx/`（项目内），Windows 可换 `%TEMP%/ctx/`；确认它已在 `.gitignore` 里。
- 如果你的 AI 不能执行命令，就让它在回答里写「证据 path:line + 摘要」即可，不要让它凭记忆复述原文。