#!/usr/bin/env python3
"""Sandbox entry for make.fun predicted-crypto-week-02.

Copies PREDICTED.json (next to this file) to /output/PREDICTED.json.
Deterministic: no network, no clock, no randomness, byte-identical output.
"""
import os
import shutil
import sys


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "PREDICTED.json")
    out_dir = "/output"
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "PREDICTED.json")
    with open(src, "rb") as f:
        data = f.read()
    with open(dst, "wb") as f:
        f.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
