"""
Configuration management.

Two layers:
  1. Secrets / API keys -> loaded from `.env` via python-dotenv. Never
     written back to disk by the app, never logged.
  2. User preferences (refresh interval, enabled sources, notification
     thresholds, etc.) -> persisted in `config/user_settings.json` and
     editable from the Settings tab in the GUI.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = BASE_DIR / ".env"
USER_SETTINGS_PATH = Path(__file__).resolve().parent / "user_settings.json"

load_dotenv(dotenv_path=ENV_PATH)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Secrets:
    """API keys pulled from environment / .env. Empty string = not configured."""

    anthropic_api_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY"))
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    ai_provider: str = field(default_factory=lambda: _env("AI_PROVIDER", "anthropic"))

    newsapi_key: str = field(default_factory=lambda: _env("NEWSAPI_KEY"))
    alphavantage_key: str = field(default_factory=lambda: _env("ALPHAVANTAGE_KEY"))
    fred_api_key: str = field(default_factory=lambda: _env("FRED_API_KEY"))
    tradingeconomics_key: str = field(default_factory=lambda: _env("TRADINGECONOMICS_KEY"))

    def configured_sources(self) -> Dict[str, bool]:
        return {
            "anthropic": bool(self.anthropic_api_key),
            "openai": bool(self.openai_api_key),
            "newsapi": bool(self.newsapi_key),
            "alphavantage": bool(self.alphavantage_key),
            "fred": bool(self.fred_api_key),
            "tradingeconomics": bool(self.tradingeconomics_key),
        }


DEFAULT_USER_SETTINGS: Dict[str, Any] = {
    "refresh_interval_seconds": 120,
    "market_refresh_interval_seconds": 30,
    "notifications": {
        "enabled": True,
        "mode": "VERY_HIGH_AND_HIGH",  # "VERY_HIGH_ONLY" | "VERY_HIGH_AND_HIGH" | "ALL"
        "sound": True,
        "min_confidence": 0.6,
    },
    "enabled_news_sources": {
        "federal_reserve": True,
        "ecb": True,
        "boe": True,
        "cnbc": True,
        "marketwatch": True,
        "yahoo_finance": True,
        "newsapi": True,
    },
    "enabled_market_sources": {
        "alphavantage": True,
        "fred": True,
    },
    "economic_calendar_provider": "fred",  # "fred" | "tradingeconomics"
    "gui": {
        "theme": "dark",
    },
}


class UserSettings:
    """Loads/saves/merges user-editable preferences from a local JSON file."""

    def __init__(self, path: Path = USER_SETTINGS_PATH):
        self._path = path
        self._data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self._path.exists():
            try:
                with open(self._path, "r", encoding="utf-8") as fh:
                    on_disk = json.load(fh)
                merged = json.loads(json.dumps(DEFAULT_USER_SETTINGS))
                _deep_merge(merged, on_disk)
                return merged
            except (json.JSONDecodeError, OSError):
                pass
        return json.loads(json.dumps(DEFAULT_USER_SETTINGS))

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2, ensure_ascii=False)

    def get(self, dotted_key: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted_key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted_key: str, value: Any) -> None:
        parts = dotted_key.split(".")
        node = self._data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
        self.save()

    @property
    def raw(self) -> Dict[str, Any]:
        return self._data

    def enabled_news_sources(self) -> List[str]:
        sources = self.get("enabled_news_sources", {})
        return [name for name, enabled in sources.items() if enabled]


def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> None:
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


# Module-level singletons used throughout the app.
secrets = Secrets()
user_settings = UserSettings()
