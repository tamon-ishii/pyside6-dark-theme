"""ThemeConfig and ThemeManager for key-color theming, icon syncing, and app icon updates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from .color_utils import derive_dark_colors
from .dark_theme import DarkThemeColors, apply_dark_theme, build_dark_palette
from .svg_icon import SvgSource, create_app_badge_icon

IconColorMode = Literal["neutral", "tinted", "key_color", "custom"]
VALID_ICON_COLOR_MODES: tuple[IconColorMode, ...] = ("neutral", "tinted", "key_color", "custom")

_DEFAULT_APP_BADGE_NEUTRAL_BG = "#2B2D31"


@dataclass(frozen=True)
class ThemeConfig:
    """Serializable theme settings driven by a user-selected key color."""

    key_color: str = "#3B82F6"
    icon_color_mode: IconColorMode = "tinted"
    custom_icon_color: str | None = None
    recolor_app_icon: bool = True

    def __post_init__(self) -> None:
        key_qc = QColor(self.key_color)
        if not key_qc.isValid():
            raise ValueError(f"Invalid key_color: {self.key_color!r}")
        object.__setattr__(self, "key_color", key_qc.name())

        if self.icon_color_mode not in VALID_ICON_COLOR_MODES:
            raise ValueError(f"Invalid icon_color_mode: {self.icon_color_mode!r}")

        if self.custom_icon_color is not None:
            custom_qc = QColor(self.custom_icon_color)
            if not custom_qc.isValid():
                raise ValueError(f"Invalid custom_icon_color: {self.custom_icon_color!r}")
            object.__setattr__(self, "custom_icon_color", custom_qc.name())

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_color": QColor(self.key_color).name(),
            "icon_color_mode": self.icon_color_mode,
            "custom_icon_color": (
                QColor(self.custom_icon_color).name() if self.custom_icon_color is not None else None
            ),
            "recolor_app_icon": self.recolor_app_icon,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ThemeConfig:
        mode = data.get("icon_color_mode", "tinted")
        if mode not in VALID_ICON_COLOR_MODES:
            mode = "tinted"
        key_color = str(data.get("key_color", "#3B82F6"))
        if not QColor(key_color).isValid():
            key_color = "#3B82F6"
        custom_raw = data.get("custom_icon_color")
        custom_color = (
            str(custom_raw) if custom_raw is not None and QColor(str(custom_raw)).isValid() else None
        )
        return cls(
            key_color=key_color,
            icon_color_mode=mode,
            custom_icon_color=custom_color,
            recolor_app_icon=bool(data.get("recolor_app_icon", True)),
        )

    def save_to_settings(self, settings: QSettings, *, group: str = "theme") -> None:
        """Persist ThemeConfig into a QSettings group."""
        settings.beginGroup(group)
        try:
            settings.setValue("key_color", QColor(self.key_color).name())
            settings.setValue("icon_color_mode", self.icon_color_mode)
            settings.setValue("custom_icon_color", self.custom_icon_color or "")
            settings.setValue("recolor_app_icon", self.recolor_app_icon)
        finally:
            settings.endGroup()

    @classmethod
    def load_from_settings(cls, settings: QSettings, *, group: str = "theme") -> ThemeConfig:
        """Restore ThemeConfig from a QSettings group (falling back to defaults safely)."""
        settings.beginGroup(group)
        try:
            key_color = str(settings.value("key_color", "#3B82F6"))
            mode = str(settings.value("icon_color_mode", "tinted"))
            custom_raw = str(settings.value("custom_icon_color", ""))
            recolor_raw = settings.value("recolor_app_icon", True)
        finally:
            settings.endGroup()

        if isinstance(recolor_raw, str):
            recolor_app_icon = recolor_raw.lower() not in ("false", "0", "no", "")
        else:
            recolor_app_icon = bool(recolor_raw)

        return cls.from_dict(
            {
                "key_color": key_color,
                "icon_color_mode": mode,
                "custom_icon_color": custom_raw if custom_raw else None,
                "recolor_app_icon": recolor_app_icon,
            }
        )


class ThemeManager(QObject):
    """Single source of truth for applying key-color themes, icon theme colors, and app icons.

    Emits ``theme_changed(ThemeConfig, QPalette)`` whenever a theme is committed, allowing
    Model/View layers or custom components to react cleanly.
    """

    theme_changed = Signal(object, QPalette)

    def __init__(
        self,
        app: QApplication,
        *,
        config: ThemeConfig | None = None,
        base_colors: DarkThemeColors | None = None,
        app_icon_svg: SvgSource | None = None,
        settings: QSettings | None = None,
        settings_group: str = "theme",
        use_fusion_style: bool = True,
        apply_immediately: bool = True,
    ) -> None:
        super().__init__(app)
        self._app = app
        self._base_colors = base_colors or DarkThemeColors()
        self._app_icon_svg = app_icon_svg
        self._settings = settings
        self._settings_group = settings_group
        self._use_fusion_style = use_fusion_style

        if config is not None:
            initial_config = config
        elif settings is not None:
            initial_config = ThemeConfig.load_from_settings(settings, group=settings_group)
        else:
            initial_config = ThemeConfig()

        self._config: ThemeConfig = initial_config
        self._colors: DarkThemeColors = self.build_preview_colors(initial_config)
        self._palette: QPalette = QPalette(app.palette())
        self._app_icon: QIcon | None = None

        if apply_immediately:
            self.apply(initial_config, save=False)

    @property
    def config(self) -> ThemeConfig:
        """Currently committed ThemeConfig."""
        return self._config

    @property
    def colors(self) -> DarkThemeColors:
        """Currently committed DarkThemeColors derived from config."""
        return self._colors

    @property
    def palette(self) -> QPalette:
        """Currently committed QPalette."""
        return QPalette(self._palette)

    @property
    def app_icon(self) -> QIcon | None:
        """Currently applied 2-layer app icon (if app_icon_svg was provided)."""
        return QIcon(self._app_icon) if self._app_icon is not None else None

    @property
    def app_icon_svg(self) -> SvgSource | None:
        """SVG source used to generate the 2-layer app badge icon."""
        return self._app_icon_svg

    def build_preview_colors(self, draft: ThemeConfig) -> DarkThemeColors:
        """Derive DarkThemeColors for a draft config without mutating the live app."""
        return derive_dark_colors(
            draft.key_color,
            icon_color_mode=draft.icon_color_mode,
            custom_icon_color=draft.custom_icon_color,
            base_colors=self._base_colors,
        )

    def build_preview_palette(self, draft: ThemeConfig) -> QPalette:
        """Build a QPalette for local preview widgets without mutating the live app."""
        colors = self.build_preview_colors(draft)
        return build_dark_palette(self._app.palette(), colors=colors)

    def build_preview_app_icon(
        self,
        draft: ThemeConfig,
        *,
        sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256),
        device_pixel_ratio: float | None = None,
    ) -> QIcon | None:
        """Build a 2-layer app badge icon for a draft config without mutating the live app."""
        if self._app_icon_svg is None:
            return None
        colors = self.build_preview_colors(draft)
        badge_bg = colors.highlight if draft.recolor_app_icon else _DEFAULT_APP_BADGE_NEUTRAL_BG
        return create_app_badge_icon(
            self._app_icon_svg,
            background_color=badge_bg,
            sizes=sizes,
            device_pixel_ratio=device_pixel_ratio,
        )

    def apply(self, config: ThemeConfig, *, save: bool = True) -> QPalette:
        """Commit a ThemeConfig to the application, synced SVG icons, and app icon."""
        self._config = config
        self._colors = self.build_preview_colors(config)
        self._palette = apply_dark_theme(
            self._app,
            colors=self._colors,
            use_fusion_style=self._use_fusion_style,
            sync_icon_theme=True,
        )

        if self._app_icon_svg is not None:
            self._app_icon = self.build_preview_app_icon(config)
            if self._app_icon is not None:
                self._app.setWindowIcon(self._app_icon)
                for widget in self._app.topLevelWidgets():
                    widget.setWindowIcon(self._app_icon)

        if save and self._settings is not None:
            config.save_to_settings(self._settings, group=self._settings_group)

        self.theme_changed.emit(self._config, QPalette(self._palette))
        return QPalette(self._palette)
