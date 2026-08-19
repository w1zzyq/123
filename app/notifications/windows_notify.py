"""
Windows toast notifications for VERY_HIGH / HIGH impact signals.

Uses `winrt` toast notifications via the `winsdk` package on Windows
10/11 (the modern, non-deprecated API). On non-Windows platforms (e.g.
during development on Linux/macOS) it falls back to a log line so the
rest of the app keeps working.
"""
from __future__ import annotations

import asyncio
import platform
from typing import Optional

from app.config.settings import user_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

IS_WINDOWS = platform.system() == "Windows"

APP_ID = "XAUUSDNewsMonitor"

_EMOJI = {
    "VERY_HIGH": "🚨",
    "HIGH": "⚠️",
    "MEDIUM": "🟡",
    "LOW": "🟢",
}
_DIRECTION_EMOJI = {
    "BULLISH": "📈 BULLISH GOLD",
    "BEARISH": "📉 BEARISH GOLD",
    "NEUTRAL": "⚪ NEUTRAL",
}


def should_notify(importance: str, confidence: float) -> bool:
    settings_enabled = user_settings.get("notifications.enabled", True)
    if not settings_enabled:
        return False

    mode = user_settings.get("notifications.mode", "VERY_HIGH_AND_HIGH")
    min_confidence = user_settings.get("notifications.min_confidence", 0.6)

    if confidence < min_confidence:
        return False

    if mode == "VERY_HIGH_ONLY":
        return importance == "VERY_HIGH"
    if mode == "VERY_HIGH_AND_HIGH":
        return importance in ("VERY_HIGH", "HIGH")
    if mode == "ALL":
        return True
    return False


def _play_sound() -> None:
    if not user_settings.get("notifications.sound", True):
        return
    if not IS_WINDOWS:
        return
    try:
        import winsound  # Windows-only stdlib module, imported lazily.

        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not play notification sound: %s", exc)


async def send_signal_notification(
    title: str,
    importance: str,
    direction: str,
    confidence: float,
    reason: str,
) -> None:
    """Fire a Windows toast notification. Never raises — a notification
    failure must not affect news collection/analysis."""

    header = f"{_EMOJI.get(importance, '')} XAUUSD {importance.replace('_', ' ')} IMPACT"
    direction_line = _DIRECTION_EMOJI.get(direction, direction)
    body = f"{title}\n\n{direction_line}\nConfidence: {int(confidence * 100)}%\n{reason}"

    logger.info("SIGNAL NOTIFICATION: %s | %s", header, title)

    if not IS_WINDOWS:
        logger.info("(Not on Windows — toast notification skipped, logged instead)\n%s", body)
        return

    try:
        await asyncio.to_thread(_send_windows_toast, header, title, direction_line, confidence, reason)
        _play_sound()
    except Exception as exc:  # noqa: BLE001 - notifications must never crash the app
        logger.error("Failed to show Windows notification: %s", exc)


def _send_windows_toast(header: str, title: str, direction_line: str, confidence: float, reason: str) -> None:
    """Runs in a worker thread. Uses winsdk (WinRT bindings) to show a
    native Windows 10/11 toast. Requires: pip install winsdk"""
    from winsdk.windows.data.xml.dom import XmlDocument
    from winsdk.windows.ui.notifications import ToastNotification, ToastNotificationManager

    safe_title = _xml_escape(title)
    safe_header = _xml_escape(header)
    safe_line = _xml_escape(f"{direction_line} · Confidence: {int(confidence * 100)}%")
    safe_reason = _xml_escape(reason[:180])

    xml = f"""
    <toast>
        <visual>
            <binding template="ToastGeneric">
                <text>{safe_header}</text>
                <text>{safe_title}</text>
                <text>{safe_line}</text>
                <text>{safe_reason}</text>
            </binding>
        </visual>
    </toast>
    """

    doc = XmlDocument()
    doc.load_xml(xml)
    notification = ToastNotification(doc)
    notifier = ToastNotificationManager.create_toast_notifier(APP_ID)
    notifier.show(notification)


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
