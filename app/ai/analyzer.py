"""
AI-driven impact analysis.

Design goals (per spec):
  - ALWAYS returns a valid, schema-conformant dict, or a well-defined
    "AI_UNAVAILABLE" / "AI_FAILED" status — never raw/free-form text.
  - Uses provider-native structured output (Anthropic tool-use with a
    forced tool_choice, or OpenAI's JSON schema response_format) so the
    model cannot "chat" instead of returning JSON.
  - Resilient to API/network failure: news collection must continue even
    if AI analysis is completely down.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from app.ai.prompts import ANALYSIS_TOOL_SCHEMA, SYSTEM_PROMPT, build_user_prompt
from app.config.settings import secrets
from app.utils.http_client import http_client, HttpError
from app.utils.logger import get_logger

logger = get_logger(__name__)

VALID_IMPORTANCE = {"VERY_HIGH", "HIGH", "MEDIUM", "LOW"}
VALID_DIRECTION = {"BULLISH", "BEARISH", "NEUTRAL"}

FALLBACK_ANALYSIS: Dict[str, Any] = {
    "importance": "LOW",
    "direction": "NEUTRAL",
    "confidence": 0.0,
    "reason": "AI analysis unavailable (no API key configured or request failed).",
    "affected_assets": [],
    "expected_volatility": "LOW",
    "ai_status": "AI_UNAVAILABLE",
}

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_MODEL = "claude-sonnet-4-6"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODEL = "gpt-4o-mini"


def _validate(analysis: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        importance = str(analysis["importance"]).upper()
        direction = str(analysis["direction"]).upper()
        confidence = float(analysis["confidence"])
        reason = str(analysis["reason"])
        affected = list(analysis.get("affected_assets", []))
        volatility = str(analysis.get("expected_volatility", "LOW")).upper()
    except (KeyError, TypeError, ValueError):
        return None

    if importance not in VALID_IMPORTANCE or direction not in VALID_DIRECTION:
        return None
    confidence = max(0.0, min(1.0, confidence))
    if volatility not in VALID_IMPORTANCE:
        volatility = "LOW"

    return {
        "importance": importance,
        "direction": direction,
        "confidence": confidence,
        "reason": reason,
        "affected_assets": [str(a) for a in affected][:8],
        "expected_volatility": volatility,
        "ai_status": "DONE",
    }


async def _analyze_with_anthropic(user_prompt: str) -> Optional[Dict[str, Any]]:
    headers = {
        "x-api-key": secrets.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    body = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": 700,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_prompt}],
        "tools": [ANALYSIS_TOOL_SCHEMA],
        "tool_choice": {"type": "tool", "name": "record_analysis"},
    }
    data = await http_client.post_json(ANTHROPIC_URL, headers=headers, json_body=body)

    for block in data.get("content", []):
        if block.get("type") == "tool_use" and block.get("name") == "record_analysis":
            return block.get("input")
    logger.warning("Anthropic response had no tool_use block: %s", str(data)[:300])
    return None


async def _analyze_with_openai(user_prompt: str) -> Optional[Dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {secrets.openai_api_key}",
        "content-type": "application/json",
    }
    schema = ANALYSIS_TOOL_SCHEMA["input_schema"]
    body = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "record_analysis", "schema": schema, "strict": True},
        },
        "max_tokens": 700,
    }
    data = await http_client.post_json(OPENAI_URL, headers=headers, json_body=body)

    try:
        content = data["choices"][0]["message"]["content"]
        return json.loads(content)
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        logger.warning("Failed to parse OpenAI structured response: %s", exc)
        return None


async def analyze_news_item(
    title: str,
    summary: str,
    published_at: str,
    source: str,
    category: str,
    market_context: str = "",
) -> Dict[str, Any]:
    """Returns a validated analysis dict. Never raises — on any failure it
    returns FALLBACK_ANALYSIS (or an AI_FAILED variant) so the caller can
    keep the item as PENDING/low-priority rather than crash the pipeline."""

    provider = secrets.ai_provider.lower()
    has_anthropic = bool(secrets.anthropic_api_key)
    has_openai = bool(secrets.openai_api_key)

    if not has_anthropic and not has_openai:
        logger.debug("No AI provider configured; returning fallback analysis.")
        return dict(FALLBACK_ANALYSIS)

    user_prompt = build_user_prompt(title, summary, published_at, source, category, market_context)

    try:
        if provider == "openai" and has_openai:
            raw = await _analyze_with_openai(user_prompt)
        elif has_anthropic:
            raw = await _analyze_with_anthropic(user_prompt)
        elif has_openai:
            raw = await _analyze_with_openai(user_prompt)
        else:
            raw = None
    except HttpError as exc:
        logger.error("AI analysis request failed: %s", exc)
        fallback = dict(FALLBACK_ANALYSIS)
        fallback["ai_status"] = "AI_FAILED"
        fallback["reason"] = f"AI request failed: {exc}"
        return fallback
    except Exception as exc:  # noqa: BLE001 - AI analysis must never crash the pipeline
        logger.exception("Unexpected error during AI analysis: %s", exc)
        fallback = dict(FALLBACK_ANALYSIS)
        fallback["ai_status"] = "AI_FAILED"
        return fallback

    if raw is None:
        fallback = dict(FALLBACK_ANALYSIS)
        fallback["ai_status"] = "AI_FAILED"
        fallback["reason"] = "AI returned no structured output."
        return fallback

    validated = _validate(raw)
    if validated is None:
        logger.warning("AI output failed schema validation: %s", str(raw)[:300])
        fallback = dict(FALLBACK_ANALYSIS)
        fallback["ai_status"] = "AI_FAILED"
        fallback["reason"] = "AI output failed schema validation."
        return fallback

    return validated
