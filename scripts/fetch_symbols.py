#!/usr/bin/env python3
"""Append recent EUR/USD and NASDAQ-100 1-minute BID candles (public Dukascopy data) to symrecent.json.

Same shape as fetch_gold.py: a small JSON the chart can merge on top of its static bundles,
so new days land without rebuilding the 30 MB chunk files.
"""
import json, lzma, struct, sys, time, datetime as dt, urllib.request, urllib.error

SYMS = {"eurusd": ("EURUSD", 100000.0), "nsxusd": ("USATECHIDXUSD", 1000.0)}
OUT = "symrecent.json"
KEEP_DAYS = 40


def get(url):
    for k in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(3 + 4 * k)
        except Exception:
            time.sleep(3 + 4 * k)
    return None


def unpack(raw):
    if not raw:
        return b""
    if raw[:1] == b"\x5d":
        return lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(raw)
    return lzma.decompress(raw)


def candles(inst, scale, d):
    url = "https://datafeed.dukascopy.com/datafeed/%s/%d/%02d/%02d/BID_candles_min_1.bi5" % (
        inst, d.year, d.month - 1, d.day)
    raw = get(url)
    if raw is None:
        return None
    buf = unpack(raw)
    t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
    rows = []
    for i in range(0, len(buf) - 23, 24):
        s, o, c, l, h, v = struct.unpack(">IIIIIf", buf[i:i + 24])
        if v > 0:
            rows.append([t0 + s, round(o / scale, 5), round(h / scale, 5),
                         round(l / scale, 5), round(c / scale, 5)])
    return rows


def main():
    try:
        out = json.load(open(OUT))
    except Exception:
        out = {}
    today = dt.datetime.now(dt.timezone.utc).date()
    cutoff = int(dt.datetime.combine(today - dt.timedelta(days=KEEP_DAYS), dt.time(), dt.timezone.utc).timestamp())
    for key, (inst, scale) in SYMS.items():
        rows = [r for r in out.get(key, []) if r[0] >= cutoff]
        have = {r[0] for r in rows}
        last = max(have) if have else 0
        got = 0
        for back in range(0, 4):
            d = today - dt.timedelta(days=back)
            if d.weekday() == 5:      # Saturday: market closed
                continue
            day = candles(inst, scale, d)
            if not day:
                continue
            new = [r for r in day if r[0] > last and r[0] not in have]
            if new:
                rows.extend(new)
                have.update(r[0] for r in new)
                last = max(last, new[-1][0])
                got += len(new)
            time.sleep(0.5)
        rows.sort(key=lambda r: r[0])
        out[key] = rows
        print(key, "rows", len(rows), "new", got,
              "last", dt.datetime.utcfromtimestamp(rows[-1][0]).isoformat() if rows else "-")
    json.dump(out, open(OUT, "w"), separators=(",", ":"))


if __name__ == "__main__":
    main()
