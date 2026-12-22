"""ThemeConfig, ThemeManager, and init_theme for key-color theming, dict serialization, and app icons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from .color_utils import derive_dark_colors
from .dark_theme import DarkThemeColors, apply_dark_theme, build_dark_palette
from .svg_bundle import DEFAULT_ICO_SIZES, export_icon_to_ico, register_svg_zip
from .svg_icon import SvgSource, create_app_badge_icon

SvgZipRegistration = str | Path | bytes | Sequence[str | Path | bytes] | Mapping[str, str | Path | bytes]

IconColorMode = Literal["neutral", "tinted", "key_color", "custom"]
VALID_ICON_COLOR_MODES: tuple[IconColorMode, ...] = ("neutral", "tinted", "key_color", "custom")

_DEFAULT_APP_BADGE_NEUTRAL_BG = "#2B2D31"


def _parse_bool(value: Any, *, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off", ""):
            return False
        return default
    if value is None:
        return default
    return bool(value)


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
        """Export settings as a plain JSON/YAML/TOML-friendly dictionary."""
        return {
            "key_color": QColor(self.key_color).name(),
            "icon_color_mode": self.icon_color_mode,
            "custom_icon_color": (
                QColor(self.custom_icon_color).name() if self.custom_icon_color is not None else None
            ),
            "recolor_app_icon": bool(self.recolor_app_icon),
        }

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        *,
        defaults: ThemeConfig | None = None,
    ) -> ThemeConfig:
        """Create a ThemeConfig from a dictionary, falling back to ``defaults`` on missing/invalid entries."""
        if not isinstance(data, Mapping):
            raise TypeError(f"Expected a mapping for ThemeConfig.from_dict(), got {type(data).__name__}")

        fb = defaults or cls()

        mode_raw = data.get("icon_color_mode", fb.icon_color_mode)
        mode: IconColorMode = mode_raw if mode_raw in VALID_ICON_COLOR_MODES else fb.icon_color_mode

        key_raw = data.get("key_color", fb.key_color)
        key_color = (
            str(key_raw)
            if key_raw is not None and QColor(str(key_raw)).isValid()
            else fb.key_color
        )

        if "custom_icon_color" in data:
            custom_raw = data.get("custom_icon_color")
            if custom_raw is None:
                custom_color = None
            else:
                custom_str = str(custom_raw).strip()
                if not custom_str:
                    custom_color = None
                elif QColor(custom_str).isValid():
                    custom_color = custom_str
                else:
                    custom_color = fb.custom_icon_color
        else:
            custom_color = fb.custom_icon_color

        recolor_app_icon = _parse_bool(
            data.get("recolor_app_icon", fb.recolor_app_icon),
            default=fb.recolor_app_icon,
        )

        return cls(
            key_color=key_color,
            icon_color_mode=mode,
            custom_icon_color=custom_color,
            recolor_app_icon=recolor_app_icon,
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
    def load_from_settings(
        cls,
        settings: QSettings,
        *,
        group: str = "theme",
        defaults: ThemeConfig | None = None,
    ) -> ThemeConfig:
        """Restore ThemeConfig from a QSettings group, falling back to ``defaults`` when absent."""
        fb = defaults or cls()
        settings.beginGroup(group)
        try:
            has_key_color = settings.contains("key_color")
            has_mode = settings.contains("icon_color_mode")
            has_custom = settings.contains("custom_icon_color")
            has_recolor = settings.contains("recolor_app_icon")

            data: dict[str, Any] = {}
            if has_key_color:
                data["key_color"] = settings.value("key_color")
            if has_mode:
                data["icon_color_mode"] = settings.value("icon_color_mode")
            if has_custom:
                custom_val = settings.value("custom_icon_color")
                data["custom_icon_color"] = custom_val if custom_val else None
            if has_recolor:
                data["recolor_app_icon"] = settings.value("recolor_app_icon")
        finally:
            settings.endGroup()

        return cls.from_dict(data, defaults=fb)


def _register_svg_zips_arg(svg_zips: SvgZipRegistration | None) -> None:
    if svg_zips is None:
        return
    if isinstance(svg_zips, Mapping):
        for alias, zip_src in svg_zips.items():
            register_svg_zip(zip_src, alias=alias)
    elif isinstance(svg_zips, (str, Path, bytes)):
        register_svg_zip(svg_zips)
    else:
        for zip_src in svg_zips:
            register_svg_zip(zip_src)


class ThemeManager(QObject):
    """Single source of truth for applying key-color themes, icon theme colors, and app icons.

    Supports an application-specific ``default_config`` (used when no saved settings are loaded,
    when filling missing/invalid keys in loaded dicts, and when resetting to defaults), plain
    dictionary export/load via ``to_dict()`` / ``load_dict()``, external SVG ZIP registration,
    and opening the optional color settings dialog via ``open_settings_dialog()``.
    """

    theme_changed = Signal(object, QPalette)

    def __init__(
        self,
        app: QApplication,
        *,
        default_config: ThemeConfig | None = None,
        config: ThemeConfig | None = None,
        config_dict: Mapping[str, Any] | None = None,
        base_colors: DarkThemeColors | None = None,
        app_icon_svg: SvgSource | None = None,
        svg_zips: SvgZipRegistration | None = None,
        settings: QSettings | None = None,
        settings_group: str = "theme",
        use_fusion_style: bool = True,
        apply_immediately: bool = True,
    ) -> None:
        super().__init__(app)
        if config is not None and config_dict is not None:
            raise ValueError("Pass either config or config_dict, not both")

        _register_svg_zips_arg(svg_zips)

        self._app = app
        self._default_config: ThemeConfig = default_config or ThemeConfig()
        self._base_colors = base_colors or DarkThemeColors()
        self._app_icon_svg = app_icon_svg
        self._settings = settings
        self._settings_group = settings_group
        self._use_fusion_style = use_fusion_style

        if config is not None:
            initial_config = config
        elif config_dict is not None:
            initial_config = ThemeConfig.from_dict(config_dict, defaults=self._default_config)
        elif settings is not None:
            initial_config = ThemeConfig.load_from_settings(
                settings,
                group=settings_group,
                defaults=self._default_config,
            )
        else:
            initial_config = self._default_config

        self._config: ThemeConfig = initial_config
        self._colors: DarkThemeColors = self.build_preview_colors(initial_config)
        self._palette: QPalette = QPalette(app.palette())
        self._app_icon: QIcon | None = None

        if apply_immediately:
            self.apply(initial_config, save=False)

    @property
    def default_config(self) -> ThemeConfig:
        """Application default ThemeConfig used when no settings are loaded or upon reset."""
        return self._default_config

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

    def export_app_icon_ico(
        self,
        output_path: str | Path,
        *,
        sizes: Sequence[int] = DEFAULT_ICO_SIZES,
    ) -> Path:
        """Export the current 2-layer app icon (reflecting key color) to a multi-size ``.ico`` file."""
        icon = self.build_preview_app_icon(self._config, sizes=tuple(int(s) for s in sizes), device_pixel_ratio=1.0)
        if icon is None:
            raise ValueError("Cannot export app icon: app_icon_svg was not configured")
        return export_icon_to_ico(icon, output_path, sizes=sizes)

    def to_dict(self) -> dict[str, Any]:
        """Export the current committed theme settings as a plain dictionary for file persistence."""
        return self._config.to_dict()

    def load_dict(
        self,
        data: Mapping[str, Any],
        *,
        apply: bool = True,
        save: bool = True,
    ) -> ThemeConfig:
        """Load theme settings from a dictionary (falling back to ``default_config``) and apply."""
        loaded = ThemeConfig.from_dict(data, defaults=self._default_config)
        if apply:
            self.apply(loaded, save=save)
        else:
            self._config = loaded
            self._colors = self.build_preview_colors(loaded)
        return loaded

    def reset_to_defaults(self, *, apply: bool = True, save: bool = True) -> ThemeConfig:
        """Reset current theme settings back to this application's ``default_config``."""
        if apply:
            self.apply(self._default_config, save=save)
        else:
            self._config = self._default_config
            self._colors = self.build_preview_colors(self._default_config)
        return self._default_config

    def open_settings_dialog(
        self,
        parent: QWidget | None = None,
        *,
        title: str = "Theme & Key Color Settings",
        presets: Sequence[tuple[str, str]] | None = None,
        preview_app_icon_svg: SvgSource | None = None,
        show_presets: bool = True,
        show_icon_mode: bool = True,
        show_app_icon_option: bool = True,
        show_preview: bool = True,
        debounce_ms: int = 30,
    ) -> ThemeConfig | None:
        """Open the optional color settings dialog and return the new ThemeConfig if applied.

        Returns ``None`` if the user closed the dialog without applying any changes.
        """
        from .settings_dialog import DEFAULT_KEY_COLOR_PRESETS, ThemeSettingsDialog

        dialog = ThemeSettingsDialog(
            self,
            parent,
            title=title,
            presets=tuple(presets) if presets is not None else DEFAULT_KEY_COLOR_PRESETS,
            preview_app_icon_svg=preview_app_icon_svg,
            show_presets=show_presets,
            show_icon_mode=show_icon_mode,
            show_app_icon_option=show_app_icon_option,
            show_preview=show_preview,
            debounce_ms=debounce_ms,
        )
        dialog.exec()
        return self._config if dialog.has_applied_changes else None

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


