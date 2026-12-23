#!/usr/bin/env python3
"""SessionStart(compact) hook: inject a short post-compaction checklist.

Stdout of a SessionStart hook is added to the model as developer context,
so this text must stay short (about 110 tokens in o200k_base; 164 chars).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

CHECKLIST = """[Context Budget] 上下文刚被压缩。继续之前先做三件事：
1. 核对关键事实（ID/路径/数值/URL/命名/约束）是否还在；缺了就按“指针”回查原文或落盘文件，不要猜。
2. 用四行收敛状态：目标 / 已完成 / 待办 / 指针。
3. 后续先 rg 取片段、大输出落盘；完成当前子任务后再 /compact。"""


def main():
    payload = c.read_stdin_json()
    c.append_jsonl(
        "events.jsonl",
        {
            "ts": c.utc_now(),
            "event": "SessionStart:compact",
            "source": payload.get("source") or payload.get("matcher") or "compact",
        },
    )
    try:
        c.reset_auto_state(payload.get("session_id"))
    except Exception:
        pass
    sys.stdout.write(CHECKLIST + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
