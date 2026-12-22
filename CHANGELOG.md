# Changelog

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