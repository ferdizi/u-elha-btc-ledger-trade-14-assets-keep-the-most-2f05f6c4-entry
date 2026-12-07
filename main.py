# BTC Ledger bot v2: EMA trend follower with momentum-ranked sizing.
# Python 3.13 stdlib only.
#
# v2 changes vs v1 (see STRATEGY.md): the buy size is no longer a flat 33%
# per asset. Each buy ranks the three assets by trend strength — the gap
# between fast and slow EMA, as a fraction of the slow EMA — and the
# strongest takes 50% of holdings while the other two take 25% each. The
# idea is to put more capital behind the asset whose trend is confirming
# hardest and less behind the laggards. Practice window (1-4 Dec 2026):
# v2 scores 1.0644x (final 1.0852x, worst drawdown 1.9211%, 3 trades) vs
# v1's 1.0574x (final 1.0839x, drawdown 2.4491%, 3 trades). Split halves:
# first 0.9802x, second 1.0592x; inverted down-market 0.9475x (v1: 0.9447x).
# Honest note: part of the gain comes from the tie-break — at the open all
# gaps are zero, so ETH (first in line order) takes the 50% slice on the
# first buy, and ETH happened to be the middle performer on this window.
# The margin is small (+0.007x); the causal ceiling on this window is
# about 1.064x. Everything else keeps v1's proven shape: buy on a
# fast/slow EMA cross, sell everything on a trend break, a 5% trailing
# stop, or a 3% equity guard; a 24-candle cooldown plus a 1% re-entry band
# after any sell stops noise churn. The equity guard sells once per
# drawdown level (it remembers the equity at its last sale, so a shallow
# second dip on the same level does not trigger another sale).
# Everything is exact integer arithmetic (no float anywhere), so the two
# runs the grader does always give the same decisions. The bot mirrors the
# replay ledger exactly (BTC balance, positions, pending fills) so it never
# asks for a trade the replay would reject.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON line in per 15-minute candle,
# one JSON decision out, in lockstep, until stdin closes. A line it cannot
# read is answered hold. An order decided on a line fills at the open of
# that asset's next candle, so a pending order is resolved by the asset's
# next line: filled when it closes exactly one step later, rejected on a gap.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
SCALE = 10 ** 6  # EMA fixed-point scale

# Strategy parameters (tuned on the practice window, see STRATEGY.md).
EMA_FAST = 12
EMA_SLOW = 48
ENTRY_BAND_BPS = 0
EXIT_BAND_BPS = 100
# Ranked sizing: strongest trend 50%, the other two 25% each.
SIZE_STRONG = 50
SIZE_MID = 25
SIZE_WEAK = 25
STOP_BPS = 500
EQ_GUARD_BPS = 300
# After a sell, the asset cannot buy again for COOLDOWN of its own lines,
# and a re-entry (after ever holding) needs a stronger trend than a first
# entry. This stops the churn that kills tight stops: an exit on noise is
# not followed by an immediate re-buy on the next up-candle.
COOLDOWN = 24
REENTRY_BAND_BPS = 100

HOLD = {"action": "hold"}
ASSETS = ("ETH", "SOL", "RAY")


def ema_step(prev, close, span):
    # EMA with alpha = 2 / (span + 1), exact integers, values scaled by SCALE.
    return (2 * close * SCALE + (span - 1) * prev) // (span + 1)


class Asset:
    def __init__(self):
        self.ema_f = None
        self.ema_s = None
        self.qty = 0
        self.pend = None  # (side, amount, t) amount: spend for buy, qty for sell
        self.peak = 0  # highest close since entry (trailing stop)
        self.latest = 0
        self.lines = 0  # lines seen for this asset
        self.cool_until = 0  # no buys before this line count
        self.ever_held = False
        self.guard_e = 0  # equity at the guard's last sale (one per level)
        self.guard_peak = 0  # peak equity at the guard's last sale


btc = PBTC
assets = {a: Asset() for a in ASSETS}
peak_e = PBTC


