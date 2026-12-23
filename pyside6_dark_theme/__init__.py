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
from .svg_bundle import (
    DEFAULT_ICO_SIZES,
    ExportIconFormat,
    clear_registered_svg_zips,
    clear_used_svgs,
    export_icon_to_ico,
    export_svg_bytes_to_ico,
    export_used_icons,
    export_used_svgs_to_zip,
    is_zip_svg_uri,
    list_registered_svg_zips,
    list_used_svgs,
    register_svg_zip,
    unregister_svg_zip,
)
from .svg_icon import SvgPictogramIcon, create_app_badge_icon
from .theme_manager import (
    THEME_PRESETS,
    IconColorMode,
    ThemeConfig,
    ThemeManager,
    ThemePreset,
    get_theme_preset,
    init_theme,
    list_theme_presets,
)

__all__ = [
    "DEFAULT_ICO_SIZES",
    "DEFAULT_KEY_COLOR_PRESETS",
    "DarkThemeColors",
    "ExportIconFormat",
    "IconColorMode",
    "SvgPictogramIcon",
    "THEME_PRESETS",
    "ThemeConfig",
    "ThemeManager",
    "ThemePreset",
    "ThemeSettingsDialog",
    "apply_dark_theme",
    "blend_colors",
    "build_dark_palette",
    "clear_registered_svg_zips",
    "clear_used_svgs",
    "contrasting_text_color",
    "create_app_badge_icon",
    "derive_dark_colors",
    "ensure_dark_bg_visibility",
    "export_icon_to_ico",
    "export_svg_bytes_to_ico",
    "export_used_icons",
    "export_used_svgs_to_zip",
    "get_theme_preset",
    "init_theme",
    "is_zip_svg_uri",
    "list_registered_svg_zips",
    "list_theme_presets",
    "list_used_svgs",
    "open_color_settings_dialog",
    "register_svg_zip",
    "relative_luminance",
    "unregister_svg_zip",
]
