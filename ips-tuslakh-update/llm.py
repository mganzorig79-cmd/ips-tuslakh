"""Gemini дуудлага: үндсэн загвар завгүй бол нөөц загвараар дахин оролдоно."""
from google.genai import types

import config

BUSY = ("503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timed out", "Timeout")


def is_busy_error(e: Exception) -> bool:
    text = f"{type(e).__name__} {e}"
    return any(k in text for k in BUSY)


def generate(client, contents, fallback=True, **cfg):
    cfg["thinking_config"] = types.ThinkingConfig(thinking_level="low")
    conf = types.GenerateContentConfig(**cfg)
    try:
        return client.models.generate_content(model=config.GEMINI_MODEL, contents=contents, config=conf)
    except Exception as e:
        if not (fallback and is_busy_error(e)):
            raise
    return client.models.generate_content(model=config.GEMINI_FALLBACK_MODEL, contents=contents, config=conf)
