# SPY forward simulation

This independent execution benchmark consumes public Yahoo Finance daily bars after the US close. It has no broker connection. The Kalman strategy stays disabled.

## Start

From a clean checkout, install the package and choose a private directory outside the repository.

```bash
python -m pip install -e '.[dev]'
python -m pairs_trading.forward ../SPY-forward
```

Run again with the same directory at least one hour after each XNYS close and before the next open. The original local journal was initialized on 19 December 2026 UTC using the 18 December close. The first 20 bars seed the moving average. The initial ledger row starts in cash and is excluded from forward observations.

## Execution and controls

The [benchmark rules](../reports/offline/README.md) determine the next request using only the archived close. On the following post-close run, the simulator applies that request to the reported open with five basis points of adverse slippage. Fills are modeled after the fact. No intraday quote or broker confirmation is observed.

SQLite stores the first captured bars and timestamps. Duplicate runs keep those observations. The engine rebuilds and reconciles prior records before appending. Missing sessions, unsupported splits, invalid bars or ledger differences stop processing. Retain the original journal if a run is missed. Any new series needs a separate folder and start date.

Review monitor.html, daily.csv, orders.csv and alerts.csv locally. Check the last date before relying on the display. The feed can be delayed or revised, including dividends. A local schedule needs a running device and connectivity. No performance results are claimed at initialization.
