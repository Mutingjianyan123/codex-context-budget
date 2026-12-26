# Changelog

## v0.3.4-beta — 2026-12-26

小更新：新增本地「压缩统计后台」（入口在插件段），插件更名为 **Context Turbo**（`context-turbo`），skill 合并为唯一一个 `context-turbo`（不再区分版本）。

### Added
- **默认存储目录改为非系统盘（v0.3.4-beta）**：`_common.py` 新增 `home_data_dir()`（`$CODEX_HOME/context-turbo`，存放 `store_path.txt` 指针）、`uses_standard_codex_home()`、`_non_system_drive_dir()`。`default_data_dir()` 在 Windows 标准安装（`CODEX_HOME` 为 `~/.codex`）下取首个可写的非系统盘目录 `<盘符>:\ContextTurbo`（优先 `D:\ContextTurbo`，D 不可写依次试 E、F…），不再默认落系统盘；没有可用非系统盘、自定义 `CODEX_HOME`（沙箱 / 测试 / `--codex-home`）或非 Windows 时仍为 `$CODEX_HOME/context-turbo`。`data_dir()` 自定义目录不可用时按「默认非系统盘目录 → `$CODEX_HOME/context-turbo`」逐级回退；`install.py` 的 `store_path.txt` 仍写在 `$CODEX_HOME/context-turbo`，`--reset-data-dir` 回到新的默认目录。
- **`scripts/dashboard.py`（本地压缩统计后台，stdlib only）**：聚合存储目录下的 `metrics.jsonl`、`events.jsonl`、`spill/`、`auto_compact_state.json`、`settings.json`，提供统计 JSON 与本地 HTTP 服务。默认只监听 `127.0.0.1:8765`（`--host` / `--port` 或 `CONTEXT_TURBO_DASHBOARD_PORT`，被占用自动顺延），路由 `/`（页面）、`/api/stats`（统计）、`/api/health`（健康检查）、`/api/refresh`（立即重算）。CLI：`--open`（拉起后台并开浏览器）、`--ensure`（只拉起并打印 URL）、`--daemon`（后台守护，状态/PID 写 `dashboard.json`）、`--stop`、`--json`（直接打印统计）、`--dir`（打印存储目录）。统计口径：累计节省 tokens、实时压缩次数 / 平均节省率 / 压缩前后 token、自动压缩触发次数 / 最高水位 / 当前会话水位、PreCompact 压缩整理次数与平均水位、落盘文件数与体积、近 14 天逐日趋势、工具输出 TOP 10 排行、最近 12 条压缩明细、最近 20 条事件时间线、生效阈值与存储信息；无数据时返回空态结构。
- **`assets/dashboard.html`（统计后台页面）**：单文件内联 CSS/JS、无外链 CDN，深色卡片风 + 品牌绿 `#10A37F`。展示 8 个 KPI 卡（累计节省 tokens、实时压缩次数、平均节省率、自动压缩触发、压缩整理、落盘文件、工具调用、活跃天数）、近 14 天压缩趋势 SVG 图（柱=节省 tokens，折线=压缩次数）、自动压缩水位表（含 50% 自动压缩线刻度与最近触发列表）、最近压缩明细表、工具输出排行、最近事件时间线、阈值与存储信息；空数据时显示提示，每 5 秒自动刷新并带手动刷新按钮。
- **`hooks/scripts/dashboard_ensure.py`**：`SessionStart` 钩子，静默拉起本地统计后台（detached、仅 127.0.0.1），stdout 始终 0 字节、不占上下文；可在 `settings.json` 写 `{"dashboard_auto_start": false}` 或设环境变量 `CONTEXT_TURBO_NO_DASHBOARD=1`（旧名 `CONTEXT_BUDGET_NO_DASHBOARD` 兼容）关闭自动启动。
- **插件段入口**：`plugin.json` 的 `interface.websiteUrl = "http://127.0.0.1:8765/"`，`defaultPrompt` 增加「打开 Context Turbo 统计后台」，插件页打开 Context Turbo 即可进入后台；同时新增 `keywords`（`turbo` / `dashboard`）。（后台入口优化后改为备用入口，主入口见下条「侧栏入口」。）
- **`assets/sidebar-entry.js` + `.mcp.json` + `hooks/scripts/{common,bootstrap,activate,mcp-server}.ps1`（侧栏入口）**：Codex 桌面端启动时由插件 MCP 服务 `context_turbo` 拉起后台注入进程，通过本机回环 CDP 把「统计后台」导航项注入左侧导航栏——克隆原生导航项类名/结构，柱状图图标 + 运行状态圆点（绿=运行中、灰=未启动、橙=启动中、红=失败），自适应插到「更多 / 插件」所在导航分组末尾；点击即执行 `dashboard.py --open`（必要时拉起后台）并打开 `http://127.0.0.1:8765/`。找不到导航锚点时回退为左下角设置行上方的固定入口；`.disabled` 可停用并移除入口。MCP 服务另提供工具 `context_turbo_dashboard`（`action: open/status`）。
- **向后兼容更名**：`_common.py` 新增 `CONTEXT_TURBO_*` 环境变量优先读取（旧 `CONTEXT_BUDGET_*` 兜底）、新配置键 `context_turbo_data_dir` / `context_turbo_store_dir`（旧 `context_budget_data_dir` / `context_budget_store_dir` 仍读取）、新指针文件 `$CODEX_HOME/context-turbo/store_path.txt`（旧指针仍读取）、Claude 自动卸载同时识别 `context-turbo` / `context-budget` 两种插件名与技能目录。
- **`tests/selftest.py`**：适配 v0.3.4-beta 新名与新默认目录；新增插件清单/市场/技能名检查、`hooks.json` 含 `dashboard_ensure` 检查、`dashboard.py --json` 聚合断言、`--dir`、HTTP 服务 `/` `/api/stats` `/api/health` 断言、`install.py --data-dir` 写新键并同步旧键、仅旧键配置仍生效等用例。

