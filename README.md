# Context Budget（所有 AI 通用 · Codex 插件 v0.1.0）

给所有 AI 助手用的上下文节流工具包：一套让 AI 只把「结论 + 指针」留在上下文里的规则（`SKILL.md` / 系统提示词），外加给 Codex 的插件封装（3 个零上下文成本 hooks + 报告脚本）与实测基准。
把「原文」留在磁盘，只让「结论 + 指针」进上下文。**实测 1M token 数据只耗约 90 token 进上下文（省 99.99%）。**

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
│   ├── system-prompt.md                 # 任意聊天 AI 直接粘贴的 6 条规则
│   └── adapters.md                      # 各平台安装方法
├── plugins/context-budget/              # Codex 插件版（hooks + report.py + install.py）
├── .agents/plugins/marketplace.json     # Codex 本地 marketplace 清单
└── benchmarks/                          # 复现测试数据：gen_bigdata.py / stream_summary.py
```

## 快速开始

**任意 AI 聊天窗口 / 自定义指令**：复制 [`universal/system-prompt.md`](universal/system-prompt.md) 粘贴即可。

**Claude Code / 豆包 / 其他支持 skills 的工具**：把 `universal/` 整个目录拷到对应 skills 目录。

**Codex（带 hooks 的完整版）**：

```bash
cd codex-context-budget
codex                                  # 在这个目录启动，Codex 会读到 .agents/plugins/marketplace.json
# 会话里输入 /plugins → 安装 Context Budget → 开新会话
# 或者：codex plugin add context-budget@context-budget-local
```

装完后：

1. `/hooks` → 审阅并信任三个 hook；
2. `python3 plugins/context-budget/scripts/install.py` → 复制压缩提示词；
3. 把 `plugins/context-budget/config/config.toml.example` 里需要的 key 合并进 `~/.codex/config.toml`（改完新开会话生效）。

## 实测数据

测试环境：Windows 11 · PowerShell 7.6.4 · Python 3.13.16 · 上下文窗口 1,000,000 token 的 Codex 桌面端；另在豆包办公（Doubao Work）本机工作台复测了工具输入上限与流式方案。
合成数据由 `benchmarks/gen_bigdata.py` 生成，每行 69 字节（`000000,INFO,ok,latency_ms=0,payload=xxx…`）。

| 测试文件 | 行数 | 大小 | 折合 token |
|---|---:|---:|---:|
| `bigdata-1m-tokens.log` | 60,000 | 4,126,800 字节（≈4.13 MB） | ≈**1,031,700**（`Read` 实测 17.195 token/行） |
| `bigdata-1m-rows.log` | 1,000,000 | 68,780,000 字节（≈65.6 MB） | ≈17,195,000 |

### 1）想一次性塞进 1M token 会怎样（实测输入上限）

| 尝试 | 结果 |
|---|---|
| 终端一次性输出 4.13 MB 文件 | 被系统自动落盘（`system/tool-results/bash_A4D55E0B6C45.txt`），只回显**头 2K + 尾 2K 字符**（≈1K token，约 0.1%） |
| `Read` 工具一次读 2000 行 | 被拒绝：`File content (34390 tokens) exceeds maximum allowed tokens (25000)` |
| 终端输出 2000 行（139,560 字节） | 同样落盘，只回显头尾 |
| 终端输出 500 行（34,400 字节） | 直接完整进入上下文（≈8.6K token）——实测能直入的最大档位 |

**结论**：单次工具结果上限约 **25,000 token**（`Read` 硬限）；终端 stdout 超过数万字节会被自动落盘兜底。1M token 不可能一次进上下文。

### 2）按 Context Budget 规则（落盘 + 流式）实测

同一道题：统计 行数 / ok·err / latency 合计 / 最大值 / 前 3 条。用 `benchmarks/stream_summary.py`（598 字符，一次性成本 ≈150 token，可复用）。

| 文件 | 耗时 | 上下文内输出 | 输出折合 token |
|---|---:|---|---:|
| `bigdata-1m-tokens.log`（1.03M token） | 0.17 s | `lines=60000 ok=60000 err=0 sum=14970000 max=499@000499 top3=[(499,'059999'),(499,'059499'),(499,'058999')]`（111 字符） | ≈**28** |
| `bigdata-1m-rows.log`（17.2M token） | 1.08 s | `lines=1000000 ok=1000000 err=0 sum=249500000 max=499@000499 top3=[(499,'999999'),(499,'999499'),(499,'998999')]`（116 字符） | ≈**29** |

加一次命令调用开销（≈250 字符，≈60 token）后：**每次约 90 token**。

| 项目 | 1M-token 文件 | 1M 行文件 |
|---|---:|---:|
| 全量进上下文 | 1,031,700 token | 17,195,000 token |
| Context Budget 流式方案 | ≈90 token（首跑含脚本 ≈240） | ≈90 token |
| **节省** | **1,031,610 token（99.99%，≈1.1 万倍）** | **≈17,194,910 token（99.999%）** |

补充：即使不按规则、直接 `cat`，系统落盘兜底也只回显头尾共 4K 字符（≈1,000 token）；按规则走 111 字符摘要，比它再省约 **97%**。

### 3）skill 渐进披露的成本（字符数实测）

| 加载方式 | 字符数 | 折合 token（2.5 字符/token 粗估） |
|---|---:|---:|
| 把整个技能包 7 个文件一次全读 | 9,770 | ≈3,900 |
| 只读 `SKILL.md`（触发时才读） | 1,153 | ≈460 |
| `SKILL.md` + 按需 1 份 reference | 1,744–2,227 | ≈700–890 |

单次触发比全量少读 **77%–88%**；3 份 reference 只在对应场景读一份。

### 4）hooks 与 report.py

- `PostToolUse` / `PreCompact` / `SessionStart(compact)` 三个 hook 只写本地 `~/.codex/context-budget/*.jsonl`，**stdout 为零**（`PostToolUse`、`PreCompact` 不占上下文；`SessionStart(compact)` 只在压缩后注入约 100 token 清单）。
- `report.py` 只读本机日志，输出 ≤15 行。空数据时输出：`工具调用: 0 次 | 输出合计 0.0 KB | 粗估 0 tokens` / `压缩: 0 次 | 最近: 无记录`。
- `tests/selftest.py`：**11/11 通过**（用临时 `CODEX_HOME`，不碰真实日志）。

### 5）复现

```bash
python3 benchmarks/gen_bigdata.py            # 在当前目录生成两份合成日志
python3 benchmarks/stream_summary.py bigdata-1m-tokens.log
python3 benchmarks/stream_summary.py bigdata-1m-rows.log
python3 plugins/context-budget/tests/selftest.py    # ALL PASS（11 项）
```

详细说明看 [plugins/context-budget/README.md](plugins/context-budget/README.md) 和 [universal/adapters.md](universal/adapters.md)。