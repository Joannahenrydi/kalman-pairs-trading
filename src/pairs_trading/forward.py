"""Post-close SPY observation journal. No routing, credentials or exchange orders."""

import argparse
import json
import sqlite3
from pathlib import Path
from urllib.request import Request, urlopen

import exchange_calendars as xc
import numpy as np
import pandas as pd

from .monitor import render
from .offline import replay

URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/SPY"
    "?range=3mo&interval=1d&events=div%2Csplits%2CcapitalGains"
)
CAL = xc.get_calendar("XNYS")


def session(ts):
    return pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("America/New_York").date().isoformat()


def parse(data):
    item = data["chart"]["result"][0]
    if item["meta"]["symbol"] != "SPY":
        raise ValueError("Wrong symbol")
    quotes = item["indicators"]["quote"][0]
    bars = {}
    for i, ts in enumerate(item["timestamp"]):
        key = session(ts)
        if key in bars:
            raise ValueError("Duplicate session")
        bars[key] = {k: quotes[k][i] for k in ("open", "close", "volume")}
        bars[key].update(dividends=0.0, capital_gains=0.0, split=False)
    for kind, events in item.get("events", {}).items():
        for event in events.values():
            day = session(event["date"])
            if day in bars:
                if kind == "splits":
                    bars[day]["split"] = True
                else:
                    bars[day][
                        {"dividends": "dividends", "capitalGains": "capital_gains"}[kind]
                    ] += event["amount"]
    return bars


def update(db, bars, now):
    day = CAL.date_to_session(now.tz_convert("America/New_York").date(), direction="previous")
    if now < CAL.session_close(day) + pd.Timedelta(hours=1):
        day = CAL.previous_session(day)
    if now >= CAL.session_open(CAL.next_session(day)):
        raise ValueError("Outside post-close observation window")
    db.execute("CREATE TABLE IF NOT EXISTS observations(day TEXT PRIMARY KEY, bar TEXT, seen TEXT)")
    history = db.execute("SELECT day,bar,seen FROM observations ORDER BY day").fetchall()
    key = day.date().isoformat()
    if history:
        last = history[-1][0]
        if key < last or key > CAL.next_session(last).date().isoformat():
            raise ValueError("Missed session or clock reversal. No backfill.")
        wanted = [] if key == last else [key]
    else:
        wanted = [
            s.date().isoformat()
            for s in CAL.sessions_in_range(day - pd.Timedelta(days=50), day)[-20:]
        ]
        if len(wanted) != 20:
            raise ValueError("Calendar warm-up mismatch")
    records = {d: json.loads(raw) for d, raw, _ in history}
    for d in wanted:
        bar = bars.get(d)
        if not bar or bar["split"]:
            raise ValueError(f"Missing bar or split on {d}")
        for field in ("open", "close", "volume", "dividends", "capital_gains"):
            x = bar[field]
            if (
                x is None
                or not np.isfinite(x)
                or x < 0
                or (not x and field in ("open", "close", "volume"))
            ):
                raise ValueError(f"Invalid {field} on {d}")
        records[d] = bar
    frame = pd.DataFrame.from_dict(records, orient="index")
    frame.index = pd.to_datetime(frame.index)
    if not frame.index.equals(CAL.sessions_in_range(frame.index[0], day)):
        raise ValueError("Calendar discontinuity")
    frame["average"] = frame.close.rolling(20).mean()
    frame["capacity"] = np.floor(frame.volume.shift(1) * 0.0001)
    # Replay privately before atomically appending both journals.
    with sqlite3.connect(":memory:") as scratch:
        result = replay(frame, scratch)
        expected = scratch.execute("SELECT day,record FROM ledger ORDER BY day").fetchall()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS ledger(day TEXT PRIMARY KEY, record TEXT NOT NULL)")
        old = db.execute("SELECT day,record FROM ledger ORDER BY day").fetchall()
        if old != expected[: max(0, len(history) - 19)]:
            raise ValueError("Prior ledger mismatch")
        db.executemany(
            "INSERT INTO observations VALUES (?,?,?)",
            [(d, json.dumps(records[d]), now.isoformat()) for d in wanted],
        )
        db.executemany("INSERT INTO ledger VALUES (?,?)", expected[len(old) :])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    path = parser.parse_args().output
    path.mkdir(exist_ok=True, parents=True)
    with urlopen(Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as reply:
        bars = parse(json.load(reply))
    now = pd.Timestamp.now(tz="UTC")
    with sqlite3.connect(path / "forward.sqlite") as db:
        frame = update(db, bars, now)
        seen = db.execute("SELECT day, seen FROM observations ORDER BY day").fetchall()[19:]
    frame["captured_utc"] = [r[1] for r in seen]
    frame["phase"] = ["initialization"] + ["forward"] * (len(frame) - 1)
    frame.to_csv(path / "daily.csv", index=False)
    frame[frame.requested != 0].to_csv(path / "orders.csv", index=False)
    render(frame, path)
    page = path / "monitor.html"
    page.write_text(
        page.read_text()
        .replace("OFFLINE REPLAY", "FORWARD SIMULATION")
        .replace("Offline execution", "Forward simulation")
        .replace(
            "No live or forward performance.",
            f"Initial row is a seed. {len(frame) - 1} forward sessions. No live trading.",
        )
        .replace("Execution monitor", "Forward simulation monitor")
    )
    print(frame.tail(1).to_string(index=False))


if __name__ == "__main__":
    main()