### Changed
- 版本号 `0.3.3` → `0.3.4-beta`（beta 预发布）：版本号、`plugin.json` 描述、`dashboard.py VERSION`、`dashboard.html` 页头版本、`sidebar-entry.js` 版本与注入校验（`activate.ps1`）、MCP `serverInfo.version`、`hooks.json` 描述、`config.toml.example`、`SKILL.md` / `adapters.md` / `system-prompt.md`、`README` / `CHANGELOG` 与自测断言统一为 `0.3.4-beta`。插件名 `context-budget` → `context-turbo`，目录 `plugins/context-budget` → `plugins/context-turbo`，插件内 skill 目录 `skills/context-budget` → `skills/context-turbo`（skill frontmatter `name: context-turbo`），marketplace `context-budget-local` → `context-turbo-local`，显示名 `Context Budget` → `Context Turbo`。
- 默认存储目录 `$CODEX_HOME/context-budget` → `$CODEX_HOME/context-turbo`，并在 Windows 标准安装下默认改到非系统盘 `<盘符>:\ContextTurbo`（优先 `D:\ContextTurbo`）；`install.py --data-dir` 写新键 `context_turbo_data_dir`（旧键存在时同步更新），`--reset-data-dir` 同时清理新旧指针文件；打印的安装指引更新为 `codex plugin add context-turbo@context-turbo-local` 并增加统计后台地址与 `dashboard.py --open` 提示。
- `hooks.json`：`SessionStart` 第一组新增 `dashboard_ensure.py`；statusMessage 统一为 `Context Turbo:`。hook 消息与日志前缀（`auto_compact_guard.py`、`post_tool_use.py`、`post_compact_guard.py`、`claude_guard.py`、`report.py`）统一改为 `Context Turbo` / `[context-turbo]`。
- `config/config.toml.example`：标题改为 Context Turbo v0.3.4-beta，存储目录示例改用 `context_turbo_data_dir` 并注明旧键兼容，新增 `# dashboard_port = 8765` 说明。
- **skill 合并（不再区分版本）**：删除仓库根 `universal/`，所有 AI 共用唯一一个 skill `context-turbo`（`plugins/context-turbo/skills/context-turbo/`，frontmatter `name: context-turbo`，版本 0.3.4-beta）。`SKILL.md` 合并两版规则：规则 2 同时兼容 `.codex/tmp/ctx` / `.tmp/ctx` / `%TEMP%/ctx` 与插件存储目录（`context_turbo_data_dir` 优先、旧键兼容），规则 5/6 兼容 `/compact` 与通用 AI，保留查询用量与压缩统计后台章节；`references/output.md`、`references/handoff.md` 取两版并集（`references/exploration.md` 两版相同）；新增 `prompts/compact-6sec.md`、`system-prompt.md`（第 0 条改为不加载 `context-turbo` skill）、`adapters.md`（路径统一指向 `plugins/context-turbo/skills/context-turbo/`，豆包安装改为拷该目录到 `…/DoubaoWork/skills/context-turbo/`，Cursor 规则名 `context-turbo.mdc`，保留 Claude/Anthropic 禁用说明）。
- 文档同步：`README.md`（标题、v0.3.4-beta 更新段、目录树、包内容表、快速开始、统计后台用法、升级提示 v0.3.3→v0.3.4-beta、说明与边界）、`skills/context-turbo/SKILL.md`（新名 + 后台统计章节 + 两版合并）、`skills/context-turbo/references/{output,handoff}.md`、`system-prompt.md`、`adapters.md`。
- **后台入口优化（侧栏导航项）**：统计后台主入口从插件页网站链接改为 Codex 桌面端左侧导航栏的常驻「统计后台」导航项（与「新聊天 / 插件 / 更多」同一导航栏、同款样式），插件页网站链接、默认提示词、MCP 工具与命令行降级为备用入口；`plugin.json` 增加 `mcpServers: "./.mcp.json"` 并更新描述。

