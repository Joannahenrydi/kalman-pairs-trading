import sqlite3

import numpy as np
import pandas as pd
import pytest

from pairs_trading.offline import execute, load, reconcile, replay


def fixture(tmp_path):
    path = tmp_path/"prices.csv"
    prices = np.r_[np.arange(100.,125.), 80., 81., 82.]
    pd.DataFrame({"symbol": "SPY", "date": pd.bdate_range("2023-01-03", periods=len(prices)),
                      "open": prices-.5, "close": prices, "volume": 1e7, "dividends": 0.,
                      "stock_splits": 0., "capital_gains": 0.}).to_csv(path, index=False)
    return load(path)


def test_next_open_and_dividend(tmp_path):
    x = fixture(tmp_path)
    x.loc[x.index[21], "dividends"] = .75
    f = replay(x, sqlite3.connect(":memory:"))
    assert f.qty.iloc[0] == 0 and f.qty.iloc[1] == f.next_request.iloc[0] > 0
    assert f.fill.iloc[1] == pytest.approx(119.5*1.0005)
    assert f.income.iloc[2] == f.shares.iloc[1]*.75
    assert f.shares.iloc[-1] == 0
    np.testing.assert_allclose(f.frictionless-f.nav, f.slippage.cumsum(), atol=1e-7)


def test_restart_and_revision(tmp_path):
    x = fixture(tmp_path)
    file = tmp_path/"journal.sqlite"
    first = sqlite3.connect(file)
    replay(x.iloc[:-3], first)
    first.close()
    db = sqlite3.connect(file)
    full = replay(x, db)
    pd.testing.assert_frame_equal(full, replay(x, db))
    assert db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == len(full)
    x.iloc[20, x.columns.get_loc("open")] += 1
    with pytest.raises(ValueError, match="History"):
        replay(x, db)


@pytest.mark.parametrize("request_qty,cash,cap,halt,result", [
    (15, 5000, 10, False, (10,"PARTIAL_CANCEL")),
    (15, 5000, 0, False, (0,"REJECT_CAPACITY")),
    (-1, 5000, 20, False, (0,"REJECT_LIMIT")),
    (601, 100000, 700, False, (0,"REJECT_LIMIT")),
    (10, 1000, 20, False, (0,"REJECT_CASH")),
    (10, 5000, 20, True, (0,"REJECT_HALT"))])
def test_risk(request_qty, cash, cap, halt, result):
    assert execute(request_qty, 100, cash, 0, cap, halt) == result


def test_break(tmp_path):
    rows = replay(fixture(tmp_path), sqlite3.connect(":memory:")).to_dict("records")
    rows[-1]["cash"] += 1
    with pytest.raises(ValueError, match="Ledger"):
        reconcile(rows)


def test_bad_market_data(tmp_path):
    fixture(tmp_path)
    path = tmp_path/"prices.csv"
    df = pd.read_csv(path)
    df.loc[2,"stock_splits"] = 2
    df.to_csv(path,index=False)
    with pytest.raises(ValueError):
        load(path)


def test_monitor(tmp_path):
    from pairs_trading.monitor import render
    frame = replay(fixture(tmp_path), sqlite3.connect(":memory:"))
    render(frame, tmp_path)
    html = (tmp_path/"monitor.html").read_text()
    assert html.count("<polyline") == 2 and frame.day.iloc[-1] in html
    assert pd.read_csv(tmp_path/"alerts.csv").empty
