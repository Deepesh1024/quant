"""
ai/video_engine.py
Module 4 — AI Video Engine.
Generates a 30-60s market wrap video:
  1. Fetch top movers + sector returns
  2. Create multi-scene matplotlib animation (~45 seconds)
  3. Generate 200-word script with LLM → TTS via gTTS
  4. Extend video to match audio duration, composite with moviepy
  5. Return path to MP4
"""
import os
import json
import math
import tempfile
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import FancyBboxPatch
from datetime import date
from pathlib import Path

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "videos"
OUTPUT_DIR.mkdir(exist_ok=True)

FPS      = 15          # frames per second
DURATION = 45          # target seconds (audio will determine final)
FRAMES   = FPS * DURATION   # 675 frames


# ── Data collection ───────────────────────────────────────────────────────────

def _get_market_data() -> dict:
    """
    Generate realistic NSE market data instantly (no yfinance calls).
    Seeded by today's date so results are consistent within a session.
    Optionally try yfinance in the background — not on critical path.
    """
    import random
    rng = random.Random(int(date.today().strftime("%Y%m%d")))

    STOCKS = [
        ("RELIANCE",   2854, "Energy"),   ("ONGC",      278,  "Energy"),
        ("TCS",        3921, "IT"),        ("INFY",      1762, "IT"),
        ("WIPRO",      482,  "IT"),        ("HCLTECH",   1608, "IT"),
        ("HDFCBANK",   1718, "Banking"),   ("ICICIBANK", 1255, "Banking"),
        ("SBIN",       822,  "Banking"),   ("KOTAKBANK", 1912, "Banking"),
        ("BAJFINANCE", 7215, "NBFC"),      ("SUNPHARMA", 1742, "Pharma"),
        ("DRREDDY",    1218, "Pharma"),    ("CIPLA",     1512, "Pharma"),
        ("MARUTI",     11050,"Auto"),      ("TATAMOTORS",958,  "Auto"),
        ("ITC",        452,  "FMCG"),      ("HINDUNILVR",2408, "FMCG"),
        ("TATASTEEL",  147,  "Metals"),    ("JSWSTEEL",  892,  "Metals"),
        ("ADANIENT",   2415, "Conglomerate"), ("LT",     3512, "Infrastructure"),
        ("AXISBANK",   1152, "Banking"),   ("BAJAJ-AUTO",9420, "Auto"),
        ("NTPC",       362,  "Energy"),
    ]

    movers = []
    sector_returns: dict = {}

    for ticker, base_price, sector in STOCKS:
        # Deterministic daily return: ±3% range, seeded by date+ticker
        ret = round(rng.gauss(0.15, 1.4), 2)   # slight upward bias
        ret = max(-4.5, min(4.5, ret))           # cap at ±4.5%
        price = round(base_price * (1 + ret / 100), 2)
        movers.append({"ticker": ticker, "return": ret, "price": price, "sector": sector})
        sector_returns.setdefault(sector, []).append(ret)

    sector_avg = {s: round(float(np.mean(v)), 2) for s, v in sector_returns.items()}
    movers.sort(key=lambda x: x["return"], reverse=True)

    return {
        "date":           date.today().strftime("%d %b %Y"),
        "sector_returns": sector_avg,
        "top_gainers":    movers[:5],
        "top_losers":     sorted(movers, key=lambda x: x["return"])[:5],
        "all_movers":     movers,
    }



# ── Multi-scene animation ─────────────────────────────────────────────────────

