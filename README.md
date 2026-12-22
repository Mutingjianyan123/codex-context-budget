# Context Budget（所有 AI 通用 · Codex 插件 v0.3.0）

给所有 AI 助手用的上下文节流工具包：一套让 AI 只把「结论 + 指针」留在上下文里的规则（`SKILL.md` / 系统提示词，含 50% 自动压缩线），外加给 Codex 的插件封装（自动把压缩阈值设为窗口 50% + 4 类零上下文成本 hooks + 报告脚本）与实测基准。
把「原文」留在磁盘，只让「结论 + 指针」进上下文。**1M token 级日志做统计：全量 `o200k_base` 实测 1,260,000 token → 流式摘要输出 46 token（含命令 61 token），省 99.995%；即使宿主已用「头 2K + 尾 2K」落盘兜底（1,265 token），本方案仍再省 96.4%，且统计结论完整。**

## 支持哪些 AI

| 工具 | 用法 |
|---|---|
| OpenAI Codex CLI / ChatGPT 桌面（Codex 模式） | 本仓库当本地 marketplace 安装（`plugins/context-budget/`，带 hooks） |
| Claude Code | 拷 `universal/` 到 `~/.claude/skills/context-budget/` |
| Cursor / Windsurf / Cline / Continue | 把 `universal/system-prompt.md` 放进 rules / custom instructions |
| Gemini CLI | 把 `universal/system-prompt.md` 追加到 `GEMINI.md` |
| 豆包办公（Doubao Work） | 拷 `universal/SKILL.md` + `references/` 到 `…/DoubaoWork/skills/context-budget/`（本机已实测） |
| 其他任意 AI 聊天窗口（ChatGPT / Claude / Gemini / Kimi / 通义 / 文心…） | 首条消息粘贴 `universal/system-prompt.md` |

完整安装表见 [universal/adapters.md](universal/adapters.md)。

```
context-budget/
├── universal/                           # ★ 所有 AI 通用
│   ├── SKILL.md                         # 通用 skill（渐进披露：按需只读 1 份 reference）
│   ├── references/{output,exploration,handoff}.md
│   ├── prompts/compact-6sec.md          # 六段交接提示词
│   ├── system-prompt.md                 # 任意聊天 AI 直接粘贴的 7 条规则
│   └── adapters.md                      # 各平台安装方法
├── plugins/context-budget/              # Codex 插件版（hooks + report.py + install.py）
├── .agents/plugins/marketplace.json     # Codex 本地 marketplace 清单
├── .gitattributes                       # 固定 LF，避免跨平台 clone 后 hook 反复重信任
└── benchmarks/                          # 复现测试数据：gen_bigdata.py / stream_summary.py
```

## 快速开始

**任意 AI 聊天窗口 / 自定义指令**：复制 [`universal/system-prompt.md`](universal/system-prompt.md) 粘贴即可（常驻仅 360 token，含 50% 自动压缩线）。

**Claude Code / 豆包 / 其他支持 skills 的工具**：把 `universal/` 整个目录拷到对应 skills 目录。

**Codex（带 hooks 的完整版）**：

```bash
cd codex-context-budget
codex                                  # 在这个目录启动，Codex 会读到 .agents/plugins/marketplace.json
# 会话里输入 /plugins → 安装 Context Budget → 开新会话
# 或者：codex plugin add context-budget@context-budget-local
```

装完后：

1. `/hooks` → 审阅并信任 Context Budget 的 4 类 hook 事件（`PreCompact` / `PostToolUse` / `UserPromptSubmit` / `SessionStart:compact`）；
2. `python3 plugins/context-budget/scripts/install.py` → 复制压缩提示词，并自动把 `model_auto_compact_token_limit` 设为 `model_context_window` 的 50%（默认 50%，可用 `--auto-compact-percent` 调整；改前备份 `config.toml.bak`）；
3. 其余推荐 key（`experimental_compact_prompt_file`、`tool_output_token_limit = 6000` 等）按 `config/config.toml.example` 合并进 `~/.codex/config.toml`（改完新开会话生效）。

> **升级提示（v0.2.0 → v0.3.0）**：新增 `auto_compact_guard.py` 与 `UserPromptSubmit` hook，请重新执行 `/hooks` 并信任；再跑一次 `install.py` 写入 50% 阈值。v0.2 的 >4MB 截断修复保留；如果 `report.py` 显示 0 次或报告为空，先重跑 `/hooks`。

## 实测数据

测试环境：Windows 11 · PowerShell 7.6.4 · Python 3.13.16 · 上下文窗口 1,000,000 token 的 Codex 桌面端；另在豆包办公（Doubao Work）本机工作台复测了工具输入上限与流式方案。
token 口径用 `tiktoken` 的 `o200k_base` 复测，并保留 `chars/4` 理论上界做对照。合成数据由 `benchmarks/gen_bigdata.py` 生成，每行 69 字节（`000000,INFO,ok,latency_ms=0,payload=xxx…`）。

| 测试文件 | 行数 | 大小 | 全量 token（`o200k_base`） | chars/4 估算 |
|---|---:|---:|---:|---:|
| `bigdata-1m-tokens.log` | 60,000 | 4,126,800 字节（≈4.13 MB） | **1,260,000** | 1,031,700 |
| `bigdata-1m-rows.log` | 1,000,000 | 68,780,000 字节（≈65.6 MB） | **21,000,000** | 17,195,000 |

