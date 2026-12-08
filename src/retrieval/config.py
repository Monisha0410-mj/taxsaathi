"""Phase 5 Configuration: Securely load Groq API key from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def get_groq_api_key() -> str | None:
    """Return GROQ_API_KEY if configured and non-placeholder, else None."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key or key == "your_groq_api_key_here":
        return None
    return key


def is_groq_configured() -> bool:
    """Check whether GROQ_API_KEY is set without exposing its value."""
    return get_groq_api_key() is not None


if __name__ == "__main__":
    print(f"GROQ_API_KEY configured: {is_groq_configured()}")
