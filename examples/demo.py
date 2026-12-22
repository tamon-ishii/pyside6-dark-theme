"""Interactive demo for pyside6_dark_theme (QPalette dark theme + SvgPictogramIcon)."""

from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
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

from pyside6_dark_theme import DarkThemeColors, SvgPictogramIcon, apply_dark_theme

# Sample monochrome SVG pictograms (using standard stroke/fill styles)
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
    """Demo window showcasing QPalette dark theme and runtime SVG icon recoloring."""

    def __init__(self, palette: QPalette) -> None:
        super().__init__()
        self.setWindowTitle("PySide6 Dark Theme (QPalette) & SVG Pictogram Icon Demo")
        self.resize(720, 520)

        # Create SVG pictogram icons synced with the dark palette
        self.icon_settings = SvgPictogramIcon.from_palette(SVG_SETTINGS, palette)
        self.icon_search = SvgPictogramIcon.from_palette(SVG_SEARCH, palette)
        self.icon_star = SvgPictogramIcon(SVG_STAR, color="#FBBF24")
        self.icon_trash = SvgPictogramIcon(SVG_TRASH, color="#F87171")
        self.theme_icons = [self.icon_settings, self.icon_search, self.icon_star, self.icon_trash]

        # Toolbar with bound actions
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setIconSize(QSize(20, 20))
        self.addToolBar(toolbar)

        act_search = QAction("Search", self)
        self.icon_search.bind(act_search)
        toolbar.addAction(act_search)

        act_settings = QAction("Settings", self)
        self.icon_settings.bind(act_settings)
        toolbar.addAction(act_settings)

        act_star = QAction("Favorite", self)
        self.icon_star.bind(act_star)
        toolbar.addAction(act_star)

        act_delete = QAction("Delete", self)
        self.icon_trash.bind(act_delete)
        toolbar.addAction(act_delete)

        # Central layout
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        # Runtime SVG icon recoloring controls
        icon_group = QGroupBox("SVG Pictogram Runtime Recoloring", self)
        icon_layout = QVBoxLayout(icon_group)

        btn_row = QHBoxLayout()
        self.btn_settings = QPushButton("Settings", self)
        self.btn_settings.setIconSize(QSize(20, 20))
        self.icon_settings.bind(self.btn_settings)

        self.btn_search = QPushButton("Search", self)
        self.btn_search.setIconSize(QSize(20, 20))
        self.icon_search.bind(self.btn_search)

        self.btn_star = QPushButton("Star (Disabled)", self)
        self.btn_star.setIconSize(QSize(20, 20))
        self.btn_star.setEnabled(False)
        self.icon_star.bind(self.btn_star)

        self.btn_trash = QPushButton("Delete", self)
        self.btn_trash.setIconSize(QSize(20, 20))
        self.icon_trash.bind(self.btn_trash)

        for btn in (self.btn_settings, self.btn_search, self.btn_star, self.btn_trash):
            btn_row.addWidget(btn)
        icon_layout.addLayout(btn_row)

        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("Change all icons color:", self))

        presets = [
            ("Palette Default", None),
            ("Sky Blue (#38BDF8)", "#38BDF8"),
            ("Emerald (#34D399)", "#34D399"),
            ("Amber (#FBBF24)", "#FBBF24"),
            ("Rose (#FB7185)", "#FB7185"),
        ]
        for label, hex_color in presets:
            preset_btn = QPushButton(label, self)
            if hex_color is None:
                preset_btn.clicked.connect(self._reset_icons_to_palette)
            else:
                preset_btn.clicked.connect(lambda _=False, c=hex_color: self._recolor_all(c))
            color_row.addWidget(preset_btn)

        pick_btn = QPushButton("Pick Color...", self)
        pick_btn.clicked.connect(self._pick_custom_color)
        color_row.addWidget(pick_btn)
        icon_layout.addLayout(color_row)

        root_layout.addWidget(icon_group)

        # Standard widgets showcase (pure QPalette, zero custom painting)
        tabs = QTabWidget(self)
        root_layout.addWidget(tabs)

        controls_tab = QWidget(self)
        controls_layout = QVBoxLayout(controls_tab)

        input_row = QHBoxLayout()
        line_edit = QLineEdit(self)
        line_edit.setPlaceholderText("Placeholder text in dark QPalette...")
        combo = QComboBox(self)
        combo.addItems(["Fusion Dark", "Palette Accent Blue", "Zero Custom Paint"])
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

        slider = QSlider(Qt.Orientation.Horizontal, self)
        slider.setRange(0, 100)
        slider.setValue(65)
        controls_layout.addWidget(slider)

        list_widget = QListWidget(self)
        list_widget.setAlternatingRowColors(True)
        for idx, text in enumerate(
            ["Item 1 - Active selection uses Highlight role", "Item 2 - AlternateBase row", "Item 3 - Base row", "Item 4 - AlternateBase row"]
        ):
            item = QListWidgetItem(text)
            if idx == 0:
                self.icon_star.bind(item)
            list_widget.addItem(item)
        list_widget.setCurrentRow(0)
        controls_layout.addWidget(list_widget)

        tabs.addTab(controls_tab, "Controls")

        editor_tab = QTextEdit(self)
        editor_tab.setPlainText(
            "Pure QPalette dark theme.\n"
            "No paintEvent overrides, no QProxyStyle, no QSS hacks.\n"
            "All standard widgets follow the rewritten QPalette automatically."
        )
        tabs.addTab(editor_tab, "Text Editor")

        status = QStatusBar(self)
        status.showMessage("Ready - Dark theme applied via QPalette (Fusion style)")
        self.setStatusBar(status)

    def _recolor_all(self, color: str | QColor) -> None:
        for icon in self.theme_icons:
            icon.set_color(color)
        hex_name = QColor(color).name()
        self.statusBar().showMessage(f"Recolored all SVG icons to {hex_name}")

    def _reset_icons_to_palette(self) -> None:
        palette = QApplication.palette()
        for icon in self.theme_icons:
            icon.apply_palette(palette)
        self.statusBar().showMessage("Synced all SVG icons with QApplication QPalette")

    def _pick_custom_color(self) -> None:
        chosen = QColorDialog.getColor(self.icon_settings.color, self, "Choose SVG Icon Color")
        if chosen.isValid():
            self._recolor_all(chosen)


def main() -> int:
    app = QApplication(sys.argv)
    palette = apply_dark_theme(app, DarkThemeColors())
    window = DemoWindow(palette)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
