import numpy as np
import pandas as pd

from pairs_trading.microstructure import SECOND, asof, features, fill_delay


def test_backward_only_and_stale():
    f = pd.DataFrame({"mid": [101.0, 102.0]}, index=[10, 2 * SECOND])
    out = asof(f, np.array([9, 10, SECOND + 11, 2 * SECOND]))
    assert out.mid.isna().tolist() == [True, False, True, False]
    assert out.mid.iloc[1] == 101.0


def test_ofi_and_weighted_mid():
    book = {}
    for i in range(5):
        book[f"bids[{i}].amount"] = [3.0, 5.0, 6.0]
        book[f"asks[{i}].amount"] = [1.0, 2.0, 2.0]
    book["bids[0].price"] = [99, 99, 100]
    book["asks[0].price"] = [101, 101, 101]
    out = features(pd.DataFrame(book))
    assert out.ofi.tolist() == [0, 1, 7]
    assert out.micro.iloc[0] == 50
    assert out.queue.iloc[0] == 0.5


def test_price_time_proxy():
    z = pd.DataFrame(
        {
            "price": [99, 100, 100, 99],
            "amount": [3.0, 0.02, 0.05, 0.01],
            "side": ["buy", "sell", "sell", "sell"],
        },
        index=[1, 2, 3, 4],
    )
    assert fill_delay(z, 100, 0.05, 1, "front") == 2
    assert fill_delay(z, 100, 0.05, 1, "back") == 3
    assert fill_delay(z, 100, 2, 1, "back") == 4
    assert fill_delay(z.iloc[:3], 100, 2, 1, "back") is None
    assert fill_delay(z, 101, 2, -1, "back") is None
