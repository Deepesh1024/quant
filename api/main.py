"""
api/main.py
FastAPI backend — serves all 7 endpoints + static frontend files.
"""
import os
import json
import asyncio
import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse
from pydantic import BaseModel

# ── Local imports ─────────────────────────────────────────────────────────────
from data.fetcher import get_ohlcv, get_fundamentals, get_top_nse_stocks
from data.nse_scraper import get_bulk_deals, get_insider_trades
from engine.technical import get_indicators, get_indicator_summary
from engine.pattern_detector import detect_patterns, backtest_pattern
from engine.forecaster import var_forecast
from engine.signals import score_stock
from ai.agent import stream_ask
from ai.opportunity_radar import run_radar

ROOT = Path(__file__).resolve().parent.parent

app = FastAPI(title="XtractAI — AI for the Indian Investor", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend
FRONTEND = ROOT / "frontend"
if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")


# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/")
async def root():
    index = FRONTEND / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"status": "XtractAI backend running", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "ok"}


# ── Stocks list ───────────────────────────────────────────────────────────────
@app.get("/api/stocks")
async def list_stocks():
    return {"stocks": get_top_nse_stocks()}


# ── Chart data ────────────────────────────────────────────────────────────────
class ChartResponse(BaseModel):
    ticker: str

@app.get("/api/chart/{ticker}")
async def chart_data(ticker: str, period: str = "3mo"):
    """
    Returns OHLCV + indicator summary + detected patterns for a ticker.
    Ticker should be URL-encoded, e.g. RELIANCE.NS → RELIANCE.NS
    """
    try:
        df  = get_ohlcv(ticker, period=period, interval="1d")
        df  = get_indicators(df)
        ind = get_indicator_summary(df)
        patterns = detect_patterns(df)

        # Back-test the first 3 patterns found
        for p in patterns[:3]:
            bt = backtest_pattern(ticker, p["pattern"])
            p["backtest"] = bt

        # Convert OHLCV + indicators to JSON-serializable list
        df_out   = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        ohlcv    = []
        for ts, row in df_out.iterrows():
            ohlcv.append({
                "date":   ts.strftime("%Y-%m-%d"),
                "open":   round(float(row["Open"]), 2),
                "high":   round(float(row["High"]), 2),
                "low":    round(float(row["Low"]),  2),
                "close":  round(float(row["Close"]), 2),
                "volume": int(row["Volume"]),
            })

        # Indicator series for overlays
        def _series(col):
            return [
                {"date": ts.strftime("%Y-%m-%d"), "value": round(float(v), 4) if not __import__("math").isnan(float(v)) else None}
                for ts, v in df[col].items()
            ] if col in df.columns else []

        return {
            "ticker":   ticker,
            "ohlcv":    ohlcv,
            "indicators": ind,
            "series": {
                "EMA20": _series("EMA20"),
                "EMA50": _series("EMA50"),
                "EMA200": _series("EMA200"),
                "RSI": _series("RSI"),
                "MACD": _series("MACD"),
                "MACD_signal": _series("MACD_signal"),
                "BB_upper": _series("BB_upper"),
                "BB_lower": _series("BB_lower"),
                "Volume": _series("Volume"),
            },
            "patterns": patterns,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── VAR Forecast ──────────────────────────────────────────────────────────────
@app.get("/api/forecast/{ticker}")
async def forecast(ticker: str):
    try:
        df = get_ohlcv(ticker, period="1y", interval="1d")
        df = get_indicators(df)
        result = var_forecast(df, steps=5)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Opportunity Radar ─────────────────────────────────────────────────────────
_radar_cache: dict = {"data": [], "timestamp": ""}

@app.get("/api/radar")
async def radar(refresh: bool = False):
    """Returns top 30 signal-scored stocks. Cached after first call."""
    global _radar_cache
    import datetime
    if not _radar_cache["data"] or refresh:
        signals = run_radar()
        _radar_cache = {
            "data": signals,
            "timestamp": datetime.datetime.now().isoformat(),
        }
    return _radar_cache


# ── Chat (SSE Streaming) ──────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str
    portfolio: Optional[dict] = None

@app.post("/api/chat")
async def chat_stream(req: ChatRequest):
    """
    Streaming chat endpoint using Server-Sent Events.
    Truly streams token-by-token: runs the sync generator in a thread,
    forwards each chunk onto an asyncio.Queue consumed by the SSE generator.
    """
    async def _event_generator():
        loop   = asyncio.get_event_loop()
        queue: asyncio.Queue = asyncio.Queue()
        _SENTINEL = object()

        def _producer():
            """Runs in a background thread; puts chunks onto the queue."""
            try:
                for chunk in stream_ask(req.question, req.portfolio):
                    loop.call_soon_threadsafe(queue.put_nowait, chunk)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, _SENTINEL)

        threading.Thread(target=_producer, daemon=True).start()

        while True:
            chunk = await queue.get()
            if chunk is _SENTINEL:
                yield {"event": "done", "data": ""}
                return
            if chunk.startswith("STEP:"):
                yield {"event": "step", "data": chunk[5:]}
            elif chunk.startswith("TOKEN:"):
                yield {"event": "token", "data": chunk[6:]}
            elif chunk.startswith("ERROR:"):
                yield {"event": "error", "data": chunk[6:]}
            elif chunk == "DONE:":
                yield {"event": "done", "data": ""}
                return

    return EventSourceResponse(_event_generator())


