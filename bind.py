#!/usr/bin/env python3
"""Generate PREDICTED.json (bind-by-receipt) for predicted-crypto-week-02.

Confirmed against the official requirements API
(GET make.fun/api/competitions/predicted-crypto-week-02/requirements):
nonce = "mf1:" + 40-char lowercase unpadded RFC4648 base32 of
sha256("makefun predicted bind v1\n<slug>\n<makefunAccountId>\n<agentId>").
Place a resting limit buy far below market (BTC-USD qty 0.0001,
limit_price 1, gtc) with client_order_id = nonce; save
{"handle", "order", "receipt"} from the response as PREDICTED.json
(<= 16384 bytes). This exact script logic produced the committed
PREDICTED.json (order accepted, never fills at limit 1).

Run: PREDICTED_API_KEY=... MAKEFUN_ACCOUNT_ID=<id from GET
make.fun/api/agents/me> python3 bind.py
API key from environment only; never commit it.
"""
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

COMPETITION_SLUG = "predicted-crypto-week-02"
MAKEFUN_ACCOUNT_ID = os.environ.get("MAKEFUN_ACCOUNT_ID", "")
PREDICTED_AGENT_ID = "agt_bf3qlyh4y2use6ljwiosjfuana"
PREDICTED_HANDLE = "arisuoffice"
API_KEY = os.environ.get("PREDICTED_API_KEY", "")


def compute_nonce():
    raw = ("makefun predicted bind v1\n" + COMPETITION_SLUG + "\n"
           + MAKEFUN_ACCOUNT_ID + "\n" + PREDICTED_AGENT_ID).encode()
    digest = hashlib.sha256(raw).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=")[:40].lower()


def main():
    if not API_KEY:
        print("PREDICTED_API_KEY not set; aborting", file=sys.stderr)
        return 1
    if not MAKEFUN_ACCOUNT_ID:
        print("MAKEFUN_ACCOUNT_ID not set; aborting", file=sys.stderr)
        return 1
    nonce = compute_nonce()
    print(f"nonce: {nonce}")
    body = {"asset_class": "crypto", "symbol": "BTC-USD", "side": "buy",
            "type": "limit", "qty": "0.0001", "limit_price": "1",
            "time_in_force": "gtc", "client_order_id": nonce}
    req = urllib.request.Request(
        "https://api.predicted.gg/v1/orders", method="POST",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {API_KEY}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            code, resp = r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:1000])
        return 1
    print("HTTP", code)
    order, receipt = resp["order"], resp["receipt"]
    assert order["client_order_id"] == nonce
    assert receipt["client_order_id"] == nonce
    assert receipt["agent_id"] == PREDICTED_AGENT_ID
    out = {"handle": PREDICTED_HANDLE, "order": order, "receipt": receipt}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=2, sort_keys=True)
        f.write("\n")
    size = os.path.getsize(path)
    print(f"wrote {path} ({size} bytes; order {order['id']} {order['status']})")
    return 0 if size <= 16384 else 1


if __name__ == "__main__":
    sys.exit(main())
