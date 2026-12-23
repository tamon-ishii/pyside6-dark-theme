"""Color derivation helpers (WCAG contrast, luminance clamping, dark & light surface derivation)."""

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
    for _ in range(14):
        mid = (low + high) / 2.0
        candidate = QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), mid, a)
        if relative_luminance(candidate) < min_luminance:
            low = mid
        else:
            high = mid
    return QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), high, a)


def ensure_light_bg_visibility(
    color: QColor | str,
    *,
    max_luminance: float = 0.36,
) -> QColor:
    """Deepen overly bright colors in HSL lightness so they remain legible on light surfaces."""
    c = QColor(color)
    if not c.isValid():
        raise ValueError(f"Invalid color: {color!r}")
    if relative_luminance(c) <= max_luminance:
        return c

    h, s, l, a = c.getHslF()
    low = 0.0
    high = min(1.0, max(0.0, l))
    for _ in range(14):
        mid = (low + high) / 2.0
        candidate = QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), mid, a)
        if relative_luminance(candidate) > max_luminance:
            high = mid
        else:
            low = mid
    return QColor.fromHslF(h if h >= 0.0 else 0.0, max(0.0, s), low, a)


def derive_dark_colors(
    key_color: QColor | str,
    *,
    background_color: QColor | str | None = None,
    text_color: QColor | str | None = None,
    selection_color: QColor | str | None = None,
    icon_color_mode: str = "tinted",
    custom_icon_color: QColor | str | None = None,
    base_colors: DarkThemeColors | None = None,
) -> DarkThemeColors:
    """Derive a complete, WCAG-friendly theme palette (dark or light) from key/bg/text/selection."""
    base = base_colors or DarkThemeColors()

    raw_key = QColor(key_color)
    if not raw_key.isValid():
        raise ValueError(f"Invalid key color: {key_color!r}")

    # 1) Surface hierarchy derived from background_color (supports both dark and light themes)
    if background_color is not None:
        bg_qc = QColor(background_color)
        if not bg_qc.isValid():
            raise ValueError(f"Invalid background color: {background_color!r}")
    else:
        bg_qc = QColor(base.window)

    is_dark_bg = relative_luminance(bg_qc) < 0.35
    custom_bg = bg_qc.name().lower() != QColor(base.window).name().lower()

    if custom_bg:
        window_hex = bg_qc.name()
        if is_dark_bg:
            surface_base = blend_colors(bg_qc, "#000000", 0.28).name()
            alternate_base = blend_colors(bg_qc, "#FFFFFF", 0.045).name()
            button = blend_colors(bg_qc, "#FFFFFF", 0.08).name()
            tooltip_base = blend_colors(bg_qc, "#FFFFFF", 0.11).name()
            light = blend_colors(bg_qc, "#FFFFFF", 0.17).name()
            midlight = blend_colors(bg_qc, "#FFFFFF", 0.12).name()
            mid = blend_colors(bg_qc, "#FFFFFF", 0.06).name()
            dark = blend_colors(bg_qc, "#000000", 0.22).name()
            shadow = blend_colors(bg_qc, "#000000", 0.52).name()
            disabled_button = blend_colors(bg_qc, "#FFFFFF", 0.04).name()
            disabled_base = blend_colors(bg_qc, "#000000", 0.14).name()
            disabled_highlight = blend_colors(bg_qc, "#FFFFFF", 0.09).name()
        else:
            surface_base_qc = blend_colors(bg_qc, "#FFFFFF", 0.72)
            surface_base = surface_base_qc.name()
            alternate_base = blend_colors(surface_base_qc, bg_qc, 0.55).name()
            button = blend_colors(bg_qc, "#FFFFFF", 0.35).name()
            tooltip_base = blend_colors(bg_qc, "#FFFFFF", 0.85).name()
            light = "#FFFFFF"
            midlight = blend_colors(bg_qc, "#FFFFFF", 0.30).name()
            mid = blend_colors(bg_qc, "#000000", 0.14).name()
            dark = blend_colors(bg_qc, "#000000", 0.24).name()
            shadow = blend_colors(bg_qc, "#000000", 0.42).name()
            disabled_button = blend_colors(bg_qc, "#000000", 0.04).name()
            disabled_base = blend_colors(bg_qc, "#000000", 0.03).name()
            disabled_highlight = blend_colors(bg_qc, "#000000", 0.14).name()
    else:
        window_hex = base.window
        surface_base = base.base
        alternate_base = base.alternate_base
        button = base.button
        tooltip_base = base.tooltip_base
        light = base.light
        midlight = base.midlight
        mid = base.mid
        dark = base.dark
        shadow = base.shadow
        disabled_button = base.disabled_button
        disabled_base = base.disabled_base
        disabled_highlight = base.disabled_highlight

    # 2) Foreground / font color hierarchy
    if text_color is not None:
        text_qc = QColor(text_color)
        if not text_qc.isValid():
            raise ValueError(f"Invalid text color: {text_color!r}")
    else:
        text_qc = QColor(base.window_text if is_dark_bg else "#1F2937")

    custom_text = custom_bg or text_qc.name().lower() != QColor(base.window_text).name().lower()
    if custom_text:
        window_text = text_qc.name()
        text_hex = text_qc.name()
        button_text = text_qc.name()
        tooltip_text = text_qc.name()
        placeholder_text = blend_colors(bg_qc, text_qc, 0.50).name()
        disabled_text = blend_colors(bg_qc, text_qc, 0.44).name()
    else:
        window_text = base.window_text
        text_hex = base.text
        button_text = base.button_text
        tooltip_text = base.tooltip_text
        placeholder_text = base.placeholder_text
        disabled_text = base.disabled_text

    # 3) Accent (key_color) and Selection (selection_color or fallback to accent)
    accent = (
        ensure_dark_bg_visibility(raw_key, min_luminance=0.14)
        if is_dark_bg
        else ensure_light_bg_visibility(raw_key, max_luminance=0.45)
    )

    if selection_color is not None:
        raw_selection = QColor(selection_color)
        if not raw_selection.isValid():
            raise ValueError(f"Invalid selection color: {selection_color!r}")
        highlight = (
            ensure_dark_bg_visibility(raw_selection, min_luminance=0.10)
            if is_dark_bg
            else ensure_light_bg_visibility(raw_selection, max_luminance=0.50)
        )
    else:
        highlight = accent

    highlighted_text = contrasting_text_color(highlight)
    inactive_highlight = blend_colors(bg_qc, highlight, 0.34 if is_dark_bg else 0.24)
    inactive_highlighted_text = contrasting_text_color(
        inactive_highlight,
        light=window_text if is_dark_bg else "#FFFFFF",
        dark=window_text if not is_dark_bg else "#111318",
    )

    link = (
        ensure_dark_bg_visibility(raw_key, min_luminance=0.28)
        if is_dark_bg
        else ensure_light_bg_visibility(raw_key, max_luminance=0.26)
    )
    link_visited = blend_colors(link, "#7C3AED" if not is_dark_bg else "#C084FC", 0.35)

    # 4) Icon theme color
    if icon_color_mode == "neutral":
        icon_hex: str | None = None
    elif icon_color_mode == "tinted":
        icon_hex = blend_colors(text_qc, accent, 0.34).name()
    elif icon_color_mode == "key_color":
        icon_color = (
            ensure_dark_bg_visibility(raw_key, min_luminance=0.22)
            if is_dark_bg
            else ensure_light_bg_visibility(raw_key, max_luminance=0.30)
        )
        icon_hex = icon_color.name()
    elif icon_color_mode == "custom":
        if custom_icon_color is not None and QColor(custom_icon_color).isValid():
            icon_hex = QColor(custom_icon_color).name()
        else:
            icon_hex = None
    else:
        raise ValueError(f"Unsupported icon_color_mode: {icon_color_mode!r}")

    return replace(
        base,
        window=window_hex,
        base=surface_base,
        alternate_base=alternate_base,
        button=button,
        tooltip_base=tooltip_base,
        window_text=window_text,
        text=text_hex,
        button_text=button_text,
        tooltip_text=tooltip_text,
        placeholder_text=placeholder_text,
        bright_text="#DC2626" if not is_dark_bg else base.bright_text,
        light=light,
        midlight=midlight,
        mid=mid,
        dark=dark,
        shadow=shadow,
        highlight=highlight.name(),
        highlighted_text=highlighted_text.name(),
        inactive_highlight=inactive_highlight.name(),
        inactive_highlighted_text=inactive_highlighted_text.name(),
        accent=accent.name(),
        link=link.name(),
        link_visited=link_visited.name(),
        disabled_text=disabled_text,
        disabled_button=disabled_button,
        disabled_base=disabled_base,
        disabled_highlight=disabled_highlight,
        icon=icon_hex,
    )
