#!/usr/bin/env python3
"""Generate synthetic benchmark logs for Context Budget.

Usage: python3 benchmarks/gen_bigdata.py [out_dir]

Creates (in out_dir, default current directory):
  bigdata-1m-tokens.log   60,000 lines  / 4,126,800 bytes  ~= 1.03M tokens (4 chars/token)
  bigdata-1m-rows.log     1,000,000 lines / 68,780,000 bytes (65.6 MB)

Line format (69 bytes): 000000,INFO,ok,latency_ms=0,payload=xx...xx
"""
import os
import sys


def write_log(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for i in range(rows):
            fh.write(f"{i:06d},INFO,ok,latency_ms={i % 500},payload={'x' * 30}\n")
    return os.path.getsize(path)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out_dir, exist_ok=True)
    for name, rows in (("bigdata-1m-tokens.log", 60_000), ("bigdata-1m-rows.log", 1_000_000)):
        path = os.path.join(out_dir, name)
        size = write_log(path, rows)
        print(f"{name}: lines={rows} bytes={size} approx_tokens(chars/4)={size / 4:.0f}")


if __name__ == "__main__":
    main()