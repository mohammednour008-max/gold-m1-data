#!/usr/bin/env python3
"""Fetch a date range of 1-minute BID candles from the public Dukascopy datafeed.

Writes one JSON file per calendar month under data/<instrument>/<YYYY-MM>.json so a
long backfill can be committed month by month. Resumable: a month already on disk is
skipped unless --force is given.

Usage: python3 scripts/backfill_days.py <INSTRUMENT> <scale> <YYYY-MM-DD> <YYYY-MM-DD>
"""
import json, lzma, os, struct, sys, time, datetime as dt, urllib.request, urllib.error

inst, scale, start, end = sys.argv[1], float(sys.argv[2]), dt.date.fromisoformat(sys.argv[3]), dt.date.fromisoformat(sys.argv[4])
force = "--force" in sys.argv
outdir = os.path.join("data", inst)
os.makedirs(outdir, exist_ok=True)


def get(url, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + 4 * k)
        except Exception:
            time.sleep(2 + 4 * k)
    return None


def unpack(raw):
    if not raw:
        return b""
    if raw[:1] == b"\x5d":
        return lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(raw)
    return lzma.decompress(raw)


def day_rows(d):
    url = "https://datafeed.dukascopy.com/datafeed/%s/%d/%02d/%02d/BID_candles_min_1.bi5" % (
        inst, d.year, d.month - 1, d.day)
    raw = get(url)
    if not raw:
        return []
    buf = unpack(raw)
    t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
    rows = []
    for i in range(0, len(buf) - 23, 24):
        s, o, c, l, h, v = struct.unpack(">IIIIIf", buf[i:i + 24])
        if v > 0:
            rows.append([t0 + s, round(o / scale, 5), round(h / scale, 5),
                         round(l / scale, 5), round(c / scale, 5)])
    return rows


d = start
total = 0
while d <= end:
    month = d.strftime("%Y-%m")
    path = os.path.join(outdir, month + ".json")
    rows = []
    if os.path.exists(path) and not force:
        rows = json.load(open(path))
    have_days = {dt.datetime.utcfromtimestamp(r[0]).strftime("%Y-%m-%d") for r in rows}
    before = len(rows)
    m_end = min(end, dt.date(d.year + (d.month == 12), (d.month % 12) + 1, 1) - dt.timedelta(days=1))
    cur = d
    fetched = 0
    while cur <= m_end:
        key_day = cur.strftime("%Y-%m-%d")
        # Sunday opens a few hours of the week; Saturday has no market. Retry a day
        # only when it has no candles at all, so gaps inside a month get filled too.
        if cur.weekday() != 5 and key_day not in have_days:
            got = day_rows(cur)
            time.sleep(0.2)
            if got:
                rows.extend(got)
                have_days.add(key_day)
                total += len(got)
                fetched += 1
            print(cur.isoformat(), len(got), flush=True)
            time.sleep(0.6)
        cur += dt.timedelta(days=1)
    if fetched or not os.path.exists(path):
        rows.sort(key=lambda r: r[0])
        with open(path, "w") as f:
            json.dump(rows, f, separators=(",", ":"))
        print("wrote", path, len(rows), "(+%d days, +%d rows)" % (fetched, len(rows) - before), flush=True)
    if "--commit" in sys.argv:
        os.system('git add "%s" && git -c user.name=gold-data-bot -c user.email=gold-data-bot@users.noreply.github.com commit -q -m "backfill %s %s" || true && (git pull --rebase --autostash -q origin main; git push -q) || true' % (path, inst, month))
    d = m_end + dt.timedelta(days=1)
print("total rows", total)
