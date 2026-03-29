"""
engine/pattern_detector.py
Detects chart patterns and back-tests their historical win rate.
"""
import pandas as pd
import numpy as np
from typing import Optional
from data.fetcher import get_ohlcv
from engine.technical import get_indicators


# ── Pattern Detection ─────────────────────────────────────────────────────────

def detect_patterns(df: pd.DataFrame) -> list[dict]:
    """
    Run all pattern detectors on the DataFrame.
    Returns a list of detected pattern dicts with name, description, signal.
    """
    df = df.copy()
    results = []

    for fn in [
        _golden_cross, _death_cross, _breakout, _breakdown,
        _rsi_bullish_divergence, _rsi_overbought, _rsi_oversold,
        _macd_bullish_cross, _macd_bearish_cross,
        _hammer, _doji, _bullish_engulfing, _bearish_engulfing,
        _bollinger_squeeze, _volume_climax,
    ]:
        try:
            result = fn(df)
            if result:
                results.append(result)
        except Exception:
            continue

    return results


def _golden_cross(df):
    ema20 = df["Close"].ewm(span=20).mean()
    ema50 = df["Close"].ewm(span=50).mean()
    if len(df) < 52:
        return None
    if ema20.iloc[-1] > ema50.iloc[-1] and ema20.iloc[-3] < ema50.iloc[-3]:
        return {
            "pattern": "Golden Cross",
            "signal": "BULLISH",
            "description": "EMA20 just crossed above EMA50 — trend reversal to upside",
            "strength": "STRONG",
        }


def _death_cross(df):
    ema20 = df["Close"].ewm(span=20).mean()
    ema50 = df["Close"].ewm(span=50).mean()
    if len(df) < 52:
        return None
    if ema20.iloc[-1] < ema50.iloc[-1] and ema20.iloc[-3] > ema50.iloc[-3]:
        return {
            "pattern": "Death Cross",
            "signal": "BEARISH",
            "description": "EMA20 just crossed below EMA50 — sustained downtrend likely",
            "strength": "STRONG",
        }


def _breakout(df):
    if len(df) < 22:
        return None
    resistance = df["High"].iloc[-21:-1].max()
    last_close = df["Close"].iloc[-1]
    avg_vol    = df["Volume"].iloc[-20:].mean()
    last_vol   = df["Volume"].iloc[-1]
    if last_close > resistance * 1.005 and last_vol > avg_vol * 1.5:
        return {
            "pattern": "Volume Breakout",
            "signal": "BULLISH",
            "description": f"Close broke 20-day resistance ₹{resistance:.0f} on {last_vol/avg_vol:.1f}x avg volume",
            "strength": "STRONG",
        }


def _breakdown(df):
    if len(df) < 22:
        return None
    support    = df["Low"].iloc[-21:-1].min()
    last_close = df["Close"].iloc[-1]
    avg_vol    = df["Volume"].iloc[-20:].mean()
    last_vol   = df["Volume"].iloc[-1]
    if last_close < support * 0.995 and last_vol > avg_vol * 1.3:
        return {
            "pattern": "Support Breakdown",
            "signal": "BEARISH",
            "description": f"Close broke 20-day support ₹{support:.0f} with high volume — bearish",
            "strength": "STRONG",
        }


def _rsi_bullish_divergence(df):
    """Detect bullish RSI divergence: price lower-low while RSI makes higher-low."""
    if len(df) < 30:
        return None
    # Use the pre-computed RSI column instead of a custom (incorrect) formula
    if "RSI" not in df.columns or df["RSI"].isna().all():
        return None
    rsi = df["RSI"]
    recent_window  = df.iloc[-15:-1]
    previous_window = df.iloc[-30:-15]
    if recent_window.empty or previous_window.empty:
        return None
    price_low_idx = recent_window["Close"].idxmin()
    prev_low_idx  = previous_window["Close"].idxmin()
    if df["Close"].loc[price_low_idx] < df["Close"].loc[prev_low_idx]:
        if rsi.loc[price_low_idx] > rsi.loc[prev_low_idx]:
            return {
                "pattern": "RSI Bullish Divergence",
                "signal": "BULLISH",
                "description": "Price making lower lows while RSI making higher lows — hidden accumulation",
                "strength": "MODERATE",
            }