### 更新原因
- 用户希望看到插件每次压缩到底省了多少、压缩了几次、自动压缩在什么水位触发、落盘占了多少空间，需要一个集中查看的后台，且入口放在 Codex 的插件页（插件段）。
- 插件页里的网站链接与默认提示词入口不够直观（插件页显示「网站 不可用」或点击直接进入试用会话），因此把后台入口放到左侧导航栏做成与原生一致的常驻导航项，一眼可见、一点即开，并自动适配导航栏布局。
- 原插件名 Context Budget 容易和系统「预算」概念混淆，更名为 Context Turbo 以突出「加速/节流」定位，同时保留全部旧配置、旧环境变量与旧存储目录的兼容，避免升级后丢数据或失效。
- 通用版此前仍叫 `context-budget`、与插件内 skill 分成两份维护，名称不一致且易出现两份规则漂移；合并为同一份 `context-turbo` skill 后，Codex 插件与其他 AI 共用同一套规则与文档，不再重复维护。
- 系统盘（C 盘）空间紧张，用户希望插件的落盘、日志与状态默认就不要放在系统盘，而是直接落到 D 盘等非系统盘；现在只要机器上存在可写的非系统盘，默认目录就自动选它（优先 D 盘），无需手动配置，只有没有可用非系统盘时才回退 `$CODEX_HOME/context-turbo`。
- 本轮改动量较大（更名 + 统计后台 + 侧栏入口 + 默认非系统盘存储），按用户要求将版本标记为 beta 预发布 `0.3.4-beta`，先验证一轮再转正式版。

## v0.3.3 — 2026-12-25

小更新：压缩落盘/日志/状态的存储目录可自定义，可放到非系统盘（如 `D:\CodexContextBudget`）。

