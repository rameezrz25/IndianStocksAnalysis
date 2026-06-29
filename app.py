"""Flask web dashboard for the swing-trade signal scanner."""
import os
import json
import functools
from flask import (Flask, jsonify, render_template, request, send_file,
                   Response, stream_with_context, session, redirect, url_for)

import config
from signal_engine import scan

app = Flask(__name__)
app.secret_key = config.APP_SECRET_KEY


# ── Auth helpers ────────────────────────────────────────────────────────────

def login_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username == config.APP_USERNAME and password == config.APP_PASSWORD:
            session.permanent = True
            session["logged_in"] = True
            return redirect(request.args.get("next") or url_for("index"))
        error = "Invalid username or password."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ── skill metadata (used by /skills and /info) ─────────────────────────────
SKILLS = [
    {
        "slug": "india-stock-analysis",
        "name": "India Stock Analysis",
        "icon": "🔬",
        "desc": "Full fundamental + technical deep-dive on any NSE/BSE listed stock. Covers financials, ratios, shareholding, price history, and a buy/hold/sell verdict.",
        "tags": ["fundamental", "technical", "NSE", "BSE", "report"],
        "prereq": None,
        "prompts": [
            "/india-stock-analysis\nAnalyse RELIANCE. Give me a full fundamental and technical report with a verdict.",
            "/india-stock-analysis\nCompare TCS vs INFY on P/E, ROE, revenue growth and technical trend. Which is the better buy right now?",
            "/india-stock-analysis\nIs HDFCBANK oversold or overbought? Check RSI, MACD, and the 200 DMA.",
        ],
    },
    {
        "slug": "technical-analyst",
        "name": "Technical Analyst",
        "icon": "📊",
        "desc": "Pure chart analysis for NSE/BSE stocks and indices. Identifies trend, support/resistance, moving average relationships, and gives probabilistic price scenarios.",
        "tags": ["charts", "technical", "Nifty", "support", "resistance"],
        "prereq": "Upload or paste a weekly/daily price chart image when invoking.",
        "prompts": [
            "/technical-analyst\n[attach chart image]\nAnalyse this weekly chart. Identify the trend, key support/resistance, and give me a bull and bear scenario with probabilities.",
            "/technical-analyst\nAnalyse Bank Nifty on the weekly timeframe. Where is the next major support and resistance?",
        ],
    },
    {
        "slug": "nse-vcp-screener",
        "name": "NSE VCP Screener",
        "icon": "🎯",
        "desc": "Screens Nifty 500 for Mark Minervini's Volatility Contraction Pattern — Stage 2 uptrends forming tight bases with declining volume before a potential breakout.",
        "tags": ["VCP", "Minervini", "breakout", "Stage 2", "screening"],
        "prereq": "Requires yfinance and niftystocks packages: pip install yfinance niftystocks",
        "prompts": [
            "/nse-vcp-screener\nScreen the Nifty 500 for VCP setups. Show top 10 ranked by composite score.",
            "/nse-vcp-screener\nScreen only Nifty 50 stocks for VCP. I want tight bases with at least 3 contractions.",
            "/nse-vcp-screener\nFind VCP setups in the banking sector (Nifty Bank constituents).",
        ],
    },
    {
        "slug": "options-strategy-advisor",
        "name": "Options Strategy Advisor",
        "icon": "⚙️",
        "desc": "Options strategy recommendations for Indian F&O markets. Covers strategy selection, Greeks, margin estimation, P&L simulation, and risk management for Nifty/Bank Nifty/stocks.",
        "tags": ["options", "F&O", "Greeks", "NSE", "Bank Nifty"],
        "prereq": None,
        "prompts": [
            "/options-strategy-advisor\nNifty is at 24,500 and I'm moderately bullish for the next 2 weeks. Suggest the best options strategy with strikes, expiry, and max loss.",
            "/options-strategy-advisor\nI sold a Bank Nifty 52000 CE. It's moved against me by ₹200. What are my adjustment options?",
            "/options-strategy-advisor\nExplain the best strategy to trade RELIANCE earnings next week with defined risk.",
        ],
    },
    {
        "slug": "weekly-fno-trade-planner",
        "name": "Weekly F&O Trade Planner",
        "icon": "📅",
        "desc": "End-to-end weekly F&O planning — macro thesis, sector screening, direction call, option strategy with entry/exit levels, and position management rules.",
        "tags": ["weekly", "F&O", "trade plan", "macro", "direction"],
        "prereq": None,
        "prompts": [
            "/weekly-fno-trade-planner\nBuild my F&O trade plan for this week. Check macro events, FII flows, and give me one high-conviction directional trade on Nifty or Bank Nifty.",
            "/weekly-fno-trade-planner\nMarkets sold off 2% today on FII outflows. Should I hedge or look for a bounce trade? Give me a complete plan.",
        ],
    },
    {
        "slug": "fii-dii-flow-tracker",
        "name": "FII / DII Flow Tracker",
        "icon": "🌊",
        "desc": "Tracks and analyses daily FII and DII buy/sell flows in Indian markets. Interprets institutional activity and its directional impact on Nifty and key sectors.",
        "tags": ["FII", "DII", "institutional", "flows", "Nifty"],
        "prereq": None,
        "prompts": [
            "/fii-dii-flow-tracker\nWhat are FII and DII flows for this week? Are institutions net buyers or sellers and what does it mean for Nifty?",
            "/fii-dii-flow-tracker\nFII have been selling for 5 consecutive days. Analyse the trend and tell me which sectors are most at risk.",
        ],
    },
    {
        "slug": "india-market-breadth",
        "name": "India Market Breadth",
        "icon": "📡",
        "desc": "Analyses NSE/BSE market breadth using advance/decline data, stocks above key moving averages, new highs/lows, and sector participation. Scores breadth 0–100.",
        "tags": ["breadth", "advance/decline", "DMA", "sector", "health"],
        "prereq": None,
        "prompts": [
            "/india-market-breadth\nGive me today's market breadth score for NSE. Is the rally broad-based or narrow?",
            "/india-market-breadth\nNifty is near all-time highs but I'm worried it's only a few stocks driving it. Check breadth and tell me if I should reduce equity exposure.",
        ],
    },
    {
        "slug": "india-news-tracker",
        "name": "India News Tracker",
        "icon": "📰",
        "desc": "Fetches, categorises, and scores Indian market news — corporate announcements, SEBI circulars, bulk/block deals, earnings calendars, and breaking headlines.",
        "tags": ["news", "corporate actions", "SEBI", "earnings", "sentiment"],
        "prereq": None,
        "prompts": [
            "/india-news-tracker\nGive me today's market news briefing. Top headlines, earnings surprises, bulk deals, and the overall sentiment.",
            "/india-news-tracker\nAny major news on ADANIENT or ADANIPORTS this week? Check corporate announcements and bulk deals.",
            "/india-news-tracker\nWhat SEBI circulars or RBI announcements came out this week that could impact markets?",
        ],
    },
    {
        "slug": "scenario-analyzer",
        "name": "Scenario Analyzer",
        "icon": "🔮",
        "desc": "Takes a news headline or macro event and builds 3 probabilistic 18-month scenarios (bull/base/bear) with 1st, 2nd, and 3rd order sector impacts and stock picks.",
        "tags": ["macro", "scenarios", "RBI", "budget", "geopolitical"],
        "prereq": None,
        "prompts": [
            "/scenario-analyzer\nHeadline: 'RBI cuts repo rate by 25bps unexpectedly'. Build 3 scenarios for Indian markets over the next 18 months with sector and stock impacts.",
            "/scenario-analyzer\nHeadline: 'India imposes 20% import duty on electronics'. Which sectors win and lose? Give me a full scenario analysis.",
            "/scenario-analyzer\nHeadline: 'US Fed signals two more rate hikes in 2025'. What is the probable impact on FII flows, Nifty, and INR?",
        ],
    },
    {
        "slug": "backtest-expert",
        "name": "Backtest Expert",
        "icon": "🧪",
        "desc": "Expert guidance for systematic backtesting on Indian markets. Validates strategy logic, checks for overfitting, stress-tests across market regimes, and reviews results.",
        "tags": ["backtest", "strategy", "overfitting", "validation", "NSE"],
        "prereq": None,
        "prompts": [
            "/backtest-expert\nI want to backtest a strategy: buy Nifty 500 stocks that break their 52-week high on 2x average volume, hold for 10 days. How do I set this up correctly and what pitfalls should I avoid?",
            "/backtest-expert\nHere are my backtest results: CAGR 32%, max drawdown 18%, Sharpe 1.4, tested on 3 years of data. Is this robust or am I overfitting?",
            "/backtest-expert\nReview this strategy hypothesis: 'Sell Bank Nifty strangles every Wednesday expiry with delta <0.15'. What are the key risks and how should I backtest it?",
        ],
    },
]


