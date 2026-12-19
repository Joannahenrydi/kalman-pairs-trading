# Does a directional signal survive passive execution?

**The bid-heavy group averaged a +0.211 bp next-second midpoint move. Yet the back-of-queue simulation averaged −0.850 bp one second after a fill, even with zero delay.** These measure different populations. The first statistic conditions on the book. The second conditions on an opposing trade reaching a hypothetical resting order. The simulation probes both sides independently of the signal. It does not estimate the P&L of a signal-driven trading strategy.

![Imbalance bins and execution sensitivity](study.png)

## Observed book and trades

One Binance ETHUSDT spot session, 1 January 2024 UTC, from [Tardis downloadable samples](https://docs.tardis.dev/downloadable-csv-files). The files contain 552,054 five-level snapshots and 536,688 trades. Use local reception timestamps in microseconds. Match each whole second to the latest available book, reject quotes older than one second and drop labels crossing the 16:00 split or midnight. Compare the first 16 hours with the final eight. There is no fitted model or independent day.

| Signal | Early 1s rank IC | Late 1s | Late 5s | Late 10s |
|---|---:|---:|---:|---:|
| Best queue imbalance | 0.442 | 0.506 | 0.445 | 0.337 |
| Weighted midpoint displacement | 0.442 | 0.505 | 0.444 | 0.337 |
| Five-level imbalance | 0.438 | 0.498 | 0.438 | 0.330 |
| One-second order flow imbalance | 0.327 | 0.395 | 0.317 | 0.236 |

Queue imbalance divides bid minus ask quantity by their sum. The five-level version sums each side first. The microprice proxy displaces midpoint by half the spread times queue imbalance. Its sign is identical to the queue signal. OFI sums best-quote changes over the preceding second. Bid improvements add new size, retreats remove previous size, unchanged prices contribute size changes. Ask effects have opposite signs. Snapshots miss intervening messages.

Spearman correlations include unchanged outcomes. The **89.56%** one-second directional hit rate applies only to **6,963 of 28,625** late observations where both the signal and move were nonzero. Windows overlap and samples are autocorrelated. One holiday session cannot establish persistence.

## Simulated execution and adverse selection

Every ten seconds during the late sample, probe both best quotes with independent 0.01 ETH orders. Cancel at arrival if that side's touch changed or the book is stale. Otherwise wait five seconds after arrival. Count only opposing prints received strictly after arrival. A trade through the limit implies a fill. At the limit, require cumulative prints covering the order alone (front) or the displayed queue at arrival plus the order (back). Equal timestamps retain file order. No cancellations ahead, partial fills, fees, inventory or market response are modeled. Neither scenario reconstructs true queue position.

| Delay | Canceled on arrival | Front fill rate | Back fill rate | Back fill markout |
|---|---:|---:|---:|---:|
| 0 ms | 0 | 85.97% | 32.33% | −0.850 bp |
| 100 ms | 380 | 78.99% | 28.94% | −0.860 bp |
| 500 ms | 967 | 71.10% | 24.45% | −0.874 bp |

Each row uses the same 5,750 attempts per queue scenario. Markout is the side-signed difference between midpoint one second after the modeled fill and the limit, divided by the limit in basis points. Zero-delay front fills averaged −0.106 bp. Waiting behind displayed depth selects more adverse prints in this sample. Delays reflect simulated arrival offsets, not measured exchange latency.

[Signal diagnostics](signals.csv) · [Imbalance groups](buckets.csv) · [Execution scenarios](execution.csv) · [Implementation](../../src/pairs_trading/microstructure.py)

## Reproduce from the repository root

Only aggregate statistics are published. Keep the raw files outside the repository.

```bash
python -m pip install -e '.[dev,charts]'
mkdir -p ../lob
for feed in book_snapshot_5 trades
do
  curl -fsSL "https://datasets.tardis.dev/v1/binance/$feed/2024/01/01/ETHUSDT.csv.gz" -o "../lob/$feed.gz"
done
python -m pairs_trading.microstructure ../lob reports/microstructure
python scripts/plot_microstructure.py
python -m pytest -q
```