# ── Portfolio Analysis ────────────────────────────────────────────────────────
@app.post("/api/portfolio/analyze")
async def portfolio_analyze(file: UploadFile = File(...)):
    """
    Upload a CSV with columns: ticker, quantity, avg_buy_price
    Returns portfolio analysis JSON.
    """
    try:
        import pandas as pd, io
        content = await file.read()
        df = pd.read_csv(io.BytesIO(content))
        df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
        required = {"ticker", "quantity", "avg_buy_price"}
        if not required.issubset(set(df.columns)):
            raise HTTPException(
                status_code=400,
                detail=f"CSV must have columns: ticker, quantity, avg_buy_price. Got: {list(df.columns)}"
            )
        holdings = df.to_dict(orient="records")
        # Normalize tickers
        for h in holdings:
            t = str(h["ticker"]).strip().upper()
            h["ticker"] = t if t.endswith(".NS") else t + ".NS"

        from ai.tools import portfolio_context_tool
        result = portfolio_context_tool.invoke(json.dumps({"holdings": holdings}))
        return json.loads(result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Video Generation ──────────────────────────────────────────────────────────
_video_status: dict = {"status": "idle", "result": None}
_video_lock = threading.Lock()          # Fix 4: protect shared state across threads

@app.post("/api/video/generate")
async def generate_video(background_tasks: BackgroundTasks):
    """Trigger video generation asynchronously."""
    global _video_status
    with _video_lock:
        if _video_status["status"] == "running":
            return {"status": "running", "message": "Video generation already in progress"}
        _video_status = {"status": "running", "result": None}

    def _run():
        global _video_status
        try:
            from ai.video_engine import generate_market_wrap
            from datetime import date
            result = generate_market_wrap(date.today())
            with _video_lock:
                _video_status = {"status": "done", "result": result}
        except Exception as e:
            with _video_lock:
                _video_status = {"status": "error", "result": {"error": str(e)}}

    background_tasks.add_task(_run)
    return {"status": "started"}


@app.get("/api/video/status")
async def video_status():
    """Poll video generation status."""
    with _video_lock:
        return dict(_video_status)    # return a copy so the lock window is small


@app.get("/api/video/file")
async def video_file():
    """Download the generated video."""
    if _video_status["status"] != "done":
        raise HTTPException(status_code=404, detail="Video not ready yet")
    path = _video_status["result"]["video_path"]
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Video file not found")
    return FileResponse(path, media_type="video/mp4", filename="market_wrap.mp4")
