"""PySide6 QPalette-based dark theme and runtime-recolorable SVG pictogram icon."""

from .dark_theme import DarkThemeColors, apply_dark_theme, build_dark_palette
from .svg_icon import SvgPictogramIcon

__all__ = [
    "DarkThemeColors",
    "SvgPictogramIcon",
    "apply_dark_theme",
    "build_dark_palette",
]