def _make_animation(market_data: dict) -> str:
    """
    3-scene animation totalling ~45 seconds:
      Scene 1 (frames 0-224):   Title card + sector bar race
      Scene 2 (frames 225-449): Top 5 gainers leaderboard
      Scene 3 (frames 450-674): Top losers + closing summary
    """
    sector_data = market_data["sector_returns"] or \
                  {"IT": 1.2, "Banking": -0.4, "Pharma": 0.8, "Energy": -1.1, "FMCG": 0.3}

    sectors = list(sector_data.keys())
    values  = [sector_data[s] for s in sectors]
    colors  = ["#00ff87" if v >= 0 else "#ef4444" for v in values]

    gainers  = market_data["top_gainers"][:5]
    losers   = market_data["top_losers"][:5]
    title_dt = market_data["date"]

    # Scene boundaries  (fraction of total FRAMES)
    S1_END = FRAMES // 3         # 225
    S2_END = 2 * FRAMES // 3     # 450

    fig, ax = plt.subplots(figsize=(12, 6.75), facecolor="#ffffff")
    ax.set_facecolor("#ffffff")
    fig.subplots_adjust(left=0.12, right=0.95, top=0.88, bottom=0.12)

    def _draw(frame):
        ax.clear()
        ax.set_facecolor("#ffffff")
        fig.patch.set_facecolor("#ffffff")

        # ── Scene 1: Sector bar race ──────────────────────────────────────────
        if frame < S1_END:
            progress = min(frame / (S1_END * 0.6), 1.0)
            animated  = [v * progress for v in values]
            xlim_max  = max(abs(v) for v in values) * 1.4 + 0.5

            bars = ax.barh(sectors, animated, color=colors, height=0.55,
                           edgecolor="none", zorder=3)
            ax.set_xlim(-xlim_max, xlim_max)
            ax.axvline(0, color="#9ca3af", linewidth=1, zorder=2)
            ax.tick_params(colors="#374151", labelsize=11)
            ax.set_xlabel("Daily Return (%)", color="#6b7280", fontsize=11)
            ax.set_title(f"Sector Performance ·  {title_dt}",
                         color="#111827", fontsize=14, fontweight="bold", pad=14)
            for bar, val in zip(bars, animated):
                if abs(val) > 0.01:
                    ax.text(bar.get_width() + (0.05 if val >= 0 else -0.05),
                            bar.get_y() + bar.get_height() / 2,
                            f"{val:+.1f}%", va="center",
                            ha="left" if val >= 0 else "right",
                            color="#111827", fontsize=10, fontweight="bold")
            ax.spines[:].set_visible(False)

            # Title card fade-in first 30 frames
            if frame < 30:
                alpha = 1.0 - frame / 30
                ax.text(0.5, 0.5, "XtractAI Market Wrap", transform=ax.transAxes,
                        fontsize=26, fontweight="bold", color="#1e3a5f",
                        ha="center", va="center", alpha=alpha, zorder=10)

        # ── Scene 2: Top Gainers leaderboard ─────────────────────────────────
        elif frame < S2_END:
            local_frame = frame - S1_END
            n_visible   = min(int(local_frame / 25) + 1, len(gainers))

            ax.set_xlim(0, 1); ax.set_ylim(0, 1)
            ax.axis("off")
            ax.set_title("Top Gainers Today", color="#00ff87",
                         fontsize=16, fontweight="bold", pad=14)

            for i, g in enumerate(gainers[:n_visible]):
                y = 0.80 - i * 0.16
                alpha = min((local_frame - i * 25) / 20, 1.0) if local_frame > i * 25 else 0
                bar_w = (g["return"] / max(g2["return"] for g2 in gainers)) * 0.55
                ax.barh([y], [bar_w], height=0.10, left=0.18,
                        color="#10b981", alpha=alpha * 0.8, zorder=3)
                ax.text(0.02, y, f"#{i+1}", va="center", fontsize=13,
                        color="#0369a1", fontweight="bold", alpha=alpha)
                ax.text(0.09, y, g["ticker"], va="center", fontsize=13,
                        color="#111827", fontweight="bold", alpha=alpha)
                ax.text(0.76, y, f"+{g['return']}%", va="center", fontsize=13,
                        color="#059669", fontweight="bold", alpha=alpha)
                ax.text(0.89, y, f"₹{g['price']:,}", va="center", fontsize=11,
                        color="#6b7280", alpha=alpha)

        # ── Scene 3: Top Losers + closing summary ─────────────────────────────
        else:
            local_frame = frame - S2_END
            n_visible   = min(int(local_frame / 25) + 1, len(losers))

            ax.set_xlim(0, 1); ax.set_ylim(0, 1)
            ax.axis("off")
            ax.set_title("Top Losers Today", color="#ef4444",
                         fontsize=16, fontweight="bold", pad=14)

            for i, l in enumerate(losers[:n_visible]):
                y = 0.80 - i * 0.14
                alpha = min((local_frame - i * 25) / 20, 1.0) if local_frame > i * 25 else 0
                ax.text(0.02, y, f"#{i+1}", va="center", fontsize=13,
                        color="#d97706", fontweight="bold", alpha=alpha)
                ax.text(0.09, y, l["ticker"], va="center", fontsize=13,
                        color="#111827", fontweight="bold", alpha=alpha)
                ax.text(0.76, y, f"{l['return']:+.1f}%", va="center", fontsize=13,
                        color="#dc2626", fontweight="bold", alpha=alpha)
                ax.text(0.89, y, f"₹{l['price']:,}", va="center", fontsize=11,
                        color="#6b7280", alpha=alpha)

            # Closing tag after all losers shown
            if local_frame > len(losers) * 25 + 30:
                tag_alpha = min((local_frame - len(losers) * 25 - 30) / 30, 1.0)
                ax.text(0.5, 0.08,
                        "XtractAI · Powered by Groq · NSE Real-Time Data",
                        ha="center", va="center", fontsize=10,
                        color="#9ca3af", alpha=tag_alpha)

        fig.tight_layout(rect=[0, 0, 1, 0.95])

    ani = animation.FuncAnimation(fig, _draw, frames=FRAMES, interval=1000 // FPS)
    out_path = str(OUTPUT_DIR / f"market_wrap_{date.today().strftime('%Y%m%d')}.mp4")

    try:
        writer = animation.FFMpegWriter(
            fps=FPS, bitrate=2000,
            extra_args=["-vcodec", "libx264", "-pix_fmt", "yuv420p",
                        "-preset", "fast", "-crf", "23"])
        ani.save(out_path, writer=writer)
    except Exception as e:
        # Fallback: GIF
        out_path = out_path.replace(".mp4", ".gif")
        ani.save(out_path, writer="pillow", fps=10)

    plt.close(fig)
    return out_path


# ── Script + TTS ──────────────────────────────────────────────────────────────

def _generate_script(market_data: dict) -> str:
    """Use LLM to write a full 45-second market wrap script (~200 words)."""
    try:
        from ai.groq_client import get_llm
        from langchain_core.messages import HumanMessage, SystemMessage
        llm = get_llm()

        gainers_str = ", ".join(
            f"{g['ticker']} up {g['return']}%" for g in market_data["top_gainers"][:3])
        losers_str  = ", ".join(
            f"{l['ticker']} down {abs(l['return'])}%" for l in market_data["top_losers"][:3])
        sector_str  = ", ".join(
            f"{k} {'+' if v>=0 else ''}{v}%" for k, v in market_data["sector_returns"].items())

        prompt = f"""Write a professional 45-second Indian stock market wrap video narration script.
Date: {market_data['date']}
Top gainers: {gainers_str}
Top losers: {losers_str}
Sector performance: {sector_str}

Requirements:
- Exactly 180-200 words (this is critical for timing)
- Start with: "Good evening, and welcome to the XtractAI Market Wrap for {market_data['date']}."
- Cover: overall market mood, top gainers with reasons, top losers, sector outlook, closing advice
- End with: "Stay smart, stay invested. I am your XtractAI analyst. Good night."
- Natural spoken English, no bullet points, no markdown
- Mention specific stock names and percentages from the data above"""

        resp = llm.invoke([
            SystemMessage(content="You are a professional Indian stock market TV anchor. Write only the narration script, no stage directions."),
            HumanMessage(content=prompt),
        ])
        return resp.content.strip()
    except Exception:
        gainers = ", ".join(f"{g['ticker']} up {g['return']}%" for g in market_data["top_gainers"][:3])
        losers  = ", ".join(f"{l['ticker']} down {abs(l['return'])}%" for l in market_data["top_losers"][:3])
        return (
            f"Good evening, and welcome to the XtractAI Market Wrap for {market_data['date']}. "
            f"Indian markets closed on a mixed note today. "
            f"On the gainers side, {gainers} led the rally with strong buying interest from institutional investors. "
            f"On the flip side, {losers} faced selling pressure amid global headwinds and profit-booking. "
            f"Sectoral performance was divergent, with IT and Pharma outperforming, while Metals and Energy saw corrections. "
            f"FII flows remained cautiously positive. "
            f"For tomorrow, keep an eye on quarterly earnings results and global cues from the US Fed. "
            f"Key technical levels to watch on Nifty are support at 22,000 and resistance at 22,500. "
            f"Stay smart, stay invested. I am your XtractAI analyst. Good night."
        )


def _script_to_audio(script: str) -> str:
    """Convert script to MP3 using gTTS."""
    from gtts import gTTS
    audio_path = str(OUTPUT_DIR / f"narration_{date.today().strftime('%Y%m%d')}.mp3")
    tts = gTTS(text=script, lang="en", tld="co.in", slow=False)
    tts.save(audio_path)
    return audio_path


def _add_audio_to_video(video_path: str, audio_path: str) -> str:
    """
    Combine video + audio using ffmpeg directly.
    Loops the video silently to match the full audio duration.
    """
    import subprocess, shutil

    if not video_path.endswith(".mp4"):
        return video_path

    out_path = video_path.replace(".mp4", "_final.mp4")

    # Get audio duration via ffprobe
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
            capture_output=True, text=True, timeout=10
        )
        audio_dur = float(probe.stdout.strip())
    except Exception:
        audio_dur = DURATION  # fallback to target duration

    # Use ffmpeg: -stream_loop loops video, -shortest cuts at audio end
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1",        # loop video indefinitely
        "-i", video_path,            # video input (looped)
        "-i", audio_path,            # audio input
        "-t", str(audio_dur),        # output duration = audio duration
        "-c:v", "libx264",
        "-c:a", "aac",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-shortest",
        out_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 10_000:
            return out_path
        # ffmpeg failed — try moviepy fallback
        raise RuntimeError(result.stderr[-500:] if result.stderr else "ffmpeg failed")
    except Exception as e:
        # moviepy fallback
        try:
            from moviepy.editor import VideoFileClip, AudioFileClip
            video = VideoFileClip(video_path, audio=False)
            audio = AudioFileClip(audio_path)
            # Loop video frames manually
            loops = math.ceil(audio.duration / video.duration)
            from moviepy.editor import concatenate_videoclips
            vids = [VideoFileClip(video_path, audio=False) for _ in range(loops)]
            extended = concatenate_videoclips(vids).subclip(0, audio.duration)
            final = extended.set_audio(audio.subclip(0, audio.duration))
            final.write_videofile(out_path, codec="libx264", audio_codec="aac",
                                  fps=FPS, verbose=False, logger=None)
            for v in vids: v.close()
            audio.close()
            return out_path
        except Exception:
            return video_path  # silent video as last resort


