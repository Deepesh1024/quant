"""
ai/tools.py
Four LangChain tools the ReAct agent can call.
"""
import json
from langchain.tools import tool
from data.fetcher import get_ohlcv, get_fundamentals, get_sector_pe
from data.nse_scraper import get_bulk_deals, get_insider_trades, get_announcements
from engine.technical import get_indicators, get_indicator_summary
from engine.pattern_detector import detect_patterns, backtest_pattern
from engine.forecaster import var_forecast
from engine.signals import score_stock


@tool
def technical_analysis_tool(ticker: str) -> str:
    """
    Runs full technical analysis on a NSE stock ticker (e.g. 'RELIANCE.NS').
    Returns current indicators, detected chart patterns, and their back-tested win rates.
    Use this when the user asks about chart outlook, technicals, patterns, or buy/sell signals.
    """
    try:
        df = get_ohlcv(ticker, period="6mo", interval="1d")
        df = get_indicators(df)
        ind = get_indicator_summary(df)
        patterns = detect_patterns(df)

        # Back-test top 3 patterns
        for p in patterns[:3]:
            bt = backtest_pattern(ticker, p["pattern"])
            p["backtest"] = bt

        return json.dumps({
            "source": "NSE/yfinance Technical Data",
            "ticker": ticker,
            "indicators": ind,
            "patterns": patterns,
        }, default=str)
    except Exception as e:
        return json.dumps({"error": str(e), "ticker": ticker})


@tool
def change_detector_tool(ticker: str) -> str:
    """
    Compares today's price/volume/indicator snapshot against 5-day and 20-day averages.
    Also fetches recent bulk deals, insider trades, and announcements for the ticker.
    Use this to answer 'what changed?' or 'what's driving the move?'
    """
    try:
        df = get_ohlcv(ticker, period="3mo", interval="1d")
        df = get_indicators(df)

        latest = df.iloc[-1]
        avg5   = df.iloc[-6:-1]
        avg20  = df.iloc[-21:-1]

        close     = float(latest["Close"])
        close_5   = float(avg5["Close"].mean())
        vol_today = float(latest["Volume"])
        vol_20    = float(avg20["Volume"].mean())
        rsi_now   = float(latest.get("RSI", 50)) if "RSI" in df.columns else 50
        rsi_5ago  = float(avg5["RSI"].mean()) if "RSI" in df.columns else 50

        bulk     = [b for b in get_bulk_deals(days_back=7) if b["ticker"] == ticker]
        insiders = [i for i in get_insider_trades(days_back=14) if i["ticker"] == ticker]
        anns     = get_announcements(ticker, limit=5)

        return json.dumps({
            "source": "NSE Corporate Data + Price History",
            "ticker": ticker,
            "price_vs_5d_avg_pct": round((close - close_5) / close_5 * 100, 2),
            "volume_vs_20d_avg": round(vol_today / vol_20, 2),
            "rsi_now": round(rsi_now, 1),
            "rsi_5d_ago": round(rsi_5ago, 1),
            "bulk_deals_7d": bulk[:5],
            "insider_trades_14d": insiders[:5],
            "announcements": anns[:5],
        }, default=str)
    except Exception as e:
        return json.dumps({"error": str(e), "ticker": ticker})


