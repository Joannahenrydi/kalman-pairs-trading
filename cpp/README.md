# C++20 price–time matching engine

A single-threaded continuous limit book with integer ticks and lots. The engine crosses at the resting price, consumes each price level in FIFO order, keeps partially filled makers in place and expires unfilled market quantity. It is isolated from the trading adapters and the SPY simulation.

## Build and check

From the repository root, use a C++20 compiler and Python 3.11+.

```bash
c++ -std=c++20 -O3 -Wall -Wextra -Werror cpp/main.cpp -o /tmp/book
python3 cpp/parity_tests.py /tmp/book
printf 'L 9 S 101 3\nL 2 S 101 4\nL 1 B 102 5\nC 2 - 0 0\n' | /tmp/book
/tmp/book benchmark
/tmp/book batch
```

The incoming buy consumes maker 9 before maker 2 despite the larger ID. The final cancel removes the two remaining lots.

```text
OK 0 101
OK 0 101
OK 0 101 9:1:101:3 2:1:101:2
OK 0 0
```

Each input line contains kind, positive ID, side, price and quantity. L means limit, M means market with price zero, C means cancel with side dash and both numbers zero. Output gives status, best bid and ask (zero if absent), then maker:taker:price:quantity fills. End of input dumps resting orders by side and ascending price, FIFO within level. Rejected duplicates, unknown cancels and invalid quantities leave the book unchanged. Malformed input terminates with exit code 2.

[Book](book.hpp) · [CLI and benchmark](main.cpp) · [Python oracle](verify.py) · [Tests](parity_tests.py)

Ordered price maps hold FIFO lists. An ID hash table points to list nodes for direct removal. A new level costs O(log L) for L levels. Cancel uses expected constant-time ID lookup and logarithmic level lookup. Session-wide ID uniqueness uses memory proportional to accepted order count. No concurrency, self-trade prevention, modification, persistence or exchange connectivity is modeled.

## Verification and snapshot replay

Four tests cover FIFO, sweeping, partial fills, cancellation, malformed messages and a deterministic 20,000-command stream. The Python oracle scans live orders in insertion order. It compares status, top quotes and all fills after each command, plus the entire resting book at the end. The same suite passed with AddressSanitizer and UndefinedBehaviorSanitizer locally.

Use the [same ETHUSDT sample](../reports/microstructure/README.md) to reproduce the [snapshot results](replay.csv).

```bash
python3 cpp/verify.py /tmp/book --snapshot ../lob/book_snapshot_5.gz
```

Take the first received five-level snapshot of each UTC minute on 1 January 2024. Represent one aggregate order per level with a 0.01 USDT tick and 0.0001 ETH lot. Probe each side with a one-ETH market order, then clear the remaining levels before the next snapshot. The two probes consume opposite sides. The oracle checked all 20,160 commands.

| Side | Full fills / 1,440 | Swept multiple levels | Mean slippage vs touch, full fills only |
|---|---:|---:|---:|
| Buy | 1,425 | 31 | 0.00146 bp |
| Sell | 1,430 | 38 | 0.00220 bp |

The 25 incomplete probes exhausted visible depth. The averages exclude those probes, spread and fees. Independent snapshot sweeps cannot reconstruct actual queue priority, deeper liquidity or realized fills.

## Local timing

[Five runs](benchmark.csv) on Apple silicon arm64, Apple Clang 21, C++20 with -O3. Each run warms up 10,000 commands then measures 500,000 commands with 200,000 fills. The repeated sequence adds a bid and ask, partially crosses the ask, sweeps its remainder and cancels the bid. It returns to an empty book each cycle.

Median batch throughput was **21.0 million commands/s**. The separate timer-instrumented loop reported p50 **42 ns** and p99 **84 ns**. These values show substantial clock quantization. The tiny working book and predictable flow favor cache and branch behavior. Timing excludes text parsing, networking, persistence, risk and order routing. Use these figures only to compare this local workload.
