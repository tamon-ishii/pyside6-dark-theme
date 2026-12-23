"""PySide6 dark theme built purely by rewriting a QPalette (no custom painting)."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class DarkThemeColors:
    """Color tokens used to rewrite a QPalette into a dark theme."""

    # Surfaces
    window: str = "#1E1F22"
    base: str = "#16171A"
    alternate_base: str = "#23252A"
    button: str = "#2B2D31"
    tooltip_base: str = "#2D3036"

    # Foreground / text
    window_text: str = "#E8EAED"
    text: str = "#E8EAED"
    button_text: str = "#E8EAED"
    tooltip_text: str = "#F1F3F4"
    placeholder_text: str = "#7D828C"
    bright_text: str = "#FF6B6B"

    # Bevels, borders, and separators (important for Fusion style)
    light: str = "#3C3F46"
    midlight: str = "#33363C"
    mid: str = "#26282C"
    dark: str = "#18191C"
    shadow: str = "#0E0F11"

    # Selection & accent
    highlight: str = "#3B82F6"
    highlighted_text: str = "#FFFFFF"
    inactive_highlight: str = "#334155"
    inactive_highlighted_text: str = "#E2E8F0"
    accent: str = "#3B82F6"

    # Links
    link: str = "#60A5FA"
    link_visited: str = "#A78BFA"

    # Disabled states
    disabled_text: str = "#6E737D"
    disabled_button: str = "#232529"
    disabled_base: str = "#1B1C20"
    disabled_highlight: str = "#2C2F36"

    # Shared SVG icon theme color (None = follow window_text / QPalette)
    icon: str | None = None


def build_dark_palette(
    base_palette: QPalette | None = None,
    colors: DarkThemeColors | None = None,
) -> QPalette:
    """Take an existing QPalette (or the current application palette) and rewrite it for dark mode.

    No custom painting, QProxyStyle, or QSS overrides are used.
    """
    if base_palette is None:
        app = QApplication.instance()
        palette = QPalette(app.palette()) if isinstance(app, QApplication) else QPalette()
    else:
        palette = QPalette(base_palette)

    c = colors or DarkThemeColors()

    active = QPalette.ColorGroup.Active
    inactive = QPalette.ColorGroup.Inactive
    disabled = QPalette.ColorGroup.Disabled
    role = QPalette.ColorRole

    # Common roles applied to Active and Inactive groups
    common_roles: dict[QPalette.ColorRole, str] = {
        role.Window: c.window,
        role.WindowText: c.window_text,
        role.Base: c.base,
        role.AlternateBase: c.alternate_base,
        role.ToolTipBase: c.tooltip_base,
        role.ToolTipText: c.tooltip_text,
        role.PlaceholderText: c.placeholder_text,
        role.Text: c.text,
        role.Button: c.button,
        role.ButtonText: c.button_text,
        role.BrightText: c.bright_text,
        role.Light: c.light,
        role.Midlight: c.midlight,
        role.Mid: c.mid,
        role.Dark: c.dark,
        role.Shadow: c.shadow,
        role.Link: c.link,
        role.LinkVisited: c.link_visited,
    }

    for group in (active, inactive):
        for color_role, hex_color in common_roles.items():
            palette.setColor(group, color_role, QColor(hex_color))

    # Active vs Inactive selection colors
    palette.setColor(active, role.Highlight, QColor(c.highlight))
    palette.setColor(active, role.HighlightedText, QColor(c.highlighted_text))
    palette.setColor(inactive, role.Highlight, QColor(c.inactive_highlight))
    palette.setColor(inactive, role.HighlightedText, QColor(c.inactive_highlighted_text))

    # Disabled group roles
    disabled_roles: dict[QPalette.ColorRole, str] = {
        role.Window: c.window,
        role.WindowText: c.disabled_text,
        role.Base: c.disabled_base,
        role.AlternateBase: c.window,
        role.ToolTipBase: c.tooltip_base,
        role.ToolTipText: c.disabled_text,
        role.PlaceholderText: c.disabled_text,
        role.Text: c.disabled_text,
        role.Button: c.disabled_button,
        role.ButtonText: c.disabled_text,
        role.BrightText: c.disabled_text,
        role.Light: c.mid,
        role.Midlight: c.mid,
        role.Mid: c.dark,
        role.Dark: c.shadow,
        role.Shadow: c.shadow,
        role.Highlight: c.disabled_highlight,
        role.HighlightedText: c.disabled_text,
        role.Link: c.disabled_text,
        role.LinkVisited: c.disabled_text,
    }

    for color_role, hex_color in disabled_roles.items():
        palette.setColor(disabled, color_role, QColor(hex_color))

    # Qt 6.6+ introduced QPalette.ColorRole.Accent
    accent_role = getattr(role, "Accent", None)
    if accent_role is not None:
        palette.setColor(active, accent_role, QColor(c.accent))
        palette.setColor(inactive, accent_role, QColor(c.inactive_highlight))
        palette.setColor(disabled, accent_role, QColor(c.disabled_highlight))

    return palette


def apply_dark_theme(
    app: QApplication,
    colors: DarkThemeColors | None = None,
    *,
    use_fusion_style: bool = True,
    set_color_scheme: bool = True,
    sync_icon_theme: bool = True,
) -> QPalette:
    """Apply the QPalette-based dark theme to a QApplication.

    Args:
        app: Target QApplication instance.
        colors: Optional custom color tokens.
        use_fusion_style: Switch to Qt's built-in "Fusion" style before fetching
            and rewriting the palette so QPalette colors are respected consistently
            across Windows, macOS, and Linux without custom painting.
        set_color_scheme: Also hint Qt 6.5+ styleHints().setColorScheme(Dark)
            when available.
        sync_icon_theme: Sync ``SvgPictogramIcon``'s shared theme color with the
            rewritten dark palette (or ``colors.icon`` if specified). Icons with
            per-icon color overrides keep their individual colors.

    Returns:
        The rewritten dark QPalette that was applied to the application.
    """
    if use_fusion_style:
        app.setStyle("Fusion")

    # Fetch the current palette and rewrite it
    dark_palette = build_dark_palette(app.palette(), colors=colors)

    if set_color_scheme:
        style_hints = app.styleHints()
        color_scheme_enum = getattr(Qt, "ColorScheme", None)
        if (
            style_hints is not None
            and color_scheme_enum is not None
            and hasattr(style_hints, "setColorScheme")
        ):
            from .color_utils import relative_luminance

            window_color = dark_palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window)
            scheme = (
                color_scheme_enum.Dark
                if relative_luminance(window_color) < 0.35
                else color_scheme_enum.Light
            )
            style_hints.setColorScheme(scheme)

    app.setPalette(dark_palette)

    if sync_icon_theme:
        from .svg_icon import SvgPictogramIcon

        SvgPictogramIcon.set_theme_palette(
            dark_palette,
            color_override=colors.icon if colors is not None else None,
        )

    return dark_palette


apply_theme = apply_dark_theme
