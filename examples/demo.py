"""Interactive demo for pyside6_dark_theme (QPalette dark theme, ThemeManager, Settings Dialog, SVG icons)."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from pyside6_dark_theme import (
    SvgPictogramIcon,
    ThemeConfig,
    ThemeManager,
    init_theme,
    open_color_settings_dialog,
)

# Sample monochrome SVG pictograms (using standard stroke/fill styles)
SVG_APP_LOGO = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polygon points="12 2 2 7 12 12 22 7 12 2"/>
  <polyline points="2 17 12 22 22 17"/>
  <polyline points="2 12 12 17 22 12"/>
</svg>
"""

SVG_SETTINGS = """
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

SVG_SEARCH = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="#000000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <circle cx="11" cy="11" r="8"/>
  <line x1="21" y1="21" x2="16.65" y2="16.65"/>
</svg>
"""

SVG_STAR = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#000000">
  <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
</svg>
"""

SVG_TRASH = """
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
     fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polyline points="3 6 5 6 21 6"/>
  <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
  <path d="M10 11v6"/>
  <path d="M14 11v6"/>
  <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
</svg>
"""


class DemoWindow(QMainWindow):
    """Demo window showcasing ThemeManager, ThemeSettingsDialog, and bound SVG icons."""

    def __init__(self, theme_manager: ThemeManager) -> None:
        super().__init__()
        self.theme_manager = theme_manager
        self.setWindowTitle("PySide6 Dark Theme, Key Color Settings & SVG Icon Demo")
        self.resize(840, 580)

        # Theme-following icons (color omitted -> follow ThemeManager / SvgPictogramIcon theme)
        self.icon_settings = SvgPictogramIcon(SVG_SETTINGS)
        self.icon_search = SvgPictogramIcon(SVG_SEARCH)
        self.icon_star = SvgPictogramIcon(SVG_STAR)

        # Per-icon override (always takes precedence over the shared theme color)
        self.icon_trash = SvgPictogramIcon(SVG_TRASH, color="#F87171")

        # Toolbar with bound actions
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setIconSize(QSize(20, 20))
        self.addToolBar(toolbar)

        act_theme = QAction("Theme Settings...", self)
        act_theme.triggered.connect(self.open_theme_settings)
        self.icon_settings.bind(act_theme)
        toolbar.addAction(act_theme)

        act_search = QAction("Search (Theme)", self)
        self.icon_search.bind(act_search)
        toolbar.addAction(act_search)

        act_star = QAction("Favorite (Theme)", self)
        self.icon_star.bind(act_star)
        toolbar.addAction(act_star)

        act_delete = QAction("Delete (Override)", self)
        self.icon_trash.bind(act_delete)
        toolbar.addAction(act_delete)

        # Central layout
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        # Header showing live 2-layer app icon & Theme Settings launcher
        header_row = QHBoxLayout()
        self.app_icon_label = QLabel(self)
        self.app_icon_label.setFixedSize(40, 40)
        self.header_info = QLabel(self)
        self.btn_open_settings = QPushButton("Open Key Color && Theme Settings...", self)
        self.btn_open_settings.setIconSize(QSize(18, 18))
        self.icon_settings.bind(self.btn_open_settings)
        self.btn_open_settings.clicked.connect(self.open_theme_settings)

        header_row.addWidget(self.app_icon_label)
        header_row.addWidget(self.header_info, 1)

        btn_save_json = QPushButton("Save JSON...", self)
        btn_save_json.clicked.connect(self.save_theme_json)
        btn_load_json = QPushButton("Load JSON...", self)
        btn_load_json.clicked.connect(self.load_theme_json)
        header_row.addWidget(btn_save_json)
        header_row.addWidget(btn_load_json)
        header_row.addWidget(self.btn_open_settings)
        root_layout.addLayout(header_row)

        # Runtime SVG icon theme & override controls
        icon_group = QGroupBox("SVG Pictogram Theme Color && Per-Icon Override", self)
        icon_layout = QVBoxLayout(icon_group)

        btn_row = QHBoxLayout()
        self.btn_settings = QPushButton("Settings (Theme)", self)
        self.btn_settings.setIconSize(QSize(20, 20))
        self.icon_settings.bind(self.btn_settings)

        self.btn_search = QPushButton("Search (Theme)", self)
        self.btn_search.setIconSize(QSize(20, 20))
        self.icon_search.bind(self.btn_search)

        self.btn_star = QPushButton("Star (Disabled)", self)
        self.btn_star.setIconSize(QSize(20, 20))
        self.btn_star.setEnabled(False)
        self.icon_star.bind(self.btn_star)

        self.btn_trash = QPushButton("Delete (Override)", self)
        self.btn_trash.setIconSize(QSize(20, 20))
        self.icon_trash.bind(self.btn_trash)

        for btn in (self.btn_settings, self.btn_search, self.btn_star, self.btn_trash):
            btn_row.addWidget(btn)
        icon_layout.addLayout(btn_row)

        override_row = QHBoxLayout()
        override_row.addWidget(QLabel("Delete Icon Override:", self))
        btn_rose = QPushButton("Rose (#F87171)", self)
        btn_rose.clicked.connect(lambda: self._set_trash_override("#F87171"))
        btn_purple = QPushButton("Purple (#C084FC)", self)
        btn_purple.clicked.connect(lambda: self._set_trash_override("#C084FC"))
        btn_follow = QPushButton("Reset Delete to Theme", self)
        btn_follow.clicked.connect(self._reset_trash_to_theme)
        for btn in (btn_rose, btn_purple, btn_follow):
            override_row.addWidget(btn)
        override_row.addStretch()
        icon_layout.addLayout(override_row)

        root_layout.addWidget(icon_group)

        # Standard widgets showcase with bound tab icons (pure QPalette, zero custom painting)
        tabs = QTabWidget(self)
        root_layout.addWidget(tabs)

        controls_tab = QWidget(self)
        controls_layout = QVBoxLayout(controls_tab)

        input_row = QHBoxLayout()
        line_edit = QLineEdit(self)
        line_edit.setPlaceholderText("Placeholder text in QPalette...")
        combo = QComboBox(self)
        combo.addItems(["Fusion QPalette", "Key Color Accent", "Dark & Light Themes"])
        spin = QSpinBox(self)
        spin.setValue(42)
        input_row.addWidget(line_edit, 2)
        input_row.addWidget(combo, 1)
        input_row.addWidget(spin)
        controls_layout.addLayout(input_row)

        checks_row = QHBoxLayout()
        cb1 = QCheckBox("Enabled CheckBox", self)
        cb1.setChecked(True)
        cb2 = QCheckBox("Disabled CheckBox", self)
        cb2.setChecked(True)
        cb2.setEnabled(False)
        rb1 = QRadioButton("Radio A", self)
        rb1.setChecked(True)
        rb2 = QRadioButton("Radio B", self)
        checks_row.addWidget(cb1)
        checks_row.addWidget(cb2)
        checks_row.addWidget(rb1)
        checks_row.addWidget(rb2)
        checks_row.addStretch()
        controls_layout.addLayout(checks_row)

        slider_progress_row = QHBoxLayout()
        slider = QSlider(Qt.Orientation.Horizontal, self)
        slider.setRange(0, 100)
        slider.setValue(65)
        progress = QProgressBar(self)
        progress.setRange(0, 100)
        progress.setValue(65)
        slider.valueChanged.connect(progress.setValue)
        slider_progress_row.addWidget(slider, 1)
        slider_progress_row.addWidget(progress, 1)
        controls_layout.addLayout(slider_progress_row)

        list_widget = QListWidget(self)
        list_widget.setAlternatingRowColors(True)
        for idx, text in enumerate(
            [
                "Item 1 - Theme icon & Highlight color synced with ThemeManager",
                "Item 2 - AlternateBase row",
                "Item 3 - Base row",
                "Item 4 - AlternateBase row",
            ]
        ):
            item = QListWidgetItem(text)
            if idx == 0:
                self.icon_star.bind(item)
            list_widget.addItem(item)
        list_widget.setCurrentRow(0)
        controls_layout.addWidget(list_widget)

        tabs.addTab(controls_tab, "Controls")
        self.icon_settings.bind_tab(tabs, controls_tab)

        editor_tab = QTextEdit(self)
        editor_tab.setPlainText(
            "Pure QPalette dark theme with ThemeManager & ThemeSettingsDialog.\n"
            "Click 'Open Key Color & Theme Settings...' to preview key colors in real time,\n"
            "then Apply/OK to update the app palette, bound icons, tab icons, and 2-layer app icon."
        )
        tabs.addTab(editor_tab, "Text Editor")
        self.icon_search.bind_tab(tabs, editor_tab)

        status = QStatusBar(self)
        self.setStatusBar(status)

        self.theme_manager.theme_changed.connect(self._on_theme_changed)
        self._on_theme_changed(self.theme_manager.config, self.theme_manager.palette)

    def open_theme_settings(self) -> None:
        updated_dict = open_color_settings_dialog(self.theme_manager, self)
        if updated_dict is not None:
            self.statusBar().showMessage(f"Applied settings dict: {json.dumps(updated_dict)}")

    def save_theme_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save Theme Settings", "theme.json", "JSON (*.json)")
        if not path:
            return
        Path(path).write_text(
            json.dumps(self.theme_manager.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        self.statusBar().showMessage(f"Saved theme dict to {path}")

    def load_theme_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load Theme Settings", "", "JSON (*.json)")
        if not path:
            return
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.theme_manager.load_dict(data)
        self.statusBar().showMessage(f"Loaded theme dict from {path}")

    def _on_theme_changed(self, config: ThemeConfig, _palette: QPalette) -> None:
        app_icon = self.theme_manager.app_icon
        if app_icon is not None:
            self.setWindowIcon(app_icon)
            self.app_icon_label.setPixmap(app_icon.pixmap(40, 40))
        self.header_info.setText(
            f"Key Color: {QColor(config.key_color).name()}  |  Icon Mode: {config.icon_color_mode}\n"
            f"App Icon Sync: {'ON' if config.recolor_app_icon else 'OFF'}"
        )
        self.statusBar().showMessage(
            f"Theme applied: key_color={config.key_color}, icon_mode={config.icon_color_mode}"
        )

    def _set_trash_override(self, color: str) -> None:
        self.icon_trash.set_color(color)
        self.btn_trash.setText("Delete (Override)")
        self.statusBar().showMessage(f"Delete icon per-icon override -> {color}")

    def _reset_trash_to_theme(self) -> None:
        self.icon_trash.reset_to_theme()
        self.btn_trash.setText("Delete (Theme)")
        self.statusBar().showMessage("Delete icon reset to follow shared icon theme color")


def main() -> int:
    app = QApplication(sys.argv)
    manager = init_theme(
        app,
        default_key_color="#3B82F6",
        default_icon_color_mode="tinted",
        app_icon_svg=SVG_APP_LOGO,
    )
    window = DemoWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
