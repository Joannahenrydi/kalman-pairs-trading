"""Single-symbol execution drill. No broker, network or credential access."""
import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

INITIAL = 100_000.0


def load(path):
    x = pd.read_csv(path, parse_dates=["date"])
    x = x.loc[(x.symbol == "SPY") & x.date.dt.year.ge(2023)].set_index("date")
    cols = ["open", "close", "volume", "dividends", "stock_splits", "capital_gains"]
    if (x.empty or not x.index.is_unique or not x.index.is_monotonic_increasing
            or not np.isfinite(x[cols]).all().all() or (x[cols[:3]] <= 0).any().any()
            or x.stock_splits.ne(0).any() or x.index.to_series().diff().dt.days.gt(5).any()):
        raise ValueError("Invalid prices, calendar gap or unsupported split")
    x["average"] = x.close.rolling(20).mean()
    x["capacity"] = np.floor(x.volume.shift(1)*.0001)
    return x


def execute(request, price, cash, held, capacity, halt=False):
    if not request:
        return 0, "IDLE"
    if halt:
        return 0, "REJECT_HALT"
    if held+request < 0 or abs(request)*price > 60_000:
        return 0, "REJECT_LIMIT"
    qty = int(np.sign(request))*min(abs(request), int(capacity))
    if not qty:
        return 0, "REJECT_CAPACITY"
    if qty*price+abs(qty)*price*.0005 > cash:
        return 0, "REJECT_CASH"
    return qty, "FILLED" if qty == request else "PARTIAL_CANCEL"


def reconcile(records):
    cash, held = INITIAL, 0
    for r in records:
        cash += held*r["distribution"] - r["qty"]*r["fill"]
        held += r["qty"]
        if (held != r["shares"] or abs(cash-r["cash"]) > 1e-6
                or abs(cash+held*r["close"]-r["nav"]) > 1e-6):
            raise ValueError("Ledger break")


def replay(x, db):
    db.execute("CREATE TABLE IF NOT EXISTS ledger(day TEXT PRIMARY KEY, record TEXT NOT NULL)")
    cash = prev_nav = shadow = INITIAL
    held = request = 0
    previous = None
    records = []
    for day, bar in x.iterrows():
        if pd.isna(bar.average):
            continue
        date = day.date().isoformat()
        distribution = float(bar.dividends+bar.capital_gains)
        income = held*distribution
        cash += income
        qty, status = execute(request, bar.open, cash, held, bar.capacity)
        fill = float(bar.open*(1+np.sign(qty)*.0005)) if qty else 0.
        cost = qty*(fill-bar.open)
        market = held*(bar.close-previous) if previous is not None else 0.
        intraday = qty*(bar.close-bar.open)
        cash -= qty*fill
        held += qty
        nav = cash+held*bar.close
        shadow += market+intraday+income
        if abs(nav-prev_nav-market-intraday-income+cost) > 1e-6:
            raise ValueError("P&L break")
        signal = int(bar.close > bar.average)
        target = int(.5*nav/bar.close)*signal
        record = {"day": date, "requested": request, "qty": qty, "status": status, "fill": fill,
                      "close": bar.close, "distribution": distribution, "income": income,
                      "holding": market, "execution_move": intraday, "slippage": cost, "pnl": nav-prev_nav,
                      "shares": held, "cash": cash, "nav": nav, "frictionless": shadow,
                      "signal": signal, "next_request": target-held}
        records.append(record)
        request, previous, prev_nav = target-held, bar.close, nav
    if not records:
        raise ValueError("Insufficient history")
    reconcile(records)
    with db:
        existing = db.execute("SELECT day, record FROM ledger ORDER BY day").fetchall()
        rows = [(r["day"], json.dumps(r, allow_nan=False)) for r in records]
        if existing != rows[:len(existing)]:
            raise ValueError("History changed or truncated. Use a separate database for revisions.")
        db.executemany("INSERT INTO ledger VALUES (?,?)", rows[len(existing):])
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.output/"journal.sqlite") as db:
        frame = replay(load(args.source), db)
    frame.to_csv(args.output/"daily.csv", index=False)
    frame[frame.requested != 0].to_csv(args.output/"orders.csv", index=False)
    from .monitor import render
    render(frame, args.output)
    print(frame.status.value_counts(), frame.iloc[-1][["nav","frictionless","next_request"]])


if __name__ == "__main__":
    main()
