"""Generate a shareable PDF report from swing-trade scan results."""
import io
import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether,
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

# ── Colour palette (matches the dark UI's accent colours) ──────────────────
C_BG       = colors.HexColor("#0f1117")
C_SURFACE  = colors.HexColor("#1a1d27")
C_ACCENT   = colors.HexColor("#4f8ef7")
C_GREEN    = colors.HexColor("#22c55e")
C_RED      = colors.HexColor("#ef4444")
C_YELLOW   = colors.HexColor("#f59e0b")
C_MUTED    = colors.HexColor("#8892a4")
C_TEXT     = colors.HexColor("#1a1d27")   # dark text on white paper
C_WHITE    = colors.white
C_LIGHT    = colors.HexColor("#f1f5f9")
C_BORDER   = colors.HexColor("#cbd5e1")

W, H = A4   # 210 × 297 mm


def _styles():
    base = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", fontSize=20, textColor=C_ACCENT,
                             fontName="Helvetica-Bold", spaceAfter=2),
        "sub": ParagraphStyle("sub", fontSize=9, textColor=C_MUTED,
                              fontName="Helvetica", spaceAfter=10),
        "h2": ParagraphStyle("h2", fontSize=12, textColor=C_TEXT,
                             fontName="Helvetica-Bold", spaceBefore=12, spaceAfter=6),
        "body": ParagraphStyle("body", fontSize=8.5, textColor=C_TEXT,
                               fontName="Helvetica", leading=13),
        "small": ParagraphStyle("small", fontSize=7.5, textColor=C_MUTED,
                                fontName="Helvetica", leading=11),
        "mono": ParagraphStyle("mono", fontSize=8, textColor=C_TEXT,
                               fontName="Courier", leading=12),
        "center": ParagraphStyle("center", fontSize=8, textColor=C_MUTED,
                                 fontName="Helvetica", alignment=TA_CENTER),
    }