def init_theme(
    app: QApplication,
    *,
    default_key_color: str = "#3B82F6",
    default_icon_color_mode: IconColorMode = "tinted",
    default_custom_icon_color: str | None = None,
    default_recolor_app_icon: bool = True,
    default_config: ThemeConfig | None = None,
    config_dict: Mapping[str, Any] | None = None,
    base_colors: DarkThemeColors | None = None,
    app_icon_svg: SvgSource | None = None,
    svg_zips: SvgZipRegistration | None = None,
    settings: QSettings | None = None,
    settings_group: str = "theme",
    use_fusion_style: bool = True,
    apply_immediately: bool = True,
) -> ThemeManager:
    """Initialize the app's dark theme with application-defined default key color & options.

    Pass ``svg_zips`` (single path, list of paths, or ``{alias: path}`` mapping) to register
    external SVG ZIP archives immediately so ``app_icon_svg="zip://..."`` and
    ``SvgPictogramIcon("zip://...")`` work right away.
    """
    resolved_default = default_config or ThemeConfig(
        key_color=default_key_color,
        icon_color_mode=default_icon_color_mode,
        custom_icon_color=default_custom_icon_color,
        recolor_app_icon=default_recolor_app_icon,
    )
    return ThemeManager(
        app,
        default_config=resolved_default,
        config_dict=config_dict,
        base_colors=base_colors,
        app_icon_svg=app_icon_svg,
        svg_zips=svg_zips,
        settings=settings,
        settings_group=settings_group,
        use_fusion_style=use_fusion_style,
        apply_immediately=apply_immediately,
    )
