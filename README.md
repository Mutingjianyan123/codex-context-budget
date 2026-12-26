# Context Turbo v0.3.4-beta（除 Claude 外的 AI 通用）

> v0.3.4-beta 起插件更名为 **Context Turbo**（原名 Context Budget，插件 id 由 `context-budget` 改为 `context-turbo`，marketplace 为 `context-turbo-local`）；旧配置键、旧环境变量与旧指针文件继续兼容。不再区分版本：所有 AI 共用同一个 skill `context-turbo`（`plugins/context-turbo/skills/context-turbo/`），原 `universal/` 已并入该目录。

给除 Claude / Anthropic 外的 AI 助手用的上下文节流工具包：一套让 AI 只把「结论 + 指针」留在上下文里的规则（`SKILL.md` / 系统提示词，含 1000 token 实时压缩闸门与 50% 自动压缩线），外加给 Codex 的插件封装（Claude 检测自动卸载 + 1000 token 实时闸门 + 自动把压缩阈值设为窗口 50% + 5 类零上下文成本 hooks + 报告脚本 + 可自定义存储目录 + **本地压缩统计后台**）与实测基准。**本项目禁止 Claude / Anthropic 及其代理使用，已移除 Claude Code 支持；检测到 Claude 会自动卸载。**

把「原文」留在磁盘，只让「结论 + 指针」进上下文。**1M token 级日志做统计：全量 `o200k_base` 实测 1,260,000 token → 流式摘要输出 46 token（含命令 61 token），省 99.995%；即使宿主已用「头 2K + 尾 2K」落盘兜底（1,265 token），本方案仍再省 96.4%，且统计结论完整。**

**v0.3.4-beta 更新**：① 插件更名为 **Context Turbo**（`context-turbo`），默认存储目录 Windows 标准安装（`CODEX_HOME` 为 `~/.codex`）改为非系统盘（优先 `D:\ContextTurbo`，D 不可写依次 `E:\ContextTurbo`…；无可用非系统盘、自定义 `CODEX_HOME` 或非 Windows 时为 `$CODEX_HOME/context-turbo`），配置键 `context_turbo_data_dir`、环境变量 `CONTEXT_TURBO_*`；旧名 `context-budget`、旧键 `context_budget_data_dir`、旧环境变量 `CONTEXT_BUDGET_*` 与旧指针文件全部向后兼容。② 新增**本地压缩统计后台**：`scripts/dashboard.py` + `assets/dashboard.html`，只监听 `127.0.0.1:8765`，统计累计节省 token、实时压缩次数与平均节省率、自动压缩触发次数与水位、PreCompact 压缩整理、落盘文件数与体积、近 14 天趋势、工具输出排行、最近压缩明细与事件时间线、生效阈值与存储目录；每 5 秒自动刷新，无数据时显示空态提示。③ 后台入口在 **Codex 桌面端左侧导航栏**：在「新聊天 / 插件 / 更多」下方自适应注入一个与原生一致的「统计后台」导航项（柱状图图标 + 运行状态圆点），点击即拉起本地后台并在浏览器打开 `http://127.0.0.1:8765/`；由 `.mcp.json` 的本地 MCP 服务 `context_turbo`（`context_turbo_dashboard` 工具）在 Codex 启动时拉起后台注入进程，仅 Windows 桌面端在启用本机调试端口时生效。插件页网站链接、默认提示词「打开 Context Turbo 统计后台」、命令行 `dashboard.py --open` 继续作为备用入口；新增 `SessionStart` 钩子 `dashboard_ensure.py` 静默拉起后台服务（不占上下文，可在 `settings.json` 写 `{"dashboard_auto_start": false}` 或设 `CONTEXT_TURBO_NO_DASHBOARD=1` 关闭）。④ **skill 合并**：原 `universal/` 并入 `plugins/context-turbo/skills/context-turbo/`，不再区分版本，所有 AI 共用同一个 skill `context-turbo`（版本 0.3.4-beta），`adapters.md`、`system-prompt.md`、`prompts/compact-6sec.md` 同放该目录；其他 AI 直接拷这个目录即可。

## 支持哪些 AI

| 工具 | 用法（统一 skill 目录：`plugins/context-turbo/skills/context-turbo/`） |
|---|---|
| OpenAI Codex CLI / ChatGPT 桌面（Codex 模式） | 本仓库当本地 marketplace 安装（`plugins/context-turbo/`，带 hooks，自动加载统一 skill） |
| Cursor / Windsurf / Cline / Continue | 把 `plugins/context-turbo/skills/context-turbo/system-prompt.md` 放进 rules / custom instructions |
| Gemini CLI | 把 `plugins/context-turbo/skills/context-turbo/system-prompt.md` 追加到 `GEMINI.md` |
| 豆包办公（Doubao Work） | 拷 `plugins/context-turbo/skills/context-turbo/` 整个目录到 `…/DoubaoWork/skills/context-turbo/` |
| 其他任意 AI 聊天窗口（ChatGPT / Gemini / Kimi / 通义 / 文心…） | 首条消息粘贴 `plugins/context-turbo/skills/context-turbo/system-prompt.md` |

完整安装表见 [plugins/context-turbo/skills/context-turbo/adapters.md](plugins/context-turbo/skills/context-turbo/adapters.md)。

