"""
engine/technical.py
Computes 15 key technical indicators using pandas-ta.
"""
import pandas as pd
import numpy as np
import pandas_ta as ta
from typing import Optional


def get_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes key technical indicators on OHLCV DataFrame.
    Returns enriched DataFrame with indicator columns.
    """
    df = df.copy()

    # ── Trend ────────────────────────────────────────────────────────────────
    df["EMA20"]  = ta.ema(df["Close"], length=20)
    df["EMA50"]  = ta.ema(df["Close"], length=50)
    df["EMA200"] = ta.ema(df["Close"], length=200)

    # ── Momentum ─────────────────────────────────────────────────────────────
    df["RSI"] = ta.rsi(df["Close"], length=14)

    macd_df = ta.macd(df["Close"], fast=12, slow=26, signal=9)
    if macd_df is not None and not macd_df.empty:
        # pandas_ta macd() column order: [MACD_12_26_9, MACDh_12_26_9, MACDs_12_26_9]
        # i.e. index 0=MACD line, 1=Histogram, 2=Signal — never rearranged
        df["MACD"]        = macd_df.iloc[:, 0]   # MACD line
        df["MACD_hist"]   = macd_df.iloc[:, 1]   # Histogram (was incorrectly swapped)
        df["MACD_signal"] = macd_df.iloc[:, 2]   # Signal line (was incorrectly swapped)

    stoch_df = ta.stoch(df["High"], df["Low"], df["Close"])
    if stoch_df is not None and not stoch_df.empty:
        df["STOCH_K"] = stoch_df.iloc[:, 0]
        df["STOCH_D"] = stoch_df.iloc[:, 1]

    df["CCI"] = ta.cci(df["High"], df["Low"], df["Close"], length=20)
    df["ADX"] = ta.adx(df["High"], df["Low"], df["Close"], length=14).iloc[:, 0]

    # ── Volatility ───────────────────────────────────────────────────────────
    bb_df = ta.bbands(df["Close"], length=20, std=2)
    if bb_df is not None and not bb_df.empty:
        df["BB_upper"] = bb_df.iloc[:, 2]
        df["BB_mid"]   = bb_df.iloc[:, 1]
        df["BB_lower"] = bb_df.iloc[:, 0]
        df["BB_width"] = (df["BB_upper"] - df["BB_lower"]) / df["BB_mid"]

    df["ATR"] = ta.atr(df["High"], df["Low"], df["Close"], length=14)

    # ── Volume ───────────────────────────────────────────────────────────────
    df["OBV"]   = ta.obv(df["Close"], df["Volume"])
    df["VWAP"]  = ta.vwap(df["High"], df["Low"], df["Close"], df["Volume"])

    # ── Support / Resistance ─────────────────────────────────────────────────
    df["support_20"]    = df["Low"].rolling(20).min()
    df["resistance_20"] = df["High"].rolling(20).max()
    df["pivot"] = (df["High"] + df["Low"] + df["Close"]) / 3

    # ── Volume ratio ─────────────────────────────────────────────────────────
    df["vol_avg_20"] = df["Volume"].rolling(20).mean()
    df["vol_ratio"]  = df["Volume"] / df["vol_avg_20"]

    return df


def get_indicator_summary(df: pd.DataFrame) -> dict:
    """
    Returns a human-readable snapshot of the latest indicator values.
    """
    latest = df.iloc[-1]
    prev   = df.iloc[-2] if len(df) > 1 else latest

    def _v(col, dec=2):
        val = latest.get(col)
        return round(float(val), dec) if pd.notna(val) else None

    rsi = _v("RSI")
    macd = _v("MACD")
    signal = _v("MACD_signal")
    close = _v("Close")
    ema50 = _v("EMA50")
    ema200 = _v("EMA200")

    trend = "UPTREND" if (ema50 and ema200 and ema50 > ema200) else "DOWNTREND"
    rsi_zone = "OVERSOLD" if rsi and rsi < 30 else ("OVERBOUGHT" if rsi and rsi > 70 else "NEUTRAL")
    macd_signal = "BULLISH" if (macd and signal and macd > signal) else "BEARISH"

    return {
        "close": close,
        "rsi": rsi,
        "rsi_zone": rsi_zone,
        "macd": macd,
        "macd_signal_val": signal,
        "macd_bias": macd_signal,
        "ema20": _v("EMA20"),
        "ema50": ema50,
        "ema200": ema200,
        "trend": trend,
        "adx": _v("ADX"),
        "atr": _v("ATR"),
        "bb_upper": _v("BB_upper"),
        "bb_lower": _v("BB_lower"),
        "obv": _v("OBV", 0),
        "vol_ratio": _v("vol_ratio"),
        "support": _v("support_20"),
        "resistance": _v("resistance_20"),
    }
