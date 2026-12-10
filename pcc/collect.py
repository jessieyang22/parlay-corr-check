"""Collect one row per (asset, day, strike offset): price 55 minutes before the 3pm ET hourly close, and the result.

Spot one hour before = the settlement value of the 2pm ET event of the same series. Strikes are the three
nearest that spot (offsets -1..+1), so no future information is used to pick them.
"""
import sys, datetime as dt
import pandas as pd
from . import kalshi as K

MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
ASSETS = {  # series -> event ticker format for hour H (ET)
    "BTC": ("KXBTCD", lambda d, h: f"KXBTCD-{d:%y}{MON[d.month-1]}{d:%d}{h:02d}"),
    "ETH": ("KXETHD", lambda d, h: f"KXETHD-{d:%y}{MON[d.month-1]}{d:%d}{h:02d}"),
    "SPX": ("KXINXU", lambda d, h: f"KXINXU-{d:%y}{MON[d.month-1]}{d:%d}H{h:02d}00"),
    "NDX": ("KXNASDAQ100U", lambda d, h: f"KXNASDAQ100U-{d:%y}{MON[d.month-1]}{d:%d}H{h:02d}00"),
}
HOUR = 15


def rows_for(asset, day):
    series, fmt = ASSETS[asset]
    prev, _ = K.event_markets(fmt(day, HOUR - 1))
    cur, path = K.event_markets(fmt(day, HOUR))
    if not prev or not cur:
        return []
    ev = [m.get("expiration_value") for m in prev if m.get("expiration_value")]
    if not ev:
        return []
    spot = float(ev[0])
    cur = [m for m in cur if m.get("floor_strike") is not None and m.get("result") in ("yes", "no")
           and str(m.get("strike_type", "")).startswith("greater")]
    if len(cur) < 5:
        return []
    cur.sort(key=lambda m: float(m["floor_strike"]))
    i0 = min(range(len(cur)), key=lambda i: abs(float(cur[i]["floor_strike"]) - spot))
    close = K.ts(cur[0]["close_time"])
    out = []
    for off in (-1, 0, 1):
        i = i0 + off
        if not 0 <= i < len(cur):
            continue
        m = cur[i]
        q = K.mid_at(series, m["ticker"], path.startswith("/historical"), close - 3300)  # T-55 min: crypto hourly books open at T-60
        if q is None:
            continue
        out.append(dict(asset=asset, day=day.isoformat(), close_ts=close, offset=off, ticker=m["ticker"],
                        strike=float(m["floor_strike"]), spot_1h=spot, settle=float(m["expiration_value"]),
                        yes=int(m["result"] == "yes"), **q))
    return out


def main(start="2026-06-01", end="2026-12-09"):
    d0, d1 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    rows = []
    d = d0
    while d <= d1:
        for a in ASSETS:
            if a in ("SPX", "NDX") and d.weekday() >= 5:
                continue
            try:
                rows += rows_for(a, d)
            except Exception as e:
                print(a, d, "ERR", e, file=sys.stderr)
        if d.day == 1 or d == d1:
            print(d, len(rows), file=sys.stderr, flush=True)
        d += dt.timedelta(days=1)
    pd.DataFrame(rows).to_csv("data/processed/legs.csv", index=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
