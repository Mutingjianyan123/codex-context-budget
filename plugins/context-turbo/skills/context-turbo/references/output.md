# 工具输出与大文件：落盘与节流

## 阈值（默认）

| 体量 | 处理 | 上下文里留下 |
|---|---|---|
| ≤ 2K token（约 250 行内） | 原样看 | 全文 |
| 2K–32K token | 用 `rg`/`sed`/`jq` 只抽需要的片段 | 片段 + 行号范围 |
| > 32K token | 落盘，只读摘要与首尾 | `[落盘] 路径 | 摘要 | 行数` |

## 落盘目录

同一项目、同一天用一个目录，避免散落：

```bash
mkdir -p .codex/tmp/ctx
# 示例：把测试输出落盘，只留最后 40 行 + 失败计数
npm test > .codex/tmp/ctx/test-$(date +%m%d-%H%M).log 2>&1; tail -n 40 .codex/tmp/ctx/test-$(date +%m%d-%H%M).log
```

- 落盘文件**不要提交**：确认 `.codex/tmp/` 已在 `.gitignore`（没有就加一行）。
- 想放非系统盘：Codex 插件可在 `config.toml` 写 `context_turbo_data_dir = "D:/CodexContextTurbo"`（旧键 `context_budget_data_dir` 仍兼容），或 `install.py --data-dir D:\CodexContextTurbo`（环境变量 `CONTEXT_TURBO_DATA_DIR` 优先，旧名 `CONTEXT_BUDGET_DATA_DIR` 仍兼容；目录会自动创建，不可写时回退默认目录 `~/.codex/context-turbo`）。
- 超过 7 天的 `.codex/tmp/ctx/*` 可以直接删。
- 落盘后在回复里给：`[落盘] .codex/tmp/ctx/xxx.log | 一句话摘要 | N 行`，后续要细节再用 `rg` 回查。

## 常用瘦身写法

```bash
rg -n --max-count 20 "keyword" src/        # 限条数 + 带行号
rg -l "keyword"                            # 只要文件名，不要内容
git diff --stat                            # 先看规模，再看具体文件
git diff -- src/a.ts | head -n 120         # 单文件片段
jq '.[] | {id, name, status}' big.json     # 只投影需要的字段
jq 'length' big.json                       # 先问规模再决定读不读
find . -name "*.log" -printf "%s %p\n" | sort -rn | head   # 只列最大的几个
pytest -q --tb=short --maxfail=3 2>&1 | tail -n 60         # 测试只留尾部
```
