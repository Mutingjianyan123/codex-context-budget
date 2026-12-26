---
name: context-turbo
description: 当任务涉及大范围代码勘查、处理长日志或大输出、长会话接近上下文水位，或用户提到上下文、token、压缩、compact、压缩统计时使用。提供 1000 token 实时压缩闸门、节流规则、落盘方法、子代理委派、50% 自动压缩线、六段交接模板与本地统计后台。
---

# Context Turbo

目标是让上下文里只留「结论 + 指针」，把原文放进文件。**按需只读一份参考，不要全部读取。**

## 按情况选一份参考

- 出现长日志、大 JSON、整页文件、测试刷屏 → 读 [references/output.md](references/output.md)
- 要搜索/定位/梳理多文件、范围不明的勘查 → 读 [references/exploration.md](references/exploration.md)
- 会话变长、准备 `/compact`、准备切换子任务 → 读 [references/handoff.md](references/handoff.md)

## 通用规则（始终有效）

0. **实时压缩闸门（总闸门）**：本轮输入 + 输出 ≤ 1000 token 时直接回答，不加载本 skill、不读 references、不写交接摘要。超过 1000 token 时，先估算压缩后的长度；只有压缩后至少省 50 token 且省 20%，才落盘/摘要/交接，否则按原文回答，不做无效压缩。
1. **先定位再读**：先用 `rg -n --max-count` 找到行号，再只读命中的片段（单次 ≤ 200 行），不整篇读大文件。
2. **大输出落盘**：超过约 300 行或 20KB 的输出，重定向到 `.codex/tmp/ctx/<name>.log`（Codex 插件的自动落盘在存储目录 `spill/`，默认 `~/.codex/context-turbo`，可在 config.toml 用 `context_turbo_data_dir` 或 `install.py --data-dir D:\你的目录` 改到非系统盘），上下文只留「路径 + 3 行以内摘要 + 行数」。
3. **要结论不要原文**：工具结果不整段复述给用户；回答给结论、证据 `path:line` 和下一步。
4. **脏活外派**：范围明确的只读探查优先交给子代理（若本会话可用），只收「结论 / 证据 / 未决」三行回执。
5. **自然节点压缩**：完成一个子任务或准备换题时执行 `/compact`；先写好六段摘要，不要等自动压缩在任务中途触发。
6. **50% 自动压缩**：上下文用量达到窗口的 50% 时（v0.3 自动压缩线，`install.py` 已设 `model_auto_compact_token_limit`），先写六段交接摘要，再继续或 `/compact`。
7. **指路不搬运**：同一文件/同一结果本会话已读过，只给路径或引用，不重复粘贴。

## 查询用量（可选）

用户问「上下文用了多少 / 都花在哪」时，运行插件自带脚本（把 `<plugin>` 换成插件根目录）：

```bash
python3 "<plugin>/scripts/report.py"
```

它读取本机存储目录（默认 `~/.codex/context-turbo/`，可用 `context_turbo_data_dir` / `CONTEXT_TURBO_DATA_DIR` 指向非系统盘；旧键 `context_budget_data_dir` / `CONTEXT_BUDGET_DATA_DIR` 仍兼容）下的日志，打印最近工具输出排行与压缩次数，输出控制在 15 行以内；`--dir` 只打印当前存储目录。

## 压缩统计后台（v0.3.4 新增）

用户想看「压缩了多少 / 省了多少 token / 什么时候触发的自动压缩」时，用插件自带的本地统计后台（只监听 `127.0.0.1:8765`，数据不出本机）：

- **插件段入口**：在 Codex 插件页打开 Context Turbo → 网站链接 `http://127.0.0.1:8765/`，或直接用默认提示词「打开 Context Turbo 统计后台」。
- **命令行**：

```bash
python3 "<plugin>/scripts/dashboard.py" --open    # 确保后台服务在跑并打开浏览器
python3 "<plugin>/scripts/dashboard.py" --ensure  # 只确保服务在跑，打印 URL
python3 "<plugin>/scripts/dashboard.py" --json    # 直接打印统计 JSON
python3 "<plugin>/scripts/dashboard.py" --stop    # 停止后台服务
```

- 后台服务由 SessionStart 钩子 `dashboard_ensure.py` 自动拉起（静默、不占上下文）；不想自动启动可在 `settings.json` 写 `{"dashboard_auto_start": false}` 或设环境变量 `CONTEXT_TURBO_NO_DASHBOARD=1`。
- 页面指标：累计节省 tokens、实时压缩次数与平均节省率、自动压缩触发次数与水位表、压缩整理（PreCompact）次数与平均水位、落盘文件数与体积、近 14 天趋势、工具输出排行、最近压缩明细、最近事件、生效阈值与存储目录；空数据时有空态提示，每 5 秒自动刷新，也可点「刷新」。
- 端口默认 8765；被占用时后台自动顺延到下一个可用端口（可用 `--port` 或环境变量 `CONTEXT_TURBO_DASHBOARD_PORT` 指定）。