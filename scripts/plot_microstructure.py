"""Render from public aggregate tables."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

root = Path("reports/microstructure")
x = pd.read_csv(root / "buckets.csv").query("sample=='late' and seconds==1")
z = pd.read_csv(root / "execution.csv")
navy, teal, rust = "#18334E", "#04786D", "#BD4827"
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.5))
fig.subplots_adjust(left=0.08, right=0.96, top=0.72, bottom=0.22, wspace=0.27)
fig.text(
    0.04,
    0.89,
    "Queue imbalance predicted direction, but passive fills lost value",
    size=18,
    weight="bold",
    color=navy,
)
fig.text(
    0.04,
    0.81,
    "ETHUSDT spot   /   1 January 2024   /   16:00–24:00 UTC   /   Single-day diagnostic",
    size=12,
    color=navy,
)
bars = a.bar(range(5), x.mean_bp, color=[rust, rust, teal, teal, teal])
a.bar_label(bars, fmt="%.3f", padding=3)
a.set_xticks(range(5), ["Ask-heavy", "2", "3", "4", "Bid-heavy"])
a.set_ylim(-0.26, 0.27)
a.axhline(0, color=navy, lw=0.7)
a.set_title("Next-second midpoint move (bp)", loc="left", weight="bold", color=navy)
for rule, color, offset in [("front", teal, -0.18), ("back", navy, 0.18)]:
    t = z[z.queue_model == rule]
    bars = b.bar(
        [i + offset for i in range(3)],
        100 * t.fill_rate,
        width=0.35,
        color=color,
        label=rule.title() + " of queue",
    )
    b.bar_label(bars, fmt="%.1f%%", padding=3)
b.set_xticks(range(3), ["0 ms", "100 ms", "500 ms"])
b.set_ylim(0, 115)
b.legend(ncol=2, frameon=False, loc="upper center")
b.set_title("Simulated fill rate by delay", loc="left", weight="bold", color=navy)
for ax in (a, b):
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#DEE7EB")
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=navy)
fig.text(
    0.04,
    0.055,
    "Left: five equal-width imbalance bins. Right: unchanged-touch arrival rule, five-second lifetime. Queue positions are assumptions.",
    size=10,
    color=navy,
)
fig.savefig(root / "study.png", dpi=160)