```
context-turbo/
├── plugins/context-turbo/               # Codex 插件（hooks + dashboard.py/assets + report.py + install.py + selftest.py）
│   └── skills/context-turbo/            # ★ skill（所有 AI 共用，不区分版本，Name context-turbo）
│       ├── SKILL.md                     # skill（渐进披露：按需只读 1 份 reference）
│       ├── references/{output,exploration,handoff}.md
│       ├── prompts/compact-6sec.md      # 六段交接提示词
│       ├── system-prompt.md             # 任意聊天 AI 直接粘贴的 8 条规则（0 为总闸门）
│       └── adapters.md                  # 各平台安装方法
├── .agents/plugins/marketplace.json     # Codex 本地 marketplace 清单
├── .gitattributes                       # 固定 LF，避免跨平台 clone 后 hook 反复重信任
└── benchmarks/                          # 复现测试数据：gen_bigdata.py / stream_summary.py
```

## 快速开始

**任意 AI 聊天窗口 / 自定义指令**：复制 [`plugins/context-turbo/skills/context-turbo/system-prompt.md`](plugins/context-turbo/skills/context-turbo/system-prompt.md) 粘贴即可（常驻仅 453 token，含 1000 token 实时压缩闸门与 50% 自动压缩线）。

**豆包 / 其他支持 skills 的工具**：把 `plugins/context-turbo/skills/context-turbo/` 整个目录拷到对应 skills 目录并保持目录名 `context-turbo`（**不包含 Claude Code**）。

**Codex（带 hooks 的完整版）**：

```bash
cd codex-context-budget
codex                                  # 在这个目录启动，Codex 会读到 .agents/plugins/marketplace.json
# 会话里输入 /plugins → 安装 Context Turbo → 开新会话
# 或者：codex plugin add context-turbo@context-turbo-local
```

也可以把插件并入你自己的仓库：把 `plugins/context-turbo/` 复制到 `<你的仓库>/plugins/context-turbo/`，并在 `<你的仓库>/.agents/plugins/marketplace.json` 的 `plugins` 数组里加一条：

```json
{
  "name": "context-turbo",
  "source": { "source": "local", "path": "./plugins/context-turbo" },
  "policy": { "installation": "AVAILABLE", "authentication": "ON_INSTALL" },
  "category": "Productivity"
}
```

装完后（必做两步）：

1. `/hooks` → 审阅并信任 Context Turbo 的 5 类 hook 事件（`SessionStart` 含 `compact` / `PreCompact` / `PostToolUse` / `UserPromptSubmit`）；改动脚本后要重新信任。
2. `python3 plugins/context-turbo/scripts/install.py` → 复制压缩提示词，把 `~/.codex/config.toml` 里的 `model_auto_compact_token_limit` 设为 `model_context_window × 50%`（默认 50%，可用 `--auto-compact-percent` 调整；改前备份 `config.toml.bak`，保留 CRLF 与 `[table]` 内原有键），并写入存储目录的 `settings.json`（实时闸门默认 1000 / 50 / 0.20；Windows 标准安装存储目录默认在非系统盘 `D:\ContextTurbo`，否则 `~/.codex/context-turbo`）。可调参数：`--auto-compact-percent`、`--realtime-threshold N`、`--min-save-tokens N`、`--min-save-ratio R`、`--no-realtime-gate`、`--no-config`、`--data-dir D:\CodexContextBudget`（自定义存储目录；默认已在非系统盘）、`--reset-data-dir`。
3. 其余推荐 key（`experimental_compact_prompt_file`、`tool_output_token_limit = 6000` 等）按 `config/config.toml.example` 合并进 `~/.codex/config.toml`（改完新开会话生效）。
4. 看压缩统计：在 Codex 桌面端**左侧导航栏**点「更多」所在导航区下方注入的「**统计后台**」导航项（带运行状态圆点；点一下自动拉起后台并在浏览器打开 `http://127.0.0.1:8765/`）。备用入口：插件页 Context Turbo 的网站链接 `http://127.0.0.1:8765/`、默认提示词「打开 Context Turbo 统计后台」、MCP 工具 `context_turbo_dashboard`（`action: open/status`），或命令行 `python3 plugins/context-turbo/scripts/dashboard.py --open`。后台服务由 `SessionStart` 钩子 `dashboard_ensure.py` 在会话启动时静默拉起，首次点开入口时通常已在运行；端口被占用会自动顺延并打印实际地址。左侧导航项由插件自带 MCP 服务 `context_turbo`（`.mcp.json`）在 Codex 启动时拉起后台注入进程实现，仅 Windows 桌面端且已启用本机调试端口时注入；没有调试端口或窗口布局不匹配时自动退回其它入口。

> **升级提示（v0.3.3 → v0.3.4-beta）**：插件改名 `context-turbo`（marketplace `context-turbo-local`）、默认存储目录改为非系统盘 `D:\ContextTurbo`（Windows 标准安装；否则 `$CODEX_HOME/context-turbo`），新增统计后台（`dashboard.py`、`assets/dashboard.html`、`dashboard_ensure.py`）与左侧导航栏入口（`.mcp.json`、`assets/sidebar-entry.js`、`hooks/scripts/{common,bootstrap,activate,mcp-server}.ps1`）并改动 `hooks.json`、`_common.py`、`install.py`、`report.py`。升级后请重新 `/plugins` 安装 `Context Turbo`（旧 `context-budget` 可用 `codex plugin remove context-budget` 移除）、重新 `/hooks` 信任，并重启 Codex 让新的 MCP 服务拉起侧栏入口；再跑一次 `install.py`（已用过 `--data-dir` 的，旧配置键 `context_budget_data_dir` 与旧指针文件会被自动识别，`install.py` 会补写新键 `context_turbo_data_dir`）。旧数据目录里的 `metrics.jsonl` / `events.jsonl` / `spill/` 不用搬，后台直接读取同一存储目录。**skill 合并**：原 `universal/` 已并入 `plugins/context-turbo/skills/context-turbo/`，不再区分版本；若之前把 `universal/` 拷到 `…/skills/context-budget/`（或 `~/.codex/skills/context-budget/`），删掉旧副本并把 `plugins/context-turbo/skills/context-turbo/` 拷成 `…/skills/context-turbo/` 即可。