def _zoya_enabled() -> bool:
    return bool(config.ZOYA_API_KEY)

def _zoya_sandbox() -> bool:
    return config.ZOYA_IS_SANDBOX


# ── Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
@login_required
def index():
    presets = [
        {"key": k, "label": v["label"], "count": len(v["symbols"])}
        for k, v in config.INDEX_PRESETS.items()
    ]
    return render_template(
        "index.html",
        active="scanner",
        universe=config.UNIVERSE,
        min_confluence=config.MIN_CONFLUENCE,
        max_hold_days=config.MAX_HOLD_DAYS,
        risk_pct=config.RISK_PER_TRADE_PCT,
        zoya_enabled=_zoya_enabled(),
        zoya_sandbox=_zoya_sandbox(),
        presets=presets,
    )


@app.route("/skills")
@login_required
def skills():
    return render_template("skills.html", active="skills", skills=SKILLS)


@app.route("/info")
@login_required
def info():
    return render_template("info.html", active="info", skills=SKILLS)


@app.route("/sharia")
@login_required
def sharia():
    return render_template("sharia.html", active="sharia",
                           zoya_enabled=_zoya_enabled(),
                           zoya_sandbox=_zoya_sandbox())


# ── API endpoints ──────────────────────────────────────────────────────────

@app.route("/api/universe", methods=["GET"])
@login_required
def universe_list():
    """Return the active universe — all NSE symbols if config.UNIVERSE is empty."""
    from upstox_client import all_nse_symbols
    symbols = config.UNIVERSE if config.UNIVERSE else all_nse_symbols()
    return jsonify({"symbols": symbols, "count": len(symbols)})


