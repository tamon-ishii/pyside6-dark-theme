"""PySide6 QPalette-based dark theme, key-color manager, settings dialog, and SVG pictogram icons."""

from .color_utils import (
    blend_colors,
    contrasting_text_color,
    derive_dark_colors,
    ensure_dark_bg_visibility,
    relative_luminance,
)
from .dark_theme import DarkThemeColors, apply_dark_theme, build_dark_palette
from .settings_dialog import (
    DEFAULT_KEY_COLOR_PRESETS,
    ThemeSettingsDialog,
    open_color_settings_dialog,
)
from .svg_icon import SvgPictogramIcon, create_app_badge_icon
from .theme_manager import IconColorMode, ThemeConfig, ThemeManager, init_theme

__all__ = [
    "DEFAULT_KEY_COLOR_PRESETS",
    "DarkThemeColors",
    "IconColorMode",
    "SvgPictogramIcon",
    "ThemeConfig",
    "ThemeManager",
    "ThemeSettingsDialog",
    "apply_dark_theme",
    "blend_colors",
    "build_dark_palette",
    "contrasting_text_color",
    "create_app_badge_icon",
    "derive_dark_colors",
    "ensure_dark_bg_visibility",
    "init_theme",
    "open_color_settings_dialog",
    "relative_luminance",
]
