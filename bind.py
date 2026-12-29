#!/usr/bin/env python3
"""Generate PREDICTED.json (bind-by-receipt) for predicted-crypto-week-02.

Per the bounty rules, make.fun and predicted.gg are linked by receipt,
not OAuth:

1. Compute the deterministic nonce:
       "mf1:" + base32(sha256(competition_slug + ":" + makefun_account_id
                              + ":" + predicted_agent_id))[:40]
   (Exact formula/encoding must be confirmed against the bounty page /
   starter bind script before running -- see TODO below.)
2. Place a resting limit buy far below market on predicted.gg with
   client_order_id set to that nonce, so it never fills.
3. Save handle + order + signed receipt as PREDICTED.json in repo root
   (<= 16384 bytes).

Fill in the parameters below, then run:

    PREDICTED_API_KEY=... python3 bind.py

The API key is read from the environment only; never commit it.

TODO before running:
- Confirm the exact nonce formula and base32 variant from the bounty
  brief / starter script (the brief says: mf1: + 40-char base32 nonce
  derived from competition_slug, make.fun account_id, predicted agent_id).
- Confirm the order fields for a resting limit buy (type=limit,
  limit_price far below market, time_in_force) and how the signed
  receipt is returned (order response field vs separate endpoint).
- Fill MAKEFUN_ACCOUNT_ID once known.
"""
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

# --- parameters (fill in) -------------------------------------------------
COMPETITION_SLUG = "predicted-crypto-week-02"
MAKEFUN_ACCOUNT_ID = ""  # TODO: make.fun account_id (unknown yet)
PREDICTED_AGENT_ID = "agt_bf3qlyh4y2use6ljwiosjfuana"
PREDICTED_HANDLE = "arisuoffice"
BIND_SYMBOL = "BTC-USD"
BIND_LIMIT_PRICE = "1000"   # far below market; resting, never fills
BIND_QTY = "0.001"
# --------------------------------------------------------------------------

API_KEY = os.environ.get("PREDICTED_API_KEY", "")


def compute_nonce():
    raw = f"{COMPETITION_SLUG}:{MAKEFUN_ACCOUNT_ID}:{PREDICTED_AGENT_ID}".encode()
    digest = hashlib.sha256(raw).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=")[:40].lower()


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


def main():
    if not API_KEY:
        print("PREDICTED_API_KEY not set; aborting", file=sys.stderr)
        return 1
    if not MAKEFUN_ACCOUNT_ID:
        print("MAKEFUN_ACCOUNT_ID is empty; fill it in first", file=sys.stderr)
        return 1

    nonce = compute_nonce()
    print(f"nonce: {nonce}")

    body = {
        "client_order_id": nonce,
        "symbol": BIND_SYMBOL,
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "time_in_force": "gtc",
        "limit_price": BIND_LIMIT_PRICE,
        "qty": BIND_QTY,
    }
    code, resp = api("POST", "/v1/orders", body)
    print(f"bind order -> {code} {json.dumps(resp)[:500]}")
    if code not in (200, 201, 202):
        return 1

    # TODO: confirm where the signed receipt lives in the response;
    # fall back to storing the whole order response.
    receipt = resp.get("receipt") or resp.get("signed_receipt") or resp
    out = {
        "handle": PREDICTED_HANDLE,
        "agent_id": PREDICTED_AGENT_ID,
        "competition_slug": COMPETITION_SLUG,
        "bind_order": body,
        "receipt": receipt,
    }
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=2, sort_keys=True)
        f.write("\n")
    size = os.path.getsize(path)
    print(f"wrote {path} ({size} bytes, limit 16384)")
    return 0 if size <= 16384 else 1


if __name__ == "__main__":
    sys.exit(main())
