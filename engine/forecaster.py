"""
engine/forecaster.py
Multi-variate technical forecasting using statsmodels VAR.
Forecasts price, RSI, volume trends 5 days ahead with plain-English explanation.
"""
import warnings
import numpy as np
import pandas as pd
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller
from typing import Optional


warnings.filterwarnings("ignore")


def var_forecast(df: pd.DataFrame, steps: int = 5) -> dict:
    """
    Run Vector AutoRegression on [Close, RSI_proxy, Volume, OBV_proxy].
    Returns:
        forecasted_prices: list of [date_str, predicted_price, lower, upper]
        pct_change: expected % move
        explanation: plain-English 'what changed & why'
    """
    df = df.copy().dropna()

    # ── Build feature matrix ─────────────────────────────────────────────────
    features = pd.DataFrame(index=df.index)
    features["close"]   = df["Close"]
    features["rsi"]     = _compute_rsi(df["Close"], 14)
    features["vol_ma"]  = df["Volume"].rolling(5).mean()
    features["obv"]     = (df["Volume"] * np.sign(df["Close"].diff())).cumsum()

    features = features.dropna()
    if len(features) < 30:
        return {"error": "Not enough data for VAR (need 30+ rows)"}

    # ── Stationarity: difference the non-stationary series ───────────────────
    raw = features.copy()
    diff_series = {}
    stationary_df = pd.DataFrame(index=features.index)

    for col in features.columns:
        series = features[col]
        p_value = _adf_p(series)
        if p_value < 0.05:          # already stationary
            stationary_df[col] = series
            diff_series[col] = False
        else:                        # difference it
            stationary_df[col] = series.diff()
            diff_series[col] = True

    stationary_df = stationary_df.dropna()

    # ── Fit VAR ──────────────────────────────────────────────────────────────
    try:
        maxlags = min(5, len(stationary_df) // 10)
        model   = VAR(stationary_df)
        result  = model.fit(maxlags=maxlags, ic="aic")
        lag_order = result.k_ar
    except Exception as e:
        return {"error": f"VAR fitting failed: {e}"}

    # ── Forecast ─────────────────────────────────────────────────────────────
    last_obs = stationary_df.values[-lag_order:]
    try:
        fc_mean, fc_lower, fc_upper = result.forecast_interval(
            last_obs, steps=steps, alpha=0.2
        )
    except Exception:
        fc_mean = result.forecast(last_obs, steps=steps)
        fc_lower = fc_mean * 0.98
        fc_upper = fc_mean * 1.02

    # ── Un-difference price column ────────────────────────────────────────────
    last_price = float(raw["close"].iloc[-1])
    close_idx  = list(stationary_df.columns).index("close")

    if diff_series["close"]:
        pred_prices = [last_price]
        lo_prices   = [last_price]
        hi_prices   = [last_price]
        for i in range(steps):
            pred_prices.append(pred_prices[-1] + fc_mean[i, close_idx])
            lo_prices.append(lo_prices[-1]   + fc_lower[i, close_idx])
            hi_prices.append(hi_prices[-1]   + fc_upper[i, close_idx])
        pred_prices = pred_prices[1:]
        lo_prices   = lo_prices[1:]
        hi_prices   = hi_prices[1:]
    else:
        pred_prices = fc_mean[:, close_idx].tolist()
        lo_prices   = fc_lower[:, close_idx].tolist()
        hi_prices   = fc_upper[:, close_idx].tolist()

    # ── Build date labels ─────────────────────────────────────────────────────
    last_date = df.index[-1]
    dates = pd.bdate_range(start=last_date, periods=steps + 1, freq="B")[1:]
    dates_str = [d.strftime("%Y-%m-%d") for d in dates]

    forecast_rows = [
        {
            "date": dates_str[i],
            "price": round(float(pred_prices[i]), 2),
            "lower": round(float(lo_prices[i]), 2),
            "upper": round(float(hi_prices[i]), 2),
        }
        for i in range(steps)
    ]

    pct_change = round((pred_prices[-1] - last_price) / last_price * 100, 2)

    # ── Plain-English explanation ─────────────────────────────────────────────
    explanation = _explain(df, pct_change, diff_series, fc_mean, stationary_df)

    return {
        "current_price": round(last_price, 2),
        "forecast": forecast_rows,
        "pct_change_5d": pct_change,
        "explanation": explanation,
        "var_lag": int(result.k_ar),
    }


def _compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain  = delta.clip(lower=0).rolling(period).mean()
    loss  = (-delta.clip(upper=0)).rolling(period).mean()
    rs    = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _adf_p(series: pd.Series) -> float:
    try:
        return adfuller(series.dropna())[1]
    except Exception:
        return 1.0


def _explain(df, pct_change, diff_series, fc_mean, stationary_df) -> str:
    """Generate a concise 'what changed and why' narrative."""
    direction = "upward" if pct_change > 0 else "downward"
    magnitude = abs(pct_change)

    # RSI trend
    rsi_recent = _compute_rsi(df["Close"], 14)
    rsi_now    = float(rsi_recent.iloc[-1]) if not rsi_recent.empty else 50
    rsi_5ago   = float(rsi_recent.iloc[-6]) if len(rsi_recent) > 5 else rsi_now
    rsi_delta  = rsi_now - rsi_5ago

    # Volume spike
    vol_ratio = float(df["Volume"].iloc[-1] / df["Volume"].iloc[-20:].mean())

    # Price vs EMA50
    ema50 = df["Close"].ewm(span=50).mean().iloc[-1]
    price_vs_ema = "above" if df["Close"].iloc[-1] > ema50 else "below"

    reasons = []
    if abs(rsi_delta) > 5:
        reasons.append(
            f"RSI {'rising' if rsi_delta > 0 else 'falling'} "
            f"({rsi_5ago:.0f} → {rsi_now:.0f}) signals {'buying' if rsi_delta > 0 else 'selling'} momentum"
        )
    if vol_ratio > 1.5:
        reasons.append(f"Volume is {vol_ratio:.1f}x the 20-day average — confirming the move")
    reasons.append(f"Price trading {price_vs_ema} EMA50 ({ema50:.0f})")

    reason_str = "; ".join(reasons) if reasons else "mixed signals from indicators"
    confidence = "high" if magnitude > 3 else "moderate" if magnitude > 1.5 else "low"

    return (
        f"VAR model forecasts a {direction} move of ~{magnitude:.1f}% over 5 trading days "
        f"({confidence} confidence). Key drivers: {reason_str}."
    )
