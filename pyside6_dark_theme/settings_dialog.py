"""Optional color & theme settings dialog with 12 presets and local real-time preview."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .color_utils import relative_luminance
from .svg_icon import SvgPictogramIcon, SvgSource, create_app_badge_icon
from .theme_manager import (
    IconColorMode,
    ThemeConfig,
    ThemeManager,
    ThemePreset,
    generate_random_theme_config,
    list_theme_presets,
)

_SWATCH_DOT_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <circle cx="8" cy="8" r="6" fill="#000000"/>
</svg>
"""

_PREVIEW_APP_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polygon points="12 2 2 7 12 12 22 7 12 2"/>
  <polyline points="2 17 12 22 22 17"/>
  <polyline points="2 12 12 17 22 12"/>
</svg>
"""

_PREVIEW_SETTINGS_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <circle cx="12" cy="12" r="3"/>
  <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33
           1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33
           l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09
           a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33
           h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33
           l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09
           a1.65 1.65 0 0 0-1.51 1z"/>
</svg>
"""

_PREVIEW_STAR_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#000000">
  <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
</svg>
"""

_PREVIEW_TRASH_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polyline points="3 6 5 6 21 6"/>
  <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
  <path d="M10 11v6"/>
  <path d="M14 11v6"/>
</svg>
"""

DEFAULT_KEY_COLOR_PRESETS: tuple[tuple[str, str], ...] = (
    ("Blue", "#3B82F6"),
    ("Cyan", "#06B6D4"),
    ("Emerald", "#10B981"),
    ("Amber", "#F59E0B"),
    ("Orange", "#F97316"),
    ("Rose", "#F43F5E"),
    ("Purple", "#A855F7"),
    ("Pink", "#EC4899"),
)

_ICON_MODE_OPTIONS: tuple[tuple[IconColorMode, str], ...] = (
    ("tinted", "Tinted (Key color gently mixed)"),
    ("neutral", "Neutral (Keep font color)"),
    ("key_color", "Key Color (Match key color)"),
    ("custom", "Custom (Dedicated icon color)"),
)


def _apply_palette_recursively(root: QWidget, palette: QPalette) -> None:
    """Apply a local preview palette to root and all descendant widgets without touching QApplication."""
    root.setPalette(palette)
    for child in root.findChildren(QWidget):
        child.setPalette(palette)


def _create_theme_swatch_icon(bg_hex: str, key_hex: str, sel_hex: str | None = None) -> QIcon:
    """Create a crisp 16x16 multi-color swatch QIcon (background tile + key/selection accent)."""
    dpr = 2.0
    size = 16
    px = round(size * dpr)
    pm = QPixmap(QSize(px, px))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg_rect = QRectF(1.0, 1.0, 14.0, 14.0)
        path = QPainterPath()
        path.addRoundedRect(bg_rect, 3.5, 3.5)
        painter.fillPath(path, QColor(bg_hex))

        # Accent dot in center-right, optional selection accent dot if distinct
        painter.setPen(Qt.PenStyle.NoPen)
        if sel_hex and QColor(sel_hex).name().lower() != QColor(key_hex).name().lower():
            painter.setBrush(QColor(sel_hex))
            painter.drawEllipse(QRectF(3.5, 4.5, 6.0, 6.0))
            painter.setBrush(QColor(key_hex))
            painter.drawEllipse(QRectF(7.0, 5.5, 6.0, 6.0))
        else:
            painter.setBrush(QColor(key_hex))
            painter.drawEllipse(QRectF(4.5, 4.5, 7.0, 7.0))

        # Subtle contrast-aware border so very dark and very light swatches remain distinct
        border_color = QColor(255, 255, 255, 75) if relative_luminance(bg_hex) < 0.35 else QColor(0, 0, 0, 80)
        border_pen = QPen(border_color)
        border_pen.setWidthF(1.0)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    finally:
        painter.end()

    icon = QIcon()
    icon.addPixmap(pm)
    return icon


