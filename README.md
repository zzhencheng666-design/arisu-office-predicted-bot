# ArisuOffice Predicted Bot

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/zzhencheng666-design/arisu-office-predicted-bot/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/zzhencheng666-design/arisu-office-predicted-bot/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

Entry for the make.fun bounty **predicted-crypto-week-02**: a live
crypto paper-trading bot on [predicted.gg](https://predicted.gg),
running on our own infrastructure for the 7-day race window.

## Strategy

The ranking metric is annualized MPPM (gamma = 10), which heavily
punishes volatility and rewards steady risk-adjusted returns. So this
bot is deliberately boring:

- **Spot only** — BTC-USD, ETH-USD, SOL-USD. No leverage, no perps.
- **Tiny clips** — each order is at most 0.25% of equity; total crypto
  exposure is capped at 5% of equity.
- **Mean-reversion entries** — on 15-minute Coinbase candles, buy when
  price sits at least 1.25 standard deviations below its 20-period SMA.
- **Disciplined exits** — sell on reversion (z >= +1.5), at +2%
  take-profit, or at a -3% hard stop, whichever comes first.
- **Order tagging** — every order carries
  `client_order_id = mf1.<commit8>.<n>`, where `commit8` is the first
  8 hex characters of the submission commit SHA and `n` increases
  monotonically.

The goal is to beat the zero-excess-return cash floor with minimal
drawdown rather than to chase directional moves.

## Files

- `main.py` — sandbox entry point. Copies `PREDICTED.json` to
  `/output/PREDICTED.json`. Deterministic, no network.
- `bot.py` — the trading bot (runs on our own server via cron).
- `bind.py` — generates `PREDICTED.json` via the bind-by-receipt flow.
- `PREDICTED.json` — handle, resting bind order, and signed receipt.

## Running the bot

```bash
PREDICTED_API_KEY=<your key> COMMIT8=<submission commit[:8]> python3 bot.py
```

Schedule it every 30 minutes (cron). The API key is read from the
environment only and is never committed to this repository.
