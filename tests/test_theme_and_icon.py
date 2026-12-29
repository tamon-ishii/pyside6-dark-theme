"""Automated tests for QPalette dark theme, ThemeManager, ThemeSettingsDialog, and SvgPictogramIcon."""

from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import random
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QSize
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBox,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from pyside6_dark_theme import (
    __version__,
    DarkThemeColors,
    SvgPictogramIcon,
    THEME_PRESETS,
    ThemeConfig,
    ThemeManager,
    ThemeSettingsDialog,
    apply_dark_theme,
    bind_ui_icons,
    build_dark_palette,
    clear_registered_svg_zips,
    clear_used_svgs,
    contrasting_text_color,
    create_app_badge_icon,
    derive_dark_colors,
    export_icon_to_ico,
    export_used_icons,
    export_used_svgs_to_zip,
    extract_ui_svg_map,
    generate_random_theme_config,
    get_bound_ui_icons,
    get_theme_preset,
    init_theme,
    list_registered_svg_zips,
    list_theme_presets,
    list_used_svgs,
    load_ui,
    open_color_settings_dialog,
    register_svg_zip,
    relative_luminance,
)

SOLID_SQUARE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <rect x="2" y="2" width="20" height="20" fill="#000000"/>
</svg>
"""

SOLID_CIRCLE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <circle cx="12" cy="12" r="10" fill="#000000"/>
</svg>
"""


class DarkThemeAndSvgIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        SvgPictogramIcon.reset_theme_color()
        SvgPictogramIcon.clear_cache()
        clear_registered_svg_zips()
        clear_used_svgs()

    def tearDown(self) -> None:
        SvgPictogramIcon.reset_theme_color()
        SvgPictogramIcon.clear_cache()
        clear_registered_svg_zips()
        clear_used_svgs()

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

        SvgPictogramIcon.set_theme_color("#38BDF8")
        self.assertEqual(follower.color, QColor("#38BDF8"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
        self.assertEqual(override.color, QColor("#F87171"))
        self.assertEqual(btn_override.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))

        follower.set_color("#10B981")
        self.assertFalse(follower.uses_theme_color)
        SvgPictogramIcon.set_theme_color("#F59E0B")
        self.assertEqual(follower.color, QColor("#10B981"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))

        follower.reset_to_theme()
        self.assertTrue(follower.uses_theme_color)
        self.assertEqual(follower.color, QColor("#F59E0B"))
        self.assertEqual(btn_follower.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

    def test_bind_tab_tracks_page_even_after_tab_reordering_and_bind_callback(self) -> None:
        tabs = QTabWidget()
        page_a = QWidget()
        page_b = QWidget()
        tabs.addTab(page_a, "A")
        tabs.addTab(page_b, "B")

        icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
        icon.bind_tab(tabs, page_b)

        seen_colors: list[str] = []
        owner = QWidget()
        icon.bind_callback(owner, lambda ic: seen_colors.append(ic.color.name()))

        # Insert a new tab at index 0 so page_b shifts from index 1 -> 2
        tabs.insertTab(0, QWidget(), "NewFirst")
        self.assertEqual(tabs.indexOf(page_b), 2)

        SvgPictogramIcon.set_theme_color("#10B981")
        tab_img = tabs.tabIcon(2).pixmap(24, 24).toImage()
        self.assertEqual(tab_img.pixelColor(12, 12), QColor("#10B981"))
        self.assertEqual(seen_colors[-1], "#10b981")

    def test_derive_dark_colors_and_wcag_contrast(self) -> None:
        # Bright yellow key color must pick dark text for readability
        yellow = derive_dark_colors("#FACC15", icon_color_mode="key_color")
        self.assertEqual(QColor(yellow.highlighted_text), QColor("#111318"))
        self.assertEqual(QColor(yellow.icon), QColor("#FACC15"))

        # Deep blue key color picks white text
        blue = derive_dark_colors("#2563EB", icon_color_mode="neutral")
        self.assertEqual(QColor(blue.highlighted_text), QColor("#FFFFFF"))
        self.assertIsNone(blue.icon)

        # Near-black key color is lifted so highlight remains visible on dark surface
        very_dark = derive_dark_colors("#050505", icon_color_mode="tinted")
        self.assertGreaterEqual(relative_luminance(very_dark.highlight), 0.13)
        self.assertIsNotNone(very_dark.icon)

        # Custom icon color mode uses custom_icon_color
        custom = derive_dark_colors("#3B82F6", icon_color_mode="custom", custom_icon_color="#F472B6")
        self.assertEqual(QColor(custom.icon), QColor("#F472B6"))

    def test_create_app_badge_icon_two_layer_rendering(self) -> None:
        # Bright yellow badge -> dark pictogram foreground
        badge_yellow = create_app_badge_icon(
            SOLID_SQUARE_SVG,
            "#FACC15",
            sizes=(48,),
            device_pixel_ratio=1.0,
        )
        img_y = badge_yellow.pixmap(48, 48).toImage()
        self.assertEqual(img_y.pixelColor(4, 24), QColor("#FACC15"))  # badge background
        self.assertEqual(img_y.pixelColor(24, 24), contrasting_text_color("#FACC15"))  # center pictogram

        # Dark blue badge -> white pictogram foreground
        badge_blue = create_app_badge_icon(
            SOLID_SQUARE_SVG,
            "#1D4ED8",
            sizes=(48,),
            device_pixel_ratio=1.0,
        )
        img_b = badge_blue.pixmap(48, 48).toImage()
        self.assertEqual(img_b.pixelColor(4, 24), QColor("#1D4ED8"))
        self.assertEqual(img_b.pixelColor(24, 24), QColor("#FFFFFF"))

    def test_theme_manager_and_settings_dialog_local_preview_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = str(Path(tmpdir) / "theme.ini")
            settings = QSettings(ini_path, QSettings.Format.IniFormat)

            manager = ThemeManager(
                self.app,
                config=ThemeConfig(key_color="#3B82F6", icon_color_mode="tinted"),
                app_icon_svg=SOLID_SQUARE_SVG,
                settings=settings,
            )

            theme_icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
            override_icon = SvgPictogramIcon(
                SOLID_SQUARE_SVG,
                color="#F87171",
                sizes=(24,),
                device_pixel_ratio=1.0,
            )
            btn_theme = QPushButton()
            btn_override = QPushButton()
            theme_icon.bind(btn_theme)
            override_icon.bind(btn_override)

            emitted: list[ThemeConfig] = []
            manager.theme_changed.connect(lambda cfg, _pal: emitted.append(cfg))

            dialog = ThemeSettingsDialog(manager, debounce_ms=0)
            initial_live_icon_color = theme_icon.color

            # Update draft in dialog -> local preview updates, live app & icons remain untouched
            draft = ThemeConfig(key_color="#10B981", icon_color_mode="key_color", recolor_app_icon=True)
            dialog.set_draft_config(draft, immediate=True)

            self.assertEqual(QColor(manager.config.key_color), QColor("#3B82F6"))
            self.assertEqual(theme_icon.color, initial_live_icon_color)
            self.assertEqual(len(emitted), 0)
            self.assertEqual(
                dialog._preview_group.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
                QColor(manager.build_preview_colors(draft).highlight),
            )

            # Commit changes -> live app, bound theme icon, app icon, and QSettings all update
            dialog.apply_changes()

            self.assertEqual(manager.config, draft)
            self.assertEqual(len(emitted), 1)
            self.assertEqual(
                self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
                QColor("#10B981"),
            )
            self.assertEqual(theme_icon.color, QColor("#10B981"))
            self.assertEqual(btn_theme.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            # Per-icon override still wins!
            self.assertEqual(override_icon.color, QColor("#F87171"))
            self.assertEqual(btn_override.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))
            # App window icon updated to 2-layer emerald badge
            self.assertIsNotNone(manager.app_icon)
            self.assertFalse(self.app.windowIcon().isNull())

            # Reload from QSettings verifies persistence
            settings.sync()
            restored = ThemeConfig.load_from_settings(settings)
            self.assertEqual(restored, draft)

    def test_svg_icon_renders_exact_color_and_recolors_at_runtime(self) -> None:
        icon = SvgPictogramIcon(
            SOLID_SQUARE_SVG,
            color="#FF3366",
            disabled_color="#445566",
            sizes=(24,),
            device_pixel_ratio=1.0,
        )

        normal_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Normal).toImage()
        self.assertEqual(normal_img.pixelColor(12, 12), QColor("#FF3366"))
        self.assertEqual(normal_img.pixelColor(0, 0).alpha(), 0)

        disabled_img = icon.pixmap(QSize(24, 24), QIcon.Mode.Disabled).toImage()
        self.assertEqual(disabled_img.pixelColor(12, 12), QColor("#445566"))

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
                selected_img.pixelColor(12, 12),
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

    def test_dict_export_and_load_roundtrip_and_fallback(self) -> None:
        manager = ThemeManager(
            self.app,
            config_dict={
                "key_color": "#F97316",
                "background_color": "#1A1B26",
                "text_color": "#C0CAF5",
                "selection_color": "#7C3AED",
                "icon_color_mode": "custom",
                "custom_icon_color": "#38BDF8",
                "recolor_app_icon": False,
            },
            app_icon_svg=SOLID_SQUARE_SVG,
        )

        exported = manager.to_dict()
        # Must be pure JSON-serializable primitives
        serialized = json.dumps(exported)
        reloaded_dict = json.loads(serialized)

        self.assertEqual(
            reloaded_dict,
            {
                "key_color": "#f97316",
                "background_color": "#1a1b26",
                "text_color": "#c0caf5",
                "selection_color": "#7c3aed",
                "icon_color_mode": "custom",
                "custom_icon_color": "#38bdf8",
                "recolor_app_icon": False,
            },
        )

        # Load a new dict at runtime -> palette and theme icon update immediately
        icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
        manager.load_dict(
            {
                "key_color": "#10B981",
                "background_color": "#16201C",
                "text_color": "#E6F2EC",
                "selection_color": "#059669",
                "icon_color_mode": "key_color",
                "recolor_app_icon": True,
            }
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
            QColor("#16201C"),
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText),
            QColor("#E6F2EC"),
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
            QColor("#059669"),
        )
        self.assertEqual(icon.color, QColor("#10B981"))

        # Malformed/unknown keys fall back cleanly without raising
        safe_cfg = manager.load_dict(
            {
                "key_color": "not-a-color",
                "background_color": "bad",
                "text_color": "bad",
                "selection_color": "",
                "icon_color_mode": "invalid_mode",
                "custom_icon_color": "",
                "recolor_app_icon": "false",
                "unknown_extra_field": 123,
            },
            apply=False,
        )
        self.assertEqual(safe_cfg.key_color, "#3b82f6")
        self.assertEqual(safe_cfg.background_color, "#1e1f22")
        self.assertEqual(safe_cfg.text_color, "#e8eaed")
        self.assertIsNone(safe_cfg.selection_color)
        self.assertEqual(safe_cfg.icon_color_mode, "tinted")
        self.assertIsNone(safe_cfg.custom_icon_color)
        self.assertFalse(safe_cfg.recolor_app_icon)

    def test_eighteen_theme_presets_and_bg_text_selection_customization(self) -> None:
        presets = list_theme_presets()
        dark_presets = list_theme_presets(appearance="dark")
        light_presets = list_theme_presets(appearance="light")
        self.assertEqual(len(presets), 18)
        self.assertEqual(len(THEME_PRESETS), 18)
        self.assertEqual(len(dark_presets), 12)
        self.assertEqual(len(light_presets), 6)

        # Initialize app using a named preset as the application's standard default
        manager = init_theme(self.app, default_preset="nordic_slate")
        nordic = get_theme_preset("nordic_slate")
        self.assertEqual(manager.default_config, nordic)
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
            QColor("#242933"),
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText),
            QColor("#ECEFF4"),
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
            QColor("#5E81AC"),
        )

        # Every built-in dark & light preset must apply cleanly with valid colors
        for preset in presets:
            pal = manager.apply_preset(preset.id)
            self.assertEqual(
                pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
                QColor(preset.config.background_color),
            )
            self.assertEqual(
                pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText),
                QColor(preset.config.text_color),
            )
            win_lum = relative_luminance(pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window))
            if preset.is_dark:
                self.assertLess(win_lum, 0.35)
            else:
                self.assertGreaterEqual(win_lum, 0.35)

        # Verify distinct selection_color vs key_color in Dracula Plum
        manager.apply_preset("dracula_plum")
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
            QColor("#BD93F9"),
        )
        accent_role = getattr(QPalette.ColorRole, "Accent", None)
        if accent_role is not None:
            self.assertEqual(
                self.app.palette().color(QPalette.ColorGroup.Active, accent_role),
                QColor("#FF79C6"),
            )

        # Dialog preset click & local preview reflect background/text/selection without mutating live app
        dlg = ThemeSettingsDialog(manager, debounce_ms=0)
        warm = get_theme_preset("warm_paper")
        dlg._apply_theme_preset_draft(warm)
        self.assertEqual(
            dlg._preview_group.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window),
            QColor("#F7F2E8"),
        )
        # Live app is still Dracula Plum until applied
        self.assertEqual(manager.config.background_color, "#21222c")

        # Unknown preset raises KeyError
        with self.assertRaises(KeyError):
            get_theme_preset("nonexistent_theme")

    def test_light_theme_and_random_theme_generator(self) -> None:
        manager = init_theme(self.app, default_preset="daylight_blue")
        icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)

        # Light theme yields bright window, dark readable text & dark-tinted icon
        self.assertGreater(relative_luminance(manager.config.background_color), 0.7)
        self.assertLess(relative_luminance(manager.config.text_color), 0.2)
        self.assertLess(relative_luminance(icon.color), 0.35)

        # Deterministic random dark & light generation
        rng = random.Random(42)
        rand_dark = generate_random_theme_config(appearance="dark", rng=rng)
        rand_light = generate_random_theme_config(appearance="light", rng=rng)
        self.assertLess(relative_luminance(rand_dark.background_color), 0.35)
        self.assertGreater(relative_luminance(rand_dark.text_color), 0.6)
        self.assertGreaterEqual(relative_luminance(rand_light.background_color), 0.35)
        self.assertLess(relative_luminance(rand_light.text_color), 0.2)

        # Dialog randomize buttons update local draft without touching live app
        dlg = ThemeSettingsDialog(manager, debounce_ms=0)
        generated = dlg.randomize_draft("dark")
        self.assertEqual(dlg.draft_config, generated)
        self.assertLess(relative_luminance(dlg.draft_config.background_color), 0.35)
        # Live app still remains Daylight Blue
        self.assertEqual(manager.config.background_color, "#f3f4f6")

    def test_optional_color_settings_dialog_options_and_helper(self) -> None:
        manager = ThemeManager(
            self.app,
            config_dict={"key_color": "#3B82F6", "icon_color_mode": "tinted"},
        )

        # Dialog visibility options work without error
        compact = ThemeSettingsDialog(
            manager,
            title="Compact Color Picker",
            show_theme_presets=False,
            show_presets=False,
            show_color_fields=False,
            show_icon_mode=False,
            show_app_icon_option=False,
            show_preview=False,
        )
        self.assertEqual(compact.windowTitle(), "Compact Color Picker")
        self.assertTrue(compact._theme_presets_group.isHidden())
        self.assertTrue(compact._presets_widget.isHidden())
        self.assertTrue(compact._surface_fields_widget.isHidden())
        self.assertTrue(compact._selection_fields_widget.isHidden())
        self.assertTrue(compact._icon_mode_combo.isHidden())
        self.assertTrue(compact._app_icon_check.isHidden())
        self.assertTrue(compact._preview_group.isHidden())
        self.assertFalse(compact.has_applied_changes)
        self.assertEqual(compact.draft_dict()["key_color"], "#3b82f6")

        # One-line helper returns updated dict when applied, None when canceled
        def fake_exec_apply(dlg: ThemeSettingsDialog) -> int:
            dlg.set_draft_config(ThemeConfig(key_color="#EC4899", icon_color_mode="key_color"), immediate=True)
            dlg.apply_changes()
            return int(ThemeSettingsDialog.DialogCode.Accepted)

        with patch.object(ThemeSettingsDialog, "exec", fake_exec_apply):
            result = open_color_settings_dialog(manager)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["key_color"], "#ec4899")
        self.assertEqual(result["icon_color_mode"], "key_color")
        self.assertEqual(manager.to_dict(), result)

        with patch.object(ThemeSettingsDialog, "exec", lambda _dlg: int(ThemeSettingsDialog.DialogCode.Rejected)):
            canceled = open_color_settings_dialog(self.app, config_dict=result)
        self.assertIsNone(canceled)

    def test_init_theme_app_defaults_fallback_and_restore_defaults(self) -> None:
        # 1) Without saved settings, init_theme defaults become the app's standard theme
        manager = init_theme(
            self.app,
            default_key_color="#10B981",
            default_icon_color_mode="key_color",
            default_recolor_app_icon=False,
        )
        self.assertEqual(manager.default_config.key_color, "#10b981")
        self.assertEqual(manager.config, manager.default_config)
        self.assertEqual(
            self.app.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight),
            QColor("#10B981"),
        )

        # 2) Partial or malformed loaded dicts fall back to the app's defaults (not library blue)
        loaded = manager.load_dict({"key_color": "invalid-hex", "icon_color_mode": "bad"})
        self.assertEqual(loaded, manager.default_config)

        # 3) Change to a user color, then verify Restore Defaults in dialog & reset_to_defaults()
        manager.load_dict({"key_color": "#F43F5E", "icon_color_mode": "neutral", "recolor_app_icon": True})
        self.assertEqual(manager.config.key_color, "#f43f5e")

        dialog = ThemeSettingsDialog(manager, debounce_ms=0)
        dialog._restore_defaults()
        self.assertEqual(dialog.draft_config, manager.default_config)

        reset_cfg = manager.reset_to_defaults()
        self.assertEqual(reset_cfg, manager.default_config)
        self.assertEqual(manager.config.key_color, "#10b981")
        self.assertFalse(manager.config.recolor_app_icon)

        # 4) Empty QSettings also falls back to app's defaults
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_settings = QSettings(str(Path(tmpdir) / "empty.ini"), QSettings.Format.IniFormat)
            manager2 = init_theme(
                self.app,
                default_key_color="#A855F7",
                default_icon_color_mode="neutral",
                settings=empty_settings,
            )
            self.assertEqual(manager2.config.key_color, "#a855f7")
            self.assertEqual(manager2.config.icon_color_mode, "neutral")

    def test_zip_registration_and_zip_uri_loading(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            default_zip = root / "icons.zip"
            brand_zip = root / "brand.zip"

            with zipfile.ZipFile(default_zip, "w") as zf:
                zf.writestr("settings.svg", SOLID_SQUARE_SVG)
                zf.writestr("actions/save.svg", SOLID_CIRCLE_SVG)
            with zipfile.ZipFile(brand_zip, "w") as zf:
                zf.writestr("logo.svg", SOLID_CIRCLE_SVG)

            # Register default + aliased ZIP archives
            entries = register_svg_zip(default_zip)
            self.assertEqual(entries, ["actions/save.svg", "settings.svg"])
            SvgPictogramIcon.register_zip(brand_zip, alias="brand")

            uris = list_registered_svg_zips()
            self.assertIn("zip://settings.svg", uris)
            self.assertIn("zip://actions/save.svg", uris)
            self.assertIn("zip://brand/logo.svg", uris)

            # Load via zip://, omitted .svg, forgiving zip:/, aliased zip://brand/..., and direct zip!
            icon1 = SvgPictogramIcon("zip://settings.svg", color="#38BDF8", sizes=(24,), device_pixel_ratio=1.0)
            icon2 = SvgPictogramIcon("zip://actions/save", color="#10B981", sizes=(24,), device_pixel_ratio=1.0)
            icon3 = SvgPictogramIcon("zip:/settings.svg", color="#F59E0B", sizes=(24,), device_pixel_ratio=1.0)
            icon4 = SvgPictogramIcon("zip://brand/logo.svg", color="#F43F5E", sizes=(24,), device_pixel_ratio=1.0)
            icon5 = SvgPictogramIcon(f"{default_zip}!settings.svg", color="#A855F7", sizes=(24,), device_pixel_ratio=1.0)

            self.assertEqual(icon1.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(icon2.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(icon3.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))
            self.assertEqual(icon4.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F43F5E"))
            self.assertEqual(icon5.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#A855F7"))

            # Register via init_theme(svg_zips=...) and load app_icon_svg from zip://
            clear_registered_svg_zips()
            manager = init_theme(
                self.app,
                default_key_color="#10B981",
                svg_zips={"brand": brand_zip},
                app_icon_svg="zip://brand/logo.svg",
            )
            self.assertIsNotNone(manager.app_icon)
            self.assertFalse(self.app.windowIcon().isNull())

            # Export 2-layer app icon to multi-size .ico and verify ICO header + count
            app_ico = root / "app.ico"
            manager.export_app_icon_ico(app_ico, sizes=(16, 32, 64))
            ico_bytes = app_ico.read_bytes()
            reserved, ico_type, count = struct.unpack_from("<HHH", ico_bytes, 0)
            self.assertEqual((reserved, ico_type, count), (0, 1, 3))

    def test_export_used_svgs_to_zip_and_icons_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            square_icon = SvgPictogramIcon(
                SOLID_SQUARE_SVG,
                name="ui/square",
                color="#38BDF8",
                sizes=(24,),
                device_pixel_ratio=1.0,
            )
            circle_icon = SvgPictogramIcon(
                SOLID_CIRCLE_SVG,
                name="circle.svg",
                color="#F43F5E",
                sizes=(24,),
                device_pixel_ratio=1.0,
            )

            used = list_used_svgs()
            self.assertEqual(set(used.keys()), {"ui/square.svg", "circle.svg"})

            # 1) Export all used SVGs (+ optional .ico) to ZIP
            exported_zip = root / "used_bundle.zip"
            written = export_used_svgs_to_zip(
                exported_zip,
                include_ico=True,
                ico_color="#10B981",
                ico_sizes=(16, 32),
            )
            self.assertIn("ui/square.svg", written)
            self.assertIn("circle.svg", written)
            self.assertIn("icons/ui/square.ico", written)
            self.assertIn("icons/circle.ico", written)

            # Re-register the exported ZIP and load via zip:// -> full round-trip
            register_svg_zip(exported_zip)
            reloaded = SvgPictogramIcon("zip://ui/square.svg", color="#F59E0B", sizes=(24,), device_pixel_ratio=1.0)
            self.assertEqual(reloaded.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

            # 2) Export all used SVGs to folder as .ico / .png / .svg
            ico_files = export_used_icons(root / "out_ico", format="ico", color="#38BDF8", sizes=(16, 48))
            self.assertEqual(len(ico_files), 2)
            for ico_path in ico_files:
                raw = ico_path.read_bytes()
                self.assertEqual(struct.unpack_from("<HHH", raw, 0), (0, 1, 2))
                # Verify first embedded payload starts with PNG signature
                img_offset = struct.unpack_from("<I", raw, 6 + 12)[0]
                self.assertTrue(raw[img_offset : img_offset + 8].startswith(b"\x89PNG\r\n\x1a\n"))

            png_files = export_used_icons(root / "out_png", format="png", color="#38BDF8", png_size=32)
            self.assertEqual(len(png_files), 2)
            img = QImage(str(root / "out_png" / "ui" / "square.png"))
            self.assertEqual(img.size(), QSize(32, 32))
            self.assertEqual(img.pixelColor(16, 16), QColor("#38BDF8"))

            svg_files = export_used_icons(root / "out_svg", format="svg")
            self.assertEqual(len(svg_files), 2)
            self.assertTrue((root / "out_svg" / "circle.svg").is_file())

            # 3) Single-icon exports (.ico, .png, .svg) + export_icon_to_ico
            single_ico = square_icon.export_ico(root / "single.ico", sizes=(16, 32))
            self.assertEqual(struct.unpack_from("<HHH", single_ico.read_bytes(), 0), (0, 1, 2))
            single_png = circle_icon.export_png(root / "single.png", size=48)
            self.assertEqual(QImage(str(single_png)).pixelColor(24, 24), QColor("#F43F5E"))
            single_svg = circle_icon.export_svg(root / "single.svg")
            self.assertIn(b"<circle", single_svg.read_bytes())

            direct_ico = export_icon_to_ico(square_icon, root / "direct.ico", sizes=(24,))
            self.assertEqual(struct.unpack_from("<HHH", direct_ico.read_bytes(), 0), (0, 1, 1))

    def test_load_ui_and_bind_ui_icons_unified_for_quiloader_and_uic(self) -> None:
        sample_ui_xml = """<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>SampleForm</class>
 <widget class="QWidget" name="SampleForm">
  <widget class="QPushButton" name="btnTheme">
   <property name="text"><string>Theme</string></property>
   <property name="icon">
    <iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset>
   </property>
  </widget>
  <widget class="QPushButton" name="btnDelete">
   <property name="text"><string>Delete</string></property>
   <property name="icon">
    <iconset><normaloff>icons/circle.svg</normaloff>icons/circle.svg</iconset>
   </property>
   <property name="svgIconColor" stdset="0">
    <string>#F87171</string>
   </property>
  </widget>
  <widget class="QTabWidget" name="tabWidget">
   <widget class="QWidget" name="tabHome">
    <attribute name="title"><string>Home</string></attribute>
    <attribute name="icon">
     <iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset>
    </attribute>
   </widget>
  </widget>
  <action name="actionSave">
   <property name="text"><string>Save</string></property>
   <property name="icon">
    <iconset><normaloff>icons/circle.svg</normaloff>icons/circle.svg</iconset>
   </property>
  </action>
 </widget>
</ui>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            icons_dir = root / "icons"
            icons_dir.mkdir()
            (icons_dir / "square.svg").write_text(SOLID_SQUARE_SVG, encoding="utf-8")
            (icons_dir / "circle.svg").write_text(SOLID_CIRCLE_SVG, encoding="utf-8")
            ui_path = root / "sample.ui"
            ui_path.write_text(sample_ui_xml, encoding="utf-8")

            # Verify build-time extraction helper
            extracted = extract_ui_svg_map(ui_path)
            self.assertEqual(
                extracted,
                {
                    "btnTheme": "icons/square.svg",
                    "btnDelete": "icons/circle.svg",
                    "tabHome": "icons/square.svg",
                    "actionSave": "icons/circle.svg",
                },
            )

            # 1) QUiLoader one-line load_ui() with local SVGs + Designer dynamic svgIconColor + color_overrides
            SvgPictogramIcon.set_theme_color("#38BDF8")
            loaded = load_ui(ui_path, color_overrides={"actionSave": "#F59E0B"})
            gc.collect()  # Bound icons must stay alive with loaded widget!

            btn_theme = loaded.findChild(QPushButton, "btnTheme")
            btn_delete = loaded.findChild(QPushButton, "btnDelete")
            tab_widget = loaded.findChild(QTabWidget, "tabWidget")
            act_save = loaded.findChild(QAction, "actionSave")
            assert btn_theme and btn_delete and tab_widget and act_save

            # Theme icon follows #38BDF8, Designer svgIconColor keeps #F87171, color_overrides keeps #F59E0B
            self.assertEqual(btn_theme.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(btn_delete.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))
            self.assertEqual(tab_widget.tabIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(act_save.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

            # Runtime theme change updates theme-following icons & tabs, preserves per-icon overrides
            SvgPictogramIcon.set_theme_color("#10B981")
            self.assertEqual(btn_theme.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(tab_widget.tabIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(btn_delete.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F87171"))
            self.assertEqual(act_save.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

            # Post-bind individual color change via get_bound_ui_icons()
            get_bound_ui_icons(loaded)["btnDelete"].set_color("#C084FC")
            self.assertEqual(btn_delete.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#C084FC"))

            # 2) pyside6-uic style (no .ui file at runtime): dynamic properties svgIcon/svgIconColor + ZIP
            zip_path = root / "dist_icons.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("square.svg", SOLID_SQUARE_SVG)
                zf.writestr("circle.svg", SOLID_CIRCLE_SVG)
            register_svg_zip(zip_path)

            uic_root = QWidget()
            uic_root.setObjectName("UicForm")
            uic_btn = QPushButton(uic_root)
            uic_btn.setObjectName("btnUicTheme")
            uic_btn.setProperty("svgIcon", "icons/square.svg")  # auto-resolved via registered ZIP!

            uic_del = QPushButton(uic_root)
            uic_del.setObjectName("btnUicDelete")
            uic_del.setProperty("svgIcon", "zip://circle.svg")
            uic_del.setProperty("svgIconColor", "#F43F5E")

            uic_extra = QPushButton(uic_root)
            uic_extra.setObjectName("btnUicExtra")

            # Same bind_ui_icons() interface without ui_file!
            bind_ui_icons(uic_root, icons={"btnUicExtra": ("zip://square.svg", "#FACC15")})
            gc.collect()

            self.assertEqual(uic_btn.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(uic_del.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F43F5E"))
            self.assertEqual(uic_extra.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#FACC15"))

            SvgPictogramIcon.set_theme_color("#A855F7")
            self.assertEqual(uic_btn.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#A855F7"))
            self.assertEqual(uic_del.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F43F5E"))
            self.assertEqual(uic_extra.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#FACC15"))

    def test_invalid_svg_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            SvgPictogramIcon("<svg><broken")

    def test_package_version_matches_pyproject(self) -> None:
        pyproject_path = Path(__file__).resolve().parent.parent / "pyproject.toml"
        pyproject_text = pyproject_path.read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', pyproject_text)
        self.assertEqual(__version__, "0.1.1")

    def test_direct_qt_api_passing_updates_live_and_survives_gc(self) -> None:
        """Direct Qt APIs that copy QIcon (addTab, setIcon, addItem, etc.) update live without bind()."""
        SvgPictogramIcon.set_theme_color("#FF0000")

        tabs = QTabWidget()
        tab_page_1 = QWidget()
        tab_page_2 = QWidget()
        btn = QPushButton("Direct")
        tool_btn = QToolButton()
        action = QAction("Act")
        combo = QComboBox()
        list_widget = QListWidget()
        tree = QTreeWidget()
        tree.setColumnCount(2)
        tree_item = QTreeWidgetItem(["Col0", "Col1"])
        tree.addTopLevelItem(tree_item)
        table = QTableWidget(1, 1)
        table_item = QTableWidgetItem("Cell")
        table.setItem(0, 0, table_item)
        toolbox = QToolBox()
        tb_page = QWidget()

        # Pass SvgPictogramIcon directly to standard Qt APIs WITHOUT keeping Python references
        tabs.addTab(tab_page_1, SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0), "Theme")
        tabs.addTab(
            tab_page_2,
            SvgPictogramIcon(SOLID_SQUARE_SVG, color="#0000FF", sizes=(24,), device_pixel_ratio=1.0),
            "Fixed",
        )
        btn.setIcon(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        tool_btn.setIcon(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        action.setIcon(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        combo.addItem(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0), "Item 0")
        list_widget.addItem(
            QListWidgetItem(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0), "Row 0")
        )
        tree_item.setIcon(0, SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        tree_item.setIcon(1, SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        table_item.setIcon(SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0))
        toolbox.addItem(tb_page, SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0), "Box")

        # Also test explicit QIcon copy & per-icon runtime set_color() propagation
        keep_icon = SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0)
        copied_qicon = QIcon(keep_icon)
        btn_single = QPushButton("Single")
        btn_single.setIcon(keep_icon)

        # Force GC cycles after dropping all temporary SvgPictogramIcon objects
        for _ in range(3):
            gc.collect()

        # Show tabs + button and verify actual rendered QTabBar pixels change live!
        tabs.resize(260, 120)
        tabs.show()
        self.app.processEvents()

        def _count_rgb(img: QImage, target: tuple[int, int, int]) -> int:
            r_t, g_t, b_t = target
            count = 0
            for y in range(img.height()):
                for x in range(img.width()):
                    c = img.pixelColor(x, y)
                    if abs(c.red() - r_t) < 20 and abs(c.green() - g_t) < 20 and abs(c.blue() - b_t) < 20:
                        count += 1
            return count

        bar_before = tabs.tabBar().grab().toImage()
        self.assertGreater(_count_rgb(bar_before, (255, 0, 0)), 30)
        self.assertGreater(_count_rgb(bar_before, (0, 0, 255)), 30)
        self.assertEqual(_count_rgb(bar_before, (0, 255, 0)), 0)

        # Change shared theme color -> all theme-following direct-passed icons update immediately
        SvgPictogramIcon.set_theme_color("#00FF00")
        self.app.processEvents()

        bar_after = tabs.tabBar().grab().toImage()
        self.assertEqual(_count_rgb(bar_after, (255, 0, 0)), 0)
        self.assertGreater(_count_rgb(bar_after, (0, 255, 0)), 30)
        self.assertGreater(_count_rgb(bar_after, (0, 0, 255)), 30)  # Fixed tab stays blue

        # Verify pixmap color across every widget type
        self.assertEqual(tabs.tabIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(tabs.tabIcon(1).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#0000FF"))
        self.assertEqual(btn.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(tool_btn.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(action.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(combo.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(list_widget.item(0).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(tree_item.icon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(tree_item.icon(1).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(table_item.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(toolbox.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))
        self.assertEqual(copied_qicon.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#00FF00"))

        # Individual set_color() propagates through both QIcon copy and widget without bind()
        keep_icon.set_color("#F59E0B")
        self.assertEqual(copied_qicon.pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))
        self.assertEqual(btn_single.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))

        # Clean teardown + GC stress
        tabs.close()
        del tabs, btn, tool_btn, action, combo, list_widget, tree, tree_item, table, table_item, toolbox, tb_page
        del btn_single, copied_qicon, keep_icon
        for _ in range(3):
            gc.collect()
        SvgPictogramIcon.set_theme_color("#38BDF8")

    def test_one_liner_bind_and_new_bind_helpers(self) -> None:
        SvgPictogramIcon.set_theme_color("#38BDF8")

        btn = QPushButton("OneLiner")
        SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0).bind(btn)

        tree = QTreeWidget()
        tree.setColumnCount(2)
        t_item = QTreeWidgetItem(["A", "B"])
        tree.addTopLevelItem(t_item)
        SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0).bind(t_item)
        SvgPictogramIcon(SOLID_CIRCLE_SVG, sizes=(24,), device_pixel_ratio=1.0).bind_tree_item(t_item, column=1)

        toolbox = QToolBox()
        page = QWidget()
        toolbox.addItem(page, "Section 1")
        SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0).bind_toolbox(toolbox, page)

        combo = QComboBox()
        combo.addItem("Choice 0")
        SvgPictogramIcon(SOLID_SQUARE_SVG, sizes=(24,), device_pixel_ratio=1.0).bind_combo_item(combo, 0)

        for _ in range(3):
            gc.collect()

        SvgPictogramIcon.set_theme_color("#10B981")
        self.assertEqual(btn.icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
        self.assertEqual(t_item.icon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
        self.assertEqual(t_item.icon(1).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
        self.assertEqual(toolbox.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
        self.assertEqual(combo.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))

    def test_load_ui_list_combo_toolbox_tree_table_and_gc_safety(self) -> None:
        rich_ui_xml = """<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>RichForm</class>
 <widget class="QWidget" name="RichForm">
  <widget class="QListWidget" name="listWidget">
   <item>
    <property name="text"><string>Row 0</string></property>
    <property name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></property>
   </item>
   <item>
    <property name="text"><string>Row 1</string></property>
    <property name="icon"><iconset><normaloff>icons/circle.svg</normaloff>icons/circle.svg</iconset></property>
   </item>
  </widget>
  <widget class="QComboBox" name="comboBox">
   <item>
    <property name="text"><string>Option 0</string></property>
    <property name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></property>
   </item>
  </widget>
  <widget class="QToolBox" name="toolBox">
   <widget class="QWidget" name="boxPage1">
    <attribute name="label"><string>Box 1</string></attribute>
    <attribute name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></attribute>
   </widget>
  </widget>
  <widget class="QTreeWidget" name="treeWidget">
   <column><property name="text"><string>Name</string></property></column>
   <column><property name="text"><string>Status</string></property></column>
   <item>
    <property name="text"><string>Top</string></property>
    <property name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></property>
    <property name="text"><string>OK</string></property>
    <property name="icon"><iconset><normaloff>icons/circle.svg</normaloff>icons/circle.svg</iconset></property>
    <item>
     <property name="text"><string>Child</string></property>
     <property name="text"><string>Done</string></property>
     <property name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></property>
    </item>
   </item>
  </widget>
  <widget class="QTableWidget" name="tableWidget">
   <row><property name="text"><string>R0</string></property></row>
   <column><property name="text"><string>C0</string></property></column>
   <column><property name="text"><string>C1</string></property></column>
   <item row="0" column="1">
    <property name="text"><string>Cell</string></property>
    <property name="icon"><iconset><normaloff>icons/square.svg</normaloff>icons/square.svg</iconset></property>
   </item>
  </widget>
 </widget>
</ui>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            icons_dir = root / "icons"
            icons_dir.mkdir()
            (icons_dir / "square.svg").write_text(SOLID_SQUARE_SVG, encoding="utf-8")
            (icons_dir / "circle.svg").write_text(SOLID_CIRCLE_SVG, encoding="utf-8")
            ui_path = root / "rich.ui"
            ui_path.write_text(rich_ui_xml, encoding="utf-8")

            SvgPictogramIcon.set_theme_color("#38BDF8")
            loaded = load_ui(
                ui_path,
                color_overrides={
                    "listWidget[1]": "#F43F5E",
                    "treeWidget[0]:1": "#F59E0B",
                },
            )
            for _ in range(3):
                gc.collect()

            lw = loaded.findChild(QListWidget, "listWidget")
            cb = loaded.findChild(QComboBox, "comboBox")
            tb = loaded.findChild(QToolBox, "toolBox")
            tw = loaded.findChild(QTreeWidget, "treeWidget")
            table = loaded.findChild(QTableWidget, "tableWidget")
            assert lw and cb and tb and tw and table

            self.assertEqual(lw.item(0).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(lw.item(1).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F43F5E"))
            self.assertEqual(cb.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(tb.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            top_item = tw.topLevelItem(0)
            self.assertEqual(top_item.icon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))
            self.assertEqual(top_item.icon(1).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))
            self.assertEqual(
                top_item.child(0).icon(1).pixmap(24, 24).toImage().pixelColor(12, 12),
                QColor("#38BDF8"),
            )
            self.assertEqual(table.item(0, 1).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#38BDF8"))

            # Change theme color after GC -> all theme-following items update, overrides stay fixed
            del top_item
            gc.collect()
            SvgPictogramIcon.set_theme_color("#10B981")
            self.assertEqual(lw.item(0).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(lw.item(1).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F43F5E"))
            self.assertEqual(cb.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(tb.itemIcon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            top_item_after = tw.topLevelItem(0)
            self.assertEqual(top_item_after.icon(0).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))
            self.assertEqual(top_item_after.icon(1).pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#F59E0B"))
            self.assertEqual(
                top_item_after.child(0).icon(1).pixmap(24, 24).toImage().pixelColor(12, 12),
                QColor("#10B981"),
            )
            self.assertEqual(table.item(0, 1).icon().pixmap(24, 24).toImage().pixelColor(12, 12), QColor("#10B981"))


if __name__ == "__main__":
    unittest.main()
