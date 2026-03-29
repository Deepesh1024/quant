"""
ai/opportunity_radar.py
Module 1 — Opportunity Radar.
Runs the neuro-symbolic signal engine across top NSE stocks
and returns ranked daily alerts.
"""
import concurrent.futures
from data.fetcher import NSE_TICKERS, get_fundamentals
from engine.signals import score_stock, get_signal_color
from datetime import datetime


def run_radar(tickers: list[str] = None, max_workers: int = 6) -> list[dict]:
    """
    Score all (or specified) tickers in parallel.
    Returns a sorted list of signal dicts, highest-magnitude signals first.
    """
    tickers = tickers or NSE_TICKERS[:30]   # limit to 30 for speed on demo

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(score_stock, t): t for t in tickers}
        for future in concurrent.futures.as_completed(futures):
            try:
                res = future.result(timeout=30)
                results.append(res)
            except Exception:
                pass

    # Sort: non-neutral first, then by abs(score) desc
    results.sort(key=lambda r: (r["signal"] == "NEUTRAL", -abs(r["score"])))

    # Enrich with color + timestamp
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for r in results:
        r["color"]     = get_signal_color(r["signal"])
        r["timestamp"] = now
        # Reuse name/sector from fundamentals already fetched inside score_stock if present;
        # only fall back to a second get_fundamentals call when truly absent.
        if not r.get("name"):
            try:
                fund = get_fundamentals(r["ticker"])
                r["name"]   = fund.get("name", r["ticker"])
                r["sector"] = fund.get("sector", "")
            except Exception:
                r["name"]   = r["ticker"]
                r["sector"] = ""

    return results


def get_top_signals(n: int = 10) -> list[dict]:
    """Return top N non-neutral signals for the dashboard."""
    all_signals = run_radar()
    return [r for r in all_signals if r["signal"] != "NEUTRAL"][:n]