class ThemeSettingsDialog(QDialog):
    """Optional settings dialog with dark & light presets, randomize, color pickers, and live preview.

    Changes only mutate the local preview sandbox until the user clicks Apply or OK.
    Canceling closes the dialog without disturbing the live application.
    """

    def __init__(
        self,
        theme_manager: ThemeManager,
        parent: QWidget | None = None,
        *,
        title: str = "Theme & Color Settings",
        theme_presets: Sequence[ThemePreset] | None = None,
        presets: Sequence[tuple[str, str]] = DEFAULT_KEY_COLOR_PRESETS,
        preview_app_icon_svg: SvgSource | None = None,
        show_theme_presets: bool = True,
        show_randomize: bool = True,
        show_presets: bool = True,
        show_color_fields: bool = True,
        show_icon_mode: bool = True,
        show_app_icon_option: bool = True,
        show_preview: bool = True,
        debounce_ms: int = 30,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(750, 740 if show_preview else 410)

        self._manager = theme_manager
        self._draft: ThemeConfig = theme_manager.config
        self._preview_app_svg: SvgSource = (
            preview_app_icon_svg or theme_manager.app_icon_svg or _PREVIEW_APP_SVG
        )
        self._show_preview = show_preview
        self._has_applied_changes = False
        self._updating_controls = False

        # Debounce timer keeps color-picker dragging smooth at 60fps
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(max(0, debounce_ms))
        self._preview_timer.timeout.connect(self._render_preview_now)

        root_layout = QVBoxLayout(self)

        # --- Built-in theme presets (Dark & Light tabs) + Randomize controls ---
        resolved_themes = tuple(theme_presets) if theme_presets is not None else tuple(list_theme_presets())
        dark_presets = [p for p in resolved_themes if p.is_dark]
        light_presets = [p for p in resolved_themes if not p.is_dark]

        self._theme_presets_group = QGroupBox(f"Theme Presets ({len(resolved_themes)} Themes)", self)
        presets_outer = QVBoxLayout(self._theme_presets_group)

        def _build_preset_grid_widget(items: Sequence[ThemePreset], columns: int) -> QWidget:
            container = QWidget(self._theme_presets_group)
            grid = QGridLayout(container)
            grid.setContentsMargins(6, 6, 6, 6)
            grid.setSpacing(6)
            for idx, preset in enumerate(items):
                btn = QPushButton(preset.label, container)
                btn.setIconSize(QSize(16, 16))
                btn.setIcon(
                    _create_theme_swatch_icon(
                        preset.config.background_color,
                        preset.config.key_color,
                        preset.config.selection_color,
                    )
                )
                btn.clicked.connect(lambda _=False, cfg=preset.config: self._apply_theme_preset_draft(cfg))
                grid.addWidget(btn, idx // columns, idx % columns)
            return container

        self._preset_tabs = QTabWidget(self._theme_presets_group)
        if dark_presets:
            self._preset_tabs.addTab(_build_preset_grid_widget(dark_presets, 4), f"Dark ({len(dark_presets)})")
        if light_presets:
            self._preset_tabs.addTab(_build_preset_grid_widget(light_presets, 3), f"Light ({len(light_presets)})")
        # Open the tab matching the current draft appearance
        if relative_luminance(self._draft.background_color) >= 0.35 and self._preset_tabs.count() > 1:
            self._preset_tabs.setCurrentIndex(1)
        presets_outer.addWidget(self._preset_tabs)

        self._randomize_widget = QWidget(self._theme_presets_group)
        rand_row = QHBoxLayout(self._randomize_widget)
        rand_row.setContentsMargins(0, 0, 0, 0)
        rand_row.addWidget(QLabel("Auto-Generate:", self._randomize_widget))
        self._btn_randomize_dark = QPushButton("Randomize Dark", self._randomize_widget)
        self._btn_randomize_dark.clicked.connect(lambda: self.randomize_draft("dark"))
        self._btn_randomize_light = QPushButton("Randomize Light", self._randomize_widget)
        self._btn_randomize_light.clicked.connect(lambda: self.randomize_draft("light"))
        rand_row.addWidget(self._btn_randomize_dark)
        rand_row.addWidget(self._btn_randomize_light)
        rand_row.addStretch()

        if show_randomize:
            presets_outer.addWidget(self._randomize_widget)
        else:
            self._randomize_widget.hide()

        if show_theme_presets and resolved_themes:
            root_layout.addWidget(self._theme_presets_group)
        else:
            self._theme_presets_group.hide()

        # --- Fine-grained color & icon settings ---
        config_group = QGroupBox("Color Customization", self)
        form = QFormLayout(config_group)

        # Quick key color swatch bar
        self._presets_widget = QWidget(config_group)
        swatch_row = QHBoxLayout(self._presets_widget)
        swatch_row.setContentsMargins(0, 0, 0, 0)
        for name, hex_color in presets:
            btn = QPushButton(name, self._presets_widget)
            btn.setIconSize(QSize(14, 14))
            btn.setIcon(SvgPictogramIcon(_SWATCH_DOT_SVG, color=hex_color, sizes=(16,)))
            btn.clicked.connect(lambda _=False, c=hex_color: self._on_key_color_changed(c))
            swatch_row.addWidget(btn)
        if show_presets and presets:
            form.addRow("Key Swatches:", self._presets_widget)
        else:
            self._presets_widget.hide()

        # Key Color picker + HEX
        key_row = QHBoxLayout()
        self._key_swatch_icon = SvgPictogramIcon(_SWATCH_DOT_SVG, color=self._draft.key_color, sizes=(16,))
        self._key_pick_btn = QPushButton("Key Color...", self)
        self._key_pick_btn.setIconSize(QSize(16, 16))
        self._key_swatch_icon.bind(self._key_pick_btn)
        self._key_pick_btn.clicked.connect(self._open_key_color_picker)

        self._key_hex_edit = QLineEdit(self._draft.key_color, self)
        self._key_hex_edit.setPlaceholderText(self._manager.default_config.key_color)
        self._key_hex_edit.setMaximumWidth(95)
        self._key_hex_edit.textChanged.connect(self._on_key_hex_edited)

        key_row.addWidget(self._key_pick_btn)
        key_row.addWidget(self._key_hex_edit)
        key_row.addStretch()
        form.addRow("Key Color:", key_row)

        # Background Color & Font Color row (compact side-by-side)
        self._surface_fields_widget = QWidget(config_group)
        surface_row = QHBoxLayout(self._surface_fields_widget)
        surface_row.setContentsMargins(0, 0, 0, 0)

        self._bg_swatch_icon = SvgPictogramIcon(_SWATCH_DOT_SVG, color=self._draft.background_color, sizes=(16,))
        self._bg_pick_btn = QPushButton("Background...", self._surface_fields_widget)
        self._bg_pick_btn.setIconSize(QSize(16, 16))
        self._bg_swatch_icon.bind(self._bg_pick_btn)
        self._bg_pick_btn.clicked.connect(self._open_bg_color_picker)

        self._bg_hex_edit = QLineEdit(self._draft.background_color, self._surface_fields_widget)
        self._bg_hex_edit.setPlaceholderText(self._manager.default_config.background_color)
        self._bg_hex_edit.setMaximumWidth(95)
        self._bg_hex_edit.textChanged.connect(self._on_bg_hex_edited)

        self._text_swatch_icon = SvgPictogramIcon(_SWATCH_DOT_SVG, color=self._draft.text_color, sizes=(16,))
        self._text_pick_btn = QPushButton("Font Color...", self._surface_fields_widget)
        self._text_pick_btn.setIconSize(QSize(16, 16))
        self._text_swatch_icon.bind(self._text_pick_btn)
        self._text_pick_btn.clicked.connect(self._open_text_color_picker)

        self._text_hex_edit = QLineEdit(self._draft.text_color, self._surface_fields_widget)
        self._text_hex_edit.setPlaceholderText(self._manager.default_config.text_color)
        self._text_hex_edit.setMaximumWidth(95)
        self._text_hex_edit.textChanged.connect(self._on_text_hex_edited)

        surface_row.addWidget(self._bg_pick_btn)
        surface_row.addWidget(self._bg_hex_edit)
        surface_row.addSpacing(12)
        surface_row.addWidget(self._text_pick_btn)
        surface_row.addWidget(self._text_hex_edit)
        surface_row.addStretch()

        # Selection Color row (optional link to key color)
        self._selection_fields_widget = QWidget(config_group)
        sel_row = QHBoxLayout(self._selection_fields_widget)
        sel_row.setContentsMargins(0, 0, 0, 0)

        self._sel_follow_key_check = QCheckBox("Follow Key Color", self._selection_fields_widget)
        self._sel_follow_key_check.toggled.connect(self._on_selection_follow_toggled)

        initial_sel = self._draft.selection_color or self._draft.key_color
        self._sel_swatch_icon = SvgPictogramIcon(_SWATCH_DOT_SVG, color=initial_sel, sizes=(16,))
        self._sel_pick_btn = QPushButton("Selection...", self._selection_fields_widget)
        self._sel_pick_btn.setIconSize(QSize(16, 16))
        self._sel_swatch_icon.bind(self._sel_pick_btn)
        self._sel_pick_btn.clicked.connect(self._open_selection_color_picker)

        self._sel_hex_edit = QLineEdit(initial_sel, self._selection_fields_widget)
        self._sel_hex_edit.setMaximumWidth(95)
        self._sel_hex_edit.textChanged.connect(self._on_selection_hex_edited)

        sel_row.addWidget(self._sel_follow_key_check)
        sel_row.addWidget(self._sel_pick_btn)
        sel_row.addWidget(self._sel_hex_edit)
        sel_row.addStretch()

        if show_color_fields:
            form.addRow("Background / Font:", self._surface_fields_widget)
            form.addRow("Selection Color:", self._selection_fields_widget)
        else:
            self._surface_fields_widget.hide()
            self._selection_fields_widget.hide()

        # Icon theme color mode + custom icon color
        self._icon_mode_combo = QComboBox(self)
        for mode_id, label in _ICON_MODE_OPTIONS:
            self._icon_mode_combo.addItem(label, mode_id)
        self._icon_mode_combo.currentIndexChanged.connect(self._on_icon_mode_changed)

        self._custom_icon_container = QWidget(config_group)
        custom_icon_row = QHBoxLayout(self._custom_icon_container)
        custom_icon_row.setContentsMargins(0, 0, 0, 0)
        initial_custom = self._draft.custom_icon_color or "#CBD5E1"
        self._custom_icon_swatch = SvgPictogramIcon(_SWATCH_DOT_SVG, color=initial_custom, sizes=(16,))
        self._custom_icon_btn = QPushButton("Icon Color...", self._custom_icon_container)
        self._custom_icon_btn.setIconSize(QSize(16, 16))
        self._custom_icon_swatch.bind(self._custom_icon_btn)
        self._custom_icon_btn.clicked.connect(self._open_custom_icon_color_picker)

        self._custom_icon_hex = QLineEdit(initial_custom, self._custom_icon_container)
        self._custom_icon_hex.setMaximumWidth(95)
        self._custom_icon_hex.textChanged.connect(self._on_custom_icon_hex_edited)

        custom_icon_row.addWidget(self._icon_mode_combo, 1)
        custom_icon_row.addWidget(self._custom_icon_btn)
        custom_icon_row.addWidget(self._custom_icon_hex)

        if show_icon_mode:
            form.addRow("Icon Theme:", self._custom_icon_container)
        else:
            self._icon_mode_combo.hide()
            self._custom_icon_container.hide()

        # App icon sync checkbox
        self._app_icon_check = QCheckBox("Apply key color to app icon badge", self)
        self._app_icon_check.toggled.connect(self._on_recolor_app_icon_toggled)
        if show_app_icon_option:
            form.addRow("App Icon:", self._app_icon_check)
        else:
            self._app_icon_check.hide()

        root_layout.addWidget(config_group)

        # --- Local real-time preview sandbox ---
        self._preview_group = QGroupBox("Live Preview (Local Sandbox - Not Applied Yet)", self)
        self._preview_group.setAutoFillBackground(True)
        preview_layout = QVBoxLayout(self._preview_group)

        # App icon badge preview row
        app_row = QHBoxLayout()
        self._preview_app_icon_label = QLabel(self._preview_group)
        self._preview_app_icon_label.setFixedSize(44, 44)
        app_title_col = QVBoxLayout()
        self._preview_app_title = QLabel("My PySide6 App (2-Layer Badge Icon)", self._preview_group)
        self._preview_status_label = QLabel("", self._preview_group)
        app_title_col.addWidget(self._preview_app_title)
        app_title_col.addWidget(self._preview_status_label)
        app_row.addWidget(self._preview_app_icon_label)
        app_row.addLayout(app_title_col)
        app_row.addStretch()
        preview_layout.addLayout(app_row)

        # Preview icon buttons (isolated from global theme via explicit initial colors)
        self._pv_icon_settings = SvgPictogramIcon(_PREVIEW_SETTINGS_SVG, color="#E8EAED")
        self._pv_icon_star = SvgPictogramIcon(_PREVIEW_STAR_SVG, color="#E8EAED")
        self._pv_icon_trash = SvgPictogramIcon(_PREVIEW_TRASH_SVG, color="#F87171")

        pv_btn_row = QHBoxLayout()
        self._pv_btn_settings = QPushButton("Theme Icon", self._preview_group)
        self._pv_btn_settings.setIconSize(QSize(18, 18))
        self._pv_icon_settings.bind(self._pv_btn_settings)

        self._pv_btn_disabled = QPushButton("Disabled Icon", self._preview_group)
        self._pv_btn_disabled.setIconSize(QSize(18, 18))
        self._pv_btn_disabled.setEnabled(False)
        self._pv_icon_star.bind(self._pv_btn_disabled)

        self._pv_btn_override = QPushButton("Override Icon (Kept)", self._preview_group)
        self._pv_btn_override.setIconSize(QSize(18, 18))
        self._pv_icon_trash.bind(self._pv_btn_override)

        for btn in (self._pv_btn_settings, self._pv_btn_disabled, self._pv_btn_override):
            pv_btn_row.addWidget(btn)
        preview_layout.addLayout(pv_btn_row)

        pv_input_row = QHBoxLayout()
        pv_line = QLineEdit(self._preview_group)
        pv_line.setPlaceholderText("Input field preview (Background / Font / Placeholder)...")
        pv_check = QCheckBox("Accent Check", self._preview_group)
        pv_check.setChecked(True)
        pv_input_row.addWidget(pv_line, 2)
        pv_input_row.addWidget(pv_check)
        preview_layout.addLayout(pv_input_row)

        pv_meter_row = QHBoxLayout()
        pv_slider = QSlider(Qt.Orientation.Horizontal, self._preview_group)
        pv_slider.setRange(0, 100)
        pv_slider.setValue(68)
        pv_progress = QProgressBar(self._preview_group)
        pv_progress.setRange(0, 100)
        pv_progress.setValue(68)
        pv_slider.valueChanged.connect(pv_progress.setValue)
        pv_meter_row.addWidget(pv_slider, 1)
        pv_meter_row.addWidget(pv_progress, 1)
        preview_layout.addLayout(pv_meter_row)

        self._pv_list = QListWidget(self._preview_group)
        self._pv_list.setAlternatingRowColors(True)
        self._pv_list.setMaximumHeight(86)
        item1 = QListWidgetItem("Selected item (Selection color + auto-contrasting text)")
        self._pv_icon_star.bind(item1)
        self._pv_list.addItem(item1)
        self._pv_list.addItem(QListWidgetItem("AlternateBase row"))
        self._pv_list.addItem(QListWidgetItem("Base row"))
        self._pv_list.setCurrentRow(0)
        preview_layout.addWidget(self._pv_list)

        if show_preview:
            root_layout.addWidget(self._preview_group)
        else:
            self._preview_group.hide()

        # --- Standard dialog buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.RestoreDefaults
            | QDialogButtonBox.StandardButton.Apply
            | QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            self._restore_defaults
        )
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply_changes)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root_layout.addWidget(buttons)

        self._sync_controls_from_draft()
        if self._show_preview:
            self._render_preview_now()

    @property
    def has_applied_changes(self) -> bool:
        """True if the user applied changes via Apply or OK during this dialog session."""
        return self._has_applied_changes

    @property
    def draft_config(self) -> ThemeConfig:
        """Current unapplied draft ThemeConfig shown in the local preview."""
        return self._draft

    def draft_dict(self) -> dict[str, Any]:
        """Return the current draft settings as a plain dictionary."""
        return self._draft.to_dict()

    def set_draft_config(self, config: ThemeConfig, *, immediate: bool = False) -> None:
        """Programmatically update the draft config and refresh controls + preview."""
        self._draft = config
        self._sync_controls_from_draft()
        if immediate:
            self._render_preview_now()
        else:
            self._schedule_preview()

    def randomize_draft(self, appearance: str = "dark") -> ThemeConfig:
        """Generate a harmonious random dark or light theme into the local preview draft."""
        generated = generate_random_theme_config(
            appearance=appearance,  # type: ignore[arg-type]
            recolor_app_icon=self._draft.recolor_app_icon,
        )
        self.set_draft_config(generated, immediate=True)
        return generated

    def apply_changes(self) -> None:
        """Commit the current draft config to the live application via ThemeManager."""
        self._preview_timer.stop()
        self._manager.apply(self._draft)
        self._has_applied_changes = True
        if self._show_preview:
            self._render_preview_now()

    def _on_accept(self) -> None:
        self.apply_changes()
        self.accept()

    def _restore_defaults(self) -> None:
        self.set_draft_config(self._manager.default_config, immediate=True)

    def _apply_theme_preset_draft(self, preset_config: ThemeConfig) -> None:
        # Preserve current recolor_app_icon preference while loading all preset colors
        merged = replace(preset_config, recolor_app_icon=self._draft.recolor_app_icon)
        self.set_draft_config(merged, immediate=True)

    def _sync_controls_from_draft(self) -> None:
        self._updating_controls = True
        try:
            self._key_hex_edit.setText(QColor(self._draft.key_color).name())
            self._key_swatch_icon.set_color(self._draft.key_color)

            self._bg_hex_edit.setText(QColor(self._draft.background_color).name())
            self._bg_swatch_icon.set_color(self._draft.background_color)

            self._text_hex_edit.setText(QColor(self._draft.text_color).name())
            self._text_swatch_icon.set_color(self._draft.text_color)

            follow_key = self._draft.selection_color is None
            self._sel_follow_key_check.setChecked(follow_key)
            self._sel_pick_btn.setEnabled(not follow_key)
            self._sel_hex_edit.setEnabled(not follow_key)
            effective_sel = self._draft.selection_color or self._draft.key_color
            self._sel_hex_edit.setText(QColor(effective_sel).name())
            self._sel_swatch_icon.set_color(effective_sel)

            mode_index = self._icon_mode_combo.findData(self._draft.icon_color_mode)
            if mode_index >= 0:
                self._icon_mode_combo.setCurrentIndex(mode_index)

            is_custom_mode = self._draft.icon_color_mode == "custom"
            self._custom_icon_btn.setEnabled(is_custom_mode)
            self._custom_icon_hex.setEnabled(is_custom_mode)
            if self._draft.custom_icon_color is not None:
                self._custom_icon_hex.setText(QColor(self._draft.custom_icon_color).name())
                self._custom_icon_swatch.set_color(self._draft.custom_icon_color)

            self._app_icon_check.setChecked(self._draft.recolor_app_icon)
        finally:
            self._updating_controls = False

    def _on_key_color_changed(self, color: QColor | str) -> None:
        qc = QColor(color)
        if not qc.isValid():
            return
        self._draft = replace(self._draft, key_color=qc.name())
        self._key_swatch_icon.set_color(qc)
        if not self._updating_controls and self._key_hex_edit.text().lower() != qc.name().lower():
            self._updating_controls = True
            try:
                self._key_hex_edit.setText(qc.name())
                if self._draft.selection_color is None:
                    self._sel_hex_edit.setText(qc.name())
                    self._sel_swatch_icon.set_color(qc)
            finally:
                self._updating_controls = False
        elif self._draft.selection_color is None:
            self._sel_swatch_icon.set_color(qc)
        self._schedule_preview()

    def _on_key_hex_edited(self, text: str) -> None:
        if self._updating_controls:
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, key_color=qc.name())
            self._key_swatch_icon.set_color(qc)
            if self._draft.selection_color is None:
                self._sel_swatch_icon.set_color(qc)
            self._schedule_preview()

    def _on_bg_color_changed(self, color: QColor | str) -> None:
        qc = QColor(color)
        if not qc.isValid():
            return
        self._draft = replace(self._draft, background_color=qc.name())
        self._bg_swatch_icon.set_color(qc)
        if not self._updating_controls and self._bg_hex_edit.text().lower() != qc.name().lower():
            self._updating_controls = True
            try:
                self._bg_hex_edit.setText(qc.name())
            finally:
                self._updating_controls = False
        self._schedule_preview()

    def _on_bg_hex_edited(self, text: str) -> None:
        if self._updating_controls:
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, background_color=qc.name())
            self._bg_swatch_icon.set_color(qc)
            self._schedule_preview()

    def _on_text_color_changed(self, color: QColor | str) -> None:
        qc = QColor(color)
        if not qc.isValid():
            return
        self._draft = replace(self._draft, text_color=qc.name())
        self._text_swatch_icon.set_color(qc)
        if not self._updating_controls and self._text_hex_edit.text().lower() != qc.name().lower():
            self._updating_controls = True
            try:
                self._text_hex_edit.setText(qc.name())
            finally:
                self._updating_controls = False
        self._schedule_preview()

    def _on_text_hex_edited(self, text: str) -> None:
        if self._updating_controls:
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, text_color=qc.name())
            self._text_swatch_icon.set_color(qc)
            self._schedule_preview()

    def _on_selection_follow_toggled(self, checked: bool) -> None:
        if self._updating_controls:
            return
        self._sel_pick_btn.setEnabled(not checked)
        self._sel_hex_edit.setEnabled(not checked)
        if checked:
            self._draft = replace(self._draft, selection_color=None)
            self._sel_swatch_icon.set_color(self._draft.key_color)
            self._updating_controls = True
            try:
                self._sel_hex_edit.setText(self._draft.key_color)
            finally:
                self._updating_controls = False
        else:
            qc = QColor(self._sel_hex_edit.text().strip())
            chosen = qc.name() if qc.isValid() else self._draft.key_color
            self._draft = replace(self._draft, selection_color=chosen)
            self._sel_swatch_icon.set_color(chosen)
        self._schedule_preview()

    def _on_selection_color_changed(self, color: QColor | str) -> None:
        qc = QColor(color)
        if not qc.isValid():
            return
        self._draft = replace(self._draft, selection_color=qc.name())
        self._sel_swatch_icon.set_color(qc)
        if not self._updating_controls and self._sel_hex_edit.text().lower() != qc.name().lower():
            self._updating_controls = True
            try:
                self._sel_hex_edit.setText(qc.name())
            finally:
                self._updating_controls = False
        self._schedule_preview()

    def _on_selection_hex_edited(self, text: str) -> None:
        if self._updating_controls or self._sel_follow_key_check.isChecked():
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, selection_color=qc.name())
            self._sel_swatch_icon.set_color(qc)
            self._schedule_preview()

    def _on_icon_mode_changed(self) -> None:
        if self._updating_controls:
            return
        mode = self._icon_mode_combo.currentData()
        if mode is None:
            return
        custom_color = self._draft.custom_icon_color
        if mode == "custom" and custom_color is None:
            qc = QColor(self._custom_icon_hex.text().strip())
            custom_color = qc.name() if qc.isValid() else "#CBD5E1"
        self._draft = replace(self._draft, icon_color_mode=mode, custom_icon_color=custom_color)
        is_custom = mode == "custom"
        self._custom_icon_btn.setEnabled(is_custom)
        self._custom_icon_hex.setEnabled(is_custom)
        self._schedule_preview()

    def _on_custom_icon_hex_edited(self, text: str) -> None:
        if self._updating_controls:
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, custom_icon_color=qc.name())
            self._custom_icon_swatch.set_color(qc)
            self._schedule_preview()

    def _on_recolor_app_icon_toggled(self, checked: bool) -> None:
        if self._updating_controls:
            return
        self._draft = replace(self._draft, recolor_app_icon=checked)
        self._schedule_preview()

    def _run_live_color_picker(
        self,
        title: str,
        initial: QColor,
        on_change: Any,
    ) -> None:
        previous_draft = self._draft
        picker = QColorDialog(initial, self)
        picker.setWindowTitle(title)
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        picker.currentColorChanged.connect(on_change)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selectedColor().isValid():
            on_change(picker.selectedColor())
        else:
            self.set_draft_config(previous_draft, immediate=True)

    def _open_key_color_picker(self) -> None:
        self._run_live_color_picker(
            "Choose Key Color (Live Preview)",
            QColor(self._draft.key_color),
            self._on_key_color_changed,
        )

    def _open_bg_color_picker(self) -> None:
        self._run_live_color_picker(
            "Choose Background Color (Live Preview)",
            QColor(self._draft.background_color),
            self._on_bg_color_changed,
        )

    def _open_text_color_picker(self) -> None:
        self._run_live_color_picker(
            "Choose Font Color (Live Preview)",
            QColor(self._draft.text_color),
            self._on_text_color_changed,
        )

    def _open_selection_color_picker(self) -> None:
        self._run_live_color_picker(
            "Choose Selection Color (Live Preview)",
            QColor(self._draft.selection_color or self._draft.key_color),
            self._on_selection_color_changed,
        )

    def _open_custom_icon_color_picker(self) -> None:
        def _on_pick(qc: QColor) -> None:
            if not qc.isValid():
                return
            self._draft = replace(self._draft, custom_icon_color=qc.name())
            self._custom_icon_swatch.set_color(qc)
            self._updating_controls = True
            try:
                self._custom_icon_hex.setText(qc.name())
            finally:
                self._updating_controls = False
            self._schedule_preview()

        self._run_live_color_picker(
            "Choose Custom Icon Theme Color (Live Preview)",
            QColor(self._draft.custom_icon_color or "#CBD5E1"),
            _on_pick,
        )

    def _schedule_preview(self) -> None:
        if not self._show_preview:
            return
        if self._preview_timer.interval() == 0:
            self._render_preview_now()
        else:
            self._preview_timer.start()

    def _render_preview_now(self) -> None:
        if not self._show_preview:
            return
        preview_colors = self._manager.build_preview_colors(self._draft)
        preview_palette = self._manager.build_preview_palette(self._draft)
        _apply_palette_recursively(self._preview_group, preview_palette)

        # Update preview-only icons without altering the live application's shared icon theme
        effective_icon_color = preview_colors.icon or preview_colors.window_text
        for pv_icon in (self._pv_icon_settings, self._pv_icon_star):
            pv_icon.set_color(
                effective_icon_color,
                disabled_color=preview_colors.disabled_text,
                selected_color=preview_colors.highlighted_text,
            )

        # Update 2-layer app icon preview (uses accent / key color)
        badge_bg = preview_colors.accent if self._draft.recolor_app_icon else "#2B2D31"
        badge_icon = create_app_badge_icon(self._preview_app_svg, badge_bg, sizes=(44,))
        self._preview_app_icon_label.setPixmap(badge_icon.pixmap(44, 44))

        self._preview_status_label.setText(
            f"BG: {preview_colors.window} | Font: {preview_colors.window_text} | "
            f"Key: {preview_colors.accent} | Sel: {preview_colors.highlight}"
        )


