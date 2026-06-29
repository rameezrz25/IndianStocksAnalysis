"""Technical indicators. Each function adds columns to (or returns series from) an
OHLCV DataFrame. Pure pandas/numpy so there are no compiled dependencies."""
import numpy as np
import pandas as pd


def ema(series, span):
    return series.ewm(span=span, adjust=False).mean()


def sma(series, window):
    return series.rolling(window).mean()


def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def atr(df, period=14):
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift()
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def macd(series, fast=12, slow=26, signal=9):
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    return macd_line, signal_line, macd_line - signal_line


def bollinger(series, window=20, num_std=2):
    mid = sma(series, window)
    std = series.rolling(window).std()
    return mid + num_std * std, mid, mid - num_std * std, std


def adx(df, period=14):
    """Return (adx, +DI, -DI)."""
    high, low, close = df["high"], df["low"], df["close"]
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)

    prev_close = close.shift()
    tr = pd.concat([
        high - low, (high - prev_close).abs(), (low - prev_close).abs()
    ], axis=1).max(axis=1)
    atr_ = tr.ewm(alpha=1 / period, adjust=False).mean()

    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr_
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr_
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean().fillna(0), plus_di, minus_di


def supertrend(df, period=10, multiplier=3.0):
    """Return a boolean series: True where the trend is bullish."""
    atr_ = atr(df, period)
    hl2 = (df["high"] + df["low"]) / 2
    upper = hl2 + multiplier * atr_
    lower = hl2 - multiplier * atr_
    close = df["close"]

    bull = pd.Series(True, index=df.index)
    final_lower = lower.copy()
    final_upper = upper.copy()
    for i in range(1, len(df)):
        final_lower.iloc[i] = max(lower.iloc[i], final_lower.iloc[i - 1]) \
            if close.iloc[i - 1] > final_lower.iloc[i - 1] else lower.iloc[i]
        final_upper.iloc[i] = min(upper.iloc[i], final_upper.iloc[i - 1]) \
            if close.iloc[i - 1] < final_upper.iloc[i - 1] else upper.iloc[i]
        if close.iloc[i] > final_upper.iloc[i - 1]:
            bull.iloc[i] = True
        elif close.iloc[i] < final_lower.iloc[i - 1]:
            bull.iloc[i] = False
        else:
            bull.iloc[i] = bull.iloc[i - 1]
    return bull


def enrich(df):
    """Attach every indicator the strategies need as columns on a copy of df."""
    d = df.copy()
    d["ema20"] = ema(d["close"], 20)
    d["ema50"] = ema(d["close"], 50)
    d["ema200"] = ema(d["close"], 200)
    d["rsi"] = rsi(d["close"])
    d["atr"] = atr(d)
    d["macd"], d["macd_sig"], d["macd_hist"] = macd(d["close"])
    d["bb_up"], d["bb_mid"], d["bb_low"], d["bb_std"] = bollinger(d["close"])
    d["adx"], d["plus_di"], d["minus_di"] = adx(d)
    d["st_bull"] = supertrend(d)
    d["vol_avg20"] = d["volume"].rolling(20).mean()
    d["don_high20"] = d["high"].rolling(20).max()
    d["high_52w"] = d["high"].rolling(min(250, len(d))).max()
    d["roc20"] = d["close"].pct_change(20) * 100
    # Bollinger bandwidth, used to detect "squeeze" (low-volatility) conditions.
    d["bb_width"] = (d["bb_up"] - d["bb_low"]) / d["bb_mid"]
    d["bb_width_min20"] = d["bb_width"].rolling(20).min()
    return d