### Added
- **`_common.py` 可配置存储目录**：新增 `default_data_dir` / `normalize_dir_arg` / `configured_data_dir` / `ensure_dir_writable`。`data_dir()` 解析优先级：① 环境变量 `CONTEXT_BUDGET_DATA_DIR`；② `config.toml` 根键 `context_budget_data_dir`（别名 `context_budget_store_dir`）；③ `$CODEX_HOME/context-budget/store_path.txt` 指针文件；④ 默认 `$CODEX_HOME/context-budget`。`spill/` 原文落盘、`metrics.jsonl`、`events.jsonl`、`settings.json`、`auto_compact_state.json` 全部跟随该目录；目录不存在自动创建，路径非法/不是目录/不可写时回退默认目录（hook 不崩溃）。支持 `~` 与环境变量展开、路径规范化。
- **`install.py --data-dir PATH`**：校验并创建 `PATH/spill/`，把 `settings.json` 写到 `PATH`，把 `context_budget_data_dir` 写入 `config.toml` 根键（改前备份 `.bak`，保留 CRLF 与 `[table]`，Windows 路径统一存成正斜杠），并写 `store_path.txt` 指针（`--no-config` 时也能生效）。路径不可用时打印 `[warn] ... falling back to default` 并回退默认目录。新增 `--reset-data-dir` 一键回到默认目录。`settings.json` 增加 `data_dir` 记录字段。
- **`report.py`**：改为复用 `_common.data_dir()`，跟随存储目录；新增 `--dir` 只打印当前存储目录；`--json` 摘要增加 `store_dir`。
- **`tests/selftest.py`**：新增存储目录用例（`--data-dir` 建目录+写配置键+路由 hooks/report、`CONTEXT_BUDGET_DATA_DIR` 覆盖并自动创建目录、不可用路径告警并回退默认目录）。

### Changed
- 版本号 `0.3.2` → `0.3.3`（小更新，不升 0.4.0）；`plugin.json`、`hooks.json` 描述更新。
- 文档同步：两份说明（根 `README.md` 与 `plugins/context-budget/README.md`）合并为一份根 `README.md`，删除 `plugins/context-budget/README.md`；`config/config.toml.example`、插件 `SKILL.md`、`references/output.md`、`universal/SKILL.md` 增加存储目录说明与升级提示。

### 更新原因
- 用户希望把压缩后内容（落盘原文、日志、状态）的存盘位置做成可自定义，可选非系统盘（D 盘 / E 盘等），不占系统盘。
- 原根 README 与插件 README 内容重复且各自维护，合并为一份便于阅读与同步；更新说明只描述插件功能与更新内容，不再标注测试环境/自测通过率等本机测试信息。

## v0.3.2 — 2026-12-23

小更新：移除 Claude Code 支持，新增 Claude/Anthropic 检测与自动卸载。

### Added
- **`hooks/scripts/claude_guard.py`**：注册在 `SessionStart`（任意启动/恢复/清屏/压缩）、`PreCompact`、`PostToolUse`、`UserPromptSubmit`。命中 Claude/Anthropic 时写 `events.jsonl` 的 `ClaudeDetected:uninstall` 并自动卸载；非 Claude 环境零输出、零日志、无额外 token。
- **`_common.py` 检测与卸载**：`detect_claude` 检查 `CLAUDECODE`、`CLAUDE_CODE_*`、`CLAUDE_CONFIG_DIR`、`ANTHROPIC_*` 环境变量、payload 的模型/代理/宿主字段、transcript 最新模型名及 `.claude` 路径；`auto_uninstall` 尝试 `codex plugin remove context-budget`，并删除验证为 context-budget 的已安装插件目录、`~/.claude/skills/context-budget`、`$CLAUDE_CONFIG_DIR/skills/context-budget`、`<cwd>/.claude/skills/context-budget`、`$CODEX_HOME/prompts/compact-6sec.md`、`settings.json`、`auto_compact_state.json`，保留 `metrics.jsonl` / `events.jsonl` 审计日志；Windows 文件被占用时使用延迟清理。
- **`install.py` 安装前检测**：检测到 Claude/Anthropic 时先卸载已有插件/技能残留并以退出码 2 拒绝安装。
- **文档移除 Claude 支持**：`universal/adapters.md` 删除 Claude Code 安装入口与聊天示例中的 Claude；根 README / 插件 README 同步移除并加入禁止说明。
- **`tests/selftest.py`** 从 50 项扩到 56 项：新增非 Claude 环境静默、`CLAUDECODE` 触发卸载假插件与假 Claude 技能目录、payload 中 Claude 模型触发、`install.py` 在 Claude 环境拒绝安装并卸载、文档无 Claude Code 入口、`hooks.json` 四类事件均注册守卫。

