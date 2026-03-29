"""
engine/signals.py
Neuro-symbolic signal engine.
  - Symbolic layer: hard deterministic rules (no hallucination)
  - Neural layer: LLM enriches the rule output with narrative + confidence
"""
import pandas as pd
import numpy as np
from typing import Optional
from data.fetcher import get_ohlcv, get_fundamentals
from data.nse_scraper import get_bulk_deals, get_insider_trades
from engine.technical import get_indicators, get_indicator_summary


# ── Signal Definitions ────────────────────────────────────────────────────────

SIGNAL_WEIGHTS = {
    "STRONG_BUY":   5,
    "BUY":          3,
    "BREAKOUT":     4,
    "ACCUMULATE":   2,
    "NEUTRAL":      0,
    "DISTRIBUTION": -2,
    "RED_FLAG":     -4,
    "SELL":         -3,
    "STRONG_SELL":  -5,
}


def score_stock(ticker: str) -> dict:
    """
    Run the full neuro-symbolic pipeline for a single ticker.
    Returns a structured signal dict.
    """
    try:
        # ── Fetch data ───────────────────────────────────────────────────────
        df_daily = get_ohlcv(ticker, period="1y", interval="1d")
        df       = get_indicators(df_daily)
        ind      = get_indicator_summary(df)
        fund     = get_fundamentals(ticker)
        
        bulk     = [b for b in get_bulk_deals(days_back=14) if b["ticker"] == ticker]
        insiders = [i for i in get_insider_trades(days_back=30) if i["ticker"] == ticker]

        # ── Compute insider flow ─────────────────────────────────────────────
        insider_buy_cr  = sum(i["value_cr"] for i in insiders if i["transaction"] == "BUY")
        insider_sell_cr = sum(i["value_cr"] for i in insiders if i["transaction"] == "SELL")
        bulk_buy_cr     = sum(b["value_cr"] for b in bulk if b["buy_sell"] == "BUY")

        # ── Run symbolic rules ───────────────────────────────────────────────
        fired_signals = []
        reasons       = []
        sources       = []

        rsi    = ind.get("rsi") or 50
        adx    = ind.get("adx") or 20
        close  = ind.get("close") or 0
        ema200 = ind.get("ema200")
        ema50  = ind.get("ema50")
        vol_ratio = ind.get("vol_ratio") or 1.0
        resist = ind.get("resistance")
        macd_b = ind.get("macd_bias")

        above_200dma = bool(ema200 and close > ema200)
        above_50dma  = bool(ema50  and close > ema50)

        # Rule 1 — Strong Accumulation
        if insider_buy_cr > 5 and rsi < 45 and above_200dma:
            fired_signals.append("STRONG_BUY")
            reasons.append(f"Insider buying ₹{insider_buy_cr:.1f}Cr with RSI {rsi:.0f} below 200DMA — classic accumulation")
            sources.append("NSE Insider Trading")

        # Rule 2 — Breakout
        if resist and close > resist * 1.005 and vol_ratio > 1.5:
            fired_signals.append("BREAKOUT")
            reasons.append(f"Volume breakout above ₹{resist:.0f} resistance on {vol_ratio:.1f}x avg volume")
            sources.append("Price/Volume")

        # Rule 3 — Institutional Conviction
        if bulk_buy_cr > 10 and above_200dma and adx > 22:
            fired_signals.append("BUY")
            reasons.append(f"FII/DII bulk purchase ₹{bulk_buy_cr:.1f}Cr; strong trend (ADX {adx:.0f})")
            sources.append("NSE Bulk Deals")

        # Rule 4 — Momentum
        if rsi > 50 and macd_b == "BULLISH" and above_50dma and vol_ratio > 1.2:
            fired_signals.append("BUY")
            reasons.append(f"RSI {rsi:.0f} + MACD bullish + price above 50DMA + volume confirming")
            sources.append("Technical")

        # Rule 5 — Oversold Bounce Potential
        if rsi < 30 and above_200dma:
            fired_signals.append("ACCUMULATE")
            reasons.append(f"Deeply oversold (RSI {rsi:.0f}) but above 200DMA — potential mean reversion")
            sources.append("Technical")

        # Rule 6 — Distribution
        if insider_sell_cr > 10 and rsi > 65:
            fired_signals.append("DISTRIBUTION")
            reasons.append(f"Insider sold ₹{insider_sell_cr:.1f}Cr near RSI {rsi:.0f} overbought levels")
            sources.append("NSE Insider Trading")

        # Rule 7 — Red Flag
        if insider_sell_cr > 15 and rsi > 70 and macd_b == "BEARISH":
            fired_signals.append("RED_FLAG")
            reasons.append(f"Insider dumping + MACD bearish + RSI {rsi:.0f} — high-risk setup")
            sources.append("NSE Insider Trading + Technical")

        # Rule 8 — Weak / No signal
        if not fired_signals:
            fired_signals.append("NEUTRAL")
            reasons.append("No strong signal from symbolic rules — wait for confirmation")
            sources.append("Technical")

        # ── Aggregate score ──────────────────────────────────────────────────
        score = sum(SIGNAL_WEIGHTS.get(s, 0) for s in fired_signals)
        score = max(-10, min(10, score))            # clamp to [-10, +10]

        highest = max(fired_signals, key=lambda s: abs(SIGNAL_WEIGHTS.get(s, 0)))

        pe = fund.get("pe_ratio")
        # sector_pe comparison is handled by financial_model_tool / get_sector_pe()

        return {
            "ticker": ticker,
            "signal": highest,
            "score": score,
            "signals_fired": fired_signals,
            "reasons": reasons,
            "sources": list(set(sources)),
            "indicators": ind,
            "insider_buy_cr": insider_buy_cr,
            "insider_sell_cr": insider_sell_cr,
            "bulk_buy_cr": bulk_buy_cr,
            "pe_ratio": pe,
            "current_price": close,
            "above_200dma": above_200dma,
        }

    except Exception as e:
        return {
            "ticker": ticker,
            "signal": "NEUTRAL",
            "score": 0,
            "signals_fired": ["NEUTRAL"],
            "reasons": [f"Analysis failed: {e}"],
            "sources": [],
            "error": str(e),
        }


def get_signal_color(signal: str) -> str:
    """Return hex color for signal badge."""
    colors = {
        "STRONG_BUY": "#00ff87",
        "BUY": "#00d4ff",
        "BREAKOUT": "#f59e0b",
        "ACCUMULATE": "#34d399",
        "NEUTRAL": "#94a3b8",
        "DISTRIBUTION": "#f97316",
        "RED_FLAG": "#ef4444",
        "SELL": "#f87171",
        "STRONG_SELL": "#dc2626",
    }
    return colors.get(signal, "#94a3b8")
