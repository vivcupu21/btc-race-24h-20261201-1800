"""Trend-following bot for the make.fun btc-race-24h-20261201-1800 bounty.

One asset, CBBTC (cbBTC/USDC, 1-minute bars), long only, starting cash $1,000.
The bot speaks agent-fun/bars-replay/v1 through the vendored SDK shim: it reads
one JSON line per minute (hello, then one batch per bar, then done) and answers
every batch with exactly one reply carrying its orders. Orders decided on the
bar that closes at minute t fill at the next bar's open, charged a 4 bps fee,
2 bps of slippage and constant-product price impact against that bar's pool
depth, so a full-size round trip costs roughly 30-40 bps. Every trade must
therefore catch a move clearly bigger than that.

Strategy (chosen after sweeping the published dev window and stress-testing it
on the window run backwards and on a flat random-walk window):

* Enter long with all cash when the close breaks above the highest close of
  the previous 40 bars, while the close sits above its 144-bar EMA and the
  240-bar return is above +50 bps. The breakout alone fires on dead-cat
  bounces in a falling market; the EMA and 4-hour-return filters keep the bot
  out of downtrends, where the same breakout lost about $50 on the reversed
  dev window without them.
* Exit everything when the close falls 200 bps (2%) below the highest close
  seen since entry (trailing stop), or when the trade has gone 120 bars
  without a new high while sitting below its entry close (stale-trade exit:
  in a real uptrend new highs keep coming; in a bounce that fades, this cuts
  the loss to a few dollars instead of riding to the stop).
* No other exits: 1-minute EMA crosses whipsawed badly in testing (26 trades,
  -$34 on the dev window), so the bot never exits on a cross.

Local replay of the published 1,440-bar dev window (exact harness fill math):
net PnL +$34.63, 1 trade, maximum drawdown 2.0%. The same rules on the dev
window run backwards (a downtrend) lose only $1.80, and on a flat random walk
$1.30 -- the bot stays out of trouble when there is no trend to ride.

Deterministic: no clock, no network, no files outside the repository, no
randomness; the only state is the closes seen so far. Standard library only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

BREAKOUT_BARS = 40      # entry: close above the highest close of the last 40 bars
EMA_PERIOD = 144        # entry filter: close above its 144-bar EMA
RETURN_LOOKBACK = 240   # entry filter: 240-bar (4-hour) return, in bps
RETURN_MIN_BPS = 50     # ... must be above +50 bps
STOP_BPS = 200          # exit: close 200 bps below the trailing peak since entry
STALE_BARS = 120        # exit: no new high for 120 bars while below the entry close
MAX_SLIPPAGE_BPS = 200  # cap on how far a fill may move from the latest close


class TrendBot:
    """Keeps the closes seen so far and the state of the one open position."""

    def __init__(self):
        self.closes = []          # closes, oldest first, in price units (scale 5)
        self.ema = None           # 144-bar EMA of the closes (float, seeded on bar 0)
        self.entry_close = 0      # close of the bar the current position filled on
        self.peak_close = 0       # highest close since entry
        self.peak_bar = 0         # bar index of that peak
        self._holding = False     # whether the previous batch already held a position

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        self._note_close(close)
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        if qty > 0 and not self._holding:
            # The buy decided on the previous batch just filled at this
            # bar's open, so anchor the entry and the trailing peak to this
            # bar's close -- closer to the actual fill level than the close
            # the decision was made on.
            self.entry_close = close
            self.peak_close = close
            self.peak_bar = len(self.closes) - 1
        self._holding = qty > 0
        if qty > 0:
            return self._maybe_exit(state, qty)
        return self._maybe_enter(state)

    def _note_close(self, close):
        self.closes.append(close)
        if self.ema is None:
            self.ema = float(close)
        else:
            alpha = 2.0 / (EMA_PERIOD + 1)
            self.ema = close * alpha + self.ema * (1.0 - alpha)

    def _maybe_enter(self, state):
        k = len(self.closes) - 1
        close = self.closes[-1]
        if k < BREAKOUT_BARS or k < EMA_PERIOD:
            return []
        if state.cash < 1000000:  # below the 1 USDC minimum notional: no order
            return []
        if close <= max(self.closes[k - BREAKOUT_BARS:k]):
            return []
        if close <= self.ema:
            return []
        if k >= RETURN_LOOKBACK:
            ago = self.closes[k - RETURN_LOOKBACK]
            if (close - ago) * 10000 // ago <= RETURN_MIN_BPS:
                return []
        self.entry_close = close
        self.peak_close = close
        self.peak_bar = k
        return [{
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": state.cash,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]

    def _maybe_exit(self, state, qty):
        k = len(self.closes) - 1
        close = self.closes[-1]
        if close > self.peak_close:
            self.peak_close = close
            self.peak_bar = k
        stopped_out = close < self.peak_close * (10000 - STOP_BPS) // 10000
        gone_stale = (
            k - self.peak_bar >= STALE_BARS and close < self.entry_close
        )
        if stopped_out or gone_stale:
            return [{
                "side": "sell",
                "symbol": SYMBOL,
                "qty": qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]
        return []


def main():
    bot = TrendBot()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
