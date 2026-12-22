#!/usr/bin/env python3
"""Stream-summarise a big log without loading it into context.

Usage: python3 benchmarks/stream_summary.py <logfile>

Prints one line: lines / ok / err / latency sum / max / top-3 latencies.
Designed for the Context Budget benchmark: the whole 4 MB (1M token) file
is processed on disk and only ~110 characters reach the model context.
"""
import sys


def main():
    path = sys.argv[1]
    n = 0
    lat_sum = 0
    lat_max = -1
    lat_max_id = ""
    ok = 0
    err = 0
    top = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            n += 1
            p = line.rstrip("\n").split(",")
            if p[2] == "ok":
                ok += 1
            else:
                err += 1
            v = int(p[3].split("=", 1)[1])
            lat_sum += v
            if v > lat_max:
                lat_max = v
                lat_max_id = p[0]
            top.append((v, p[0]))
            if len(top) > 4000:
                top = sorted(top, reverse=True)[:3]
    top = sorted(top, reverse=True)[:3]
    print(f"lines={n} ok={ok} err={err} sum={lat_sum} max={lat_max}@{lat_max_id} top3={top}")


if __name__ == "__main__":
    main()