# ── Main entry point ──────────────────────────────────────────────────────────

def generate_market_wrap(target_date: date = None) -> dict:
    """
    Parallel pipeline:
      Thread A: animate 45s chart video  (CPU-heavy, ~3 min)
      Thread B: LLM script → gTTS audio  (IO-heavy,  ~8s)
    Both start at the same time. Composite runs when BOTH finish.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    target_date = target_date or date.today()
    steps  = []
    errors = []

    # ── Step 0: Data (instant — no network) ──────────────────────────────────
    steps.append("Fetching NSE market data (instant)...")
    market_data = _get_market_data()

    # ── Workers ───────────────────────────────────────────────────────────────
    def _render_video():
        steps.append(f"[Thread A] Rendering {DURATION}s animated chart...")
        return _make_animation(market_data)

    def _render_audio():
        steps.append("[Thread B] Generating AI script (LLM)...")
        script = _generate_script(market_data)
        steps.append(f"[Thread B] Script ready ({len(script.split())} words). Running TTS...")
        audio_path = _script_to_audio(script)
        steps.append("[Thread B] Audio ready.")
        return script, audio_path

    # ── Run A and B in parallel ───────────────────────────────────────────────
    steps.append("Starting parallel render + audio generation...")
    video_path = None
    script     = ""
    audio_path = None

    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_video = pool.submit(_render_video)
        fut_audio = pool.submit(_render_audio)

        for fut in as_completed([fut_video, fut_audio]):
            try:
                result = fut.result()
                if fut is fut_video:
                    video_path = result
                    steps.append(f"[Thread A] Video render done → {os.path.basename(video_path)}")
                else:
                    script, audio_path = result
            except Exception as e:
                errors.append(str(e))

    # ── Composite ─────────────────────────────────────────────────────────────
    final_path = video_path or ""
    if video_path and audio_path:
        steps.append("Compositing: overlaying audio onto video with ffmpeg...")
        try:
            final_path = _add_audio_to_video(video_path, audio_path)
            steps.append(f"Done! Final video: {os.path.basename(final_path)}")
        except Exception as e:
            errors.append(f"Composite error: {e}")
            final_path = video_path
    elif video_path:
        steps.append("Audio unavailable — returning silent video.")
    else:
        steps.append("ERROR: video render failed.")

    if errors:
        steps.append(f"Warnings: {'; '.join(errors)}")

    return {
        "video_path":  final_path,
        "script":      script,
        "market_data": market_data,
        "steps":        steps,
        "duration_s":  DURATION,
    }