> **升级提示（v0.3.2 → v0.3.3）**：存储目录可自定义（`--data-dir PATH`、`--reset-data-dir`），旧日志需要迁移时把 `metrics.jsonl` / `events.jsonl` / `spill/` 拷到新目录。

> **升级提示（v0.3.1 → v0.3.2）**：新增 `claude_guard.py` 与自动卸载逻辑，改动 `hooks.json`、`_common.py`、`install.py`，升级后请重新执行 `/hooks` 并信任；检测到 Claude 时会自动卸载已安装的插件/技能目录、压缩提示词与设置（保留 metrics/events 日志），并在 `events.jsonl` 记录 `ClaudeDetected:uninstall`。v0.3.1 的实时闸门、v0.3.0 的 50% 自动压缩与 v0.2 的 >4MB 截断修复保留；如果 `report.py` 显示 0 次或报告为空，先重跑 `/hooks`。

## 怎么用

平时不用管——安装后 Codex 会在上下文用到 50% 时自动压缩；小轮次（输入+输出 ≤1000 token）不触发任何 skill / 落盘。主动调用可以说：

- “用 Context Turbo 压一下当前上下文再继续”
- “查一下这次会话的上下文用量 / 工具输出都花在哪”（Codex 会跑 `scripts/report.py`）
- “打开 Context Turbo 统计后台”（点击 Codex 左侧导航栏的「统计后台」，或打开本地统计后台 `http://127.0.0.1:8765/`；也可以自己运行 `dashboard.py --open`）

统计后台命令行：

```bash
python3 plugins/context-turbo/scripts/dashboard.py            # 前台启动，默认 http://127.0.0.1:8765/
python3 plugins/context-turbo/scripts/dashboard.py --open     # 确保后台服务在跑并打开浏览器
python3 plugins/context-turbo/scripts/dashboard.py --ensure   # 只确保后台服务在跑，打印 URL
python3 plugins/context-turbo/scripts/dashboard.py --json     # 直接打印统计 JSON（给脚本/Agent 用）
python3 plugins/context-turbo/scripts/dashboard.py --dir      # 打印当前存储目录
python3 plugins/context-turbo/scripts/dashboard.py --stop     # 停止后台服务
```

后台是纯 Python 标准库的本地 HTTP 服务：只绑定 `127.0.0.1`，页面为单文件内联 CSS/JS（无外链 CDN），数据只读存储目录里的 `metrics.jsonl` / `events.jsonl` / `spill/` / `auto_compact_state.json` / `settings.json`，不上传任何内容。端口默认 8765（`--port` 或 `CONTEXT_TURBO_DASHBOARD_PORT` 可改，被占用时自动顺延）；后台状态与 PID 写在存储目录的 `dashboard.json`。

手动压缩仍然可用：`/compact`（生成六段交接摘要）。

## 包内容