### Changed
- 版本号 `0.3.1` → `0.3.2`（小更新，不升 0.4.0）；`plugin.json` 与 `hooks.json` 描述更新；`hooks.json` 从 4 类事件扩展为 5 类事件（新增 `SessionStart` 通用守卫入口）。

### 更新原因
- 用户要求移除对克劳德（Claude）的支持，并在发现是 Claude 时自动卸载，与 v0.3.1 许可证中的 Claude/Anthropic 排除条款保持一致。

### 验证结果
- `tests/selftest.py`：**56/56 ALL PASS**（Linux 云主机与 Windows 均通过）。

## v0.3.1 — 2026-12-23

小更新：加入 1000 token 实时压缩闸门（规模闸门 + 有效性闸门），小轮次零成本直通，大轮次确认有收益才压缩。

### Added
- **`_common.py` 实时闸门工具**：`count_tokens`（有 `tiktoken` 用 `o200k_base`，无则 `chars/4` 兜底，纯 stdlib 可跑）、`count_tokens_fast`（超长输出 `len > threshold*16` 直接保守判超限，避免全量编码 64MB）、`realtime_threshold`（默认 1000，0 可关闭）、`min_save_tokens`（默认 50）、`min_save_ratio`（默认 0.20）、`summary_keep_chars`（默认 160）、`updated_tool_output_enabled`、`turn_gate_should_handoff`。
- **`post_tool_use.py` 两道闸门**：
  - 规模闸门：`tool_input + tool_response` token 合计 `<= 1000` 时保持原有行为（只记 metrics，stdout 0 字节，不落盘）。
  - 有效性闸门：`> 1000` 时先构造完整 hook stdout JSON（含转义与字段名）并计算 `new_tok`；仅当 `out_tok - new_tok >= max(50, 0.20 * out_tok)` 才落盘并替换，记录 `spilled_path` / `input_tokens` / `output_tokens` / `compressed_tokens` / `compressed: true`；收益不足则不落盘、不输出、不记 `compressed`。
  - 宿主差异：Codex 默认保持 stdout 0 字节且不做无效落盘；支持 `updatedToolOutput` 的 WorkBuddy CLI / CodeBuddy Code / IDE hooks 可通过 `CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT=1`、`settings.json` 的 `updated_tool_output: true` 或 payload `supports_updated_tool_output: true` 启用替换。
- **`install.py`**：新增 `--realtime-threshold N` / `--min-save-tokens N` / `--min-save-ratio R` / `--no-realtime-gate`，写入 `settings.json` 的 `realtime_compress_threshold` / `min_save_tokens` / `min_save_ratio`；`config.toml.example` 增加实时闸门注释。
- **通用版规则**：`universal/SKILL.md`、`universal/system-prompt.md`、`plugins/.../SKILL.md` 增加规则 `0. 实时压缩闸门`（≤1000 token 不加载 skill/不读 references/不写交接；超过且至少省 50 token 且 20% 才落盘/摘要/交接）；两份 `references/handoff.md` 同步闸门说明。
- **`tests/selftest.py`** 从 37 项扩到 50 项：新增 625 tok 静默、恰好 1000 tok 静默、Codex 宿主无 `updatedToolOutput` 保持静默且不落盘、5000 tok 压缩（完整 stdout JSON ≤300 tok、收益 ≥max(50,20%)、原文完整落盘、metrics 字段齐全）、`keep=4000` 无效压缩跳过（stdout 0、无落盘、无 `compressed`）、turn gate 低于阈值不交接/超过且有效才交接/无效不交接、install 写入闸门默认设置。

