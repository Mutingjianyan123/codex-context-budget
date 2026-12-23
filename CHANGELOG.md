# Changelog

## v0.3.0 — 2026-12-23

新增 50% 自动压缩能力（Codex 插件 + 所有 AI 通用规则）：

### Added
- **自动压缩阈值写入**：`scripts/install.py` 自动读取 `config.toml` 的 `model_context_window`，把 `model_auto_compact_token_limit` 设为窗口的 50%（默认 `--auto-compact-percent 50`；1M 窗口 → `500000`，272k 窗口 → `136000`）。修改前备份 `config.toml.bak`，保留 CRLF 与 `[table]` 内原有键；支持 `--context-window` / `--no-config`；同步写 `~/.codex/context-budget/settings.json`。
- **`hooks/scripts/auto_compact_guard.py`**（注册 `PostToolUse` + `UserPromptSubmit`）：读取会话 transcript 最新 `token_usage_record.payload.usage.total_tokens`，达到 50% 时记 `AutoCompact:trigger`（跨线只记一次，`PostToolUse` stdout 0 字节）；原生阈值已配置在目标线时不额外注入 token；未配置时在 `UserPromptSubmit` 注入一次六段交接兜底提醒。压缩后 `SessionStart(compact)` 重置状态，可再次触发。
- `PreCompact` 记录当次 `tokens` / `context_window` / `percent` / `auto_compact_percent`。
- 通用版 `SKILL.md` / `system-prompt.md` / `references/handoff.md` 增加 50% 自动压缩规则（所有 AI 可用：上下文用量达到窗口 50% 时先输出六段交接摘要）。
- `config/config.toml.example` 改为 v0.3 的 50% 阈值示例（`1M → 500000`；`272k → 136000`）。
- `tests/selftest.py` 从 20 项扩到 37 项，新增 install 阈值/备份/CRLF 保护、auto-compact 阈值上下、跨线单次记账、原生已配置不注入、兜底只提醒一次、压缩后重置、`PreCompact` 用量百分比。

### Changed
- `hooks/hooks.json` 描述更新为 v0.3；`PostToolUse` 组内新增 `auto_compact_guard.py`，新增 `UserPromptSubmit` 事件。
- `plugins/context-budget/.codex-plugin/plugin.json` 版本 `0.2.0` → `0.3.0`，描述同步为 50% auto-compact。
- 重新测量 `universal/` 7 个文件：6,332 字符 / 3,436 token（`o200k_base`）；仅 `SKILL.md` 1,210 字符 / 673 token（省 80.4%）；`SKILL.md` + 1 份 reference 省 65.4%–68.7%；`system-prompt.md` 576 字符 / 360 token。
- `universal/adapters.md` 与 `README.md` 的 hook 数量、常驻成本与 token 数据按 v0.3 重测值更新。

### 更新原因
- 用户要求上下文超过 50% 时自动压缩，减少手动 `/compact`，避免等到默认高水位后中途截断丢失关键实体。
- Codex hooks 没有直接触发压缩的输出接口，因此采用可靠组合：`install.py` 写入原生阈值 50%，`auto_compact_guard.py` 做二次检测与记账，原生阈值未配置时才注入一次兜底交接提醒。
- 将同一 50% 水位规则同步到通用版 `SKILL.md` / `system-prompt.md` / `handoff.md`，让不支持 Codex hooks 的其他 AI 也能一致执行。

### Boundaries
- Codex hooks 文档没有「直接触发压缩」的输出接口；真正压缩仍由 Codex 原生 `model_auto_compact_token_limit` 执行，本插件负责设置阈值、检测记账与未配置时的兜底提醒，不伪造「hook 直接压缩」。
- `PostToolUse` 仍只记账、不截断工具输出；stdout 0 字节。

## v0.2.0 — 2026-12-23

根据独立复测反馈（P0–P3）修复与校准：

### Fixed
- **P0**：`PostToolUse` 对 >4MB 工具输出静默失真。`_common.read_stdin_json` 改为分块读取、上限 64MB（原 4MB 截断 JSON → 解析失败返回 `{}` → 误记 `chars=2`）。
- 解析失败不再退化成 `{}`：返回 `{"_parse_error": true, "_bytes": n, "_truncated": bool}`，`PostToolUse` 记为 `tool_use_parse_error`（不污染 `tool_use` 统计），告警只写 stderr，stdout 仍为 0 字节。
- 新增 `.gitattributes`（`*.py` / `*.json` / `*.md` / `*.toml` / `*.example` 固定 `eol=lf`），避免 Windows `core.autocrlf=true` 下 hook 内容哈希变化、反复触发 `/hooks` 重新信任。

### Changed
- `config/config.toml.example`：压缩阈值改为按窗口 65%–70% 的公式化说明（272k → 170000–190000；1M → 650000–700000，示例值 650000）；补充 `tool_output_token_limit` 重勘查场景 3000–4000 的说明与「hook 只记账不截断」注释。
- `SessionStart(compact)` 注释校准为约 110 token（实测 164 字符 / 113 token，`o200k_base`）。
- `universal/adapters.md`：新增「常驻成本最低的用法」——常驻只贴 `system-prompt.md`（323 token），触发时再按需加载 `SKILL.md`（607 token）+ 至多 1 份 reference（403–516 token），单次省 284–800 token。

### Docs
- 顶层 `README.md` 实测数据全部对齐 `o200k_base`：
  - 渐进披露按当前 `universal/` 7 个文件重新测量（6,145 字符 / 3,307 token）：仅 `SKILL.md` 省 81.6%，含 1 份 reference 省 66.0%–69.5%（替换旧的 9,770 字符 / 77%–88% 口径）。
  - 99.99% 节省改为三基线对照：`chars/4` 理论全量 1,031,700 → ~61；`o200k_base` 1,260,000 → 61（99.995%）；宿主默认落盘兜底 1,265 → 46（再省 96.4%，且统计更完整）。
  - 明确职责边界：hook 只记账，真正省 token 的是 `tool_output_token_limit` + `project_doc_max_bytes` + 渐进披露 / 落盘规则。
- `plugins/context-budget/README.md`：补升级后重跑 `/hooks` 提示、职责边界与 v0.2 修复说明。

### Tests
- `tests/selftest.py` 从 11 项扩到 20 项，新增：>4MB `PostToolUse` payload 字符数断言、坏 JSON 记 `tool_use_parse_error`、CRLF payload、`.gitattributes` LF 规则、20+ 次调用后 `report.py` 输出 ≤15 行。
- 版本号：`plugins/context-budget/.codex-plugin/plugin.json` `0.1.0` → `0.2.0`。

## v0.1.0

- 初始版本：Codex 插件（3 hooks + report.py + 六段压缩提示词 + 渐进披露 skill）、`universal/` 全 AI 通用版、`benchmarks/` 合成数据与流式统计脚本。
