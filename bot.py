#!/usr/bin/env python3
"""ArisuOffice low-volatility spot mean-reversion bot for predicted.gg.

Built for the make.fun bounty "predicted-crypto-week-02". The scoring
metric (annualized MPPM, gamma=10) punishes volatility and rewards
steady risk-adjusted returns, so this bot trades tiny and rarely:

- Spot only (BTC-USD / ETH-USD / SOL-USD), no leverage.
- Per-order notional capped at 1% of equity; total crypto exposure
  capped at 10% of equity.
- Signal: 15-minute Coinbase candles; buy when price is >= 1.5 sigma
  below its 20-period SMA (mean-reversion dip buy).
- Exit: reversion (z >= +1.5), +2% take-profit, or -3% hard stop.
- Every order is tagged client_order_id = mf1.<commit8>.<n>, where
  commit8 is the first 8 hex chars of the submission commit SHA
  (env COMMIT8, default placeholder) and n increases monotonically.

Run it on your own infrastructure, e.g. cron every 30 minutes:

    PREDICTED_API_KEY=... COMMIT8=<commit8> python3 bot.py

The API key is read from the environment only; never commit it.
State (order counter) lives in state.json next to this file, or at
$BOT_STATE_PATH. Logs go to stdout.
"""
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("BOT_STATE_PATH", os.path.join(BASE, "state.json"))
API_KEY = os.environ.get("PREDICTED_API_KEY", "")
COMMIT8 = os.environ.get("COMMIT8", "a1b2c3d4")  # set to submission commit[:8]

SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
CLIP_PCT = 0.01        # per-order notional, fraction of equity
MAX_EXPOSURE = 0.10    # total crypto exposure cap, fraction of equity
STOP_PCT = -0.03       # hard stop
TAKE_PCT = 0.02        # take profit
ENTRY_Z = -1.5         # buy dip threshold
EXIT_Z = 1.5           # reversion exit threshold


def log(msg):
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}", flush=True)


def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.predicted.gg" + path,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def candles(sym):
    """Last 60 closes of 15m candles from Coinbase public API."""
    url = f"https://api.exchange.coinbase.com/products/{sym}/candles?granularity=900"
    req = urllib.request.Request(url, headers={"User-Agent": "arisu-office-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read())
    rows.sort()  # oldest first: [time, low, high, open, close, volume]
    return [float(x[4]) for x in rows][-60:]


def load_state():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return {"n": 0, "entries": {}}


def save_state(state):
    with open(STATE, "w") as f:
        json.dump(state, f)


def order(state, sym, side, notional=None, qty=None):
    state["n"] += 1
    body = {
        "client_order_id": f"mf1.{COMMIT8}.{state['n']}",
        "symbol": sym,
        "asset_class": "crypto",
        "side": side,
        "type": "market",
        "time_in_force": "gtc",
    }
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = f"{qty:.8f}"
    code, resp = api("POST", "/v1/orders", body)
    log(f"ORDER {body['client_order_id']} {side} {sym} "
        f"notional={notional} qty={qty} -> {code} {json.dumps(resp)[:300]}")
    return code, resp


def main():
    if not API_KEY:
        log("PREDICTED_API_KEY not set; aborting")
        return 1
    state = load_state()
    _, acct = api("GET", "/v1/account")
    equity = float(acct.get("equity") or acct.get("cash") or 100000)
    _, pos = api("GET", "/v1/positions")
    held = {p["symbol"]: p for p in pos.get("items", [])}
    exposure = sum(abs(float(p.get("market_value") or 0)) for p in held.values())
    log(f"equity={equity:.2f} exposure={exposure:.2f} positions={list(held)}")

    for sym in SYMBOLS:
        try:
            closes = candles(sym)
        except Exception as e:
            log(f"{sym} candles failed: {e}")
            continue
        price = closes[-1]
        sma = statistics.mean(closes[-20:])
        sd = statistics.pstdev(closes[-20:]) or 1e-9
        z = (price - sma) / sd
        log(f"{sym} price={price:.2f} sma20={sma:.2f} z={z:.2f}")

        p = held.get(sym)
        if p:
            qty = float(p.get("qty") or 0)
            avg = float(p.get("avg_cost") or p.get("avg_price") or 0)
            pnl = (price / avg - 1) if avg else 0
            if qty > 0 and (pnl <= STOP_PCT or pnl >= TAKE_PCT or z >= EXIT_Z):
                order(state, sym, "sell", qty=qty)
                state["entries"].pop(sym, None)
                continue

        if z <= ENTRY_Z and exposure < MAX_EXPOSURE * equity:
            notional = min(CLIP_PCT * equity, MAX_EXPOSURE * equity - exposure)
            if notional >= 50:
                code, _ = order(state, sym, "buy", notional=notional)
                if code in (200, 202):
                    exposure += notional

    save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
