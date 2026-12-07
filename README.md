# BTC Ledger Bot — Drawdown-Guarded EMA Trend Follower

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ferdizi/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-entry/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ferdizi/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-entry/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the make.fun bounty **"BTC Ledger: Trade 3 Assets, Keep the Most BTC"**. It starts with 1.0 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC times (1 − worst drawdown).

## Strategy

Drawdown-guarded EMA trend following — see [STRATEGY.md](STRATEGY.md) for the full reasoning and backtest numbers. In short: buy 33% of holdings per asset when its fast EMA (12) crosses above its slow EMA (48), sell everything on a trend break, a 5% trailing stop, or a 3% equity drawdown guard, with a 24-candle re-entry cooldown so exits never churn on noise.

Practice window (1–4 Dec 2026): **score 1.057x** (final 1.084 BTC, worst drawdown 2.45%, 3 trades). Mirrored down-market stress test: **0.945x** vs 0.880x for unprotected buy-and-hold. House momentum baseline on the same window: 0.621x.

## Run

```sh
python3 main.py
```

Reads one JSON candle per line on stdin, writes one JSON decision per line on stdout, exits at end of input. Python 3.13 standard library only, exact integer arithmetic, deterministic.

## Files

- `main.py` — the bot (entrypoint)
- `STRATEGY.md` — how it decides, and why
- `LICENSE` — MIT
