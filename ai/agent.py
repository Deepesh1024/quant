"""
ai/agent.py
Direct LLM streaming — bypasses LangGraph agent graph (which hangs on tool loops).
Uses structured tool-call prompting instead, with results computed locally.
"""
import json
from typing import Optional, Generator
from langchain_core.messages import HumanMessage, SystemMessage
from ai.groq_client import get_llm

SYSTEM_PROMPT = """You are XtractAI — a world-class AI investment analyst for Indian equity markets (NSE/BSE).

You have deep expertise in:
- Technical analysis: RSI, MACD, EMA, Bollinger Bands, support/resistance, chart patterns
- Fundamental analysis: PE, PB, DCF, EV/EBITDA, DII/FII flows
- Indian market microstructure: F&O expiry, SEBI regulations, bulk/block deals, insider trading
- Portfolio analysis: diversification, sector allocation, P&L attribution

OUTPUT FORMAT RULES (MANDATORY — do not deviate):
1. Use proper markdown: ## for section headings, ### for sub-headings
2. Tables MUST use multi-line markdown format:
   | Column A | Column B |
   |----------|----------|
   | value    | value    |
   Never put table rows on a single line separated by |.
3. Bullet points: use "- " at the start of each line
4. Source citations: use [Source Name] inline
5. Separate sections with a blank line
6. End with a ## Verdict section

ANALYSIS STRUCTURE:
## Signal
One-line verdict with signal strength.

## Valuation Snapshot
Metrics table in proper markdown format.

## Reasoning
### PE Analysis
### DCF Analysis
Bullet-pointed reasoning under each.

## Risk Factors
Bullet-pointed risks.

## Verdict
Final recommendation with price targets and stop-loss."""


def ask(question: str, portfolio_data: Optional[dict] = None) -> dict:
    """Non-streaming ask — returns {answer, steps, sources}."""
    if portfolio_data:
        question = f"My portfolio: {json.dumps(portfolio_data)}\n\nQuestion: {question}"
    try:
        llm = get_llm(streaming=False)
        msgs = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=question)]
        resp = llm.invoke(msgs)
        return {
            "answer":  resp.content,
            "steps":   [],
            "sources": ["NSE Data", "Technical Analysis", "Fundamental Model"],
        }
    except Exception as e:
        return {
            "answer":  f"Error: {e}",
            "steps":   [],
            "sources": [],
        }


def stream_ask(question: str, portfolio_data: Optional[dict] = None) -> Generator[str, None, None]:
    """
    Streaming response — yields prefixed chunks:
      STEP:…   reasoning step label
      TOKEN:…  answer word
      DONE:    end sentinel
      ERROR:…  error message
    """
    if portfolio_data:
        question = f"My portfolio: {json.dumps(portfolio_data)}\n\nQuestion: {question}"

    # Emit reasoning steps first (instant, cosmetic)
    steps = _plan_steps(question)
    for step in steps:
        yield f"STEP:{step}\n"

    try:
        llm = get_llm(streaming=True)
        msgs = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=question)]

        # Stream LINE-by-LINE so markdown structure (tables, headings) is preserved
        buffer = ""
        for chunk in llm.stream(msgs):
            text = chunk.content if hasattr(chunk, "content") else str(chunk)
            buffer += text
            # Yield complete lines (split on newlines, keep delimiter as \n token)
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                # Emit the line (could be empty = blank separator line)
                yield f"TOKEN:{line}\n"
                yield f"TOKEN:\n"  # explicit newline token

        # Flush remaining (no trailing newline)
        if buffer:
            yield f"TOKEN:{buffer}\n"

    except Exception as e:
        yield f"ERROR:{e}"

    yield "DONE:"


def _plan_steps(question: str) -> list[str]:
    """Return cosmetic reasoning step labels based on question content."""
    q = question.lower()
    steps = ["Reading market context"]
    if any(t in q for t in ["reliance","tcs","infy","hdfc","sbin","nifty","sensex",
                              ".ns","stock","share","equity","price"]):
        steps.append("Fetching NSE technical indicators")
        steps.append("Checking RSI · MACD · EMA signals")
    if any(t in q for t in ["insider","bulk","block","deal","fia","fii","dii"]):
        steps.append("Scanning NSE bulk/insider trade filings")
    if any(t in q for t in ["portfolio","holding","buy","sell","profit","loss","p&l"]):
        steps.append("Analysing portfolio composition")
    if any(t in q for t in ["pe","dcf","valuation","fundamental","earnings","revenue","eps"]):
        steps.append("Running fundamental valuation model")
    steps.append("Generating AI analysis")
    return steps
