"""Color derivation helpers (WCAG contrast, luminance clamping, blending) for dark themes."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtGui import QColor

from .dark_theme import DarkThemeColors


def _srgb_channel_to_linear(channel: float) -> float:
    if channel <= 0.03928:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(color: QColor | str) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    c = QColor(color)
    r = _srgb_channel_to_linear(c.redF())
    g = _srgb_channel_to_linear(c.greenF())
    b = _srgb_channel_to_linear(c.blueF())
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrasting_text_color(
    background: QColor | str,
    *,
    light: str = "#FFFFFF",
    dark: str = "#111318",
    dark_text_threshold: float = 0.42,
) -> QColor:
    """Choose readable light or dark foreground text based on background relative luminance.

    Mid-tone saturated accents (e.g. #3B82F6 blue, #10B981 emerald) stay crisp with white text,
    while bright accents (e.g. #FACC15 yellow, #F59E0B amber) automatically switch to dark text.
    """
    return QColor(dark if relative_luminance(background) >= dark_text_threshold else light)


def blend_colors(base: QColor | str, overlay: QColor | str, ratio: float) -> QColor:
    """Linearly interpolate between base (ratio=0.0) and overlay (ratio=1.0)."""
    t = max(0.0, min(1.0, ratio))
    c1 = QColor(base)
    c2 = QColor(overlay)
    return QColor(
        round(c1.red() * (1.0 - t) + c2.red() * t),
        round(c1.green() * (1.0 - t) + c2.green() * t),
        round(c1.blue() * (1.0 - t) + c2.blue() * t),
        round(c1.alpha() * (1.0 - t) + c2.alpha() * t),
    )


def ensure_dark_bg_visibility(
    color: QColor | str,
    *,
    min_luminance: float = 0.14,
) -> QColor:
    """Lift overly dark colors in HSL lightness so they remain legible on dark surfaces."""
    c = QColor(color)
    if not c.isValid():
        raise ValueError(f"Invalid color: {color!r}")
    if relative_luminance(c) >= min_luminance:
        return c

    h, s, l, a = c.getHslF()
    low = max(0.0, l)
    high = 1.0
    candidate = QColor(c)
    for _ in range(14):
        mid = (low + high) / 2.0
        candidate = QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), mid, a)
        if relative_luminance(candidate) < min_luminance:
            low = mid
        else:
            high = mid
    return QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), high, a)


def derive_dark_colors(
    key_color: QColor | str,
    *,
    icon_color_mode: str = "tinted",
    custom_icon_color: QColor | str | None = None,
    base_colors: DarkThemeColors | None = None,
) -> DarkThemeColors:
    """Derive a complete, WCAG-friendly DarkThemeColors from a single key color."""
    base = base_colors or DarkThemeColors()
    raw_key = QColor(key_color)
    if not raw_key.isValid():
        raise ValueError(f"Invalid key color: {key_color!r}")

    highlight = ensure_dark_bg_visibility(raw_key, min_luminance=0.14)
    highlighted_text = contrasting_text_color(highlight)

    inactive_highlight = blend_colors(base.window, highlight, 0.32)
    inactive_highlighted_text = contrasting_text_color(
        inactive_highlight,
        light="#E2E8F0",
        dark="#111318",
    )

    link = ensure_dark_bg_visibility(raw_key, min_luminance=0.28)
    link_visited = blend_colors(link, "#C084FC", 0.35)

    if icon_color_mode == "neutral":
        icon_hex: str | None = None
    elif icon_color_mode == "tinted":
        icon_hex = blend_colors(base.window_text, highlight, 0.32).name()
    elif icon_color_mode == "key_color":
        icon_hex = ensure_dark_bg_visibility(raw_key, min_luminance=0.22).name()
    elif icon_color_mode == "custom":
        if custom_icon_color is not None and QColor(custom_icon_color).isValid():
            icon_hex = QColor(custom_icon_color).name()
        else:
            icon_hex = None
    else:
        raise ValueError(f"Unsupported icon_color_mode: {icon_color_mode!r}")

    return replace(
        base,
        highlight=highlight.name(),
        highlighted_text=highlighted_text.name(),
        inactive_highlight=inactive_highlight.name(),
        inactive_highlighted_text=inactive_highlighted_text.name(),
        accent=highlight.name(),
        link=link.name(),
        link_visited=link_visited.name(),
        icon=icon_hex,
    )
