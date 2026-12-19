# Offline execution drill | SPY

**483 sessions, 135 fills, zero historical exceptions.** The 2023–2024 replay checks order timing, cash conservation and restart behavior. The rejected Kalman strategy stayed disabled. This standalone benchmark never contacts a broker.

[Daily ledger](daily.csv) · [Order journal](orders.csv) · [Exceptions](alerts.csv) · [Downloadable monitor](monitor.html) · [Tests](../../tests/test_offline.py)

## Operating rules

Use raw SPY closes from January 2023. After 20 observations target 50% of NAV in whole shares when close exceeds the trailing 20-session average, otherwise zero. Execute the requested difference at the next supplied open with 5 bp adverse slippage. Reject shorts, insufficient cash and requests above $60,000. Cap fills at 0.01% of prior volume and cancel any remainder. Credit distributions to entering holdings on the ex-date. No interest, fees beyond modeled slippage, or forced final liquidation.

| Accounting bridge | USD |
|---|---:|
| Opening cash | 100,000.00 |
| Prior holdings, close to close | +8,023.97 |
| Change in shares, open to close | +4,451.80 |
| Distributions | +1,115.34 |
| Modeled slippage | −1,182.10 |
| Closing NAV | 112,409.01 |

Rounded components may differ by one cent. The same fills without slippage end at $113,591.10. This comparison isolates assumed cost on fixed quantities. It does not measure observed execution quality or predictive performance.

## Replay and recovery

From the repository root with the [public ETF snapshot](https://github.com/Joannahenrydi/defensive-tsmom-v19-locked-test/blob/ec7287e/inputs/etf_daily.csv) ending December 2024, run

```bash
python -m pip install -e '.[dev]'
python -m pairs_trading.offline /path/to/etf_daily.csv /tmp/spy-drill
python -m pytest -q
```

Open monitor.html locally in the output folder. Supply the full extended CSV to the same command to update the report. A SQLite transaction appends unseen days only after verifying the existing ledger prefix. A changed ledger or shorter replay stops the update. Preserve the old journal and use a separate output directory for revisions. Check alerts.csv for canceled or rejected quantities. Input errors stop the process, leaving the previous monitor dated as of its last successful update.

The replay checks daily P&L and reconstructs balances from fills internally. It cannot verify a broker statement. It rejects splits, duplicate sessions and gaps longer than five days but does not verify every exchange holiday or missing session. Capacity, halt, insolvency, partial fills and corrupted balances are exercised with synthetic tests. No scheduler, live prices or paper account is enabled.