### 1）想一次性塞进 1M token 会怎样（实测输入上限）

| 尝试 | 结果 |
|---|---|
| 终端一次性输出 4.13 MB 文件 | 被系统自动落盘（`system/tool-results/bash_A4D55E0B6C45.txt`），只回显**头 2K + 尾 2K 字符**（4,000 字符 ≈ 1,265 token，约 0.1%） |
| `Read` 工具一次读 2000 行 | 被拒绝：`File content (34390 tokens) exceeds maximum allowed tokens (25000)` |
| 终端输出 2000 行（139,560 字节） | 同样落盘，只回显头尾 |
| 终端输出 500 行（34,400 字节） | 直接完整进入上下文（≈8.6K token）——实测能直入的最大档位 |

**结论**：单次工具结果上限约 **25,000 token**（`Read` 硬限）；终端 stdout 超过数万字节会被自动落盘兜底。1M token 不可能一次进上下文。

### 2）按 Context Budget 规则（落盘 + 流式）实测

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

### 3）skill 渐进披露的成本（当前 `universal/` 7 个文件，`o200k_base` 实测）

| 加载方式 | 字符数 | token | 相对全量 7 文件 |
|---|---:|---:|---:|
| 把整个技能包 7 个文件一次全读 | 6,332 | 3,436 | — |
| 只读 `SKILL.md`（触发时才读） | 1,210 | 673 | 省 **80.4%** |
| `SKILL.md` + `references/output.md` | 2,248 | 1,189 | 省 **65.4%** |
| `SKILL.md` + `references/exploration.md` | 1,801 | 1,076 | 省 **68.7%** |
| `SKILL.md` + `references/handoff.md` | 1,956 | 1,147 | 省 **66.6%** |

- 结论：**仅 `SKILL.md` 省约 80.4%；按需带 1 份 reference 省约 65%–69%**；3 份 reference 只在对应场景读一份。
- 更轻的常驻方案：只贴 `universal/system-prompt.md`（360 token，含 50% 自动压缩线）；触发时按需读 1 份 reference（403–516 token），`SKILL.md`（673 token）可选。相比 7 文件全读（3,436 token），`system-prompt + 1 份 reference`（763–876 token）省 74.5%–77.8%。
- 旧版 README 的「9,770 字符 / 省 77%–88%」来自历史版本文件且用 2.5 字符/token 粗估，已按当前 `universal/` + `o200k_base` 重测替换。

### 4）hooks 与自动压缩（50%）

- **职责边界**：`PostToolUse` **只记账，不截断、不回写工具输出**。真正节省 token 的是 `tool_output_token_limit` + `project_doc_max_bytes` + 渐进披露 / 落盘规则；只装 hook 不会自动省 token。
- **50% 自动压缩（v0.3.0）**：`install.py` 把 `model_auto_compact_token_limit` 设为 `model_context_window × 50%`（1M 窗口 → `500000`，272k 窗口 → `136000`；改前备份 `config.toml.bak`，保留 CRLF 与 `[table]` 内原有键），并写 `~/.codex/context-budget/settings.json`。真正执行压缩的是 Codex 原生自动压缩；hooks API 没有「直接触发压缩」的接口。`auto_compact_guard.py` 读取会话 transcript 最新 `token_usage_record.payload.usage.total_tokens` 做二次检测：跨过 50% 时记 `AutoCompact:trigger`（只记一次，`PostToolUse` stdout 仍为 0 字节）；原生阈值已配置在 50% 时不再注入额外 token，若未配置则在下一次 `UserPromptSubmit` 注入一次六段交接兜底提醒。压缩后 `SessionStart(compact)` 会重置计数，可再次触发。
- `PostToolUse` / `PreCompact` 的 stdout 为 **0 字节**（零上下文成本）；`SessionStart(compact)` 只在压缩后注入 163 字符清单（`o200k_base` 113 token）。
- **v0.2.0 修复保留**：stdin 分块读取、上限 64MB；>4MB 的工具输出不再被 4MB 截断导致 JSON 解析失败。解析失败记为 `tool_use_parse_error`（带 `bytes` / `truncated`），不再误记成 `chars=2`，告警只走 stderr。
- `report.py` 只读本机日志，输出 ≤15 行。空数据时输出：`工具调用: 0 次 | 输出合计 0.0 KB | 粗估 0 tokens` / `压缩: 0 次 | 最近: 无记录`。
- `tests/selftest.py`：**37/37 通过**（在 v0.2 20 项基础上新增：install.py 50% 阈值与备份、CRLF/表内键保护、低于 50% 静默、>50% 只记一次触发、PostToolUse 静默、原生阈值已配置时不注入、兜底提醒只注入一次、压缩后重置、PreCompact 记录用量百分比）。

### 5）复现

```bash
python3 benchmarks/gen_bigdata.py <tmpdir>     # 生成两份合成日志
python3 benchmarks/stream_summary.py <tmpdir>/bigdata-1m-tokens.log
python3 benchmarks/stream_summary.py <tmpdir>/bigdata-1m-rows.log
python3 plugins/context-budget/tests/selftest.py    # ALL PASS（37 项）
```

详细说明看 [plugins/context-budget/README.md](plugins/context-budget/README.md)、[universal/adapters.md](universal/adapters.md) 和 [CHANGELOG.md](CHANGELOG.md)。