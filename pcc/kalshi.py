"""Read-only Kalshi public API client with an on-disk cache. No auth, never trades.

Markets settled before the historical cutoff (about 2026-10-11) live under /historical.
"""
import hashlib, json, time, datetime as dt
from pathlib import Path
import requests

B = "https://api.elections.kalshi.com/trade-api/v2"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
_last = [0.0]
GAP = 0.5  # 2 req/s; the historical endpoints return 429 at 4 req/s


def _get(path, params):
    RAW.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1((path + json.dumps(params, sort_keys=True)).encode()).hexdigest()[:16]
    f = RAW / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text())
    for attempt in range(6):
        w = GAP - (time.time() - _last[0])
        if w > 0:
            time.sleep(w)
        _last[0] = time.time()
        try:
            r = requests.get(B + path, params=params, timeout=30)
        except requests.RequestException:
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** attempt)
            continue
        out = {"status": r.status_code, "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else None}
        f.write_text(json.dumps(out))
        return out
    raise RuntimeError(f"failed {path} {params}")


def ts(s):
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def event_markets(event_ticker):
    """All strikes of an event, from the live endpoint or the historical one."""
    for path in ("/markets", "/historical/markets"):
        out = _get(path, {"event_ticker": event_ticker, "limit": 1000})
        ms = (out.get("body") or {}).get("markets") or []
        if ms:
            return ms, path
    return [], None


def mid_at(series, ticker, hist, t_end):
    """Yes bid/ask mid from the last candle ending at or before t_end (1-minute within 15 min, else hourly within 6h)."""
    path = f"/historical/markets/{ticker}/candlesticks" if hist else f"/series/{series}/markets/{ticker}/candlesticks"
    cs = []
    for span, iv in ((900, 1), (6 * 3600, 60)):  # 1-minute candles, else hourly (quiet books print no minute candles)
        out = _get(path, {"start_ts": t_end - span, "end_ts": t_end, "period_interval": iv})
        cs = [c for c in ((out.get("body") or {}).get("candlesticks") or []) if c["end_period_ts"] <= t_end]
        if cs:
            break
    if not cs:
        return None
    c = cs[-1]
    def px(side):
        d = c.get(side) or {}
        v = d.get("close_dollars", d.get("close"))
        return None if v is None else float(v)
    b, a = px("yes_bid"), px("yes_ask")
    if b is None or a is None or a <= 0:
        return None
    return dict(bid=b, ask=a, mid=(b + a) / 2, spread=a - b)