### Changed
- 版本号 `0.3.0` → `0.3.1`（小更新，不升 0.4.0）。
- 重新测量 `universal/` 7 个文件：7,224 字符 / 3,925 token（`o200k_base`）；仅 `SKILL.md` 1,386 字符 / 778 token（省 80.2%）；`SKILL.md` + 1 份 reference 省 66.7%–69.9%；`system-prompt.md` 745 字符 / 453 token（较 7 文件省 88.5%）。
- `universal/adapters.md` 与 `README.md` 的常驻成本、规则数与测试数按 v0.3.1 重测值更新。

### 更新原因
- v0.3 解决了水位到 50% 自动压缩，但日常小对话仍会先付 `SKILL.md` + reference 约 1,076 token 固定成本；新增 1000 token 实时闸门，让短问答零动作直通，只在长输出/长轮次真正有收益时压缩。
- 避免“为压而压”的负收益：先算完整 hook stdout JSON 的 token（含路径、头尾片段、字段名和转义），只有至少省 50 token 且省 20% 才落盘替换；省不了就原样放行、不落盘、不注入。
- Codex 的 `PostToolUse` 不支持 `updatedToolOutput`，因此默认继续零 stdout；把替换能力做成显式宿主开关，避免破坏现有兼容性和上下文。

### 验证结果
- `tests/selftest.py`：**50/50 ALL PASS**（Linux 云主机与 Windows 均通过；含 >4MB、CRLF、无效压缩跳过等边界）。
- 5000 token 稠密文本：完整 hook stdout JSON ≈263 token（≤300），净省 ≈4,737 token（≥94%）。

### Boundaries
- 摘要替换依赖宿主的 `updatedToolOutput` 支持；Codex 当前只记账、不替换工具输出（stdout 0 字节）。阈值设为 0 可关闭实时闸门。
- `PostToolUse` 仍然不截断、不回写原始工具输出；真正生效的替换只发生在支持该字段的宿主上。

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
  - 渐进披露按当前 `universal/` 7 个文件重新测量（6,145 字符 / 3,307 token）：仅 `SKILL.md` 省 81.7%，含 1 份 reference 省 66.0%–69.5%（替换旧的 9,770 字符 / 77%–88% 口径）。
  - 99.99% 节省改为三基线对照：`chars/4` 理论全量 1,031,700 → ~61；`o200k_base` 1,260,000 → 61（99.995%）；宿主默认落盘兜底 1,265 → 46（再省 96.4%，且统计更完整）。
  - 明确职责边界：hook 只记账，真正省 token 的是 `tool_output_token_limit` + `project_doc_max_bytes` + 渐进披露 / 落盘规则。
- `plugins/context-budget/README.md`：补升级后重跑 `/hooks` 提示、职责边界与 v0.2 修复说明。

### Tests
- `tests/selftest.py` 从 11 项扩到 20 项，新增：>4MB `PostToolUse` payload 字符数断言、坏 JSON 记 `tool_use_parse_error`、CRLF payload、`.gitattributes` LF 规则、20+ 次调用后 `report.py` 输出 ≤15 行。
- 版本号：`plugins/context-budget/.codex-plugin/plugin.json` `0.1.0` → `0.2.0`。

## v0.1.0

- 初始版本：Codex 插件（3 hooks + report.py + 六段压缩提示词 + 渐进披露 skill）、`universal/` 全 AI 通用版、`benchmarks/` 合成数据与流式统计脚本。
