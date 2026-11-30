#!/usr/bin/env python3
"""Append recent XAUUSD 1-minute BID candles (public Dukascopy data) to recent.json."""
import json, lzma, struct, sys, time, datetime as dt, urllib.request, urllib.error, os

BASE = "https://datafeed.dukascopy.com/datafeed/XAUUSD/"
OUT = "recent.json"
START = dt.date(2026, 11, 27)
KEEP_DAYS = 150


def get(url):
    for k in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(3 + 4 * k)
        except Exception:
            time.sleep(3 + 4 * k)
    raise RuntimeError("failed " + url)


def unpack(raw):
    if not raw:
        return b""
    return lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(raw) if raw[:1] == b"\x5d" else lzma.decompress(raw)


def day_url(d, name):
    return "%s%d/%02d/%02d/%s" % (BASE, d.year, d.month - 1, d.day, name)


def candles(d):
    raw = get(day_url(d, "BID_candles_min_1.bi5"))
    if raw is None:
        return None
    buf = unpack(raw)
    t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
    rows = []
    for i in range(0, len(buf) - 23, 24):
        s, o, c, l, h, v = struct.unpack(">IIIIIf", buf[i:i + 24])
        if v > 0:
            rows.append([t0 + s, o / 1000, h / 1000, l / 1000, c / 1000])
    return rows


def from_ticks(d, hour_max):
    t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
    bars = {}
    for h in range(hour_max + 1):
        raw = get(day_url(d, "%02dh_ticks.bi5" % h))
        time.sleep(0.4)
        if not raw:
            continue
        buf = unpack(raw)
        for i in range(0, len(buf) - 19, 20):
            ms, ask, bid, _, _ = struct.unpack(">IIIff", buf[i:i + 20])
            t = t0 + h * 3600 + (ms // 1000) // 60 * 60
            p = bid / 1000
            b = bars.get(t)
            if b is None:
                bars[t] = [t, p, p, p, p]
            else:
                b[2] = max(b[2], p); b[3] = min(b[3], p); b[4] = p
    return [bars[k] for k in sorted(bars)]


def main():
    data = {"days": {}}
    if os.path.exists(OUT):
        try:
            data = json.load(open(OUT))
        except Exception:
            pass
    days = data.get("days", {})
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()
    d = START
    keys = sorted(days)
    # re-fetch the last 3 stored days (they may have been partial), plus everything new
    if keys:
        d = max(START, dt.date.fromisoformat(keys[-1]) - dt.timedelta(days=3))
    changed = 0
    while d <= today:
        key = d.isoformat()
        if d.weekday() == 5:  # Saturday, market closed
            d += dt.timedelta(days=1); continue
        rows = None
        if d < today:
            rows = candles(d)
            if rows is None:
                rows = from_ticks(d, 23)
        else:
            rows = from_ticks(d, now.hour)
        time.sleep(0.5)
        if rows:
            if days.get(key) != rows:
                days[key] = rows; changed += 1
            print(key, len(rows), flush=True)
            if os.environ.get("SAVE_EACH"):
                data["days"] = days
                json.dump(data, open(OUT, "w"), separators=(",", ":"))
        d += dt.timedelta(days=1)
    for k in sorted(days)[:-KEEP_DAYS]:
        del days[k]
    data["days"] = days
    data["updated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    data["note"] = "Public XAUUSD 1m BID candles from Dukascopy. [time, open, high, low, close]"
    json.dump(data, open(OUT, "w"), separators=(",", ":"))
    print("changed days:", changed)


if __name__ == "__main__":
    main()
