"""Helpers for custom formula display text (subscripts)."""

from __future__ import annotations

import re

_SUB_DIGITS = "₀₁₂₃₄₅₆₇₈₉"
_ASCII_TO_SUB = str.maketrans("0123456789", _SUB_DIGITS)


def convert_ascii_subscripts_in_display(text: str) -> str:
    """Rewrite W1, W2, … to Unicode subscript digits in display text only."""
    if not text:
        return text

    def repl(match: re.Match[str]) -> str:
        base = match.group(1)
        digits = match.group(2)
        return base + digits.translate(_ASCII_TO_SUB)

    return re.sub(r"([A-Za-z])(\d+)", repl, text)


def formula_display_preview_html(text: str) -> str:
    """Simple HTML preview for subscript characters in Streamlit."""
    safe = (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = safe.replace("\n", "<br/>")
    for ch in _SUB_DIGITS:
        safe = safe.replace(ch, f"<sub>{ch.translate(str.maketrans(_SUB_DIGITS, '0123456789'))}</sub>")
    return f'<p style="font-size:1.1rem;">{safe}</p>'