| 路径 | 作用 |
|---|---|
| `plugins/context-turbo/skills/context-turbo/SKILL.md` | **skill 本体**（Name `context-turbo`，所有 AI 共用，不区分版本）：规则 0 实时闸门；按需只读一份 references、先 `rg` 后读、大输出落盘、脏活外派、50% 自动压缩线与自然节点压缩；含查询用量与压缩统计后台说明 |
| `plugins/context-turbo/skills/context-turbo/references/*.md` | `output.md`（落盘与瘦身写法，含非系统盘存储目录说明）、`exploration.md`（勘查与子代理回执）、`handoff.md`（六段交接、闸门与压缩后自查） |
| `plugins/context-turbo/skills/context-turbo/prompts/compact-6sec.md` | 六段交接提示词（与插件根 `prompts/compact-6sec.md` 同款） |
| `plugins/context-turbo/skills/context-turbo/system-prompt.md` | 任意 AI 直接粘贴的 8 条规则（0 为总闸门，含 1000 token 实时闸门与 50% 自动压缩） |
| `plugins/context-turbo/skills/context-turbo/adapters.md` | 各平台安装方法 |
| `plugins/context-turbo/hooks/hooks.json` | 注册 5 类 hook 事件：`SessionStart`（任意启动 + `compact`）检测 Claude + 拉起统计后台 + 注入压缩后清单；`PreCompact` 检测 Claude + 记录压缩与用量；`PostToolUse` 检测 Claude + 实时闸门 + 记工具输出大小 + 检测 50% 水位；`UserPromptSubmit` 检测 Claude + 兜底提醒 |
| `plugins/context-turbo/hooks/scripts/claude_guard.py` | Claude/Anthropic 守卫：命中即记录 `ClaudeDetected:uninstall` 并自动卸载插件/Claude 技能目录/提示词/设置；非 Claude 环境无输出 |
| `plugins/context-turbo/hooks/scripts/post_tool_use.py` | 两道闸门：≤1000 token 保持原行为；>1000 且有效性通过才落盘/替换（宿主支持 `updatedToolOutput` 时） |
| `plugins/context-turbo/hooks/scripts/_common.py` | 公共工具：token 计数（`o200k_base` / `chars/4` 兜底）、`count_tokens_fast`、实时闸门阈值/收益设置、宿主能力判断、Claude 检测与自动卸载、auto-compact 工具、可自定义存储目录解析（`data_dir` / `configured_data_dir` / `ensure_dir_writable`） |
| `plugins/context-turbo/hooks/scripts/auto_compact_guard.py` | 读取 transcript 最新 `token_usage_record`，超过 50% 记 `AutoCompact:trigger`；原生阈值未配置时才在 `UserPromptSubmit` 注入一次六段交接提醒 |
| `plugins/context-turbo/scripts/report.py` | 读取存储目录（默认：Windows 标准安装为非系统盘 `D:\ContextTurbo`，否则 `~/.codex/context-turbo/`；跟随 `context_turbo_data_dir` / `CONTEXT_TURBO_DATA_DIR`，兼容旧键）日志，打印工具输出排行与压缩次数（≤15 行）；`--dir` 只打印当前存储目录 |
| `plugins/context-turbo/scripts/dashboard.py` | 本地压缩统计后台（stdlib only）：聚合 metrics/events/spill/settings/auto_compact_state 为统计 JSON，HTTP 服务默认 `127.0.0.1:8765`，提供 `/`、`/api/stats`、`/api/health`、`/api/refresh`；支持 `--open` / `--ensure` / `--daemon` / `--stop` / `--json` / `--dir` / `--host` / `--port` |
| `plugins/context-turbo/assets/dashboard.html` | 统计后台单文件页面（内联 CSS/JS、无外链）：8 个 KPI 卡、近 14 天压缩趋势图、自动压缩水位表与触发列表、最近压缩明细表、工具输出排行、最近事件时间线、阈值与存储信息；空态提示 + 每 5 秒自动刷新 |
| `plugins/context-turbo/hooks/scripts/dashboard_ensure.py` | `SessionStart` 钩子：静默拉起本地统计后台（detached、仅 127.0.0.1），不产生任何 stdout；`dashboard_auto_start: false` 或 `CONTEXT_TURBO_NO_DASHBOARD=1` 可禁用 |
| `plugins/context-turbo/.mcp.json`、`hooks/scripts/mcp-server.ps1` | 插件自带本地 MCP 服务 `context_turbo`（工具 `context_turbo_dashboard`，`action: open/status`）：Codex 启动时顺带拉起侧栏入口注入进程，也可用来打开或查看统计后台状态 |
| `plugins/context-turbo/hooks/scripts/bootstrap.ps1`、`hooks/scripts/activate.ps1`、`hooks/scripts/common.ps1` | 侧栏入口注入进程（Windows，仅本机回环 CDP）：等待 Codex 本机调试端口 → 注入 `sidebar-entry.js` → 轮询点击与后台健康状态，点击时执行 `dashboard.py --open` 并回写「运行中/失败」状态；支持 `-Open`（打开后台）、`-Check`（查看注入与运行状态） |
| `plugins/context-turbo/assets/sidebar-entry.js` | 侧栏「统计后台」导航项：克隆原生导航项样式与图标位，柱状图图标 + 运行状态圆点，自适应插入「更多 / 插件」所在导航分组末尾；找不到导航锚点时回退为左下角工具栏上方的固定入口 |
| `plugins/context-turbo/scripts/install.py` | 复制六段压缩提示词；把 `model_auto_compact_token_limit` 设为窗口的 50%（备份 `config.toml.bak`）；写 `settings.json`（含实时闸门默认 1000 / 50 / 0.20）；`--data-dir PATH` 切换存储目录到非系统盘、`--reset-data-dir` 回默认（非系统盘） |
| `plugins/context-turbo/prompts/compact-6sec.md` | 六段压缩提示词，配合 `experimental_compact_prompt_file` 使用 |
| `plugins/context-turbo/config/config.toml.example` | 推荐配置片段（50% 阈值、实时闸门、工具输出上限、`context_turbo_data_dir` 示例等） |
| `plugins/context-turbo/tests/selftest.py` | 自测脚本：用临时 `CODEX_HOME` 跑一遍所有 hook、Claude 自动卸载、自动压缩、实时闸门、install、report、统计后台与更名兼容 |
| `plugins/context-turbo/.codex-plugin/plugin.json`、`hooks/hooks.json`、`.mcp.json` | 插件清单与版本号（名称 `context-turbo`，当前 0.3.4-beta；含 `mcpServers: ./.mcp.json`） |
| `benchmarks/` | 合成数据与流式统计脚本（`gen_bigdata.py` / `stream_summary.py`） |

## 实测数据

token 口径用 `tiktoken` 的 `o200k_base` 复测，并保留 `chars/4` 理论上界做对照。合成数据由 `benchmarks/gen_bigdata.py` 生成，每行 69 字节（`000000,INFO,ok,latency_ms=0,payload=xxx…`）。

| 测试文件 | 行数 | 大小 | 全量 token（`o200k_base`） | chars/4 估算 |
|---|---:|---:|---:|---:|
| `bigdata-1m-tokens.log` | 60,000 | 4,126,800 字节（≈4.13 MB） | **1,260,000** | 1,031,700 |
| `bigdata-1m-rows.log` | 1,000,000 | 68,780,000 字节（≈65.6 MB） | **21,000,000** | 17,195,000 |