@app.route("/scan", methods=["POST"])
@login_required
def run_scan():
    body = request.get_json(force=True)
    capital = body.get("capital") or None
    if capital:
        capital = float(capital)
    symbols = body.get("symbols") or None
    min_conf = body.get("min_confluence")
    if min_conf:
        config.MIN_CONFLUENCE = int(min_conf)

    plans = scan(universe=symbols, capital=capital)
    return jsonify(plans)


@app.route("/api/sharia-universe", methods=["GET"])
@login_required
def sharia_universe():
    """Return Sharia compliance status for every symbol in the scanner universe."""
    if not _zoya_enabled():
        return jsonify({"error": "ZOYA_API_KEY not configured"}), 503
    try:
        import zoya_client
        halal_map = zoya_client.build_halal_set(config.UNIVERSE)
        # Return { symbol: { status, purificationRatio, name } }
        return jsonify({
            sym: {
                "status": r["status"],
                "purification_ratio": r.get("purificationRatio"),
                "name": r.get("name", sym),
                "exchange": r.get("exchange", ""),
                "report_date": r.get("reportDate", ""),
            }
            for sym, r in halal_map.items()
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/sharia-stocks", methods=["GET"])
@login_required
def sharia_stocks():
    """Return all COMPLIANT Indian stocks from Zoya (paginated internally)."""
    if not _zoya_enabled():
        return jsonify({"error": "ZOYA_API_KEY not configured"}), 503
    try:
        import zoya_client
        stocks = zoya_client.fetch_halal_india_stocks()
        return jsonify(stocks)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/chat")
@login_required
def chat_page():
    skills_for_chat = [
        {"slug": s["slug"], "name": s["name"], "icon": s["icon"], "desc": s["desc"]}
        for s in SKILLS
    ]
    return render_template(
        "chat.html", active="chat",
        skills=skills_for_chat,
        anthropic_enabled=bool(config.ANTHROPIC_API_KEY),
    )


@app.route("/api/chat", methods=["POST"])
@login_required
def api_chat():
    """Stream a chat response using a skill's SKILL.md as system prompt."""
    if not config.ANTHROPIC_API_KEY:
        return jsonify({"error": "ANTHROPIC_API_KEY not configured in .env"}), 503

    body = request.get_json(force=True)
    skill_slug = body.get("skill")
    messages = body.get("messages", [])

    if not messages:
        return jsonify({"error": "No messages provided"}), 400

    # Load skill system prompt from SKILL.md
    system_prompt = _load_skill_prompt(skill_slug)

    def generate():
        try:
            import anthropic as _anthropic
            client = _anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                system=system_prompt,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    yield f"data: {json.dumps({'text': text})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _load_skill_prompt(skill_slug: str) -> str:
    """Return the SKILL.md content for the given slug, or a generic fallback."""
    if skill_slug:
        skill_path = os.path.join(
            os.path.dirname(__file__),
            ".claude", "skills", skill_slug, "SKILL.md"
        )
        if os.path.exists(skill_path):
            with open(skill_path, "r") as f:
                return f.read()
    return (
        "You are an expert assistant for Indian stock market analysis. "
        "Help the user with swing trading, technical analysis, and market insights."
    )


@app.route("/api/chat/skill-prompt/<slug>", methods=["GET"])
@login_required
def skill_prompt_info(slug):
    """Return metadata about a skill's system prompt."""
    path = os.path.join(os.path.dirname(__file__), ".claude", "skills", slug, "SKILL.md")
    if not os.path.exists(path):
        return jsonify({"error": "Skill not found"}), 404
    with open(path, "r") as f:
        content = f.read()
    lines = [l for l in content.splitlines() if l.strip() and not l.startswith("---")]
    preview = " ".join(lines[:3])[:300]
    return jsonify({"slug": slug, "preview": preview, "length": len(content)})


@app.route("/trades")
@login_required
def trades_page():
    return render_template("trades.html", active="trades",
                           max_hold_days=config.MAX_HOLD_DAYS,
                           risk_pct=config.RISK_PER_TRADE_PCT)


@app.route("/api/trades/portfolio", methods=["GET"])
@login_required
def api_portfolio():
    import paper_trades
    return jsonify(paper_trades.portfolio_data())


@app.route("/api/trades", methods=["GET"])
@login_required
def api_trades():
    import paper_trades, csv, io
    status = request.args.get("status")
    trades = paper_trades.list_trades(status)
    if request.args.get("format") == "csv":
        buf = io.StringIO()
        fields = ["id","symbol","entry_date","exit_date","status","entry_price",
                  "stop_price","target1_price","target2_price","exit_price",
                  "risk_pct","pnl_r","pnl_pct","pnl_rs","days_held",
                  "confluence","qty","capital","halal_status","notes"]
        w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(trades)
        from flask import Response
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition":
                                 "attachment;filename=paper_trades.csv"})
    return jsonify(trades)


