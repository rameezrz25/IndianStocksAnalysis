"""Swing-trade signal scanner.

Runs 10 strategies across your stock universe and prints a ranked list of
BUY candidates with entry, stop-loss, targets, position size and exit rules.

Usage:
    python main.py                 # scan default universe
    python main.py --capital 100000   # also suggest share quantity per trade
    python main.py --symbols RELIANCE TCS INFY
"""
import argparse

from tabulate import tabulate

import config
from signal_engine import scan


def main():
    ap = argparse.ArgumentParser(description="Upstox swing-trade signal scanner")
    ap.add_argument("--capital", type=float, default=None,
                    help="Trading capital in INR; enables position sizing (risk %% per trade)")
    ap.add_argument("--symbols", nargs="*", default=None,
                    help="Override the universe with specific NSE symbols")
    ap.add_argument("--min-confluence", type=int, default=None,
                    help="Minimum strategies that must agree (default from config)")
    args = ap.parse_args()

    if args.min_confluence:
        config.MIN_CONFLUENCE = args.min_confluence

    universe = args.symbols or config.UNIVERSE
    print(f"Scanning {len(universe)} stocks with 10 strategies "
          f"(min confluence {config.MIN_CONFLUENCE})...\n")

    plans = scan(universe, capital=args.capital)
    if not plans:
        print("No setups today that meet the confluence threshold. "
              "Try lowering --min-confluence or check back tomorrow.")
        return

    rows = []
    for p in plans:
        row = [
            p["symbol"], p["confluence"], p["entry"], p["stop"],
            p["target1"], p["target2"], f'{p["risk_pct"]}%', p["rsi"], p["adx"],
        ]
        if args.capital:
            row.append(p.get("qty", "-"))
        rows.append(row)

    headers = ["Stock", "Agree", "Entry", "Stop", "Target1", "Target2",
               "Risk", "RSI", "ADX"]
    if args.capital:
        headers.append("Qty")

    print(tabulate(rows, headers=headers, tablefmt="rounded_outline"))

    print("\nWhy each stock fired (top candidates):\n")
    for p in plans[:8]:
        print(f"  {p['symbol']}  [{p['confluence']} strategies]")
        for s, r in zip(p["strategies"], p["reasons"]):
            print(f"     • {s}: {r}")
        print()

    print_exit_rules()


def print_exit_rules():
    print("=" * 64)
    print("EXIT / TRADE-MANAGEMENT RULES (apply to every signal above)")
    print("=" * 64)
    print(f"""
  ENTRY   : Buy near the listed entry (today's close). For confirmation,
            you can wait for the next day to trade above the entry price.

  STOP    : Hard stop-loss at the 'Stop' price. Exit if it closes below.
            (= the lower of 1.5x ATR and the recent swing low.)

  TARGET 1: Book ~half the position at Target1 (1.5x your risk),
            then move your stop-loss up to your entry price (risk-free).

  TARGET 2: Trail the rest. Exit remainder at Target2 (3x risk) OR when
            price closes below the 20 EMA / Supertrend flips bearish.

  TIME    : If neither stop nor target hits within {config.MAX_HOLD_DAYS} trading days,
            close the trade — the setup has lost momentum.

  SIZE    : Risk only {config.RISK_PER_TRADE_PCT}% of capital per trade (use --capital for qty).
            Never hold more than 4-5 swing positions at once.

  NOTE    : 'Agree' = how many of the 10 strategies fired. Higher = stronger
            conviction. These are signals, not advice — you place the trades.
""")


if __name__ == "__main__":
    main()
