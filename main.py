# BTC Ledger bot: drawdown-guarded EMA trend follower, Python 3.13 stdlib only.
#
# Idea: the score is final BTC times (1 - worst drawdown), so a win needs both
# growth and shallow drawdowns. Each asset (ETH, SOL, RAY quoted in BTC) is
# traded on its own EMA trend: buy when the fast EMA crosses above the slow
# EMA by a band, sell everything when it crosses back below, when the price
# falls a trailing-stop distance under its peak since entry, or when total
# equity falls a guard distance under its own peak. Everything is exact
# integer arithmetic (no float anywhere), so the two runs the grader does
# always give the same decisions. The bot mirrors the replay ledger exactly
# (BTC balance, positions, pending fills) so it never asks for a trade the
# replay would reject.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON line in per 15-minute candle,
# one JSON decision out, in lockstep, until stdin closes. A line it cannot
# read is answered hold. An order decided on a line fills at the open of that
# asset's next candle, so a pending order is resolved by the asset's next
# line: filled when it closes exactly one step later, rejected on a gap.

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
BUY_PCT = 33
ADD_PCT = 0
ADD_RATIO_BPS = 100
STOP_BPS = 500
EQ_GUARD_BPS = 300
# After a sell, the asset cannot buy again for COOLDOWN of its own lines, and
# a re-entry (after ever holding) needs a stronger trend than a first entry.
# This stops the churn that kills tight stops: an exit on noise is not
# followed by an immediate re-buy on the next up-candle.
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
        if stop_hit or guard_hit or trend_down:
            v.pend = ("sell", v.qty, t)
            v.cool_until = v.lines + COOLDOWN
            return {"action": "sell", "pct": 100}
        if ADD_PCT > 0 and v.ema_f * 10000 > v.ema_s * (10000 + ADD_RATIO_BPS):
            spend = (e * ADD_PCT) // 100
            waiting = sum(p[1] for a in ASSETS for p in [assets[a].pend]
                          if p is not None and p[0] == "buy")
            if spend > 0 and spend <= btc - waiting:
                v.pend = ("buy", spend, t)
                return {"action": "buy", "pct": ADD_PCT}
        return HOLD
    if v.lines >= v.cool_until:
        band = REENTRY_BAND_BPS if v.ever_held else ENTRY_BAND_BPS
        if v.ema_f * 10000 > v.ema_s * (10000 + band):
            spend = (e * BUY_PCT) // 100
            waiting = sum(p[1] for a in ASSETS for p in [assets[a].pend]
                          if p is not None and p[0] == "buy")
            if spend > 0 and spend <= btc - waiting:
                v.pend = ("buy", spend, t)
                return {"action": "buy", "pct": BUY_PCT}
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
