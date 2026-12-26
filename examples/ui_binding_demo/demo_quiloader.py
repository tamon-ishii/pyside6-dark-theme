"""QUiLoader sample: load a Qt Designer .ui file and auto-bind all SVG icons in one line."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication, QPushButton

from pyside6_dark_theme import (
    get_bound_ui_icons,
    init_theme,
    load_ui,
    open_color_settings_dialog,
)

DEMO_DIR = Path(__file__).resolve().parent
UI_FILE = DEMO_DIR / "sample_window.ui"


def main() -> int:
    app = QApplication(sys.argv)

    # 1. Initialize theme (app default preset + 2-layer app icon)
    manager = init_theme(
        app,
        default_preset="midnight_blue",
        app_icon_svg=DEMO_DIR / "icons" / "home.svg",
    )

    # 2. Load .ui via QUiLoader AND auto-bind every .svg icon declared in Qt Designer:
    #    - btnHome, btnSettings, tabs, list items -> follow shared theme color automatically
    #    - btnDelete -> keeps #F87171 from Designer's dynamic property `svgIconColor`
    #    - btnFavorite -> keeps #F59E0B from `color_overrides` argument
    window = load_ui(
        UI_FILE,
        color_overrides={"btnFavorite": "#F59E0B"},
    )
    window.setWindowTitle("QUiLoader Auto-Binding Sample (load_ui)")

    # 3. Wire demo buttons to test runtime theme switching & per-icon overrides
    bound = get_bound_ui_icons(window)

    btn_settings = window.findChild(QPushButton, "btnSettings")
    btn_dark = window.findChild(QPushButton, "btnSwitchDark")
    btn_light = window.findChild(QPushButton, "btnSwitchLight")
    btn_recolor_del = window.findChild(QPushButton, "btnRecolorDelete")
    btn_reset_del = window.findChild(QPushButton, "btnResetDelete")

    if btn_settings is not None:
        btn_settings.clicked.connect(lambda: open_color_settings_dialog(manager, window))
    if btn_dark is not None:
        btn_dark.clicked.connect(lambda: manager.apply_preset("tokyo_violet"))
    if btn_light is not None:
        btn_light.clicked.connect(lambda: manager.apply_preset("warm_paper"))
    if btn_recolor_del is not None:
        btn_recolor_del.clicked.connect(lambda: bound["btnDelete"].set_color("#C084FC"))
    if btn_reset_del is not None:
        btn_reset_del.clicked.connect(lambda: bound["btnDelete"].reset_to_theme())

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