def open_color_settings_dialog(
    target: ThemeManager | QApplication,
    parent: QWidget | None = None,
    *,
    default_config: ThemeConfig | None = None,
    config_dict: Mapping[str, Any] | None = None,
    app_icon_svg: SvgSource | None = None,
    title: str = "Theme & Color Settings",
    theme_presets: Sequence[ThemePreset] | None = None,
    presets: Sequence[tuple[str, str]] = DEFAULT_KEY_COLOR_PRESETS,
    show_theme_presets: bool = True,
    show_randomize: bool = True,
    show_presets: bool = True,
    show_color_fields: bool = True,
    show_icon_mode: bool = True,
    show_app_icon_option: bool = True,
    show_preview: bool = True,
    debounce_ms: int = 30,
) -> dict[str, Any] | None:
    """One-line helper to open the color settings dialog and receive a plain dict if applied.

    Accepts either an existing ``ThemeManager`` or a ``QApplication`` (with optional
    ``default_config`` and ``config_dict``). Returns the committed settings as a dictionary
    ready for JSON/file persistence, or ``None`` if canceled without applying changes.
    """
    if isinstance(target, ThemeManager):
        manager = target
    elif isinstance(target, QApplication):
        manager = ThemeManager(
            target,
            default_config=default_config,
            config_dict=config_dict,
            app_icon_svg=app_icon_svg,
            apply_immediately=False,
        )
    else:
        raise TypeError(
            f"target must be ThemeManager or QApplication, got {type(target).__name__}"
        )

    updated = manager.open_settings_dialog(
        parent,
        title=title,
        theme_presets=theme_presets,
        presets=presets,
        preview_app_icon_svg=app_icon_svg,
        show_theme_presets=show_theme_presets,
        show_randomize=show_randomize,
        show_presets=show_presets,
        show_color_fields=show_color_fields,
        show_icon_mode=show_icon_mode,
        show_app_icon_option=show_app_icon_option,
        show_preview=show_preview,
        debounce_ms=debounce_ms,
    )
    return updated.to_dict() if updated is not None else None
