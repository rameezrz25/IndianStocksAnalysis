"""Thin Upstox REST client: instrument lookup + historical daily candles.

Uses the public v3 historical-candle endpoint, which does NOT consume your live
data quota and is perfect for end-of-day swing scanning.
"""
import gzip
import io
import json
import datetime as dt
from functools import lru_cache

import requests
import pandas as pd

import config

INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
HIST_URL = "https://api.upstox.com/v3/historical-candle/{key}/days/1/{to}/{frm}"


@lru_cache(maxsize=1)
def _load_instruments():
    """Download the NSE instrument master once and map SYMBOL -> instrument_key."""
    resp = requests.get(INSTRUMENTS_URL, timeout=60)
    resp.raise_for_status()
    raw = gzip.GzipFile(fileobj=io.BytesIO(resp.content)).read()
    data = json.loads(raw)
    mapping = {}
    for row in data:
        # Equity, regular series only (EQ). trading_symbol is the human ticker.
        if row.get("segment") == "NSE_EQ" and row.get("instrument_type") == "EQ":
            mapping[row["trading_symbol"].upper()] = row["instrument_key"]
    return mapping


def all_nse_symbols() -> list:
    """Return every tradable NSE EQ symbol from the instrument master."""
    return sorted(_load_instruments().keys())


def resolve_key(symbol):
    """Return the Upstox instrument_key for an NSE trading symbol, or None."""
    return _load_instruments().get(symbol.upper())


def fetch_daily_candles(symbol, lookback_days=None):
    """Return a DataFrame of daily OHLCV (oldest first) for the given symbol.

    Returns None if the symbol can't be resolved or has no data.
    """
    lookback_days = lookback_days or config.CANDLE_LOOKBACK_DAYS
    key = resolve_key(symbol)
    if not key:
        return None

    to = dt.date.today()
    frm = to - dt.timedelta(days=lookback_days)
    url = HIST_URL.format(key=key, to=to.isoformat(), frm=frm.isoformat())

    headers = {"Accept": "application/json"}
    if config.ACCESS_TOKEN:
        headers["Authorization"] = f"Bearer {config.ACCESS_TOKEN}"

    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    candles = resp.json().get("data", {}).get("candles", [])
    if not candles:
        return None

    # Upstox returns newest-first: [ts, open, high, low, close, volume, oi]
    df = pd.DataFrame(candles, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.sort_values("ts").reset_index(drop=True)
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
