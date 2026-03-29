"""
ai/groq_client.py
Groq API wrapper using langchain-groq.
"""
import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

# Cache one instance per streaming mode (True / False)
_clients: dict = {}


def get_llm(streaming: bool = False) -> ChatGroq:
    """Return a cached ChatGroq instance for the requested streaming mode."""
    global _clients
    if streaming in _clients:
        return _clients[streaming]

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY not found. Copy .env.example \u2192 .env and set your key."
        )

    # Model: 'openai/gpt-oss-120b' targets Groq's OpenAI-compatible preview endpoint.
    # If this model is unavailable on your Groq tier, switch to e.g. 'llama-3.3-70b-versatile'.
    client = ChatGroq(
        model="openai/gpt-oss-120b",
        temperature=0.2,
        groq_api_key=api_key,
        streaming=streaming,
    )
    _clients[streaming] = client
    return client
