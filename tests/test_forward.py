import sqlite3

import pandas as pd
import pytest

from pairs_trading.forward import CAL, update

SEED = pd.Timestamp("2026-12-19T04:00Z")
NEXT = pd.Timestamp("2026-12-21T23:00Z")


def prices():
    return {
        d.date().isoformat(): {
            "open": 100.0,
            "close": 100.0 + i,
            "volume": 1e7,
            "dividends": 0.0,
            "split": False,
            "capital_gains": 0.0,
        }
        for i, d in enumerate(CAL.sessions_in_range("2026-11-01", "2026-12-23"))
    }


def test_forward_only(tmp_path):
    db = sqlite3.connect(tmp_path / "forward.sqlite")
    bars = prices()
    seed = update(db, bars, SEED)
    assert len(seed) == 1 and seed.qty.iloc[0] == 0
    bars["2026-12-18"]["close"] = 10.0
    pd.testing.assert_frame_equal(seed, update(db, bars, SEED))
    f = update(db, bars, NEXT)
    assert f.qty.iloc[-1] == seed.next_request.iloc[0] > 0
    assert f.fill.iloc[-1] == pytest.approx(100.05)
    assert db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 2


def test_no_backfill():
    db = sqlite3.connect(":memory:")
    update(db, prices(), SEED)
    with pytest.raises(ValueError, match="Missed"):
        update(db, prices(), NEXT + pd.Timedelta(days=1))
    assert db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 1


def test_stale_split_and_clock():
    db = sqlite3.connect(":memory:")
    update(db, prices(), SEED)
    for bars in [{}, {"2026-12-21": {"split": True}}]:
        with pytest.raises(ValueError, match="Missing"):
            update(db, bars, NEXT)
    with pytest.raises(ValueError, match="Outside"):
        update(db, prices(), NEXT - pd.Timedelta(hours=4))


def test_corrupt_state():
    db = sqlite3.connect(":memory:")
    update(db, prices(), SEED)
    db.execute("UPDATE ledger SET record='invalid'")
    db.commit()
    with pytest.raises(ValueError, match="mismatch"):
        update(db, prices(), NEXT)
