"""Paper-trading log — SQLite locally, PostgreSQL on Replit/production.

Set DATABASE_URL env var to a PostgreSQL connection string to use Postgres.
Leave it unset to use local SQLite (paper_trades.db).

Trade lifecycle
---------------
OPEN       → signal added, watching price
T1_HIT     → price touched Target 1; half position booked, stop moved to breakeven
T2_HIT     → price touched Target 2; trade fully closed (winner)
STOP_HIT   → price closed below stop; trade closed (loser)
EXPIRED    → MAX_HOLD_DAYS elapsed without hitting stop or T2; manual review needed
MANUAL_EXIT→ user closed the trade by hand
"""
import sqlite3
import json
import datetime
import os
from typing import Optional

import config
from upstox_client import fetch_daily_candles

DB_PATH     = os.path.join(os.path.dirname(__file__), "paper_trades.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
USE_POSTGRES = bool(DATABASE_URL)


# ── DB adapter (SQLite ↔ PostgreSQL) ───────────────────────────────────────

class _DB:
    """Thin context-manager wrapper that works for both SQLite and PostgreSQL."""

    def __init__(self):
        if USE_POSTGRES:
            import psycopg2
            import psycopg2.extras
            self._con = psycopg2.connect(DATABASE_URL)
            self._con.autocommit = False
            self._cur = self._con.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        else:
            self._con = sqlite3.connect(DB_PATH)
            self._con.row_factory = sqlite3.Row
            self._cur = self._con.cursor()

    # Convert SQLite-style ? placeholders to PostgreSQL %s
    @staticmethod
    def _fix(sql: str) -> str:
        if USE_POSTGRES:
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params=()):
        self._cur.execute(self._fix(sql), params)
        return self

    def executescript(self, sql: str):
        if USE_POSTGRES:
            # executescript doesn't exist in psycopg2; run statements one by one
            for stmt in sql.split(";"):
                stmt = stmt.strip()
                if stmt:
                    self._cur.execute(stmt)
        else:
            self._con.executescript(sql)
        return self

    def fetchall(self):
        rows = self._cur.fetchall()
        return [dict(r) for r in rows]

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row else None

    @property
    def lastrowid(self):
        if USE_POSTGRES:
            self._cur.execute("SELECT lastval()")
            return self._cur.fetchone()["lastval"]
        return self._cur.lastrowid

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type:
            self._con.rollback()
        else:
            self._con.commit()
        self._con.close()


def _conn():
    return _DB()


# ── Schema ─────────────────────────────────────────────────────────────────

_SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS trades (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol          TEXT    NOT NULL,
    entry_date      TEXT    NOT NULL,
    entry_price     REAL    NOT NULL,
    stop_price      REAL    NOT NULL,
    target1_price   REAL    NOT NULL,
    target2_price   REAL    NOT NULL,
    risk_pct        REAL    NOT NULL,
    rsi             REAL,
    adx             REAL,
    confluence      INTEGER,
    strategies      TEXT,
    capital         REAL,
    qty             INTEGER,
    status          TEXT    NOT NULL DEFAULT 'OPEN',
    t1_hit_date     TEXT,
    t2_hit_date     TEXT,
    stop_hit_date   TEXT,
    exit_date       TEXT,
    exit_price      REAL,
    pnl_r           REAL,
    pnl_pct         REAL,
    pnl_rs          REAL,
    days_held       INTEGER,
    halal_status    TEXT,
    last_close      REAL,
    last_close_date TEXT,
    notes           TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_symbol ON trades(symbol);
"""

_SCHEMA_POSTGRES = """
CREATE TABLE IF NOT EXISTS trades (
    id              SERIAL PRIMARY KEY,
    symbol          TEXT    NOT NULL,
    entry_date      TEXT    NOT NULL,
    entry_price     REAL    NOT NULL,
    stop_price      REAL    NOT NULL,
    target1_price   REAL    NOT NULL,
    target2_price   REAL    NOT NULL,
    risk_pct        REAL    NOT NULL,
    rsi             REAL,
    adx             REAL,
    confluence      INTEGER,
    strategies      TEXT,
    capital         REAL,
    qty             INTEGER,
    status          TEXT    NOT NULL DEFAULT 'OPEN',
    t1_hit_date     TEXT,
    t2_hit_date     TEXT,
    stop_hit_date   TEXT,
    exit_date       TEXT,
    exit_price      REAL,
    pnl_r           REAL,
    pnl_pct         REAL,
    pnl_rs          REAL,
    days_held       INTEGER,
    halal_status    TEXT,
    last_close      REAL,
    last_close_date TEXT,
    notes           TEXT,
    created_at      TEXT    NOT NULL DEFAULT NOW()::TEXT
);
CREATE INDEX IF NOT EXISTS idx_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_symbol ON trades(symbol);
"""


def init_db():
    schema = _SCHEMA_POSTGRES if USE_POSTGRES else _SCHEMA_SQLITE
    with _conn() as con:
        con.executescript(schema)
        # Migrate: add last_close columns if missing (SQLite only — Postgres schema includes them)
        if not USE_POSTGRES:
            existing = [r["name"] for r in
                        con.execute("PRAGMA table_info(trades)").fetchall()]
            for col, defn in [("last_close", "REAL"), ("last_close_date", "TEXT")]:
                if col not in existing:
                    con.execute(f"ALTER TABLE trades ADD COLUMN {col} {defn}")


# ── CRUD ───────────────────────────────────────────────────────────────────

def add_trade(plan: dict, capital: float = None, halal_status: str = None,
              notes: str = "") -> int:
    """Insert a new OPEN trade from a signal-engine plan dict. Returns trade id."""
    init_db()
    qty = plan.get("qty") or (
        int((capital * config.RISK_PER_TRADE_PCT / 100) // (plan["entry"] - plan["stop"]))
        if capital and (plan["entry"] - plan["stop"]) > 0 else None
    )
    with _conn() as con:
        cur = con.execute("""
            INSERT INTO trades
              (symbol, entry_date, entry_price, stop_price, target1_price, target2_price,
               risk_pct, rsi, adx, confluence, strategies, capital, qty,
               halal_status, notes)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            plan["symbol"],
            datetime.date.today().isoformat(),
            plan["entry"], plan["stop"], plan["target1"], plan["target2"],
            plan["risk_pct"],
            plan.get("rsi"), plan.get("adx"), plan.get("confluence"),
            json.dumps(plan.get("strategies", [])),
            capital, qty,
            halal_status, notes,
        ))
        return cur.lastrowid


def get_trade(trade_id: int) -> Optional[dict]:
    init_db()
    with _conn() as con:
        row = con.execute("SELECT * FROM trades WHERE id=?", (trade_id,)).fetchone()
        return dict(row) if row else None


