# 工具输出与大文件：落盘与节流

## 阈值（默认）

| 体量 | 处理 | 上下文里留下 |
|---|---|---|
| ≤ 2K token（约 250 行内） | 原样看 | 全文 |
| 2K–32K token | 用 `rg`/`sed`/`jq` 只抽需要的片段 | 片段 + 行号范围 |
| > 32K token | 落盘，只读摘要与首尾 | `[落盘] 路径 | 摘要 | 行数` |

## 落盘目录

同一项目、同一天用一个目录，避免散落（Codex 用 `.codex/tmp/ctx`，其他 AI 用 `.tmp/ctx` 或 `%TEMP%/ctx`）：

```bash
mkdir -p .codex/tmp/ctx
# 示例：把测试输出落盘，只留最后 40 行 + 失败计数
npm test > .codex/tmp/ctx/test-$(date +%m%d-%H%M).log 2>&1; tail -n 40 .codex/tmp/ctx/test-$(date +%m%d-%H%M).log
```

- 落盘文件**不要提交**：确认 `.codex/tmp/`（或 `.tmp/`）已在 `.gitignore`（没有就加一行）。
- 落盘默认就在非系统盘：Codex 插件在 Windows 标准安装下默认 `D:\ContextTurbo`（D 不可写依次 `E:\…`；无可用非系统盘、自定义 `CODEX_HOME` 或非 Windows 时为 `~/.codex/context-turbo`）。想换目录：在 `config.toml` 写 `context_turbo_data_dir = "D:/你的目录"`（旧键 `context_budget_data_dir` 仍兼容），或 `install.py --data-dir D:\你的目录`（环境变量 `CONTEXT_TURBO_DATA_DIR` 优先，旧名 `CONTEXT_BUDGET_DATA_DIR` 仍兼容；目录会自动创建，不可写时回退默认目录）。其他 AI 把落盘目录换到非系统盘即可（如 `%TEMP%/ctx/` 或自定义绝对路径）。
- 超过 7 天的 `.codex/tmp/ctx/*` / `.tmp/ctx/*` 可以直接删。
- 落盘后在回复里给：`[落盘] .codex/tmp/ctx/xxx.log | 一句话摘要 | N 行`，后续要细节再用 `rg` 回查。

## 常用瘦身写法

```bash
# 只看最后 N 行
tail -n 50 big.log
# 只看错误
rg -n "ERROR|FAIL|Exception" big.log | head -n 30
# 统计而不是打印
wc -l big.log; rg -c "^ERROR" big.log
# JSON 只取需要的字段（有 jq 时）
jq -r '.[] | [.id, .status] | @tsv' big.json | head -n 20
# 超大文件流式统计（仓库 benchmarks/stream_summary.py，4 MB 日志只输出几十个字符）
python3 benchmarks/stream_summary.py big.log
```

记住：**上下文里放的是「指针」，不是原文**——用户真要细节时，你手里有路径，随时 `rg` 回查。