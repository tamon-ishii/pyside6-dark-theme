"""pyside6-uic sample: use the exact same bind_ui_icons() interface on a compiled UI class."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication, QWidget

from pyside6_dark_theme import (
    bind_ui_icons,
    init_theme,
    open_color_settings_dialog,
)

DEMO_DIR = Path(__file__).resolve().parent
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from ui_sample_window import Ui_SampleUiWindow  # Generated via `pyside6-uic sample_window.ui`

UI_FILE = DEMO_DIR / "sample_window.ui"


class SampleUicWindow(QWidget):
    """Window built from pyside6-uic output, bound with the unified bind_ui_icons() helper."""

    def __init__(self, manager) -> None:
        super().__init__()
        self.manager = manager
        self.ui = Ui_SampleUiWindow()
        self.ui.setupUi(self)
        self.setWindowTitle("pyside6-uic Auto-Binding Sample (bind_ui_icons)")

        # Same unified interface as QUiLoader!
        # - Pass `ui_file` when keeping .ui available, OR omit `ui_file` and use
        #   Designer dynamic properties (`svgIcon` / `svgIconColor`) or `icons={...}`.
        self.bound_icons = bind_ui_icons(
            self,
            ui_file=UI_FILE,
            color_overrides={"btnFavorite": "#F59E0B"},
        )

        # Wire demo buttons
        self.ui.btnSettings.clicked.connect(lambda: open_color_settings_dialog(self.manager, self))
        self.ui.btnSwitchDark.clicked.connect(lambda: self.manager.apply_preset("tokyo_violet"))
        self.ui.btnSwitchLight.clicked.connect(lambda: self.manager.apply_preset("warm_paper"))
        self.ui.btnRecolorDelete.clicked.connect(lambda: self.bound_icons["btnDelete"].set_color("#C084FC"))
        self.ui.btnResetDelete.clicked.connect(lambda: self.bound_icons["btnDelete"].reset_to_theme())


def main() -> int:
    app = QApplication(sys.argv)
    manager = init_theme(
        app,
        default_preset="nordic_slate",
        app_icon_svg=DEMO_DIR / "icons" / "home.svg",
    )
    window = SampleUicWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
