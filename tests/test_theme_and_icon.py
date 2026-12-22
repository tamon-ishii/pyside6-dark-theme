"""Automated tests for QPalette dark theme and SvgPictogramIcon."""

from __future__ import annotations

import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtGui import QAction, QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QListWidgetItem, QPushButton

from pyside6_dark_theme import DarkThemeColors, SvgPictogramIcon, apply_dark_theme, build_dark_palette

SOLID_SQUARE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <rect x="2" y="2" width="20" height="20" fill="#000000"/>
</svg>
"""


class DarkThemeAndSvgIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        SvgPictogramIcon.reset_theme_color()
        SvgPictogramIcon.clear_cache()

    def tearDown(self) -> None:
        SvgPictogramIcon.reset_theme_color()
        SvgPictogramIcon.clear_cache()

    def test_build_dark_palette_rewrites_roles(self) -> None:
        base = self.app.palette()
        colors = DarkThemeColors(window="#101216", highlight="#22C55E")
        dark = build_dark_palette(base, colors=colors)

        self.assertEqual(
            dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
            QColor("#101216"),
        )
        self.assertEqual(
            dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText),
            QColor(colors.window_text),
        )
        self.assertEqual(
            dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Base),
            QColor(colors.base),
        )
        self.assertEqual(
            dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
            QColor("#22C55E"),
        )
        self.assertEqual(
            dark.color(QPalette.ColorGroup.Inactive, QPalette.ColorRole.Highlight),
            QColor(colors.inactive_highlight),
        )
        self.assertEqual(
            dark.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText),
            QColor(colors.disabled_text),
        )

    def test_apply_dark_theme_updates_app_palette_style_and_icon_theme(self) -> None:
        theme_icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
        custom_icon = SvgPictogramIcon(
            SOLID_SQUARE_SVG,
            color="#F87171",
            sizes=(24,),
            device_pixel_ratio=1.0,
        )

        colors = DarkThemeColors(icon="#94A3B8")
        applied = apply_dark_theme(self.app, colors=colors, use_fusion_style=True)

        self.assertEqual(self.app.style().objectName().lower(), "fusion")
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
            applied.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Button),
            QColor(colors.button),
        )
        # Theme-following icon synced with DarkThemeColors.icon; per-icon override preserved
        self.assertEqual(theme_icon.color, QColor("#94A3B8"))
        self.assertEqual(theme_icon.disabled_color, QColor(colors.disabled_text))
        self.assertEqual(custom_icon.color, QColor("#F87171"))

    def test_icon_theme_color_updates_followers_while_per_icon_override_wins(self) -> None:
        SvgPictogramIcon.set_theme_color("#CBD5E1")

        follower = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
        override = SvgPictogramIcon(
            SOLID_SQUARE_SVG,
            color="#F87171",
            sizes=(24,),
            device_pixel_ratio=1.0,
        )

        btn_follower = QPushButton()
        btn_override = QPushButton()
        follower.bind(btn_follower)
        override.bind(btn_override)

        self.assertTrue(follower.uses_theme_color)
        self.assertFalse(override.uses_theme_color)
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#CBD5E1"))
        self.assertEqual(btn_override.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))

        # Change shared theme color -> follower updates automatically, override stays red
        SvgPictogramIcon.set_theme_color("#38BDF8")
        self.assertEqual(follower.color, QColor("#38BDF8"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
        self.assertEqual(override.color, QColor("#F87171"))
        self.assertEqual(btn_override.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))

        # Give follower an explicit override -> subsequent theme changes no longer affect it
        follower.set_color("#10B981")
        self.assertFalse(follower.uses_theme_color)
        SvgPictogramIcon.set_theme_color("#F59E0B")
        self.assertEqual(follower.color, QColor("#10B981"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))

        # Reset override -> immediately picks up current theme color (#F59E0B)
        follower.reset_to_theme()
        self.assertTrue(follower.uses_theme_color)
        self.assertEqual(follower.color, QColor("#F59E0B"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

    def test_svg_icon_renders_exact_color_and_recolors_at_runtime(self) -> None:
        icon = SvgPictogramIcon(
            SOLID_SQUARE_SVG,
            color="#FF3366",
            disabled_color="#445566",
            sizes=(24,),
            device_pixel_ratio=1.0,
        )

        # Verify initial Normal and Disabled pixels
        normal_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
        self.assertEqual(normal_img.pixelColor(12, 12), QColor("#FF3366"))
        self.assertEqual(normal_img.pixelColor(0, 0).alpha(), 0)

        disabled_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Disabled).toImage()
        self.assertEqual(disabled_img.pixelColor(12, 12), QColor("#445566"))

        # Bind to a button, action, and list item, then recolor at runtime
        button = QPushButton()
        action = QAction()
        list_item = QListWidgetItem("Item")
        icon.bind(button).bind(action).bind(list_item)

        icon.set_color("#00CC99")
        self.assertEqual(icon.color, QColor("#00CC99"))

        btn_img = button.icon().pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
        act_img = action.icon().pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
        item_img = list_item.icon().pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
        self.assertEqual(btn_img.pixelColor(12, 12), QColor("#00CC99"))
        self.assertEqual(act_img.pixelColor(12, 12), QColor("#00CC99"))
        self.assertEqual(item_img.pixelColor(12, 12), QColor("#00CC99"))

    def test_svg_icon_loads_from_file_and_applies_palette(self) -> None:
        tmp_svg = Path("/tmp/test_pictogram_icon.svg")
        tmp_svg.write_text(SOLID_SQUARE_SVG, encoding="utf-8")
        try:
            dark = build_dark_palette()
            icon = SvgPictogramIcon.from_palette(tmp_svg, dark, sizes=(24,), device_pixel_ratio=1.0)

            normal_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
            disabled_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Disabled).toImage()
            selected_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Selected).toImage()

            self.assertEqual(
                normal_img.pixelColor(12, 12),
                dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText),
            )
            self.assertEqual(
                disabled_img.pixelColor(12, 12),
                dark.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText),
            )
            self.assertEqual(
                selected_img.pixelColor(12, 24 - 12),
                dark.color(QPalette.ColorGroup.Active, QPalette.ColorRole.HighlightedText),
            )
        finally:
            tmp_svg.unlink(missing_ok=True)

    def test_recolored_returns_independent_copy(self) -> None:
        original = SvgPictogramIcon(SOLID_SQUARE_SVG, color="#112233", sizes=(24,), device_pixel_ratio=1.0)
        copy = original.recolored("#AABBCC")

        self.assertEqual(original.color, QColor("#112233"))
        self.assertEqual(copy.color, QColor("#AABBCC"))
        self.assertEqual(original.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#112233"))
        self.assertEqual(copy.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#AABBCC"))

    def test_invalid_svg_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            SvgPictogramIcon("<svg><broken")


if __name__ == "__main__":
    unittest.main()
