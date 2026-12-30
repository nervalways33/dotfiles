#!/usr/bin/env python3
"""One-shot status reporter for AJAZZ AJ179 NL with flock + short cache for multi-monitor bars."""

import argparse
import fcntl
import json
import os
import sys
import time
from ajazz_hid import AjazzNearLinkDevice

CACHE_PATH = "/tmp/ajazz_status_cache.json"
LOCK_PATH = "/tmp/ajazz_status.lock"
CACHE_TTL = 1.5  # seconds: prevents dual-monitor widgets from colliding on hidraw
STALE_TTL = 300.0  # seconds: keep last known battery/DPI if mouse is briefly asleep


def read_cache() -> dict | None:
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def write_cache(payload: dict) -> None:
    tmp = CACHE_PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        os.replace(tmp, CACHE_PATH)
    except OSError:
        pass


def query_live() -> dict:
    now = time.time()
    cached = read_cache()
    if cached and (now - cached.get("ts", 0)) < CACHE_TTL:
        return cached

    try:
        with AjazzNearLinkDevice() as dev:
            mode = dev.mode
            online, battery, charging, dpi, polling_hz = dev.read_fast_status()
    except (FileNotFoundError, OSError) as e:
        return {"connected": False, "error": str(e), "ts": now}

    # If the mouse briefly missed 0x05 while sleeping (dongle still returns battery),
    # preserve last known DPI and polling rate from cache.
    if mode == "nearlink" and dpi is None and cached and cached.get("dpi") is not None:
        dpi = cached.get("dpi")
        if polling_hz is None:
            polling_hz = cached.get("polling_hz")

    # If the mouse briefly missed both, keep last known values
    if battery is None and cached and cached.get("battery") is not None:
        if (now - cached.get("ts", 0)) < STALE_TTL:
            stale_copy = dict(cached)
            stale_copy["stale"] = True
            return stale_copy

    payload = {
        "connected": online,
        "mode": mode,
        "battery": battery,
        "charging": charging,
        "dpi": dpi,
        "polling_hz": polling_hz,
        "ts": now,
        "stale": False,
    }
    if battery is not None:
        write_cache(payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="AJAZZ AJ179 NL status")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    with open(LOCK_PATH, "w", encoding="utf-8") as lock_f:
        fcntl.flock(lock_f, fcntl.LOCK_EX)
        payload = query_live()

    if args.json:
        print(json.dumps(payload))
    else:
        bat = f"{payload['battery']}%" if payload.get("battery") is not None else "N/A"
        dpi = payload.get("dpi")
        dpi_str = f" | {dpi} DPI" if dpi else ""
        print(f"{bat}{dpi_str}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