def _rsi_overbought(df):
    if "RSI" not in df.columns:
        return None
    rsi = df["RSI"].iloc[-1]
    if pd.notna(rsi) and rsi > 75:
        return {
            "pattern": "RSI Overbought",
            "signal": "BEARISH",
            "description": f"RSI at {rsi:.1f} — extreme overbought territory, pullback likely",
            "strength": "MODERATE",
        }


def _rsi_oversold(df):
    if "RSI" not in df.columns:
        return None
    rsi = df["RSI"].iloc[-1]
    if pd.notna(rsi) and rsi < 28:
        return {
            "pattern": "RSI Oversold",
            "signal": "BULLISH",
            "description": f"RSI at {rsi:.1f} — deeply oversold, bounce or reversal potential",
            "strength": "MODERATE",
        }


def _macd_bullish_cross(df):
    if "MACD" not in df.columns or "MACD_signal" not in df.columns:
        return None
    if len(df) < 4:
        return None
    m, s = df["MACD"], df["MACD_signal"]
    if m.iloc[-1] > s.iloc[-1] and m.iloc[-3] < s.iloc[-3]:
        return {
            "pattern": "MACD Bullish Cross",
            "signal": "BULLISH",
            "description": "MACD line crossed above signal — momentum turning positive",
            "strength": "MODERATE",
        }


def _macd_bearish_cross(df):
    if "MACD" not in df.columns or "MACD_signal" not in df.columns:
        return None
    if len(df) < 4:
        return None
    m, s = df["MACD"], df["MACD_signal"]
    if m.iloc[-1] < s.iloc[-1] and m.iloc[-3] > s.iloc[-3]:
        return {
            "pattern": "MACD Bearish Cross",
            "signal": "BEARISH",
            "description": "MACD line crossed below signal — momentum turning negative",
            "strength": "MODERATE",
        }


def _hammer(df):
    if len(df) < 2:
        return None
    row = df.iloc[-1]
    body   = abs(row["Close"] - row["Open"])
    candle = row["High"] - row["Low"]
    lower_shadow = min(row["Close"], row["Open"]) - row["Low"]
    if candle == 0:
        return None
    if lower_shadow >= 2 * body and body / candle < 0.3 and row["Close"] > row["Open"]:
        return {
            "pattern": "Hammer",
            "signal": "BULLISH",
            "description": "Hammer candle at potential support — buyers defended the low strongly",
            "strength": "MODERATE",
        }


def _doji(df):
    if len(df) < 2:
        return None
    row = df.iloc[-1]
    body   = abs(row["Close"] - row["Open"])
    candle = row["High"] - row["Low"]
    if candle > 0 and body / candle < 0.08:
        return {
            "pattern": "Doji",
            "signal": "NEUTRAL",
            "description": "Doji candle — indecision in market, watch for next candle direction",
            "strength": "WEAK",
        }


def _bullish_engulfing(df):
    if len(df) < 3:
        return None
    prev = df.iloc[-2]
    curr = df.iloc[-1]
    if (prev["Close"] < prev["Open"] and   # prev bearish
            curr["Close"] > curr["Open"] and   # curr bullish
            curr["Open"] < prev["Close"] and
            curr["Close"] > prev["Open"]):
        return {
            "pattern": "Bullish Engulfing",
            "signal": "BULLISH",
            "description": "Today's bull candle fully engulfs yesterday's bear candle — reversal signal",
            "strength": "STRONG",
        }


