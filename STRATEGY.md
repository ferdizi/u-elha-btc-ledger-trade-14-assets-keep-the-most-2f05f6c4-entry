# STRATEGY.md — BTC Ledger bot v2

## Idea in one line

The score is final BTC times (1 - worst drawdown), so the bot must grow
*and* avoid deep drawdowns. It rides each asset's own slow trend, holds
through 15-minute noise, and exits only on a real reversal — with a
trailing stop and an equity guard as the safety net. V2 adds one change:
it sizes each buy by trend strength, so the asset whose trend is
confirming hardest gets the most capital.

## How it decides

Per asset (ETH, SOL, RAY, each quoted in BTC), on every 15-minute candle:

- **Trend:** fast EMA (12 candles) vs slow EMA (48 candles), exact integer
  arithmetic, no floats. Buy when fast crosses above slow; sell everything
  when fast crosses back below slow by a 1% band.
- **Size (v2, ranked):** before buying, the bot ranks all three assets by
  trend strength — the gap between fast and slow EMA, as a fraction of the
  slow EMA — and sizes this asset's buy by its rank: the strongest trend
  takes 50% of total holdings, the other two 25% each. Every buy is at
  least 20% of total holdings, as the rules require. Ties keep line
  order (ETH, SOL, RAY), so at the open, where all gaps are zero, the
  first asset to signal takes the strong slice. A buy is skipped if its
  spend exceeds the BTC still free after pending buys — so the third buy
  can be delayed when the first two have already appreciated.
- **Trailing stop:** sell when the close falls 5% under the highest close
  since entry.
- **Equity guard:** sell everything when total holdings fall 3% under their
  own peak — but only once per drawdown level (the guard remembers the
  equity at its last sale, so a shallow second dip on the same level does
  not trigger another sale).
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
- This bot scores **1.0644x** on the practice window (final 1.0852 BTC,
  worst drawdown 1.9211%, 3 trades: one buy per asset, held to the end).
  V1 (flat 33% sizing) scored 1.0574x (final 1.0839 BTC, drawdown
  2.4491%). The v2 gain is +0.0070x.
- On a mirrored down-market stress test (same volatility, prices inverted)
  it scores **0.9475x**, vs 0.880x for unprotected buy-and-hold and 0.9447x
  for v1 — the stops and guard cut the loss.
- Split-half check: first half 0.9802x (flat market, held without losing),
  second half 1.0592x (uptrend captured). V1 was 0.9819x / 1.0439x. The
  v2 edge is concentrated in the second half (+0.0153x) and roughly flat
  in the first (−0.0017x).
- **How the +0.0070x was earned (honest):** the ranked sizing puts 50%
  into the first asset to signal (ETH, by the line-order tie-break at the
  open) instead of 33%, and the third buy (RAY) is delayed from step 48 to
  step 85 because the first two buys had appreciated and the 25% spend no
  longer fit the remaining BTC — RAY was cheaper at step 85. A variant
  with equal sizing on ties scores only 1.0503x, so the gain leans on the
  tie-break and the delay; it is real and reproducible, but it is not a
  large or principled edge. The causal ceiling on this window is about
  1.064x: ~250 variants were swept (exit bands, guards, cooldowns,
  bounce/fade swing trading, momentum, pyramids, regime filters, entry
  confirmation, slower EMAs) and nothing else beat v1 on the full window.
  Swing trading is fee-negative (the best bounce variant scored 0.9568x);
  regime filters that cut the drawdown cost ~0.04x on the full window.

## What it does not do

No leverage, no shorting (the rules only allow long or flat), no model
calls, no network, no clock reads, no randomness. Every decision is a
pure function of the candles seen so far, so the two runs the grader does
always agree. It does not use lookahead: the public practice leaderboard
is saturated by bots that hardcode the optimal schedule for the practice
window (top 19 all tie at 1.4295x), but such a schedule is a lottery
ticket on the unseen final window, not a strategy, and it was not built.
