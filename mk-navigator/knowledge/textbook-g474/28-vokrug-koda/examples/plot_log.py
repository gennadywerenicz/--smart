#!/usr/bin/env python3
"""График тока и температуры из CSV лога, сохраняет PNG (без дисплея)."""
import argparse
import csv

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_file")
    ap.add_argument("--current-limit-a", type=float, default=100.0)
    ap.add_argument("--temp-limit-c", type=float, default=80.0)
    ap.add_argument("--out", default="graph.png")
    args = ap.parse_args()

    t_s, current_a, temp_c = [], [], []
    with open(args.csv_file, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                t_s.append(int(row["t_ms"]) / 1000.0)
                current_a.append(int(row["current_ma"]) / 1000.0)
                temp_c.append(int(row["temp_c"]))
            except (KeyError, TypeError, ValueError):
                continue
    if not t_s:
        raise SystemExit("В логе нет числовых строк, график строить не из чего")

    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(10, 5))
    axes[0].plot(t_s, current_a, label="ток, А")
    axes[0].axhline(args.current_limit_a, color="r", linestyle="--",
                    label=f"лимит {args.current_limit_a} А")
    axes[0].set_ylabel("ток, А")
    axes[0].legend()
    axes[1].plot(t_s, temp_c, color="orange", label="температура, C")
    axes[1].axhline(args.temp_limit_c, color="r", linestyle="--",
                    label=f"лимит {args.temp_limit_c} C")
    axes[1].set_ylabel("темп, C")
    axes[1].set_xlabel("время МК, с")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(args.out)
    print(f"График: {args.out}, точек: {len(t_s)}")


if __name__ == "__main__":
    main()