def _bearish_engulfing(df):
    if len(df) < 3:
        return None
    prev = df.iloc[-2]
    curr = df.iloc[-1]
    if (prev["Close"] > prev["Open"] and
            curr["Close"] < curr["Open"] and
            curr["Open"] > prev["Close"] and
            curr["Close"] < prev["Open"]):
        return {
            "pattern": "Bearish Engulfing",
            "signal": "BEARISH",
            "description": "Today's bear candle fully engulfs yesterday's bull candle — distribution signal",
            "strength": "STRONG",
        }


def _bollinger_squeeze(df):
    if "BB_width" not in df.columns:
        return None
    bw = df["BB_width"].dropna()
    if len(bw) < 20:
        return None
    current_width = bw.iloc[-1]
    avg_width     = bw.rolling(20).mean().iloc[-1]
    if pd.notna(current_width) and pd.notna(avg_width) and current_width < avg_width * 0.6:
        return {
            "pattern": "Bollinger Squeeze",
            "signal": "NEUTRAL",
            "description": "Volatility compressed below 20-day average — explosive move imminent (direction unclear)",
            "strength": "MODERATE",
        }


def _volume_climax(df):
    if len(df) < 20:
        return None
    avg_vol  = df["Volume"].iloc[-20:].mean()
    last_vol = df["Volume"].iloc[-1]
    ret      = (df["Close"].iloc[-1] - df["Close"].iloc[-2]) / df["Close"].iloc[-2]
    if last_vol > avg_vol * 3 and abs(ret) > 0.02:
        direction = "bullish" if ret > 0 else "bearish"
        return {
            "pattern": "Volume Climax",
            "signal": "BULLISH" if ret > 0 else "BEARISH",
            "description": f"{last_vol/avg_vol:.1f}x avg volume on {abs(ret)*100:.1f}% move — {direction} climax",
            "strength": "STRONG",
        }


# ── Back-test ─────────────────────────────────────────────────────────────────

def backtest_pattern(ticker: str, pattern_name: str, forward_days: int = 5) -> dict:
    """
    Scan 2 years of history, find every occurrence of a pattern,
    and compute win rate + avg forward return.
    """
    try:
        df = get_ohlcv(ticker, period="2y", interval="1d")
        df = get_indicators(df)
    except Exception as e:
        return {"error": str(e), "win_rate": None, "avg_return": None, "occurrences": 0}

    detector_map = {
        "Volume Breakout": _breakout,
        "Golden Cross": _golden_cross,
        "Death Cross": _death_cross,
        "RSI Oversold": _rsi_oversold,
        "RSI Overbought": _rsi_overbought,
        "MACD Bullish Cross": _macd_bullish_cross,
        "MACD Bearish Cross": _macd_bearish_cross,
        "Bullish Engulfing": _bullish_engulfing,
        "Bearish Engulfing": _bearish_engulfing,
        "Hammer": _hammer,
    }
    detector = detector_map.get(pattern_name)
    if not detector:
        return {"error": "Pattern not back-testable", "win_rate": None, "avg_return": None, "occurrences": 0}

    wins, losses, returns = 0, 0, []
    for i in range(30, len(df) - forward_days):
        window = df.iloc[:i]
        try:
            hit = detector(window)
        except Exception:
            continue
        if hit is None:
            continue
        entry_price = df["Close"].iloc[i]
        exit_price  = df["Close"].iloc[i + forward_days]
        fwd_return  = (exit_price - entry_price) / entry_price
        signal = hit.get("signal", "BULLISH")
        if signal == "BULLISH":
            if fwd_return > 0:
                wins += 1
            else:
                losses += 1
        else:
            if fwd_return < 0:
                wins += 1
            else:
                losses += 1
        returns.append(fwd_return)

    total = wins + losses
    if total == 0:
        return {"win_rate": None, "avg_return": None, "occurrences": 0}

    return {
        "win_rate": round(wins / total * 100, 1),
        "avg_return": round(float(np.mean(returns)) * 100, 2),
        "occurrences": total,
        "forward_days": forward_days,
    }
