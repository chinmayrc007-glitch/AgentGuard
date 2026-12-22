"""Minimal Gemini API smoke test using the project's .env configuration."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not api_key:
    print("API key not found. Add GOOGLE_API_KEY to the project's .env file.")
    sys.exit(2)

print(f"Testing Gemini connectivity with model: {model_name}")

try:
    model = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        timeout=90,
        max_retries=2,
        max_tokens=64,
    )
    response = model.invoke("Reply with exactly: AgentGuard API is working.")
    text = getattr(response, "text", "") or str(getattr(response, "content", ""))
    print("SUCCESS")
    print(text)
except Exception as exc:  # do not print API key or request headers
    print(f"API TEST FAILED: {type(exc).__name__}: {exc}")
    sys.exit(1)
