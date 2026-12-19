"""Offline ETHUSDT book diagnostics. No order routing."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SECOND = 1_000_000
START = 1704067200 * SECOND
SPLIT = START + 16 * 3600 * SECOND
END = START + 86400 * SECOND


def features(book):
    b, a = book["bids[0].price"], book["asks[0].price"]
    q, r = book["bids[0].amount"], book["asks[0].amount"]
    if (a <= b).any() or (q <= 0).any() or (r <= 0).any():
        raise ValueError("Invalid quote")
    mid = (a + b) / 2
    flow = (
        q.where(b >= b.shift(), 0)
        - q.shift().where(b <= b.shift(), 0)
        - r.where(a <= a.shift(), 0)
        + r.shift().where(a >= a.shift(), 0)
    )
    depth = [
        book[[f"{side}[{i}].amount" for i in range(5)]].sum(axis=1) for side in ("bids", "asks")
    ]
    return pd.DataFrame(
        {
            "mid": mid,
            "bid": b,
            "ask": a,
            "bid_size": q,
            "ask_size": r,
            "queue": (q - r) / (q + r),
            "depth5": (depth[0] - depth[1]) / sum(depth),
            "micro": ((a - b) / 2) * (q - r) / (q + r) / mid * 10000,
            "ofi": flow.cumsum(),
        }
    )


def asof(frame, times):
    idx = frame.index.searchsorted(times, side="right") - 1
    valid = (idx >= 0) & (times - frame.index.values[idx] <= SECOND)
    return (
        frame.iloc[idx]
        .set_axis(times)
        .where(valid[:, None] & np.ones((1, len(frame.columns)), bool))
    )


def fill_delay(trades, price, ahead, side, rule):
    active = trades.side.eq("sell" if side == 1 else "buy")
    through = (trades.price - price) * side < 0
    at = trades.price.eq(price)
    volume = trades.amount.where(active & at, 0).cumsum()
    hit = active & (through | (volume >= (0.01 if rule == "front" else ahead + 0.01)))
    return None if not hit.any() else trades.index[hit][0]


def execution(f, trades, latency):
    starts = np.arange(SPLIT, END - 7 * SECOND, 10 * SECOND)
    original = asof(f, starts)
    book = asof(f, starts + latency)
    records = []
    times = trades.index.to_numpy()
    for (ts, row), quote in zip(book.iterrows(), original.itertuples()):
        if pd.isna(quote.mid):
            continue
        left, right = np.searchsorted(times, [ts, ts + 5 * SECOND], side="right")
        sub = trades.iloc[left:right]
        for side, price, size in [(1, row.bid, row.bid_size), (-1, row.ask, row.ask_size)]:
            for rule in ["front", "back"]:
                intended = quote.bid if side == 1 else quote.ask
                canceled = price != intended
                hit = None if canceled else fill_delay(sub, price, size, side, rule)
                records.append((latency // 1000, rule, side, price, hit, canceled))
    out = pd.DataFrame(
        records, columns=["latency_ms", "queue_model", "side", "price", "hit", "canceled"]
    )
    out["filled"] = out.hit.notna()
    filled = out[out.filled]
    t = filled.hit.to_numpy(dtype=np.int64)
    mid = asof(f, t - 1).mid.values
    after = asof(f, t + SECOND).mid.values
    out.loc[out.filled, "markout_bp"] = filled.side * (after - filled.price) / filled.price * 10000
    out.loc[out.filled, "move_bp"] = filled.side * (after - mid) / mid * 10000
    return (
        out.groupby(["latency_ms", "queue_model"])
        .agg(
            canceled=("canceled", "sum"),
            attempts=("filled", "size"),
            fills=("filled", "sum"),
            fill_rate=("filled", "mean"),
            valid_marks=("markout_bp", "count"),
            markout_bp=("markout_bp", "mean"),
            signed_move_bp=("move_bp", "mean"),
        )
        .reset_index()
    )


def main(root, output):
    frames = []
    for filename in ["book_snapshot_5", "trades"]:
        x = pd.read_csv(root / f"{filename}.gz", index_col="local_timestamp")
        if (
            not x.index.is_monotonic_increasing
            or x.isna().any().any()
            or not x.symbol.eq("ETHUSDT").all()
        ):
            raise ValueError("Invalid feed")
        frames.append(x)
    book, trades = frames
    f = features(book)
    data = []
    buckets = []
    for name, start, stop in [("early", START + 3 * SECOND, SPLIT), ("late", SPLIT, END)]:
        for h in [1, 5, 10]:
            t = np.arange(start, stop - h * SECOND, SECOND)
            x = asof(f, t)
            x["ofi"] -= asof(f, t - SECOND).ofi.values
            x["move"] = (asof(f, t + h * SECOND).mid.values / x.mid - 1) * 10000
            x = x.dropna()
            for key in ["queue", "micro", "depth5", "ofi"]:
                ok = (x[key] != 0) & (x.move != 0)
                data.append(
                    [
                        name,
                        h,
                        key,
                        len(x),
                        ok.sum(),
                        x[key].corr(x.move, method="spearman"),
                        (np.sign(x.loc[ok, key]) == np.sign(x.loc[ok, "move"])).mean(),
                    ]
                )
            for k, z in x.groupby(pd.cut(x.queue, np.linspace(-1, 1, 6), labels=False)):
                buckets.append([name, h, k, len(z), z.move.mean()])
    output.mkdir(exist_ok=True, parents=True)
    pd.DataFrame(
        data, columns=["sample", "seconds", "signal", "n", "directional_n", "rank_ic", "hit_rate"]
    ).to_csv(output / "signals.csv", index=False)
    pd.DataFrame(buckets, columns=["sample", "seconds", "bucket", "n", "mean_bp"]).to_csv(
        output / "buckets.csv", index=False
    )
    pd.concat([execution(f, trades, ms * 1000) for ms in (0, 100, 500)]).to_csv(
        output / "execution.csv", index=False
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    main(**vars(p.parse_args()))
