"""
data/nse_scraper.py
Scrapes bulk/block deals, insider trades, and corporate actions
from NSE India public endpoints (no auth required, session-based).
"""
import requests
import pandas as pd
from datetime import date, timedelta
from data.cache import disk_cache

NSE_BASE = "https://www.nseindia.com"
NSE_API  = "https://www.nseindia.com/api"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


def _get_session() -> requests.Session:
    """Create a session with NSE cookies."""
    s = requests.Session()
    s.headers.update(_HEADERS)
    try:
        s.get(NSE_BASE, timeout=10)
        s.get(f"{NSE_BASE}/market-data/bulk-block-deals", timeout=10)
    except Exception:
        pass
    return s


@disk_cache(ttl_minutes=60)
def get_bulk_deals(days_back: int = 7) -> list[dict]:
    """Fetch bulk deals from NSE for the past N days."""
    try:
        session = _get_session()
        today = date.today()
        from_date = today - timedelta(days=days_back)
        url = (
            f"{NSE_API}/bulk-deals?"
            f"from_date={from_date.strftime('%d-%m-%Y')}"
            f"&to_date={today.strftime('%d-%m-%Y')}"
        )
        r = session.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        records = data.get("data", [])
        result = []
        for rec in records:
            result.append({
                "date": rec.get("BD_DT_DATE", ""),
                "ticker": str(rec.get("BD_SYMBOL", "")) + ".NS",
                "client": rec.get("BD_CLIENT_NAME", ""),
                "buy_sell": rec.get("BD_BUY_SELL", ""),
                "quantity": _to_float(rec.get("BD_QTY_TRD", 0)),
                "price": _to_float(rec.get("BD_TP_WATP", 0)),
                "value_cr": round(_to_float(rec.get("BD_QTY_TRD", 0)) *
                                  _to_float(rec.get("BD_TP_WATP", 0)) / 1e7, 2),
            })
        return result
    except Exception as e:
        return _fallback_bulk_deals()


@disk_cache(ttl_minutes=60)
def get_insider_trades(days_back: int = 30) -> list[dict]:
    """Fetch insider trading disclosures from NSE."""
    try:
        session = _get_session()
        today = date.today()
        from_date = today - timedelta(days=days_back)
        url = (
            f"{NSE_API}/insider-trading-transactions?"
            f"from_date={from_date.strftime('%d-%m-%Y')}"
            f"&to_date={today.strftime('%d-%m-%Y')}"
        )
        r = session.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        records = data.get("data", [])
        result = []
        for rec in records:
            sale_qty = _to_float(rec.get("noOfShareSale", 0))
            buy_qty  = _to_float(rec.get("noOfShareBuy", 0))
            qty      = sale_qty if sale_qty > 0 else buy_qty
            price    = _to_float(rec.get("acqDispSharesPerShare", 0))
            result.append({
                "date": rec.get("intimDt", ""),
                "ticker": str(rec.get("symbol", "")) + ".NS",
                "name": rec.get("name", ""),
                "designation": rec.get("category", ""),
                "transaction": "SELL" if sale_qty > 0 else "BUY",   # fix: quantity check not truthiness
                "quantity": qty,
                "price": price,
                "value_cr": round(qty * price / 1e7, 2),
            })
        return result
    except Exception:
        return []


@disk_cache(ttl_minutes=120)
def get_corporate_actions(ticker: str) -> list[dict]:
    """Fetch dividends, splits, bonus for a ticker."""
    try:
        session = _get_session()
        symbol = ticker.replace(".NS", "")
        url = f"{NSE_API}/corporates-corporateactions?index=equities&symbol={symbol}"
        r = session.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else data.get("data", [])
    except Exception:
        return []


@disk_cache(ttl_minutes=30)
def get_announcements(ticker: str, limit: int = 10) -> list[dict]:
    """Fetch recent corporate announcements for a ticker."""
    try:
        session = _get_session()
        symbol = ticker.replace(".NS", "")
        url = f"{NSE_API}/corporates-announcements?index=equities&symbol={symbol}&issuer=&from_date=&to_date="
        r = session.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        records = data if isinstance(data, list) else data.get("data", [])
        result = []
        for rec in records[:limit]:
            result.append({
                "date": rec.get("excDt", rec.get("bcastDt", "")),
                "subject": rec.get("subject", rec.get("descr", "")),
                "desc": rec.get("attchmnt", ""),
            })
        return result
    except Exception:
        return []


def _to_float(val) -> float:
    try:
        return float(str(val).replace(",", ""))
    except Exception:
        return 0.0


def _fallback_bulk_deals() -> list[dict]:
    """Return illustrative fallback data when NSE API is unreachable."""
    return [
        {
            "date": str(date.today()),
            "ticker": "RELIANCE.NS",
            "client": "DEMO — NSE API unreachable (try VPN or retry)",
            "buy_sell": "BUY",
            "quantity": 500000,
            "price": 2850.0,
            "value_cr": 142.5,
        }
    ]