@app.route("/api/trades", methods=["POST"])
@login_required
def api_add_trade():
    import paper_trades
    body = request.get_json(force=True)
    plan = body.get("plan", {})
    capital = body.get("capital")
    halal_status = body.get("halal_status")
    notes = body.get("notes", "")
    trade_id = paper_trades.add_trade(plan, capital=capital,
                                      halal_status=halal_status, notes=notes)
    return jsonify({"id": trade_id, "ok": True})


@app.route("/api/trades/<int:trade_id>", methods=["PATCH"])
@login_required
def api_update_trade(trade_id):
    import paper_trades
    body = request.get_json(force=True)
    allowed = {"qty", "notes", "capital"}
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        return jsonify({"error": "Nothing to update"}), 400
    with paper_trades._conn() as con:
        for col, val in updates.items():
            con.execute(f"UPDATE trades SET {col}=? WHERE id=?", (val, trade_id))
    return jsonify(paper_trades.get_trade(trade_id))


@app.route("/api/trades/<int:trade_id>", methods=["DELETE"])
@login_required
def api_delete_trade(trade_id):
    import paper_trades
    paper_trades.delete_trade(trade_id)
    return jsonify({"ok": True})


@app.route("/api/trades/<int:trade_id>/exit", methods=["POST"])
@login_required
def api_exit_trade(trade_id):
    import paper_trades
    body = request.get_json(force=True)
    exit_price = float(body.get("exit_price", 0))
    notes = body.get("notes", "Manual exit")
    try:
        trade = paper_trades.manual_exit(trade_id, exit_price, notes)
        return jsonify(trade)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/trades/update", methods=["POST"])
