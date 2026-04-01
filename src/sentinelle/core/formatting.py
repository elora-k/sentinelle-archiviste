"""Shared formatting utilities for Sentinelle modules."""

import html as html_mod
from datetime import datetime

from sentinelle.core.constants import MOIS_FR, URGENCY_STYLES


def date_fr(dt: datetime) -> str:
    """Format a datetime in French: '15 mars 2026'."""
    return f"{dt.day} {MOIS_FR[dt.month]} {dt.year}"


def esc(text: str) -> str:
    """Escape user data for safe HTML injection."""
    return html_mod.escape(str(text)) if text else ""


def urgency_badge(urgency_level: str | None, days: int | None) -> str:
    """Return a plain text urgency badge like '⏰ 7j'."""
    if urgency_level is None or days is None:
        return ""
    style = URGENCY_STYLES.get(urgency_level)
    if not style:
        return ""
    return f"{style['icon']} {abs(days)}j"


def currency_fr(amount: float | None) -> str:
    """Format a number as French currency: '10 000 EUR'."""
    if amount is None:
        return ""
    return f"{amount:,.0f} EUR".replace(",", " ")
