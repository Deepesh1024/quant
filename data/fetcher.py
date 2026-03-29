"""
data/fetcher.py
yfinance wrapper for OHLCV, fundamentals, and NSE ticker list.
Includes session cookie fix for Yahoo Finance rate-limiting + synthetic fallback.
"""
import time
import warnings
import requests as req
import yfinance as yf
import pandas as pd
import numpy as np
from typing import Optional
from data.cache import disk_cache

# ── Nifty-50 tickers (NSE suffix) ──────────────────────────────────────────
NSE_TICKERS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "KOTAKBANK.NS", "BAJFINANCE.NS", "SBIN.NS", "BHARTIARTL.NS",
    "ASIANPAINT.NS", "AXISBANK.NS", "LT.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "ULTRACEMCO.NS", "WIPRO.NS", "NTPC.NS", "POWERGRID.NS",
    "ONGC.NS", "ADANIENT.NS", "ADANIPORTS.NS", "TATAMOTORS.NS", "TATASTEEL.NS",
    "BAJAJFINSV.NS", "HCLTECH.NS", "NESTLEIND.NS", "TECHM.NS", "GRASIM.NS",
    "DIVISLAB.NS", "DRREDDY.NS", "CIPLA.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
    "BPCL.NS", "IOC.NS", "COALINDIA.NS", "JSWSTEEL.NS", "ITC.NS",
    "M&M.NS", "APOLLOHOSP.NS", "BRITANNIA.NS", "HINDALCO.NS", "VEDL.NS",
    "INDUSINDBK.NS", "UPL.NS", "SBILIFE.NS", "HDFCLIFE.NS", "BAJAJ-AUTO.NS",
]

# Approximate base prices for synthetic fallback (₹)
_BASE_PRICES = {
    "RELIANCE.NS": 2850, "TCS.NS": 3900, "HDFCBANK.NS": 1700, "INFY.NS": 1750,
    "ICICIBANK.NS": 1250, "HINDUNILVR.NS": 2400, "KOTAKBANK.NS": 1900,
    "BAJFINANCE.NS": 7200, "SBIN.NS": 800, "BHARTIARTL.NS": 1600,
    "ASIANPAINT.NS": 2600, "AXISBANK.NS": 1150, "LT.NS": 3500, "MARUTI.NS": 11000,
    "SUNPHARMA.NS": 1700, "TITAN.NS": 3300, "ULTRACEMCO.NS": 11500,
    "WIPRO.NS": 480, "NTPC.NS": 360, "POWERGRID.NS": 310,
    "ONGC.NS": 270, "ADANIENT.NS": 2400, "ADANIPORTS.NS": 1200,
    "TATAMOTORS.NS": 950, "TATASTEEL.NS": 150, "HCLTECH.NS": 1600,
    "ITC.NS": 450, "M&M.NS": 2900, "DRREDDY.NS": 1200, "CIPLA.NS": 1500,
}

TICKER_LABELS = {t: t.replace(".NS", "") for t in NSE_TICKERS}


def get_top_nse_stocks() -> list[dict]:
    """Return list of {ticker, name} dicts."""
    return [{"ticker": t, "name": TICKER_LABELS[t]} for t in NSE_TICKERS]


def _make_session() -> req.Session:
    """Return a requests Session that mimics a browser (helps with Yahoo cookie auth)."""
    s = req.Session()
    s.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    })
    try:
        # Warm up the session to obtain Yahoo crumb/cookies
        s.get("https://finance.yahoo.com", timeout=6)
    except Exception:
        pass
    return s


