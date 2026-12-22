"""Optional color settings dialog with local real-time preview (zero custom painting)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .svg_icon import SvgPictogramIcon, SvgSource, create_app_badge_icon
from .theme_manager import IconColorMode, ThemeConfig, ThemeManager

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
    ("neutral", "Neutral (Keep standard text color)"),
    ("key_color", "Key Color (Match key color)"),
    ("custom", "Custom (Dedicated icon color)"),
)


def _apply_palette_recursively(root: QWidget, palette: QPalette) -> None:
    """Apply a local preview palette to root and all descendant widgets without touching QApplication."""
    root.setPalette(palette)
    for child in root.findChildren(QWidget):
        child.setPalette(palette)


class ThemeSettingsDialog(QDialog):
    """Optional settings dialog with debounced local real-time preview of key color and icons.

    Changes only mutate the local preview sandbox until the user clicks Apply or OK.
    Canceling closes the dialog without disturbing the live application.
    """

    def __init__(
        self,
        theme_manager: ThemeManager,
        parent: QWidget | None = None,
        *,
        title: str = "Theme & Key Color Settings",
        presets: Sequence[tuple[str, str]] = DEFAULT_KEY_COLOR_PRESETS,
        preview_app_icon_svg: SvgSource | None = None,
        show_presets: bool = True,
        show_icon_mode: bool = True,
        show_app_icon_option: bool = True,
        show_preview: bool = True,
        debounce_ms: int = 30,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(620, 560 if show_preview else 240)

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

        # --- Key color & icon color controls ---
        config_group = QGroupBox("Appearance Settings", self)
        form = QFormLayout(config_group)

        # Preset color swatches (pure QPushButton + tinted SVG dot icon, no QSS)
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
            form.addRow("Presets:", self._presets_widget)
        else:
            self._presets_widget.hide()

        # Custom key color HEX input + picker button
        key_row = QHBoxLayout()
        self._key_swatch_icon = SvgPictogramIcon(_SWATCH_DOT_SVG, color=self._draft.key_color, sizes=(16,))
        self._key_pick_btn = QPushButton("Choose Key Color...", self)
        self._key_pick_btn.setIconSize(QSize(16, 16))
        self._key_swatch_icon.bind(self._key_pick_btn)
        self._key_pick_btn.clicked.connect(self._open_key_color_picker)

        self._key_hex_edit = QLineEdit(self._draft.key_color, self)
        self._key_hex_edit.setPlaceholderText(self._manager.default_config.key_color)
        self._key_hex_edit.setMaximumWidth(110)
        self._key_hex_edit.textChanged.connect(self._on_key_hex_edited)

        key_row.addWidget(self._key_pick_btn)
        key_row.addWidget(self._key_hex_edit)
        key_row.addStretch()
        form.addRow("Key Color:", key_row)

        # Icon theme color mode
        self._icon_mode_combo = QComboBox(self)
        for mode_id, label in _ICON_MODE_OPTIONS:
            self._icon_mode_combo.addItem(label, mode_id)
        self._icon_mode_combo.currentIndexChanged.connect(self._on_icon_mode_changed)

        # Dedicated custom icon color picker (enabled when mode == "custom")
        self._custom_icon_container = QWidget(config_group)
        custom_icon_row = QHBoxLayout(self._custom_icon_container)
        custom_icon_row.setContentsMargins(0, 0, 0, 0)
        initial_custom = self._draft.custom_icon_color or "#CBD5E1"
        self._custom_icon_swatch = SvgPictogramIcon(_SWATCH_DOT_SVG, color=initial_custom, sizes=(16,))
        self._custom_icon_btn = QPushButton("Choose Icon Color...", self._custom_icon_container)
        self._custom_icon_btn.setIconSize(QSize(16, 16))
        self._custom_icon_swatch.bind(self._custom_icon_btn)
        self._custom_icon_btn.clicked.connect(self._open_custom_icon_color_picker)

        self._custom_icon_hex = QLineEdit(initial_custom, self._custom_icon_container)
        self._custom_icon_hex.setMaximumWidth(110)
        self._custom_icon_hex.textChanged.connect(self._on_custom_icon_hex_edited)

        custom_icon_row.addWidget(self._custom_icon_btn)
        custom_icon_row.addWidget(self._custom_icon_hex)
        custom_icon_row.addStretch()

        if show_icon_mode:
            form.addRow("Icon Theme Mode:", self._icon_mode_combo)
            form.addRow("Custom Icon Color:", self._custom_icon_container)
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
        self._preview_app_icon_label.setFixedSize(48, 48)
        app_title_col = QVBoxLayout()
        self._preview_app_title = QLabel("My PySide6 App (2-Layer Badge Icon)", self._preview_group)
        self._preview_status_label = QLabel("", self._preview_group)
        app_title_col.addWidget(self._preview_app_title)
        app_title_col.addWidget(self._preview_status_label)
        app_row.addWidget(self._preview_app_icon_label)
        app_row.addLayout(app_title_col)
        app_row.addStretch()
        preview_layout.addLayout(app_row)

        # Preview icon buttons (theme-following vs disabled vs per-icon override)
        # Explicit initial colors isolate preview icons from global theme changes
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

        # Preview input, checkbox, slider, and selected list item
        pv_input_row = QHBoxLayout()
        pv_line = QLineEdit(self._preview_group)
        pv_line.setPlaceholderText("Input field preview...")
        pv_check = QCheckBox("Accent Check", self._preview_group)
        pv_check.setChecked(True)
        pv_input_row.addWidget(pv_line, 2)
        pv_input_row.addWidget(pv_check)
        preview_layout.addLayout(pv_input_row)

        pv_slider = QSlider(Qt.Orientation.Horizontal, self._preview_group)
        pv_slider.setRange(0, 100)
        pv_slider.setValue(68)
        preview_layout.addWidget(pv_slider)

        self._pv_list = QListWidget(self._preview_group)
        self._pv_list.setAlternatingRowColors(True)
        self._pv_list.setMaximumHeight(92)
        item1 = QListWidgetItem("Selected item (Highlight + auto-contrasting text)")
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

    def _sync_controls_from_draft(self) -> None:
        self._updating_controls = True
        try:
            self._key_hex_edit.setText(QColor(self._draft.key_color).name())
            self._key_swatch_icon.set_color(self._draft.key_color)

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
            finally:
                self._updating_controls = False
        self._schedule_preview()

    def _on_key_hex_edited(self, text: str) -> None:
        if self._updating_controls:
            return
        qc = QColor(text.strip())
        if qc.isValid():
            self._draft = replace(self._draft, key_color=qc.name())
            self._key_swatch_icon.set_color(qc)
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

    def _open_key_color_picker(self) -> None:
        previous_draft = self._draft
        picker = QColorDialog(QColor(self._draft.key_color), self)
        picker.setWindowTitle("Choose Key Color (Live Preview)")
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        picker.currentColorChanged.connect(self._on_key_color_changed)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selectedColor().isValid():
            self._on_key_color_changed(picker.selectedColor())
        else:
            self.set_draft_config(previous_draft, immediate=True)

    def _open_custom_icon_color_picker(self) -> None:
        previous_draft = self._draft
        initial = QColor(self._draft.custom_icon_color or "#CBD5E1")
        picker = QColorDialog(initial, self)
        picker.setWindowTitle("Choose Custom Icon Theme Color (Live Preview)")
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)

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

        picker.currentColorChanged.connect(_on_pick)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selectedColor().isValid():
            _on_pick(picker.selectedColor())
        else:
            self.set_draft_config(previous_draft, immediate=True)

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

        # Update 2-layer app icon preview
        badge_bg = preview_colors.highlight if self._draft.recolor_app_icon else "#2B2D31"
        badge_icon = create_app_badge_icon(self._preview_app_svg, badge_bg, sizes=(48,))
        self._preview_app_icon_label.setPixmap(badge_icon.pixmap(48, 48))

        self._preview_status_label.setText(
            f"Highlight: {preview_colors.highlight} | Text: {preview_colors.highlighted_text} | "
            f"Icon: {effective_icon_color}"
        )


def open_color_settings_dialog(
    target: ThemeManager | QApplication,
    parent: QWidget | None = None,
    *,
    default_config: ThemeConfig | None = None,
    config_dict: Mapping[str, Any] | None = None,
    app_icon_svg: SvgSource | None = None,
    title: str = "Theme & Key Color Settings",
    presets: Sequence[tuple[str, str]] = DEFAULT_KEY_COLOR_PRESETS,
    show_presets: bool = True,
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
        presets=presets,
        preview_app_icon_svg=app_icon_svg,
        show_presets=show_presets,
        show_icon_mode=show_icon_mode,
        show_app_icon_option=show_app_icon_option,
        show_preview=show_preview,
        debounce_ms=debounce_ms,
    )
    return updated.to_dict() if updated is not None else None
