# BTC 24h Race Bot — btc-race-24h-20261201-1800

[![make.fun](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/c/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/vivcupu21/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/c/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/vivcupu21/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/c/btc-race-24h-20261201-1800)

A trend-following bot for the [make.fun](https://make.fun/c/btc-race-24h-20261201-1800) bounty
"Race a BTC trading bot live for 24 hours" ($100). It trades Coinbase Wrapped BTC
(cbBTC) against USDC on 1-minute on-chain bars from the Orca Whirlpool pool, starting
with $1,000 of paper money. Simulation only — no real money is traded.

## How it works

`main.py` (Python 3.13, standard library only) speaks the `agent-fun/bars-replay/v1`
protocol through the vendored SDK shim in `vendor/` (a byte-for-byte copy of the
kit's `sdk/makefun_bars.py`): it reads one JSON line per minute and answers every
batch with exactly one reply carrying its orders. Orders decided on the bar that
closes at minute *t* fill at the next bar's open, charged a 4 bps fee, 2 bps of
slippage and constant-product price impact, so a full-size round trip costs
roughly 30–40 bps. Every trade must catch a move clearly bigger than that.

**Entry (long only, all cash):** the close breaks above the highest close of the
previous 40 bars, while the close sits above its 144-bar EMA and the 240-bar
(4-hour) return is above +50 bps. The breakout alone fires on dead-cat bounces in
a falling market; the EMA and 4-hour-return filters keep the bot out of downtrends.

**Exit (sell everything):** the close falls 200 bps (2%) below the highest close
seen since entry (trailing stop), or the trade goes 120 bars without a new high
while sitting below its entry close (stale-trade exit — in a real uptrend new
highs keep coming; in a bounce that fades, this cuts the loss to a few dollars
instead of riding to the stop).

**Deliberately absent:** 1-minute EMA-cross exits. In testing they whipsawed badly
(26 trades, −$34 on the dev window), so the bot never exits on a cross.

## Local results (published dev window, exact harness fill math)

| Check | Result |
|---|---|
| Dev window net PnL | **+$34.63** (gate: > $0) |
| Trades | 1 (buy bar 160, held to the end) |
| Max drawdown | 1.9% (bar: ≤ 25%) |
| Determinism | Two runs, identical reply logs |
| Official `grade-local` | `valid: true`, net PnL 34,633,111 micro-USDC, 0 rejected orders |

Stress tests with the same rules: the dev window run backwards (a downtrend)
loses only $1.80, and a flat random-walk window loses $1.30 — the bot stays out
of trouble when there is no trend to ride.

## Run it locally

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process --worktree
```

Requires `python3.13` on PATH for the process driver (or `--driver docker`).