def _synthetic_ohlcv(ticker: str, period: str = "3mo") -> pd.DataFrame:
    """
    Generate realistic-looking synthetic OHLCV data for demo purposes.
    Used when Yahoo Finance is rate-limiting.
    """
    period_days = {"1d": 1, "5d": 5, "1mo": 22, "3mo": 65,
                   "6mo": 130, "1y": 252, "2y": 504}
    n = period_days.get(period, 65)
    base = _BASE_PRICES.get(ticker, 1000)
    rng  = np.random.default_rng(seed=abs(hash(ticker)) % (2**31))

    returns = rng.normal(0.0003, 0.015, n)
    closes  = base * np.cumprod(1 + returns)
    opens   = closes * rng.uniform(0.99, 1.01, n)
    highs   = np.maximum(opens, closes) * rng.uniform(1.001, 1.02, n)
    lows    = np.minimum(opens, closes) * rng.uniform(0.98, 0.999, n)
    volumes = rng.integers(500_000, 5_000_000, n).astype(float)

    dates = pd.bdate_range(end=pd.Timestamp.today(), periods=n)
    df = pd.DataFrame({
        "Open": opens, "High": highs, "Low": lows,
        "Close": closes, "Volume": volumes,
    }, index=dates)
    df.index = pd.to_datetime(df.index)
    df.attrs["synthetic"] = True
    return df


@disk_cache(ttl_minutes=30)
def get_ohlcv(ticker: str, period: str = "3mo", interval: str = "1d") -> pd.DataFrame:
    """
    Fetch OHLCV via yfinance Ticker.history() with browser session + 3 retries.
    Falls back to synthetic data if Yahoo Finance is rate-limited.
    """
    session = _make_session()
    t = yf.Ticker(ticker, session=session)
    for attempt in range(3):
        try:
            df = t.history(period=period, interval=interval, auto_adjust=True)
            if df is not None and not df.empty:
                df = df.dropna()
                df.index = pd.to_datetime(df.index)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                df = df[[c for c in df.columns
                          if c in {"Open", "High", "Low", "Close", "Volume"}]]
                return df
        except Exception:
            pass
        time.sleep(2 ** attempt)

    # Fallback to synthetic demo data
    warnings.warn(
        f"[XtractAI] Yahoo Finance rate-limited for {ticker}. "
        "Using synthetic demo data — real data will load when limit resets.",
        RuntimeWarning,
        stacklevel=2,
    )
    return _synthetic_ohlcv(ticker, period)


@disk_cache(ttl_minutes=60)
def get_fundamentals(ticker: str) -> dict:
    """Return key fundamental metrics for a ticker."""
    try:
        session = _make_session()
        info = yf.Ticker(ticker, session=session).info
        return {
            "ticker": ticker,
            "name": info.get("longName", ticker),
            "sector": info.get("sector", "N/A"),
            "industry": info.get("industry", "N/A"),
            "market_cap": info.get("marketCap"),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "pb_ratio": info.get("priceToBook"),
            "eps": info.get("trailingEps"),
            "roe": info.get("returnOnEquity"),
            "revenue": info.get("totalRevenue"),
            "profit_margin": info.get("profitMargins"),
            "debt_to_equity": info.get("debtToEquity"),
            "dividend_yield": info.get("dividendYield"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "average_volume": info.get("averageVolume"),
            "beta": info.get("beta"),
        }
    except Exception as e:
        base = _BASE_PRICES.get(ticker, 1000)
        return {
            "ticker": ticker,
            "name": ticker.replace(".NS", ""),
            "sector": "N/A",
            "industry": "N/A",
            "current_price": base,
            "pe_ratio": 22.0,
            "pb_ratio": 3.0,
            "eps": base / 22,
            "error": str(e),
        }


@disk_cache(ttl_minutes=30)
def get_current_price(ticker: str) -> Optional[float]:
    """Return the latest closing price."""
    try:
        df = get_ohlcv(ticker, period="5d", interval="1d")
        return float(df["Close"].iloc[-1])
    except Exception:
        return _BASE_PRICES.get(ticker)


def get_sector_pe(sector: str) -> float:
    """Return approximate sector P/E — hard-coded benchmarks for Indian market."""
    benchmarks = {
        "Technology": 28.0, "Financial Services": 18.0,
        "Consumer Defensive": 45.0, "Basic Materials": 12.0,
        "Energy": 10.0, "Healthcare": 35.0, "Consumer Cyclical": 30.0,
        "Industrials": 22.0, "Utilities": 15.0,
        "Communication Services": 20.0, "Real Estate": 25.0,
    }
    return benchmarks.get(sector, 22.0)
