# SwingBot — Upstox Swing-Trade Signal Scanner

A signals-only assistant for **2–10 day swing trades** on NSE stocks. It pulls
daily candles from Upstox, runs **10 proven strategies** on each stock, and
returns a ranked list of BUY candidates with **entry, stop-loss, two targets,
position size, and exit rules**. It never places orders — you decide and trade.

---

## The 10 strategies

| # | Strategy | Catches |
|---|----------|---------|
| 1 | EMA 20/50 Crossover | Start of a new uptrend |
| 2 | RSI Pullback in Uptrend | Buy-the-dip in a strong stock |
| 3 | Donchian 20-day Breakout | Breakout to new highs |
| 4 | Bollinger Squeeze Breakout | Move after tight consolidation |
| 5 | MACD Bullish Crossover | Momentum turning up |
| 6 | Pullback to 20 EMA | Trend-continuation entry |
| 7 | Volume Breakout | Heavy buying interest |
| 8 | Supertrend Flip | Clean trend-following entry |
| 9 | ADX + DI Crossover | Confirmed strong trend |
| 10 | Momentum / 52-wk High | The strongest leaders |

**Confluence ranking:** stocks where more strategies agree rank higher — that's
your conviction signal.

---

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in your credentials (see below)
```

### `.env` keys

| Key | Required | Where to get it |
|-----|----------|-----------------|
| `UPSTOX_API_KEY` | Optional | [developer.upstox.com](https://developer.upstox.com) → My Apps |
| `UPSTOX_API_SECRET` | Optional | Same as above |
| `UPSTOX_ACCESS_TOKEN` | Optional | Run `python generate_token.py` daily |
| `ZOYA_API_KEY` | Optional | [developer.zoya.finance](https://developer.zoya.finance) — prefix `sandbox-` or `live-` |

> **Upstox note:** the historical-candle scanner uses Upstox's **public** endpoint and works without any credentials. The token is only needed if you later add live quotes or order placement.

> **Zoya note:** a `sandbox-` key returns **randomised fake data** — useful for testing the UI but not for real Shariah compliance checks. Use a `live-` key (paid subscription) for accurate Sharia compliance ratings.

---

## Usage — Web Dashboard (recommended)

```bash
python app.py          # starts the server at http://localhost:5050
```

Open **http://localhost:5050** in your browser. The dashboard has four pages:

### Scanner (`/`)

The main scan page. Controls at the top:

| Control | What it does |
|---------|-------------|
| **Quick preset pills** | One-click universe selection — Nifty 50, Nifty 100, Midcap 100, Smallcap 100, Mid+Small, All NSE |
| **Capital (₹)** | Enter your trading capital to get per-trade share quantity in results |
| **Min Confluence** | Minimum number of strategies that must agree (default 2). Raise to 3–4 for high-conviction only |
| **Symbols** | Override with a comma-separated list, e.g. `RELIANCE,TCS,INFY` |
| **Run Scan** | Fires the scan; progress shown in the status bar |

After the scan:

- Results table shows Entry, Stop (red), Target 1 (yellow), Target 2 (green), Risk %, RSI, ADX
- **Click any row** to expand the full trade plan — R:R ratio, entry/stop/target cards, and every strategy that fired with its reason
- **☪ Sharia Compliant toggle** — filters results to Shariah-compliant stocks (requires Zoya live key for real data)
- **⬇ PDF button** — downloads a formatted, shareable A4 PDF of the current results

#### Choosing a universe

| Preset | Stocks | Approx scan time |
|--------|--------|-----------------|
| Nifty 50 | 50 | ~2 min |
| Nifty 100 | 100 | ~4 min |
| Midcap 100 | 100 | ~4 min |
| Smallcap 100 | 100 | ~4 min |
| Mid + Small | 200 | ~8 min |
| All NSE | ~2,400 | 60–90 min |

Use **All NSE** only when you want a full market sweep. For daily use, Nifty 50 or Nifty 100 is fast enough.

### Sharia Compliant Stocks (`/sharia`)

Shows all Indian stocks screened by [Zoya Finance](https://zoya.finance/api) (AAOIFI methodology).

- Summary cards: Compliant / Questionable / Non-Compliant / Unrated / Total
- Sortable and searchable table with status, purification %, exchange, report date
- Filter tabs: All / ☪ Sharia Compliant / ⚠ Questionable / ✗ Non-Compliant / Unrated
- **⚠ Sandbox key = fake data.** Statuses shown with a sandbox key are randomly generated and do not reflect real Shariah rulings. Upgrade to a Zoya live subscription for accurate data.

### Skills (`/skills`)

Describes the 10 Claude Code skills bundled in `.claude/skills/` — VCP screener, options advisor, FII/DII tracker, scenario analyser, and more. Skills run as slash-commands inside Claude Code, not in the browser.

### How to Test (`/info`)

Step-by-step setup guide and copy-ready test prompts for every skill.

---

## Usage — CLI

```bash
python main.py                              # scan all NSE stocks (slow)
python main.py --capital 100000             # also compute share quantity per trade
python main.py --symbols RELIANCE TCS INFY  # scan only these symbols
python main.py --min-confluence 3           # high-conviction setups only
```

---

## Paper trading log

The Paper Trades page (`/trades`) lets you track signals as paper trades — no real money, but real price data — to verify whether the strategy works before committing capital.

### How to use

1. Run a scan on the Scanner page
2. Click **+ Paper Trade** on any result row to record the signal (entry, stop, targets, confluence, Sharia compliance status)
3. Go to the **Paper Trades** page to see all open positions
4. Click **Update Prices** at any time — SwingBot fetches the latest candles and automatically marks trades as:

| Status | Meaning |
|--------|---------|
| **Open** | Trade in progress, watching price |
| **T1 Hit** | Price reached Target 1 — half position booked at +1.5R, stop moved to breakeven |
| **T2 Hit ✓** | Price reached Target 2 — full trade closed at +2.25R average |
| **Stop Hit ✗** | Price closed below stop — trade closed at −1R (or breakeven if T1 was already hit) |
| **Expired** | `MAX_HOLD_DAYS` elapsed with no hit — use Manual Exit to record actual price |
| **Exited** | You manually closed the trade at a custom price |

### Understanding the analytics

| Metric | What it means | Target |
|--------|---------------|--------|
| **Win Rate** | % of closed trades that were profitable | > 40% (strategy compensates with R:R) |
| **Avg Win (R)** | Average gain on winning trades in units of risk | > +2R |
| **Avg Loss (R)** | Average loss on losing trades | Close to −1R |
| **Total R** | Cumulative R earned across all closed trades | Positive and growing |
| **Profit Factor** | Sum of wins ÷ sum of losses | > 1.5 good, > 2.0 excellent |
| **Expectancy (R)** | Average R per trade (positive = edge exists) | > 0.3R per trade |

### R — the unit of risk

R = the rupee amount you risk on one trade (entry minus stop, times shares).  
A +2R result means you made twice your risk amount on that trade.  
**Expectancy** is the most important metric: if it stays consistently above 0, the strategy has a real edge.

### Exporting

Click **⬇ Export CSV** on the Paper Trades page to download a spreadsheet of all trades — useful for deeper analysis in Excel or Google Sheets.

---

## Exporting scan results

After a scan in the web dashboard, click **⬇ PDF** to download a formatted report that includes:
- Summary stats (signals found, avg RSI/ADX/risk, Sharia compliant count)
- Full results table with colour-coded entry/stop/targets
- Strategy breakdown per stock
- Exit and trade-management rules
- Disclaimer and (if applicable) Zoya attribution

The PDF is designed to be shared with a broker or trading group.

---

## API limits & restrictions

### Upstox historical candle endpoint
- **Public endpoint** — no authentication needed, served via Cloudflare CDN
- **No published rate limit** for the public endpoint; responses cached 4–9 hours by CDN
- Scanning all ~2,400 stocks fires ~2,400 requests sequentially — expect 60–90 min and possible Cloudflare throttling on very large runs
- Data redistribution and public display restricted by Upstox ToS; personal/local use is fine

### Zoya Finance API
- **Rate limit:** 10 requests per second (HTTP 429 if exceeded)
- **Sandbox key (`sandbox-`):** Free, randomised data — for UI testing only, not real compliance data
- **Live key (`live-`):** Paid subscription required; returns real AAOIFI Shariah ratings
- **Personal licence:** Non-public use only. Displaying data on a public-facing website or sharing it publicly requires a commercial licence from Zoya
- **Attribution mandatory** for all tiers: "Data provided by Zoya" linked to https://zoya.finance/api (already shown in the dashboard and exported PDFs)

---

## How to act on a signal

1. Prefer stocks with the **highest "Agree" count** — more strategies firing = stronger conviction.
2. Enter near the listed **Entry**; optionally wait for the next day to trade above it for confirmation.
3. Place a hard **Stop**. Risk only ~1% of capital per trade (use the Capital field for quantity).
4. Book half the position at **Target 1**, move stop to breakeven, trail the rest to **Target 2**.
5. Exit after **10 trading days** if neither stop nor target is hit — the setup has gone stale.

---

## Files

| File | Purpose |
|------|---------|
| `config.py` | Credentials, risk settings, index universe lists |
| `upstox_client.py` | NSE instrument lookup + daily candle fetch |
| `indicators.py` | All technical indicators (pure pandas, no TA-lib) |
| `strategies.py` | The 10 strategy rules |
| `signal_engine.py` | Builds entry/stop/target plans, ranks by confluence score |
| `main.py` | CLI scanner and tabular report |
| `app.py` | Flask web dashboard + API routes |
| `zoya_client.py` | Zoya Finance GraphQL client (Sharia compliance screening) |
| `pdf_export.py` | ReportLab PDF generator |
| `templates/` | Jinja2 HTML templates for all dashboard pages |
| `.claude/skills/` | 10 Claude Code skills for Indian market analysis |
| `generate_token.py` | Daily Upstox access-token helper |

---

## Disclaimer

Educational tool. These are algorithmic signals, **not investment advice**.
Markets carry risk — backtest and paper-trade before risking real capital.
Sharia compliance data (where shown) is provided by Zoya Finance and reflects
their AAOIFI-based methodology; always verify with a qualified Islamic finance scholar.
