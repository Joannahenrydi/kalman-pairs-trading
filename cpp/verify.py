"""Differential check against a deliberately simple linear-scan order book."""

import argparse
import csv
import gzip
import random
import subprocess
from decimal import Decimal
from pathlib import Path


def reference(commands):
    live, seen, lines = {}, set(), []
    for kind, oid, side, price, qty in commands:
        trades = []
        if kind == "C":
            valid = oid in live and (side, price, qty) == ("-", 0, 0)
            if valid:
                del live[oid]
        else:
            valid = (
                oid > 0
                and oid not in seen
                and side in ("B", "S")
                and qty > 0
                and ((kind == "L" and price > 0) or (kind == "M" and price == 0))
            )
            if valid:
                seen.add(oid)
                sign = 1 if side == "B" else -1
                while qty:
                    eligible = [
                        i
                        for i, (s, p, _) in live.items()
                        if s != side and (kind == "M" or sign * (price - p) >= 0)
                    ]
                    if not eligible:
                        break
                    maker = min(eligible, key=lambda i: sign * live[i][1])
                    _, px, size = live[maker]
                    amount = min(size, qty)
                    trades.append(f"{maker}:{oid}:{px}:{amount}")
                    qty -= amount
                    live[maker][2] -= amount
                    if not live[maker][2]:
                        del live[maker]
                if qty and kind == "L":
                    live[oid] = [side, price, qty]
        bid = max((p for s, p, _ in live.values() if s == "B"), default=0)
        ask = min((p for s, p, _ in live.values() if s == "S"), default=0)
        lines.append(" ".join(["OK" if valid else "REJECT", str(bid), str(ask), *trades]))
    for i in sorted(live, key=lambda i: live[i][:2]):
        s, p, q = live[i]
        lines.append(f"REST {s} {i} {p} {q}")
    return lines


def check(binary, commands):
    payload = "".join(" ".join(map(str, c)) + "\n" for c in commands)
    actual = subprocess.run(
        [str(binary.resolve())], input=payload, text=True, capture_output=True, check=True
    ).stdout.splitlines()
    expected = reference(commands)
    for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
        if a != b:
            raise AssertionError((i, a, b))
    return actual


def random_stream(n):
    rng = random.Random(2026)
    for i in range(1, n + 1):
        k = rng.choice("LLLLMC")
        if k == "C":
            yield k, rng.randint(max(1, i - 30), i), "-", 0, 0
        else:
            yield (
                k,
                i,
                rng.choice("BS"),
                rng.randint(95, 105) if k == "L" else 0,
                rng.randint(1, 30),
            )


def units(value, scale):
    scaled = Decimal(value) * scale
    if scaled != int(scaled) or scaled <= 0:
        raise ValueError("Invalid tick or quantity")
    return int(scaled)


def replay(source, binary):
    commands, probes = [], []
    last = None
    oid = 0
    with gzip.open(source, "rt") as handle:
        for row in csv.DictReader(handle):
            minute = int(row["local_timestamp"]) // 60_000_000
            if minute == last:
                continue
            if row["symbol"] != "ETHUSDT" or row["exchange"] != "binance":
                raise ValueError("Unexpected market")
            last = minute
            for side, prefix in [("B", "bids"), ("S", "asks")]:
                for level in range(5):
                    oid += 1
                    key = f"{prefix}[{level}]"
                    commands.append(
                        (
                            "L",
                            oid,
                            side,
                            units(row[key + ".price"], 100),
                            units(row[key + ".amount"], 10000),
                        )
                    )
            bid, ask = commands[-10][3], commands[-5][3]
            if bid >= ask:
                raise ValueError("Crossed snapshot")
            for side in "BS":
                oid += 1
                probes.append((len(commands), side, ask if side == "B" else bid))
                commands.append(("M", oid, side, 0, 10000))
            # Reset each side with a sweep, independent of the measured probes.
            for side in "BS":
                oid += 1
                commands.append(("M", oid, side, 0, 10**15))
    lines = check(binary, commands)
    rows = []
    for index, side, touch in probes:
        fills = [list(map(int, t.split(":"))) for t in lines[index].split()[3:]]
        qty = sum(t[3] for t in fills)
        vwap = sum(t[2] * t[3] for t in fills) / qty
        slip = (1 if side == "B" else -1) * (vwap / touch - 1) * 10000
        rows.append((side, qty, len(fills), slip))
    print("side,attempts,full,multiple_levels,mean_full_slippage_bp")
    for side in "BS":
        group = [r for r in rows if r[0] == side]
        full = [r for r in group if r[1] == 10000]
        print(
            side,
            len(group),
            len(full),
            sum(r[2] > 1 for r in group),
            sum(r[3] for r in full) / len(full),
            sep=",",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    check(args.binary, list(random_stream(20000)))
    if args.snapshot:
        replay(args.snapshot, args.binary)
