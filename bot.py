#!/usr/bin/env python3
"""ArisuOffice low-volatility spot mean-reversion bot for predicted.gg.

MPPM(gamma=10) punishes volatility: tiny clips (0.25% equity), total
crypto exposure capped at 5% equity, buy dips vs 20-period SMA on 15m
Coinbase candles (z<=-1.25), take profit on reversion, hard stop -3%.
Activity floor: if no order for 8h (or faster when the tagging quota
needs pace), place one clip-sized market buy so cumulative tagged
orders reach >=20 before the window closes.
Hard deadline: no orders at/after 2027-01-05 06:54 JST
(2027-01-04T21:54:00Z). Fail-closed: any account/positions API
failure aborts the run with zero orders.
Orders tagged mf1.<commit8>.<n>; commit8 from env COMMIT8 or
commit.txt. API key from env PREDICTED_API_KEY only; never commit it.
Run: PREDICTED_API_KEY=... COMMIT8=<commit8> python3 bot.py (cron 30m).
"""
import json, os, statistics, sys, time, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("BOT_STATE_PATH", os.path.join(BASE, "state.json"))
LOG = os.environ.get("BOT_LOG_PATH", os.path.join(BASE, "logs", "bot.log"))
API_KEY = os.environ.get("PREDICTED_API_KEY", "")
SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
CLIP_PCT = 0.0025        # per-order notional, fraction of equity
MAX_EXPOSURE = 0.05      # total crypto exposure cap
STOP_PCT = -0.03
TAKE_PCT = 0.02
ENTRY_Z = -1.25
EXIT_Z = 1.5
DEADLINE_TS = 1799099640  # 2027-01-04T21:54:00Z = 2027-01-05 06:54 JST
FLOOR_GAP_S = 8 * 3600
TAGGED_TARGET = 20

def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    print(line)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")

def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.predicted.gg" + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {API_KEY}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, read_json_response(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": str(e)}

def candles(sym):
    url = f"https://api.exchange.coinbase.com/products/{sym}/candles?granularity=900"
    req = urllib.request.Request(url, headers={"User-Agent": "arisu-office-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read())
    rows.sort()
    return [float(x[4]) for x in rows][-60:]

def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"n": 0, "entries": {}, "last_order_ts": 0, "tagged": 0}

def save_state(state):
    json.dump(state, open(STATE, "w"))

def commit8():
    v = os.environ.get("COMMIT8", "").strip()
    if len(v) == 8:
        return v
    p = os.path.join(BASE, "commit.txt")
    if os.path.exists(p):
        v = open(p).read().strip()
        if len(v) == 8:
            return v
    return None  # fail-closed: no valid commit tag, no orders

def order(state, sym, side, notional=None, qty=None):
    tag = commit8()
    if tag is None or time.time() >= DEADLINE_TS:
        log(f"ORDER BLOCKED tag={tag} deadline_passed={time.time() >= DEADLINE_TS}")
        return 0, {}
    state["n"] += 1
    body = {"client_order_id": f"mf1.{tag}.{state['n']}",
            "symbol": sym, "asset_class": "crypto", "side": side,
            "type": "market", "time_in_force": "gtc"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = f"{qty:.8f}"
    code, resp = api("POST", "/v1/orders", body)
    log(f"ORDER {body['client_order_id']} {side} {sym} notional={notional} qty={qty} -> {code} {json.dumps(resp)[:300]}")
    if code in (200, 201, 202):
        state["last_order_ts"] = time.time()
        state["tagged"] = state.get("tagged", 0) + 1
    return code, resp

def main():
    if time.time() >= DEADLINE_TS:
        log("past hard deadline 2027-01-05 06:54 JST; no orders")
        return 0
    if not API_KEY:
        log("PREDICTED_API_KEY not set; fail-closed, no orders")
        return 1
    if commit8() is None:
        log("COMMIT8/commit.txt missing/invalid; fail-closed, no orders")
        return 1
    state = load_state()
    code, acct = api("GET", "/v1/account")
    if code != 200 or not acct.get("equity"):
        log(f"account API failed code={code}; fail-closed, no orders")
        return 1
    equity = float(acct["equity"])
    code, pos = api("GET", "/v1/positions")
    if code != 200 or "items" not in pos:
        log(f"positions API failed code={code}; fail-closed, no orders")
        return 1
    held = {p["symbol"]: p for p in pos["items"]}
    exposure = sum(abs(float(p.get("market_value") or 0)) for p in held.values())
    log(f"equity={equity:.2f} exposure={exposure:.2f} positions={list(held)} tagged={state.get('tagged',0)}")
    placed = 0
    for sym in SYMBOLS:
        try:
            closes = candles(sym)
            if len(closes) < 20:
                raise ValueError("short candle series")
        except Exception as e:
            log(f"{sym} candles failed: {e}")
            continue
        price, sma = closes[-1], statistics.mean(closes[-20:])
        sd = statistics.pstdev(closes[-20:]) or 1e-9
        z = (price - sma) / sd
        log(f"{sym} price={price:.2f} sma20={sma:.2f} z={z:.2f}")
        p = held.get(sym)
        if p:
            qty = float(p.get("qty") or 0)
            avg = float(p.get("avg_cost") or p.get("avg_price") or 0)
            pnl = (price / avg - 1) if avg else 0
            if qty > 0 and (pnl <= STOP_PCT or pnl >= TAKE_PCT or z >= EXIT_Z):
                code, _ = order(state, sym, "sell", qty=qty)
                if code in (200, 201, 202):
                    placed += 1
                    state["entries"].pop(sym, None)
                continue
        if z <= ENTRY_Z and exposure < MAX_EXPOSURE * equity:
            notional = min(CLIP_PCT * equity, MAX_EXPOSURE * equity - exposure)
            if notional >= 50:
                code, _ = order(state, sym, "buy", notional=notional)
                if code in (200, 201, 202):
                    exposure += notional
                    placed += 1
    # Activity floor: guarantee >=20 tagged orders before deadline.
    now = time.time()
    needed = TAGGED_TARGET - state.get("tagged", 0)
    if placed == 0 and needed > 0:
        hours_left = max((DEADLINE_TS - now) / 3600, 0.01)
        gap = min(FLOOR_GAP_S, hours_left * 3600 / needed)
        if now - state.get("last_order_ts", 0) >= gap and exposure < MAX_EXPOSURE * equity:
            notional = min(CLIP_PCT * equity, MAX_EXPOSURE * equity - exposure)
            if notional >= 50:
                log(f"activity floor buy needed={needed} gap={gap:.0f}s")
                order(state, "BTC-USD", "buy", notional=notional)
    save_state(state)
    return 0

if __name__ == "__main__":
    sys.exit(main())