### 1）想一次性塞进 1M token 会怎样（工具输入上限）

| 尝试 | 结果 |
|---|---|
| 终端一次性输出 4.13 MB 文件 | 被宿主自动落盘（`system/tool-results/bash_A4D55E0B6C45.txt`），只回显**头 2K + 尾 2K 字符**（4,000 字符 ≈ 1,265 token，约 0.1%） |
| `Read` 工具一次读 2000 行 | 被拒绝：`File content (34390 tokens) exceeds maximum allowed tokens (25000)` |
| 终端输出 2000 行（139,560 字节） | 同样落盘，只回显头尾 |
| 终端输出 500 行（34,400 字节） | 直接完整进入上下文（≈8.6K token）——能直入的最大档位 |

**结论**：单次工具结果上限约 **25,000 token**（`Read` 硬限）；终端 stdout 超过数万字节会被自动落盘兜底。1M token 不可能一次进上下文。

### 2）按 Context Turbo 规则（落盘 + 流式）实测

同一道题：统计 行数 / ok·err / latency 合计 / 最大值 / 前 3 条。用 `benchmarks/stream_summary.py`（598 字符，一次性成本 ≈150 token，可复用）。

| 文件 | 耗时 | 上下文内输出 | 输出 token（`o200k_base`） | 含命令合计 |
|---|---:|---|---:|---:|
| `bigdata-1m-tokens.log` | 0.12–0.29 s | `lines=60000 ok=60000 err=0 sum=14970000 max=499@000499 top3=[(499,'059999'),(499,'059499'),(499,'058999')]`（111 字符） | 46 | 61（命令 15） |
| `bigdata-1m-rows.log` | 0.68–0.95 s | `lines=1000000 ok=1000000 err=0 sum=249500000 max=499@000499 top3=[(499,'999999'),(499,'999499'),(499,'998999')]`（116 字符） | 48 | 63（命令 15） |

三个对照基线一起看更诚实：

| 对照基线 | 进上下文 token | 流式摘要 token | 实际节省 |
|---|---:|---:|---:|
| 理论全量（`chars/4` 估算） | 1,031,700 | ~61 | 99.99% |
| 全量真实 tokenizer（`o200k_base`） | 1,260,000 | 61 | **99.995%** |
| 宿主默认落盘兜底（头 2K + 尾 2K，4,000 字符） | 1,265 | 46（纯输出） | **96.4%**，且统计结论更完整 |

1M 行文件按真实 tokenizer：21,000,000 → 63 token（约 99.999%）；按 `chars/4` 为 17,195,000 → 约 99.999%。

**结论**：即使宿主已经做头尾截断兜底，本方案仍可再省约 96%，并给出完整统计与落盘记录。

### 3）skill 渐进披露的成本（统一前 `universal/` 7 个文件，`o200k_base` 实测）

| 加载方式 | 字符数 | token | 相对全量 7 文件 |
|---|---:|---:|---:|
| 把整个技能包 7 个文件一次全读 | 7,224 | 3,925 | — |
| 只读 `SKILL.md`（触发时才读） | 1,386 | 778 | 省 **80.2%** |
| `SKILL.md` + `references/output.md` | 2,424 | 1,294 | 省 **67.0%** |
| `SKILL.md` + `references/exploration.md` | 1,977 | 1,181 | 省 **69.9%** |
| `SKILL.md` + `references/handoff.md` | 2,228 | 1,308 | 省 **66.7%** |

- 结论：**仅 `SKILL.md` 省约 80.2%；按需带 1 份 reference 省约 67%–70%**；3 份 reference 只在对应场景读一份。
- 更轻的常驻方案：只贴 `plugins/context-turbo/skills/context-turbo/system-prompt.md`（745 字符 / 453 token，含 1000 token 实时闸门与 50% 自动压缩线）；触发时按需读 1 份 reference（403–516 token），`SKILL.md`（778 token）可选。相比 7 文件全读（3,925 token），`system-prompt + 1 份 reference`（856–983 token）省 75.0%–78.2%。
- **v0.3.1 实时闸门**：本轮输入 + 输出 ≤1000 token 时直接回答，连 `SKILL.md` 都不加载（小对话不再倒贴约 1,076 token 的 skill 成本）；超过 1000 token 时，只有压缩后至少省 50 token 且省 20% 才落盘/摘要/交接，否则原样回答。

### 4）hooks：Claude 自动卸载、实时压缩闸门与自动压缩（50%）