def list_trades(status: str = None) -> list[dict]:
    init_db()
    with _conn() as con:
        if status:
            rows = con.execute(
                "SELECT * FROM trades WHERE status=? ORDER BY entry_date DESC", (status,)
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM trades ORDER BY entry_date DESC"
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["strategies"] = json.loads(d["strategies"] or "[]")
            result.append(d)
        return result


def manual_exit(trade_id: int, exit_price: float, notes: str = "") -> dict:
    """Close a trade manually at the given price. Returns the updated trade."""
    init_db()
    trade = get_trade(trade_id)
    if not trade or trade["status"] not in ("OPEN", "T1_HIT"):
        raise ValueError(f"Trade {trade_id} cannot be manually exited (status={trade['status'] if trade else 'not found'})")

    entry = trade["entry_price"]
    stop  = trade["stop_price"]
    t1    = trade["target1_price"]
    risk  = entry - stop

    today = datetime.date.today().isoformat()
    entry_dt = datetime.date.fromisoformat(trade["entry_date"])
    days_held = (datetime.date.today() - entry_dt).days

    if trade["status"] == "T1_HIT":
        # Half already exited at T1; exit remainder at exit_price
        pnl_r   = 0.5 * (t1 - entry) / risk + 0.5 * (exit_price - entry) / risk
        pnl_pct = 0.5 * (t1 - entry) / entry * 100 + 0.5 * (exit_price - entry) / entry * 100
    else:
        pnl_r   = (exit_price - entry) / risk
        pnl_pct = (exit_price - entry) / entry * 100

    pnl_rs = None
    if trade.get("qty"):
        if trade["status"] == "T1_HIT":
            half_qty = trade["qty"] // 2
            pnl_rs = half_qty * (t1 - entry) + half_qty * (exit_price - entry)
        else:
            pnl_rs = trade["qty"] * (exit_price - entry)

    with _conn() as con:
        con.execute("""
            UPDATE trades SET status='MANUAL_EXIT', exit_date=?, exit_price=?,
              pnl_r=?, pnl_pct=?, pnl_rs=?, days_held=?,
              notes=CASE WHEN notes='' THEN ? ELSE notes||' | '||? END
            WHERE id=?
        """, (today, exit_price, round(pnl_r,3), round(pnl_pct,2),
              round(pnl_rs,2) if pnl_rs is not None else None,
              days_held, notes, notes, trade_id))
    return get_trade(trade_id)


def delete_trade(trade_id: int):
    init_db()
    with _conn() as con:
        con.execute("DELETE FROM trades WHERE id=?", (trade_id,))


# ── Price-based auto-update ─────────────────────────────────────────────────

def _pnl_for_closed(trade: dict, status: str, exit_price: float, exit_date: str) -> dict:
    entry = trade["entry_price"]
    stop  = trade["stop_price"]
    t1    = trade["target1_price"]
    t2    = trade["target2_price"]
    risk  = entry - stop
    entry_dt = datetime.date.fromisoformat(trade["entry_date"])
    exit_dt  = datetime.date.fromisoformat(exit_date)
    days_held = (exit_dt - entry_dt).days

    if status == "STOP_HIT":
        if trade["status"] == "T1_HIT":
            # Stopped out after T1 at breakeven (entry)
            pnl_r   = 0.5 * (t1 - entry) / risk + 0.5 * 0       # 2nd half stopped at entry
            pnl_pct = 0.5 * (t1 - entry) / entry * 100
            ep       = entry  # stop moved to entry after T1
        else:
            pnl_r   = -1.0
            pnl_pct = (stop - entry) / entry * 100
            ep       = stop
        exit_price = ep
    elif status == "T1_HIT":
        pnl_r   = None   # partial; not fully closed yet
        pnl_pct = None
        exit_price = t1
    elif status == "T2_HIT":
        if trade["status"] == "T1_HIT":
            pnl_r   = 0.5 * (t1 - entry) / risk + 0.5 * (t2 - entry) / risk
            pnl_pct = 0.5 * (t1 - entry) / entry * 100 + 0.5 * (t2 - entry) / entry * 100
        else:
            pnl_r   = 0.5 * (t1 - entry) / risk + 0.5 * (t2 - entry) / risk
            pnl_pct = 0.5 * (t1 - entry) / entry * 100 + 0.5 * (t2 - entry) / entry * 100
        exit_price = t2
    elif status == "EXPIRED":
        pnl_r   = None
        pnl_pct = None
        exit_price = exit_price  # caller must provide last price
    else:
        pnl_r = pnl_pct = None

    pnl_rs = None
    if trade.get("qty") and pnl_pct is not None:
        if status in ("T2_HIT", "STOP_HIT", "MANUAL_EXIT") and trade["status"] == "T1_HIT":
            half = trade["qty"] // 2
            pnl_rs = half * (t1 - entry) + half * (exit_price - entry)
        elif status == "T1_HIT":
            half = trade["qty"] // 2
            pnl_rs = half * (t1 - entry)
        else:
            pnl_rs = trade["qty"] * (exit_price - entry)

    return {
        "exit_price": round(exit_price, 2) if exit_price else None,
        "pnl_r":   round(pnl_r, 3)   if pnl_r   is not None else None,
        "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
        "pnl_rs":  round(pnl_rs, 2)  if pnl_rs  is not None else None,
        "days_held": days_held,
    }


def update_open_trades() -> list[dict]:
    """Fetch latest prices for all OPEN / T1_HIT trades, update statuses.

    Returns list of trades that changed status during this update.
    """
    init_db()
    open_trades = [t for t in list_trades() if t["status"] in ("OPEN", "T1_HIT")]
    changed = []

    for trade in open_trades:
        try:
            df = fetch_daily_candles(trade["symbol"], lookback_days=30)
        except Exception:
            continue
        if df is None or df.empty:
            continue

        entry    = trade["entry_price"]
        stop     = trade["stop_price"]
        t1       = trade["target1_price"]
        t2       = trade["target2_price"]
        entry_dt = datetime.date.fromisoformat(trade["entry_date"])

        # Check each candle since entry date in order
        new_status = None
        hit_date   = None
        last_close = None

        for _, row in df[df["ts"].dt.date >= entry_dt].iterrows():
            date_str   = row["ts"].date().isoformat()
            high       = row["high"]
            low        = row["low"]
            close      = row["close"]
            last_close = close

            days_so_far = (row["ts"].date() - entry_dt).days

            if trade["status"] == "OPEN":
                if low <= stop:
                    new_status = "STOP_HIT"
                    hit_date   = date_str
                    break
                if high >= t1:
                    new_status = "T1_HIT"
                    hit_date   = date_str
                    # Don't break — continue checking same day for T2
                    if high >= t2:
                        new_status = "T2_HIT"
                        break
                    # partial — mark T1, keep looping as T1_HIT
                    _apply_status(trade, "T1_HIT", hit_date, {})
                    trade["status"] = "T1_HIT"
                    trade["t1_hit_date"] = hit_date
                    new_status = None

            elif trade["status"] == "T1_HIT":
                # Stop now at entry (breakeven)
                be_stop = entry
                if low <= be_stop:
                    new_status = "STOP_HIT"
                    hit_date   = date_str
                    break
                if high >= t2:
                    new_status = "T2_HIT"
                    hit_date   = date_str
                    break

            if days_so_far >= config.MAX_HOLD_DAYS and not new_status:
                new_status = "EXPIRED"
                hit_date   = date_str
                break

        # If no candles since entry (e.g. trade added on a weekend), use most recent available
        if not last_close and not df.empty:
            last_close = float(df.iloc[-1]["close"])

        # Always save the latest close price for open/T1_hit trades
        if last_close and not new_status:
            today_str = datetime.date.today().isoformat()
            with _conn() as con:
                con.execute(
                    "UPDATE trades SET last_close=?, last_close_date=? WHERE id=?",
                    (round(last_close, 2), today_str, trade["id"]),
                )

        if new_status:
            pnl_info = _pnl_for_closed(trade, new_status,
                                        last_close if new_status == "EXPIRED" else None,
                                        hit_date)
            _apply_status(trade, new_status, hit_date, pnl_info)
            changed.append({**trade, "new_status": new_status, **pnl_info})

    return changed


def _apply_status(trade: dict, status: str, date: str, pnl_info: dict):
    col_map = {
        "T1_HIT":     "t1_hit_date",
        "T2_HIT":     "t2_hit_date",
        "STOP_HIT":   "stop_hit_date",
        "EXPIRED":    "exit_date",
        "MANUAL_EXIT":"exit_date",
    }
    date_col = col_map.get(status, "exit_date")
    with _conn() as con:
        con.execute(f"""
            UPDATE trades
            SET status=?, {date_col}=?,
                exit_date=CASE WHEN ? IN ('T2_HIT','STOP_HIT','EXPIRED','MANUAL_EXIT') THEN ? ELSE exit_date END,
                exit_price=COALESCE(?, exit_price),
                pnl_r=COALESCE(?, pnl_r),
                pnl_pct=COALESCE(?, pnl_pct),
                pnl_rs=COALESCE(?, pnl_rs),
                days_held=COALESCE(?, days_held)
            WHERE id=?
        """, (
            status, date,
            status, date,
            pnl_info.get("exit_price"),
            pnl_info.get("pnl_r"),
            pnl_info.get("pnl_pct"),
            pnl_info.get("pnl_rs"),
            pnl_info.get("days_held"),
            trade["id"],
        ))


# ── Analytics ───────────────────────────────────────────────────────────────

def analytics() -> dict:
    """Compute summary stats across all closed trades."""
    init_db()
    closed = [t for t in list_trades()
              if t["status"] in ("T2_HIT", "STOP_HIT", "T1_HIT", "EXPIRED", "MANUAL_EXIT")
              and t.get("pnl_r") is not None]

    if not closed:
        return {"total": 0}

    winners = [t for t in closed if (t["pnl_r"] or 0) > 0]
    losers  = [t for t in closed if (t["pnl_r"] or 0) <= 0]

    win_rate   = len(winners) / len(closed) * 100
    avg_win_r  = sum(t["pnl_r"] for t in winners) / len(winners) if winners else 0
    avg_loss_r = sum(t["pnl_r"] for t in losers)  / len(losers)  if losers  else 0
    total_r    = sum(t["pnl_r"] for t in closed)
    pf         = (sum(t["pnl_r"] for t in winners) /
                  abs(sum(t["pnl_r"] for t in losers))) if losers else float("inf")
    expectancy = total_r / len(closed)

    avg_days   = sum((t["days_held"] or 0) for t in closed) / len(closed)

    total_pnl_rs = sum(t["pnl_rs"] for t in closed if t.get("pnl_rs") is not None)

    by_status = {}
    for t in list_trades():
        by_status[t["status"]] = by_status.get(t["status"], 0) + 1

    return {
        "total":        len(list_trades()),
        "closed":       len(closed),
        "open":         by_status.get("OPEN", 0),
        "t1_hit":       by_status.get("T1_HIT", 0),
        "winners":      len(winners),
        "losers":       len(losers),
        "win_rate":     round(win_rate, 1),
        "avg_win_r":    round(avg_win_r, 2),
        "avg_loss_r":   round(avg_loss_r, 2),
        "total_r":      round(total_r, 2),
        "profit_factor":round(pf, 2) if pf != float("inf") else "∞",
        "expectancy_r": round(expectancy, 3),
        "avg_days_held":round(avg_days, 1),
        "total_pnl_rs": round(total_pnl_rs, 2),
        "by_status":    by_status,
    }


def portfolio_data() -> dict:
    """Full portfolio dataset for the dashboard."""
    init_db()
    all_trades = list_trades()

    open_trades  = [t for t in all_trades if t["status"] in ("OPEN", "T1_HIT")]
    closed_trades = [t for t in all_trades if t["status"] not in ("OPEN", "T1_HIT")]
    closed_with_pnl = [t for t in closed_trades if t.get("pnl_r") is not None]

    winners = [t for t in closed_with_pnl if (t["pnl_r"] or 0) > 0]
    losers  = [t for t in closed_with_pnl if (t["pnl_r"] or 0) <= 0]

    total_r   = sum(t["pnl_r"] for t in closed_with_pnl)
    total_rs  = sum(t["pnl_rs"] for t in closed_with_pnl if t.get("pnl_rs") is not None)
    win_rate  = len(winners) / len(closed_with_pnl) * 100 if closed_with_pnl else 0
    avg_win   = sum(t["pnl_r"] for t in winners) / len(winners) if winners else 0
    avg_loss  = sum(t["pnl_r"] for t in losers) / len(losers) if losers else 0
    pf_num    = sum(t["pnl_r"] for t in winners)
    pf_den    = abs(sum(t["pnl_r"] for t in losers)) if losers else 0
    pf        = round(pf_num / pf_den, 2) if pf_den else None
    exp       = round(total_r / len(closed_with_pnl), 3) if closed_with_pnl else 0
    avg_days  = round(sum((t["days_held"] or 0) for t in closed_with_pnl) / len(closed_with_pnl), 1) if closed_with_pnl else 0

    best  = max(closed_with_pnl, key=lambda t: t["pnl_r"], default=None)
    worst = min(closed_with_pnl, key=lambda t: t["pnl_r"], default=None)

    # Unrealized P&L for open positions using last_close
    total_unrealized_rs = 0.0
    open_enriched = []
    for t in open_trades:
        lc = t.get("last_close")
        entry = t["entry_price"]
        t1 = t["target1_price"]
        t2 = t["target2_price"]
        stop = t["stop_price"]
        risk = entry - stop

        unr_pct = unr_rs = progress_pct = None
        price_zone = "between"  # below_stop / at_stop / between / near_t1 / above_t1 / above_t2
        if lc and lc > 0:
            unr_pct = round((lc - entry) / entry * 100, 2)
            if t.get("qty"):
                unr_rs = round((lc - entry) * t["qty"], 2)
                total_unrealized_rs += unr_rs
            # Progress bar: 0% = entry, 50% = T1, 100% = T2 (negative for below entry)
            span = t2 - entry
            progress_pct = round((lc - entry) / span * 100, 1) if span else 0
            progress_pct = max(-50, min(110, progress_pct))
            if lc <= stop:          price_zone = "below_stop"
            elif lc <= entry:       price_zone = "at_stop"
            elif lc < t1:           price_zone = "between"
            elif lc < t2:           price_zone = "near_t1"
            else:                   price_zone = "above_t2"

        entry_dt = datetime.date.fromisoformat(t["entry_date"])
        days_held = (datetime.date.today() - entry_dt).days

        open_enriched.append({
            **t,
            "current_price": lc,
            "unr_pct": unr_pct,
            "unr_rs": unr_rs,
            "progress_pct": progress_pct,
            "price_zone": price_zone,
            "days_held_live": days_held,
        })

    # Equity curve: sort closed trades by exit_date, cumulative sum
    dated = sorted(
        [t for t in closed_with_pnl if t.get("exit_date")],
        key=lambda t: t["exit_date"]
    )
    curve = []
    cum_r = 0.0
    cum_rs = 0.0
    for t in dated:
        cum_r  = round(cum_r + (t["pnl_r"] or 0), 3)
        cum_rs = round(cum_rs + (t["pnl_rs"] or 0), 2)
        curve.append({"date": t["exit_date"], "r": cum_r, "rs": cum_rs, "symbol": t["symbol"]})

    # Monthly P&L
    monthly: dict = {}
    for t in closed_with_pnl:
        if not t.get("exit_date"):
            continue
        m = t["exit_date"][:7]  # YYYY-MM
        monthly.setdefault(m, {"month": m, "r": 0.0, "rs": 0.0, "trades": 0, "wins": 0})
        monthly[m]["r"]      = round(monthly[m]["r"] + (t["pnl_r"] or 0), 3)
        monthly[m]["rs"]     = round(monthly[m]["rs"] + (t["pnl_rs"] or 0), 2)
        monthly[m]["trades"] += 1
        if (t["pnl_r"] or 0) > 0:
            monthly[m]["wins"] += 1
    monthly_list = sorted(monthly.values(), key=lambda x: x["month"])

    # Strategy breakdown — explode strategies JSON
    strategy_stats: dict = {}
    for t in closed_with_pnl:
        for s in (t.get("strategies") or []):
            if not s:
                continue
            strategy_stats.setdefault(s, {"strategy": s, "trades": 0, "wins": 0, "total_r": 0.0})
            strategy_stats[s]["trades"] += 1
            strategy_stats[s]["total_r"] = round(strategy_stats[s]["total_r"] + (t["pnl_r"] or 0), 3)
            if (t["pnl_r"] or 0) > 0:
                strategy_stats[s]["wins"] += 1
    for s in strategy_stats.values():
        s["win_rate"] = round(s["wins"] / s["trades"] * 100, 1) if s["trades"] else 0
        s["avg_r"]    = round(s["total_r"] / s["trades"], 3) if s["trades"] else 0
    strategy_list = sorted(strategy_stats.values(), key=lambda x: x["total_r"], reverse=True)

    # R-multiple distribution buckets
    r_buckets = {"<-1R": 0, "-1R": 0, "0 to 1R": 0, "1R–2R": 0, "2R+": 0}
    for t in closed_with_pnl:
        r = t["pnl_r"] or 0
        if r < -1:       r_buckets["<-1R"] += 1
        elif r < 0:      r_buckets["-1R"] += 1
        elif r < 1:      r_buckets["0 to 1R"] += 1
        elif r < 2:      r_buckets["1R–2R"] += 1
        else:            r_buckets["2R+"] += 1

    # Capital deployed (sum of qty * entry for open positions)
    capital_deployed = sum(
        (t["qty"] or 0) * t["entry_price"] for t in open_trades if t.get("qty")
    )

    return {
        "summary": {
            "total_trades":       len(all_trades),
            "open":               len(open_trades),
            "closed":             len(closed_trades),
            "closed_with_pnl":    len(closed_with_pnl),
            "winners":            len(winners),
            "losers":             len(losers),
            "win_rate":           round(win_rate, 1),
            "avg_win_r":          round(avg_win, 2),
            "avg_loss_r":         round(avg_loss, 2),
            "total_r":            round(total_r, 2),
            "profit_factor":      pf,
            "expectancy_r":       exp,
            "avg_days_held":      avg_days,
            "total_realized_rs":  round(total_rs, 2),
            "total_unrealized_rs": round(total_unrealized_rs, 2),
            "total_pnl_rs":       round(total_rs + total_unrealized_rs, 2),
            "capital_deployed":   round(capital_deployed, 2),
            "best_trade":  {"symbol": best["symbol"],  "pnl_r": best["pnl_r"]}  if best  else None,
            "worst_trade": {"symbol": worst["symbol"], "pnl_r": worst["pnl_r"]} if worst else None,
            "prices_updated":     max((t["last_close_date"] or "") for t in open_trades) if open_trades else None,
        },
        "open_positions": open_enriched,
        "closed_trades":  closed_trades,
        "equity_curve":   curve,
        "monthly_pnl":    monthly_list,
        "strategy_stats": strategy_list,
        "r_distribution": [{"bucket": k, "count": v} for k, v in r_buckets.items()],
    }
