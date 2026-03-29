# XtractAI — AI for the Indian Investor

> Neuro-symbolic AI investment intelligence for Indian equity markets.  
> **All free tools. Real NSE data. Working demo.**

## Modules
| # | Module | Hero |
|---|--------|------|
| 1 | **Opportunity Radar** | Signal-finder across Nifty-50 using insider trades, bulk deals, technicals |
| 2 | **Chart Pattern Intelligence** | 15 patterns detected + back-tested win rates + VAR 5-day forecast |
| 3 | **Market ChatGPT Next Gen** | Portfolio-aware ReAct agent (Groq Llama-3.3-70b) with source citations |
| 4 | **AI Video Engine** | Daily market wrap: animated chart + LLM script + TTS voiceover → MP4 |

## Setup

```bash
# 1. Clone / enter the project
cd /Users/deepeshkumarjha/Desktop/quant

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set your Groq API key
cp .env.example .env
# Edit .env → paste your key: GROQ_API_KEY=gsk_...

# 4. Start the backend
uvicorn api.main:app --reload --port 8000

# 5. Open the frontend
open frontend/index.html
# — or navigate to http://localhost:8000  (FastAPI also serves index.html)
```

## Data Sources (all free)
- **yfinance** — OHLCV, fundamentals (Nifty-50 + any NSE/BSE ticker)
- **NSE public API** — bulk deals, block deals, insider trades, announcements
- **Synthetic fallback** — if Yahoo Finance rate-limits, realistic demo data loads automatically

## Tech Stack
```
Backend  : FastAPI + uvicorn + sse-starlette
AI       : LangChain + Groq (Llama-3.3-70b-versatile)
Analysis : pandas-ta (130+ indicators) + statsmodels VAR
Video    : matplotlib animation + moviepy + gTTS
Frontend : Vanilla HTML/CSS/JS + Plotly.js
```

## Endpoints
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stocks` | List of 50 NSE tickers |
| GET | `/api/chart/{ticker}` | OHLCV + indicators + detected patterns |
| GET | `/api/forecast/{ticker}` | VAR 5-day price forecast |
| GET | `/api/radar` | All Nifty-50 signal scores |
| POST | `/api/chat` | SSE streaming LLM chat |
| POST | `/api/portfolio/analyze` | Analyze uploaded portfolio CSV |
| POST | `/api/video/generate` | Trigger market wrap video generation |

## Portfolio CSV format
```csv
ticker,quantity,avg_buy_price
RELIANCE.NS,50,2750
TCS.NS,20,3800
```

## Notes
- **Groq API key** is required for Chat and Video modules only; Radar and Chart work without it.
- NSE API may need a VPN if blocked in your region — fallback data activates automatically.
- Video generation requires FFmpeg installed (`brew install ffmpeg`).