- **Claude/Anthropic 检测与自动卸载（v0.3.2）**：`claude_guard.py` 在 `SessionStart`（含启动/恢复/清屏/压缩）、`PreCompact`、`PostToolUse`、`UserPromptSubmit` 运行。检测 `CLAUDECODE` / `CLAUDE_CODE_*` / `CLAUDE_CONFIG_DIR` / `ANTHROPIC_*` 环境变量、payload 中的 `model`/`agent`/`host`/`provider` 等字段、transcript 最新模型名，以及 `.claude` 路径。命中后会：① 写 `events.jsonl` 事件 `ClaudeDetected:uninstall`（stdout 仍 0 字节）；② 尝试 `codex plugin remove context-budget`；③ 删除已安装的 context-budget 插件目录（仅当 `PLUGIN_ROOT` / `CONTEXT_BUDGET_PLUGIN_ROOT` 验证为 context-budget）及 `~/.claude/skills/context-budget`、`$CLAUDE_CONFIG_DIR/skills/context-budget`、当前项目 `.claude/skills/context-budget`；④ 删除 `~/.codex/prompts/compact-6sec.md` 与 `settings.json` / `auto_compact_state.json`；保留 `metrics.jsonl` / `events.jsonl` 供审计。`install.py` 安装前做同样检测，命中即拒绝安装并返回退出码 2。非 Claude 环境零输出、零日志、无额外 token。
- **1000 token 实时压缩闸门（v0.3.1）**：`PostToolUse` 先算 `tool_input + tool_response` 的 token。① 规模闸门：合计 ≤1000 token → 保持原行为（只记 metrics，stdout 0 字节，不落盘）；② 有效性闸门：>1000 token 时，先构造完整 hook stdout JSON 并计算 `new_tok`，仅当 `out_tok - new_tok >= max(50, 0.20 * out_tok)` 才落盘 + 替换，并记 `spilled_path` / `input_tokens` / `output_tokens` / `compressed_tokens` / `compressed: true`；省不了就原样放行（stdout 0、不落盘、不记 `compressed`）。
- **宿主边界**：Codex 的 `PostToolUse` 不支持 `updatedToolOutput`，默认保持 **stdout 0 字节**且不做无效落盘；支持该字段的 WorkBuddy CLI / CodeBuddy Code / IDE hooks 可通过 `CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT=1`、`settings.json` 的 `"updated_tool_output": true` 或 payload `supports_updated_tool_output: true` 启用替换（输出 `hookSpecificOutput.updatedToolOutput`）。阈值设 0 / `--no-realtime-gate` 可关闭。
- **职责边界**：Codex 下 `PostToolUse` **只记账，不截断、不回写工具输出**；真正节省 token 的是 `tool_output_token_limit` + `project_doc_max_bytes` + 渐进披露 / 落盘规则 + 原生自动压缩（以及支持 `updatedToolOutput` 宿主上的实时替换）。只装 hook 不会自动省 token。
- **50% 自动压缩（v0.3.0 保留）**：`install.py` 把 `model_auto_compact_token_limit` 设为 `model_context_window × 50%`（1M 窗口 → `500000`，272k 窗口 → `136000`；改前备份 `config.toml.bak`，保留 CRLF 与 `[table]` 内原有键），并写 `settings.json`（含 `realtime_compress_threshold = 1000` / `min_save_tokens = 50` / `min_save_ratio = 0.20`）。真正执行压缩的是 Codex 原生自动压缩；hooks API 没有「直接触发压缩」的接口。`auto_compact_guard.py` 读取会话 transcript 最新 `token_usage_record.payload.usage.total_tokens` 做二次检测：跨过 50% 时记 `AutoCompact:trigger`（只记一次，`PostToolUse` stdout 仍为 0 字节）；原生阈值已配置在 50% 时不再注入额外 token，若未配置则在下一次 `UserPromptSubmit` 注入一次六段交接兜底提醒。压缩后 `SessionStart(compact)` 会重置计数，可再次触发。
- **可自定义存储目录（v0.3.3）**：`_common.data_dir()` 按 `CONTEXT_TURBO_DATA_DIR` → `config.toml` 根键 `context_turbo_data_dir` → `$CODEX_HOME/context-turbo/store_path.txt` → 默认目录解析（Windows 标准安装取首个可写非系统盘下的 `ContextTurbo`，如 `D:\ContextTurbo`；无可用非系统盘、自定义 `CODEX_HOME` 或非 Windows 时为 `$CODEX_HOME/context-turbo`）；`install.py --data-dir PATH` 创建 `PATH/spill/`、写 `settings.json` 到 `PATH`、把路径写进 `config.toml` 根键并写指针文件；不可用时告警回退默认目录。`report.py --dir` 输出当前存储目录。
- Codex 下 `PostToolUse` / `PreCompact` 的 stdout 为 **0 字节**（零上下文成本）；`SessionStart(compact)` 只在压缩后注入 163 字符清单（`o200k_base` 113 token）。
- **v0.2.0 修复保留**：stdin 分块读取、上限 64MB；>4MB 的工具输出不再被 4MB 截断导致 JSON 解析失败。解析失败记为 `tool_use_parse_error`（带 `bytes` / `truncated`），不再误记成 `chars=2`，告警只走 stderr。

### 5）复现

```bash
python3 benchmarks/gen_bigdata.py <tmpdir>     # 生成两份合成日志
python3 benchmarks/stream_summary.py <tmpdir>/bigdata-1m-tokens.log
python3 benchmarks/stream_summary.py <tmpdir>/bigdata-1m-rows.log
python3 plugins/context-turbo/tests/selftest.py    # 自测脚本：hooks / 自动压缩 / 实时闸门 / Claude 卸载 / 存储目录
```

## 说明与边界（v0.3.4-beta）

