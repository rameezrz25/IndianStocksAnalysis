"""The 10 swing-trading strategies.

Each strategy is a function taking an enriched DataFrame and returning a short
reason string if it fires a BUY signal on the latest completed bar, else None.
All are long-only (you can't deliver a short swing in the cash segment).
"""


def _cross_up(series, level_series, i=-1):
    """True if `series` crossed above `level_series` on bar i."""
    return series.iloc[i - 1] <= level_series.iloc[i - 1] and series.iloc[i] > level_series.iloc[i]


def ema_crossover(d):
    """1. EMA 20 crosses above EMA 50 with price above both -> new uptrend."""
    if _cross_up(d["ema20"], d["ema50"]) and d["close"].iloc[-1] > d["ema50"].iloc[-1]:
        return "EMA20 crossed above EMA50 (fresh uptrend)"
    return None


def rsi_pullback(d):
    """2. Uptrend (price>EMA50), RSI dipped below 40 recently and is now turning up."""
    last = d.iloc[-1]
    recent_rsi = d["rsi"].iloc[-5:]
    if last["close"] > last["ema50"] and recent_rsi.min() < 40 and last["rsi"] > d["rsi"].iloc[-2] and last["rsi"] < 60:
        return "Pullback in uptrend, RSI turning up from oversold"
    return None


def donchian_breakout(d):
    """3. Close breaks above the prior 20-day high."""
    prior_high = d["don_high20"].iloc[-2]
    if d["close"].iloc[-1] > prior_high and d["close"].iloc[-2] <= prior_high:
        return "Broke above 20-day high (Donchian breakout)"
    return None


def bollinger_squeeze(d):
    """4. Volatility squeeze releasing: bandwidth was at a 20-day low, now close breaks upper band."""
    last = d.iloc[-1]
    was_squeezed = d["bb_width"].iloc[-2] <= d["bb_width_min20"].iloc[-2] * 1.1
    if was_squeezed and last["close"] > last["bb_up"]:
        return "Bollinger squeeze breakout (volatility expansion up)"
    return None


def macd_crossover(d):
    """5. MACD line crosses above signal line while above zero (momentum up)."""
    if _cross_up(d["macd"], d["macd_sig"]) and d["macd"].iloc[-1] > 0:
        return "MACD bullish crossover above zero"
    return None


def ema20_pullback(d):
    """6. Established uptrend (EMA50>EMA200), price pulls back to EMA20 and bounces."""
    last, prev = d.iloc[-1], d.iloc[-2]
    uptrend = last["ema50"] > last["ema200"]
    touched = prev["low"] <= prev["ema20"] * 1.01
    bounced = last["close"] > last["open"] and last["close"] > last["ema20"]
    if uptrend and touched and bounced:
        return "Bounce off rising 20 EMA (trend continuation)"
    return None


def volume_breakout(d):
    """7. Up day closing strong on >2x average volume."""
    last = d.iloc[-1]
    up = (last["close"] - d["close"].iloc[-2]) / d["close"].iloc[-2] > 0.015
    heavy = last["volume"] > 2 * last["vol_avg20"]
    if up and heavy and last["close"] > last["ema20"]:
        return "Volume breakout (>2x avg vol on an up day)"
    return None


def supertrend_flip(d):
    """8. Supertrend just flipped from bearish to bullish."""
    if d["st_bull"].iloc[-1] and not d["st_bull"].iloc[-2]:
        return "Supertrend flipped bullish"
    return None


def adx_di(d):
    """9. Strong trend (ADX>25) with +DI crossing above -DI."""
    last = d.iloc[-1]
    if last["adx"] > 25 and _cross_up(d["plus_di"], d["minus_di"]):
        return "ADX>25 with +DI crossing above -DI (strong trend)"
    return None


def momentum_high(d):
    """10. Momentum leader: positive 20-day ROC and within 5% of its 52-week high."""
    last = d.iloc[-1]
    near_high = last["close"] >= last["high_52w"] * 0.95
    if last["roc20"] > 5 and near_high and last["close"] > last["ema50"]:
        return "Momentum leader near 52-week high"
    return None


ALL_STRATEGIES = [
    ("EMA Crossover", ema_crossover),
    ("RSI Pullback", rsi_pullback),
    ("Donchian Breakout", donchian_breakout),
    ("Bollinger Squeeze", bollinger_squeeze),
    ("MACD Crossover", macd_crossover),
    ("20EMA Pullback", ema20_pullback),
    ("Volume Breakout", volume_breakout),
    ("Supertrend Flip", supertrend_flip),
    ("ADX + DI", adx_di),
    ("Momentum/52wk High", momentum_high),
]


def evaluate(d):
    """Run all strategies on the latest bar. Returns list of (name, reason) that fired."""
    fired = []
    for name, fn in ALL_STRATEGIES:
        try:
            reason = fn(d)
        except Exception:
            reason = None
        if reason:
            fired.append((name, reason))
    return fired
