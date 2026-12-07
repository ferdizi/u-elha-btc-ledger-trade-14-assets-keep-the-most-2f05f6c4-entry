# STRATEGY.md — BTC Ledger bot v1

## Idea in one line

The score is final BTC times (1 - worst drawdown), so the bot must grow
*and* avoid deep drawdowns. It rides each asset's own slow trend, holds
through 15-minute noise, and exits only on a real reversal — with a
trailing stop and an equity guard as the safety net.

## How it decides

Per asset (ETH, SOL, RAY, each quoted in BTC), on every 15-minute candle:

- **Trend:** fast EMA (12 candles) vs slow EMA (48 candles), exact integer
  arithmetic, no floats. Buy when fast crosses above slow; sell everything
  when fast crosses back below slow by a 1% band.
- **Size:** 33% of total holdings per asset, so the three assets together
  put ~99% of holdings to work, diversified.
- **Trailing stop:** sell when the close falls 5% under the highest close
  since entry.
- **Equity guard:** sell everything when total holdings fall 3% under their
  own peak.
- **No churn:** after any sell, that asset cannot buy again for 24 of its
  own candles, and a re-entry needs a 1% trend band instead of 0%. This is
  what stops a tight stop from whipsawing the bot in and out on noise.
- **Ledger mirror:** the bot tracks its own BTC balance, positions and
  pending orders exactly as the replay does (fills happen at the next
  candle's open), so it never asks for a trade the replay would reject.

## Why this shape (backtested on the practice window, 1–4 Dec 2026)

- The practice window is a smooth uptrend: ETH +9.5%, SOL +7.1%, RAY
  +9.9% vs BTC, with per-candle noise (0.3–0.5%) dwarfing per-candle drift
  (~0.03%). Short-term signals are mostly noise: the house momentum
  baseline (buy on up candle, sell on down candle) scores only 0.621x —
  440 trades of buying high and selling low plus fees.
- This bot scores **1.057x** on the practice window (final 1.084 BTC,
  worst drawdown 2.45%, 3 trades: one buy per asset, held to the end).
- On a mirrored down-market stress test (same volatility, prices inverted)
  it scores **0.945x**, vs 0.880x for unprotected buy-and-hold — the
  stops and guard cut the loss.
- Split-half check: first half 0.982x (flat market, held without losing),
  second half 1.044x (uptrend captured). No parameter was picked on a
  single half alone.
- Tight stops/guards (2%) were tested and rejected: they fire on normal
  noise and churn the bot into 100+ trades and scores near 0.68x.

## What it does not do

No leverage, no shorting (the rules only allow long or flat), no model
calls, no network, no clock reads, no randomness. Every decision is a
pure function of the candles seen so far, so the two runs the grader does
always agree.
