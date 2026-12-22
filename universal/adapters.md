# 各 AI 平台安装方法（Context Budget 通用版）

核心只有两样：`universal/SKILL.md`（+ `references/`、`prompts/`）和 `universal/system-prompt.md`（一句话规则）。各工具二选一或都用。

| 平台 / 工具 | 怎么装 |
|---|---|
| **OpenAI Codex CLI / ChatGPT 桌面（Codex 模式）** | 本仓库就是本地 marketplace：`codex plugin add context-budget@context-budget-local`，或在 `/plugins` 里添加本目录；装完在 `/hooks` 信任 3 个 hook。也可直接用通用版：把 `universal/` 拷到 `~/.codex/skills/context-budget/` |
| **Claude Code** | 把 `universal/` 拷到 `~/.claude/skills/context-budget/`（项目级：`.claude/skills/context-budget/`），自动加载 `SKILL.md`；或把 `universal/system-prompt.md` 追加到 `CLAUDE.md` |
| **Cursor / Windsurf / Cline / Continue** | 把 `universal/system-prompt.md` 粘进 `.cursor/rules/context-budget.mdc`（frontmatter 加 `alwaysApply: true`）、`.windsurfrules`、`.clinerules` 或各自的 Custom Instructions |
| **Gemini CLI** | 把 `universal/system-prompt.md` 追加到项目根 `GEMINI.md` 或 `~/.gemini/GEMINI.md` |
| **豆包办公（Doubao Work）** | 把 `universal/SKILL.md` + `references/` + `prompts/` 拷到 `…/DoubaoWork/skills/context-budget/`（已在本机实测，见 README 数据） |
| **任意 AI 聊天窗口**（ChatGPT / Claude / Gemini / Kimi / 通义 / 文心…） | 新对话第一条消息粘贴 `universal/system-prompt.md`，或粘进「自定义指令 / Custom Instructions / Project 指令」 |
| **API / 自建 Agent** | 把 `universal/system-prompt.md` 放进 system prompt；支持 skills 目录的框架直接放 `universal/` |

## 只针对 Codex 的额外能力（可选）

`plugins/context-budget/` 里那 3 个 hooks（`PreCompact` / `PostToolUse` / `SessionStart:compact`）与 `scripts/report.py` 是 Codex 插件事件机制的封装；其他 AI 工具没有同名事件，不装也不影响通用规则生效（规则靠 `SKILL.md` / `system-prompt.md` 就能跑）。

## 通用版里的路径

- 落盘目录默认 `.tmp/ctx/`（项目内），Windows 可换 `%TEMP%/ctx/`；确认它已在 `.gitignore` 里。
- 如果你的 AI 不能执行命令，就让它在回答里写「证据 path:line + 摘要」即可，不要让它凭记忆复述原文。