@tool
def financial_model_tool(ticker: str) -> str:
    """
    Computes fundamental valuation metrics: P/E vs sector, P/B, PEG ratio,
    simple DCF-derived intrinsic value estimate, and margin of safety.
    Use this when the user asks about valuation, whether a stock is cheap/expensive.
    """
    try:
        fund = get_fundamentals(ticker)
        pe   = fund.get("pe_ratio")
        eps  = fund.get("eps")
        roe  = fund.get("roe") or 0
        pb   = fund.get("pb_ratio")
        div_yield = fund.get("dividend_yield") or 0
        price = fund.get("current_price")

        sector    = fund.get("sector", "N/A")
        sector_pe = get_sector_pe(sector)

        # Simple DCF: sustainable growth for 5y, 5% terminal, 12% discount
        # Note: EPS used as FCF proxy — simplification, works best for asset-light sectors.
        intrinsic = None
        if eps and eps > 0:
            g   = min(roe * 0.6, 0.20) if roe > 0 else 0.10  # sustainable growth = ROE × retention
            fcf = eps  # proxy free cash flow
            pv  = sum(fcf * (1 + g) ** t / (1.12 ** t) for t in range(1, 6))
            # Terminal value: use PROJECTED EPS at year 5, not base EPS
            eps_y5 = fcf * (1 + g) ** 5
            tv     = eps_y5 * (1 + 0.05) / (0.12 - 0.05)   # Gordon Growth on grown EPS
            intrinsic = round(pv + tv / 1.12 ** 5, 2)

        margin_of_safety = None
        if intrinsic and price:
            margin_of_safety = round((intrinsic - price) / intrinsic * 100, 1)

        verdict = "FAIRLY VALUED"
        if pe and pe < sector_pe * 0.85:
            verdict = "UNDERVALUED vs sector"
        elif pe and pe > sector_pe * 1.2:
            verdict = "OVERVALUED vs sector"
        if margin_of_safety and margin_of_safety > 20:
            verdict = "UNDERVALUED (DCF margin of safety)"
        elif margin_of_safety and margin_of_safety < -20:
            verdict = "OVERVALUED (trading above DCF)"

        return json.dumps({
            "source": "Fundamental Analysis (yfinance + DCF Model)",
            "ticker": ticker,
            "sector": sector,
            "pe_ratio": pe,
            "sector_pe_benchmark": sector_pe,
            "pb_ratio": pb,
            "eps": eps,
            "roe_pct": round(roe * 100, 1) if roe else None,
            "dcf_intrinsic": intrinsic,
            "margin_of_safety_pct": margin_of_safety,
            "dividend_yield_pct": round(div_yield * 100, 2) if div_yield else 0,
            "verdict": verdict,
        }, default=str)
    except Exception as e:
        return json.dumps({"error": str(e), "ticker": ticker})


@tool
def portfolio_context_tool(portfolio_json: str) -> str:
    """
    Analyzes the user's portfolio. Input is a JSON string with a 'holdings' list,
    each item having: ticker, quantity, avg_buy_price.
    Returns concentration risk, P&L per position, and overall exposure.
    Use when user uploads a portfolio or asks about their holdings.
    """
    try:
        data     = json.loads(portfolio_json)
        holdings = data.get("holdings", [])

        rows = []
        total_value = 0
        for h in holdings:
            ticker   = h.get("ticker", "")
            qty      = float(h.get("quantity", 0))
            avg_cost = float(h.get("avg_buy_price", 0))
            try:
                curr_price = float(get_ohlcv(ticker, period="5d", interval="1d")["Close"].iloc[-1])
            except Exception:
                curr_price = avg_cost
            value    = qty * curr_price
            pnl_pct  = round((curr_price - avg_cost) / avg_cost * 100, 2) if avg_cost else 0
            total_value += value
            rows.append({
                "ticker": ticker,
                "qty": qty,
                "avg_cost": avg_cost,
                "current_price": round(curr_price, 2),
                "value": round(value, 2),
                "pnl_pct": pnl_pct,
            })

        for r in rows:
            r["weight_pct"] = round(r["value"] / total_value * 100, 1) if total_value else 0

        top_holding = max(rows, key=lambda r: r["weight_pct"]) if rows else {}

        return json.dumps({
            "source": "Portfolio Analysis",
            "total_value": round(total_value, 2),
            "positions": rows,
            "concentration_warning": (
                f"{top_holding.get('ticker')} is {top_holding.get('weight_pct')}% of portfolio — consider diversifying"
                if top_holding.get("weight_pct", 0) > 30 else "Portfolio concentration looks healthy"
            ),
        }, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})


# Exposed list for the agent
ALL_TOOLS = [
    technical_analysis_tool,
    change_detector_tool,
    financial_model_tool,
    portfolio_context_tool,
]