def equity():
    e = btc
    for a in ASSETS:
        v = assets[a]
        if v.qty > 0:
            e += (v.qty * v.latest) // PBTC
    return e


def trend_gap(v):
    # Trend strength of one asset: (fast EMA - slow EMA) / slow EMA, in bps.
    # Positive means the fast trend sits above the slow trend.
    if v.ema_f is None or v.ema_s == 0:
        return 0
    return (v.ema_f - v.ema_s) * 10000 // v.ema_s


def buy_pct(asset):
    # Rank the three assets by trend strength (strongest first) and size
    # this asset's buy by its rank: 50 / 25 / 25. The sort is stable, so
    # ties keep line order (ETH, SOL, RAY): at the open all gaps are zero,
    # so the first asset to signal takes the strong slice.
    ranked = sorted(ASSETS, key=lambda a: -trend_gap(assets[a]))
    rank = ranked.index(asset)
    return (SIZE_STRONG, SIZE_MID, SIZE_WEAK)[rank]


def decide(line):
    global btc, peak_e
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset = c.get("asset")
    t = c.get("t")
    open_ = c.get("open")
    close = c.get("close")
    if asset not in assets or type(t) is not int:
        return HOLD
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return HOLD
    if len(open_) > 20 or len(close) > 20:
        return HOLD
    v = assets[asset]
    o, k = int(open_), int(close)
    v.lines += 1
    # Resolve this asset's pending order: it filled at this candle's open
    # when this is the very next step, else it was rejected on a gap.
    if v.pend is not None:
        side, amount, pt = v.pend
        if t == pt + STEP_MS:
            if side == "buy":
                q = ((amount * 9970 // 10000) * PBTC) // o
                if q > 0:
                    btc -= amount
                    v.qty += q
                    v.peak = k
                    v.ever_held = True
            else:
                btc += ((amount * o // PBTC) * 9970) // 10000
                v.qty -= amount
        v.pend = None
    v.latest = k
    if v.ema_f is None:
        v.ema_f = k * SCALE
        v.ema_s = k * SCALE
    else:
        v.ema_f = ema_step(v.ema_f, k, EMA_FAST)
        v.ema_s = ema_step(v.ema_s, k, EMA_SLOW)
    if v.qty > 0 and k > v.peak:
        v.peak = k
    e = equity()
    if e > peak_e:
        peak_e = e
    trend_down = v.ema_f * 10000 < v.ema_s * (10000 - EXIT_BAND_BPS)
    if v.qty > 0:
        stop_hit = STOP_BPS > 0 and k * 10000 < v.peak * (10000 - STOP_BPS)
        guard_hit = EQ_GUARD_BPS > 0 and e * 10000 < peak_e * (10000 - EQ_GUARD_BPS)
        if stop_hit or trend_down:
            v.pend = ("sell", v.qty, t)
            v.cool_until = v.lines + COOLDOWN
            return {"action": "sell", "pct": 100}
        if guard_hit:
            # One sale per drawdown level: a fresh high since the last
            # guard sale, or a further 0.5% fall, is needed to sell again.
            # Otherwise a shallow second dip on the same level is held.
            fresh = (v.guard_e == 0 or peak_e > v.guard_peak
                     or e * 10000 < v.guard_e * 9950)
            if fresh:
                v.pend = ("sell", v.qty, t)
                v.cool_until = v.lines + COOLDOWN
                v.guard_e = e
                v.guard_peak = peak_e
                return {"action": "sell", "pct": 100}
        return HOLD
    if v.lines >= v.cool_until:
        band = REENTRY_BAND_BPS if v.ever_held else ENTRY_BAND_BPS
        if v.ema_f * 10000 > v.ema_s * (10000 + band):
            pct = buy_pct(asset)
            spend = (e * pct) // 100
            waiting = sum(p[1] for a in ASSETS for p in [assets[a].pend]
                          if p is not None and p[0] == "buy")
            if spend > 0 and spend <= btc - waiting:
                v.pend = ("buy", spend, t)
                return {"action": "buy", "pct": pct}
    return HOLD


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