@login_required
def api_update_trades():
    import paper_trades
    changed = paper_trades.update_open_trades()
    return jsonify({"updated": len(changed), "changes": changed})


@app.route("/api/trades/analytics", methods=["GET"])
@login_required
def api_analytics():
    import paper_trades
    return jsonify(paper_trades.analytics())


@app.route("/api/presets", methods=["GET"])
@login_required
def presets():
    """Return available index preset names and sizes."""
    return jsonify({
        key: {"label": val["label"], "count": len(val["symbols"])}
        for key, val in config.INDEX_PRESETS.items()
    })


@app.route("/api/preset/<name>", methods=["GET"])
@login_required
def preset_symbols(name):
    preset = config.INDEX_PRESETS.get(name)
    if not preset:
        return jsonify({"error": "Unknown preset"}), 404
    return jsonify({"label": preset["label"], "symbols": preset["symbols"],
                    "count": len(preset["symbols"])})


@app.route("/api/export-pdf", methods=["POST"])
@login_required
def export_pdf():
    """Accept scan results JSON, return a formatted PDF."""
    import pdf_export
    body = request.get_json(force=True)
    plans = body.get("plans", [])
    capital = body.get("capital")
    halal_map = body.get("halal_map", {})
    universe_label = body.get("universe_label", "All NSE")
    min_confluence = body.get("min_confluence", config.MIN_CONFLUENCE)

    buf = pdf_export.generate(
        plans,
        capital=capital,
        halal_map=halal_map,
        universe_label=universe_label,
        min_confluence=min_confluence,
    )
    import datetime
    filename = f"swingbot_{datetime.date.today().isoformat()}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


@app.route("/api/zoya-status", methods=["GET"])
@login_required
def zoya_status():
    """Health-check: confirm Zoya key is present and API is reachable."""
    if not _zoya_enabled():
        return jsonify({"configured": False, "message": "Add ZOYA_API_KEY to .env"})
    try:
        import zoya_client
        regions = zoya_client.supported_regions()
        india_ok = "IN" in regions
        return jsonify({
            "configured": True,
            "india_supported": india_ok,
            "total_regions": len(regions),
        })
    except Exception as e:
        return jsonify({"configured": True, "error": str(e)}), 500


# Create DB tables on startup (works for both SQLite and PostgreSQL)
with app.app_context():
    try:
        import paper_trades as _pt
        _pt.init_db()
        print(f"[DB] Tables ready ({'PostgreSQL' if _pt.USE_POSTGRES else 'SQLite'})")
    except Exception as e:
        print(f"[DB] Init warning: {e}")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
