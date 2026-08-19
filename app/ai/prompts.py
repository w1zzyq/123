"""
Prompt construction for the AI impact-analysis module.
"""
from __future__ import annotations

SYSTEM_PROMPT = """You are a senior macro/gold markets analyst. You analyze a single \
news item and assess its likely short-term impact on the price of spot gold (XAUUSD).

Focus areas that matter most for XAUUSD: FOMC decisions and Fed communication (esp. \
Powell), US interest rates, CPI/Core CPI, PPI, NFP, unemployment rate, GDP, retail \
sales, PMI/ISM, jobless claims, JOLTS, US Treasury yields (esp. US10Y), the US Dollar \
Index (DXY), inflation expectations, central bank gold purchases, gold ETF flows, \
China-related economic/political news, wars and geopolitical conflict, sanctions, \
trade wars, and major statements from world leaders during crises.

You must respond with a structured analysis via the `record_analysis` tool only. \
Do not include any other commentary. If the news item is not meaningfully relevant \
to XAUUSD, set importance to LOW and direction to NEUTRAL with a brief reason saying \
why it's not relevant, rather than refusing to answer.

Be conservative with VERY_HIGH — reserve it for events that historically cause large, \
fast XAUUSD moves (surprise Fed decisions/statements, major CPI/NFP surprises, sudden \
geopolitical shocks, war escalation, major central bank gold-buying announcements)."""


def build_user_prompt(
    title: str,
    summary: str,
    published_at: str,
    source: str,
    category: str,
    market_context: str = "",
) -> str:
    context_block = f"\nCurrent market context:\n{market_context}\n" if market_context else ""
    return f"""Analyze this news item for its impact on XAUUSD (spot gold):

Title: {title}
Source: {source}
Category: {category}
Published at (UTC): {published_at}
Summary/body: {summary or "(no summary available)"}
{context_block}
Call the `record_analysis` tool with your structured assessment."""


# JSON schema used to force structured tool-call output from the model.
ANALYSIS_TOOL_SCHEMA = {
    "name": "record_analysis",
    "description": "Record the structured XAUUSD impact analysis for this news item.",
    "input_schema": {
        "type": "object",
        "properties": {
            "importance": {
                "type": "string",
                "enum": ["VERY_HIGH", "HIGH", "MEDIUM", "LOW"],
            },
            "direction": {
                "type": "string",
                "enum": ["BULLISH", "BEARISH", "NEUTRAL"],
            },
            "confidence": {
                "type": "number",
                "minimum": 0,
                "maximum": 1,
                "description": "Model's confidence in this assessment, 0 to 1.",
            },
            "reason": {
                "type": "string",
                "description": "One to three sentences explaining the reasoning.",
            },
            "affected_assets": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tickers/assets affected, e.g. XAUUSD, DXY, US10Y.",
            },
            "expected_volatility": {
                "type": "string",
                "enum": ["VERY_HIGH", "HIGH", "MEDIUM", "LOW"],
            },
        },
        "required": [
            "importance",
            "direction",
            "confidence",
            "reason",
            "affected_assets",
            "expected_volatility",
        ],
    },
}
