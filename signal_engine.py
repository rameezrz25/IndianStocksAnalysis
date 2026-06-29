"""Turns raw strategy hits into an actionable swing-trade plan:
entry, stop-loss, two targets, position size and exit rules. Ranks by confluence."""
import config
import indicators
import strategies
from upstox_client import fetch_daily_candles, all_nse_symbols


def _swing_low(d, lookback=10):
    return d["low"].iloc[-lookback:].min()


def build_plan(symbol, df):
    """Return a trade-plan dict for a symbol, or None if no/weak signal."""
    if df is None or len(df) < 210:
        return None

    d = indicators.enrich(df)
    fired = strategies.evaluate(d)
    if len(fired) < config.MIN_CONFLUENCE:
        return None

    last = d.iloc[-1]
    entry = float(last["close"])
    atr = float(last["atr"])

    # Stop = the tighter-is-riskier of an ATR stop and the recent swing low.
    atr_stop = entry - config.ATR_STOP_MULTIPLIER * atr
    structure_stop = float(_swing_low(d))
    stop = min(atr_stop, structure_stop)        # give the trade room; use the lower of the two
    risk = entry - stop
    if risk <= 0:
        return None

    target1 = entry + config.TARGET1_RR * risk
    target2 = entry + config.TARGET2_RR * risk

    confluence = len(fired)
    # Score blends agreement count with trend strength and momentum for ranking.
    score = confluence * 10 + float(last["adx"]) * 0.2 + max(float(last["roc20"]), 0) * 0.1

    return {
        "symbol": symbol,
        "entry": round(entry, 2),
        "stop": round(stop, 2),
        "target1": round(target1, 2),
        "target2": round(target2, 2),
        "risk_pct": round(risk / entry * 100, 2),
        "rr": config.TARGET2_RR,
        "confluence": confluence,
        "score": round(score, 1),
        "rsi": round(float(last["rsi"]), 1),
        "adx": round(float(last["adx"]), 1),
        "strategies": [name for name, _ in fired],
        "reasons": [reason for _, reason in fired],
    }


def position_size(plan, capital):
    """Shares to buy so that hitting the stop loses ~RISK_PER_TRADE_PCT of capital."""
    rupee_risk = capital * config.RISK_PER_TRADE_PCT / 100
    per_share_risk = plan["entry"] - plan["stop"]
    if per_share_risk <= 0:
        return 0
    return int(rupee_risk // per_share_risk)


def scan(universe=None, capital=None):
    """Scan the universe and return trade plans sorted strongest-first."""
    if universe:
        pass  # explicit override from caller
    elif config.UNIVERSE:
        universe = config.UNIVERSE
    else:
        universe = all_nse_symbols()  # full NSE EQ instrument master
    plans = []
    for symbol in universe:
        try:
            df = fetch_daily_candles(symbol)
        except Exception as exc:
            print(f"  ! {symbol}: fetch failed ({exc})")
            continue
        plan = build_plan(symbol, df)
        if plan:
            if capital:
                plan["qty"] = position_size(plan, capital)
            plans.append(plan)
    plans.sort(key=lambda p: p["score"], reverse=True)
    return plans