def _summary_table(plans, capital, halal_map, universe_label):
    compliant = sum(1 for p in plans if halal_map.get(p["symbol"], {}).get("status") == "COMPLIANT")
    avg = lambda key: (sum(p[key] for p in plans) / len(plans)) if plans else 0

    data = [
        ["Universe", universe_label],
        ["Signals Found", str(len(plans))],
        ["Avg RSI", f"{avg('rsi'):.1f}"],
        ["Avg ADX", f"{avg('adx'):.1f}"],
        ["Avg Risk %", f"{avg('risk_pct'):.2f}%"],
    ]
    if halal_map:
        data.append(["☪ Sharia Compliant", str(compliant)])
    if capital:
        data.append(["Capital", f"₹{float(capital):,.0f}"])

    tbl = Table(data, colWidths=[45*mm, 50*mm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (0, -1), C_LIGHT),
        ("TEXTCOLOR",   (0, 0), (0, -1), C_MUTED),
        ("TEXTCOLOR",   (1, 0), (1, -1), C_TEXT),
        ("FONTNAME",    (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME",    (1, 0), (1, -1), "Helvetica-Bold"),
        ("FONTSIZE",    (0, 0), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [C_WHITE, C_LIGHT]),
        ("GRID",        (0, 0), (-1, -1), 0.4, C_BORDER),
        ("TOPPADDING",  (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return tbl


def _results_table(plans, halal_map, show_qty):
    S = _styles()
    headers = ["Symbol", "Agree", "Entry ₹", "Stop ₹", "T1 ₹", "T2 ₹", "Risk%", "RSI", "ADX"]
    if halal_map:
        headers.append("Sharia")
    if show_qty:
        headers.append("Qty")

    rows = [headers]
    for p in plans:
        h = halal_map.get(p["symbol"], {})
        h_status = h.get("status", "")
        if h_status == "COMPLIANT":
            halal_cell = Paragraph('<font color="#22c55e">☪ Sharia</font>', S["small"])
        elif h_status == "NON_COMPLIANT":
            halal_cell = Paragraph('<font color="#ef4444">✗ Non</font>', S["small"])
        elif h_status == "QUESTIONABLE":
            halal_cell = Paragraph('<font color="#f59e0b">⚠ ?</font>', S["small"])
        else:
            halal_cell = Paragraph("—", S["small"])

        row = [
            Paragraph(f"<b>{p['symbol']}</b>", S["body"]),
            str(p["confluence"]),
            f"{p['entry']:,.2f}",
            Paragraph(f'<font color="#ef4444">{p["stop"]:,.2f}</font>', S["body"]),
            Paragraph(f'<font color="#f59e0b">{p["target1"]:,.2f}</font>', S["body"]),
            Paragraph(f'<font color="#22c55e">{p["target2"]:,.2f}</font>', S["body"]),
            f'{p["risk_pct"]}%',
            str(p["rsi"]),
            str(p["adx"]),
        ]
        if halal_map:
            row.append(halal_cell)
        if show_qty:
            row.append(str(p.get("qty", "—")))
        rows.append(row)

    col_w = [22*mm, 13*mm, 22*mm, 22*mm, 22*mm, 22*mm, 14*mm, 12*mm, 12*mm]
    if halal_map:
        col_w.append(18*mm)
    if show_qty:
        col_w.append(14*mm)

    tbl = Table(rows, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle([
        # header
        ("BACKGROUND",   (0, 0), (-1, 0), C_ACCENT),
        ("TEXTCOLOR",    (0, 0), (-1, 0), C_WHITE),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, 0), 8),
        ("ALIGN",        (0, 0), (-1, 0), "CENTER"),
        # body
        ("FONTNAME",     (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE",     (0, 1), (-1, -1), 8),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [C_WHITE, C_LIGHT]),
        ("GRID",         (0, 0), (-1, -1), 0.4, C_BORDER),
        ("TOPPADDING",   (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 4),
        ("LEFTPADDING",  (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        # right-align numbers
        ("ALIGN",        (1, 1), (-1, -1), "RIGHT"),
        ("ALIGN",        (0, 1), (0, -1), "LEFT"),
    ]))
    return tbl


def _strategy_block(p, S):
    sym = p["symbol"]
    rr = (p["target2"] - p["entry"]) / max(p["entry"] - p["stop"], 0.01)
    lines = [
        Paragraph(f"<b>{sym}</b>  ·  {p['confluence']} strategies  ·  "
                  f"Entry ₹{p['entry']:,.2f}  ·  Stop ₹{p['stop']:,.2f}  ·  "
                  f"R:R 1:{rr:.1f}", S["body"]),
    ]
    for strat, reason in zip(p["strategies"], p["reasons"]):
        lines.append(Paragraph(f"&nbsp;&nbsp;• <b>{strat}</b>: {reason}", S["small"]))
    lines.append(Spacer(1, 3))
    return KeepTogether(lines)


def generate(plans, *, capital=None, halal_map=None, universe_label="All NSE",
             min_confluence=2):
    """Return a BytesIO containing the PDF."""
    halal_map = halal_map or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15*mm, rightMargin=15*mm,
        topMargin=15*mm, bottomMargin=15*mm,
    )
    S = _styles()
    today = datetime.date.today().strftime("%d %b %Y")
    story = []

    # ── Header ──────────────────────────────────────────────────────────────
    story.append(Paragraph("📈 SwingBot — Swing Trade Signal Report", S["h1"]))
    story.append(Paragraph(
        f"Generated: {today}  ·  Universe: {universe_label}  ·  "
        f"Min Confluence: {min_confluence}  ·  "
        f"{len(plans)} signal(s) found",
        S["sub"],
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=C_BORDER, spaceAfter=10))

    # ── Summary ──────────────────────────────────────────────────────────────
    if plans:
        story.append(Paragraph("Summary", S["h2"]))
        story.append(_summary_table(plans, capital, halal_map, universe_label))
        story.append(Spacer(1, 10))

    # ── Results table ─────────────────────────────────────────────────────────
    story.append(Paragraph("BUY Candidates", S["h2"]))
    if not plans:
        story.append(Paragraph(
            "No setups meet the confluence threshold today. "
            "Try lowering Min Confluence or check back tomorrow.", S["body"]))
    else:
        show_qty = capital and any(p.get("qty") for p in plans)
        story.append(_results_table(plans, halal_map, show_qty))
        story.append(Spacer(1, 12))

        # ── Strategy breakdown ────────────────────────────────────────────────
        story.append(Paragraph("Why Each Stock Fired", S["h2"]))
        for p in plans:
            story.append(_strategy_block(p, S))

    # ── Exit rules ─────────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=C_BORDER, spaceBefore=8))
    story.append(Paragraph("Exit / Trade-Management Rules", S["h2"]))
    rules = [
        ("ENTRY", "Buy near the listed entry (today's close). "
                  "Confirm by waiting for next day to trade above entry."),
        ("STOP",  "Hard stop-loss. Exit if price closes below. "
                  "(= lower of 1.5× ATR and recent swing low.)"),
        ("T1",    "Book ~half position at Target 1 (1.5× risk), "
                  "then move stop to entry (risk-free ride)."),
        ("T2",    "Trail the rest to Target 2 (3× risk) OR when price "
                  "closes below 20 EMA / Supertrend flips bearish."),
        ("TIME",  f"Close the trade if neither stop nor target hits within 10 trading days."),
        ("SIZE",  "Risk only 1% of capital per trade. "
                  "Never hold more than 4–5 swing positions at once."),
    ]
    for label, text in rules:
        story.append(Paragraph(f"<b>{label}</b> — {text}", S["body"]))
    story.append(Spacer(1, 8))

    # ── Footer / attribution ────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.4, color=C_BORDER))
    footer_parts = ["These are algorithmic signals, not investment advice. "
                    "Markets carry risk — backtest and paper-trade before risking real capital."]
    if halal_map:
        footer_parts.append("Sharia compliance data provided by Zoya (zoya.finance/api).")
    story.append(Paragraph("  ".join(footer_parts), S["center"]))

    doc.build(story)
    buf.seek(0)
    return buf