- **更名与向后兼容（v0.3.4-beta）**：插件 id、目录、skill 名改为 `context-turbo`，marketplace 为 `context-turbo-local`，显示名 `Context Turbo`；默认存储目录：Windows 标准安装为 `D:\ContextTurbo`（非系统盘，取首个可写的 D/E/… 盘），否则 `$CODEX_HOME/context-turbo`。`_common.py` 解析配置时新名优先、旧名兜底：环境变量先读 `CONTEXT_TURBO_*` 再读 `CONTEXT_BUDGET_*`；`config.toml` 先读 `context_turbo_data_dir` / `context_turbo_store_dir` 再读 `context_budget_data_dir` / `context_budget_store_dir`；指针文件先读 `$CODEX_HOME/context-turbo/store_path.txt` 再读 `$CODEX_HOME/context-budget/store_path.txt`。`install.py --data-dir` 写新键 `context_turbo_data_dir`，若旧键存在则同步更新；Claude 自动卸载同时识别 `context-turbo` 与 `context-budget` 两种插件名/技能目录/设置路径（`codex plugin remove` 两个名字都尝试）。**skill 合并（v0.3.4-beta）**：原 `universal/` 已删除，不再区分版本，所有 AI 共用同一份 skill `plugins/context-turbo/skills/context-turbo/`（Name `context-turbo`，版本 0.3.4-beta），`adapters.md`、`system-prompt.md`、`prompts/compact-6sec.md` 一并收进该目录。
- **压缩统计后台（v0.3.4-beta）**：`scripts/dashboard.py` 为纯标准库本地 HTTP 服务（`ThreadingHTTPServer`），默认绑定 `127.0.0.1:8765`（`--host` / `--port` 或 `CONTEXT_TURBO_DASHBOARD_PORT`，被占用时自动顺延并写 `dashboard.json` 状态/PID）。数据源是存储目录里的 `metrics.jsonl`（`tool_use` 与 `compressed: true` 记录）、`events.jsonl`（`PreCompact` / `AutoCompact:trigger` / `AutoCompact:reset` / `ClaudeDetected:uninstall`）、`spill/`、`auto_compact_state.json`、`settings.json`，无数据时页面显示空态提示。接口：`GET /`（页面）、`GET /api/stats`（统计 JSON）、`GET /api/health`（`{ok, app, version, store_dir}`）、`POST /api/refresh`；`--json` 可直接打印统计、`--dir` 打印存储目录、`--open` 拉起并开浏览器、`--ensure` 只拉起并打印 URL、`--stop` 按状态文件停止后台。`hooks/scripts/dashboard_ensure.py` 在 `SessionStart` 静默拉起后台（stdout 0 字节，1.2 秒等待上限；`settings.json` 的 `dashboard_auto_start: false` 或 `CONTEXT_TURBO_NO_DASHBOARD=1` 可禁用）。**侧栏入口（v0.3.4-beta）**：Codex 桌面端左侧导航栏在「更多 / 插件」所在导航分组末尾注入一个与原生导航项同款的「统计后台」入口（柱状图图标 + 运行状态圆点：绿=后台运行中，灰=点击后启动，橙=启动中，红=上次失败），点击后由后台注入进程运行 `dashboard.py --open`（必要时拉起本地后台）并打开 `http://127.0.0.1:8765/`。注入进程由插件 `.mcp.json` 的 `context_turbo` MCP 服务在 Codex 启动时经 `bootstrap.ps1` 拉起，`activate.ps1` 通过本机回环 CDP（`--remote-debugging-port`，仅 127.0.0.1）把 `assets/sidebar-entry.js` 注入到 `app://` 页面：克隆原生导航项类名与结构，图标位替换为柱状图 SVG；找不到「更多/插件/技能」等导航锚点时自动回退为左下角设置行上方的固定入口；`entry` 状态与点击通过 `window.__CONTEXT_TURBO_NAV__` 与注入进程同步。插件目录写 `.disabled` 文件后停止注入并移除入口。非 Windows 平台、未开启本机调试端口或页面结构变化导致无法注入时，入口自动退回插件页网站链接 `interface.websiteUrl = "http://127.0.0.1:8765/"`、默认提示词「打开 Context Turbo 统计后台」、MCP 工具 `context_turbo_dashboard` 或命令行 `dashboard.py --open`。
- **可自定义存储目录（v0.3.3，v0.3.4-beta 起改用新键名）**：`data_dir()` 解析顺序：① `CONTEXT_TURBO_DATA_DIR`（旧 `CONTEXT_BUDGET_DATA_DIR`）环境变量；② `config.toml` 根键 `context_turbo_data_dir`（别名 `context_turbo_store_dir`、旧 `context_budget_data_dir` / `context_budget_store_dir`）；③ `$CODEX_HOME/context-turbo/store_path.txt`（旧 `$CODEX_HOME/context-budget/store_path.txt`）指针文件；④ 默认目录：Windows 标准安装（`CODEX_HOME` 指向 `~/.codex`）取首个可写非系统盘下的 `ContextTurbo`（如 `D:\ContextTurbo`，D 不可写依次试 E、F…），其余情况为 `$CODEX_HOME/context-turbo`；指针文件 `store_path.txt` 始终在 `$CODEX_HOME/context-turbo/`。`install.py --data-dir PATH` 会创建 `PATH/spill/`、写 `settings.json` 到 `PATH`、把 `context_turbo_data_dir = "D:/CodexContextBudget"` 写进 `config.toml` 根键（改前备份 `.bak`，CRLF 保留，Windows 路径统一存正斜杠）并写指针文件；`--no-config` 时只写指针文件。路径会做 `~`/环境变量展开与规范化；不是目录、无法创建或不可写时打印 `[warn] ... falling back to default` 并回退默认目录，hook 仍以退出码 0 正常跑完。`report.py --dir` / `dashboard.py --dir` 可查看当前生效目录。`settings.json` 里的 `data_dir` 字段仅作记录，实际以解析结果为准。
- **Claude 自动卸载**：`claude_guard.py` 在 `SessionStart`（所有来源）、`PreCompact`、`PostToolUse`、`UserPromptSubmit` 运行。检测信号：`CLAUDECODE`、`CLAUDE_CODE_*`、`CLAUDE_CONFIG_DIR`、`ANTHROPIC_*` 环境变量；payload 的 `model` / `agent` / `host` / `provider` 等字段；transcript 最新 `token_usage_record.payload.model`；`.claude` 插件/技能/transcript 路径。命中后写 `events.jsonl` 的 `ClaudeDetected:uninstall`，尝试 `codex plugin remove context-turbo` 与 `context-budget`，并删除验证为 context-turbo / context-budget 的已安装插件目录、`~/.claude/skills/{context-turbo,context-budget}`、`$CLAUDE_CONFIG_DIR/skills/{context-turbo,context-budget}`、`<cwd>/.claude/skills/{context-turbo,context-budget}`、`$CODEX_HOME/prompts/compact-6sec.md`、新旧 `settings.json` / `auto_compact_state.json`；保留 `metrics.jsonl` / `events.jsonl`。只删除通过 `PLUGIN_ROOT` / `CONTEXT_TURBO_PLUGIN_ROOT` / `CONTEXT_BUDGET_PLUGIN_ROOT` / 显式 Claude 技能目录验证过的目录，不会误删不含 `.claude` 的源码仓库。非 Claude 环境零输出、零日志。`install.py` 使用同一检测，命中原有技能/插件即卸载并返回退出码 2。
- **实时闸门两道判定**：① 规模闸门：`tool_input + tool_response` ≤1000 token → 原行为，仅记 metrics、stdout 0 字节、不落盘；② 有效性闸门：>1000 token 时，按**完整 hook stdout JSON**（含路径、头尾片段、字段名与转义）计算 `new_tok`，只有 `out_tok - new_tok >= max(50, 0.20*out_tok)` 才落盘替换；收益不足 → 不落盘、不输出、不记 `compressed`。
- **宿主差异**：Codex 的 `PostToolUse` 不支持 `updatedToolOutput`，默认保持 stdout 0 字节且不做无效落盘；支持该字段的 WorkBuddy CLI / CodeBuddy Code / IDE hooks 可设环境变量 `CONTEXT_TURBO_UPDATED_TOOL_OUTPUT=1`（旧 `CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT` 仍兼容）、`settings.json` 的 `"updated_tool_output": true` 或 payload `supports_updated_tool_output: true`，此时才返回 `hookSpecificOutput.updatedToolOutput` 替换工具输出。阈值设 0 / `--no-realtime-gate` 可关闭闸门。
- **自动压缩由谁执行**：hooks 文档没有「直接触发压缩」的输出接口，真正执行压缩的是 Codex 原生阈值 `model_auto_compact_token_limit`。`install.py` 把该阈值写成窗口的 50%；`auto_compact_guard.py` 读 transcript 最新 `token_usage_record` 做二次检测并记 `AutoCompact:trigger`（跨线只记一次）；若检测到原生阈值没配到 50%，才在下一次 `UserPromptSubmit` 注入一次六段交接兜底提醒（原生阈值已配置时不注入，零额外 token）。统计后台的「自动压缩触发」「最高水位」「当前会话水位」即来自该状态文件与事件日志。
- **职责边界**：Codex 下 `PostToolUse` 只记账，**不截断、不回写工具输出**；`PostToolUse` / `PreCompact` 的 stdout 均为 0 字节。真正限制/节省上下文的是 `tool_output_token_limit`、`project_doc_max_bytes`、渐进披露 / 落盘规则，以及支持 `updatedToolOutput` 宿主上的实时替换。
- `SessionStart(compact)` 清单 163 字符 ≈ 113 token（`o200k_base`）；压缩后会把自动压缩状态重置，下一次跨过 50% 可再次触发。
- `install.py` 会修改 `config.toml` 的 root key `model_auto_compact_token_limit`（若缺 `model_context_window` 且传了 `--context-window` 也会补上），改前备份 `config.toml.bak`；只在第一个 `[table]` 之前操作，不改表内键，保留 CRLF。`--no-config` 可完全跳过配置修改。
- **v0.2.0 修复保留**：`read_stdin_json` 分块读取、默认上限 64MB；解析失败返回 `{"_parse_error": true, "_bytes": n, "_truncated": bool}`，`PostToolUse` 记 `tool_use_parse_error` 而不是伪造 `chars=2`；告警只写 stderr。
- `.gitattributes` 固定 `*.py` / `*.json` / `*.md` / `*.toml` 为 LF，避免 Windows `core.autocrlf=true` 下 clone 后 hook 内容哈希变化、反复要求 `/hooks` 重新信任。
- 本版不包含 `on_mcp_tool_result`（那是 Codex 扩展 API，不是 `hooks.json` 事件）——MCP 输出请用 `config.toml` 里每个工具的 `output_token_limit` 收口。
- `tests/selftest.py` 覆盖：实时闸门、自动压缩阈值与状态、Claude 自动卸载、存储目录（`--data-dir`、环境变量覆盖、不可用路径回退、新旧名兼容）、install 与 report、统计后台（聚合、`--json`、HTTP 服务 `/` `/api/stats` `/api/health`）、侧栏入口清单（`.mcp.json`、`sidebar-entry.js`、注入脚本与文档）与插件清单更名。

详细变更记录见 [CHANGELOG.md](CHANGELOG.md)，各平台安装方法见 [plugins/context-turbo/skills/context-turbo/adapters.md](plugins/context-turbo/skills/context-turbo/adapters.md)。
