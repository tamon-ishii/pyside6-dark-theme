"""ThemeConfig, 12 built-in ThemePresets, ThemeManager, and init_theme."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
import random
from typing import Any, Literal

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from .color_utils import derive_dark_colors, relative_luminance
from .dark_theme import DarkThemeColors, apply_dark_theme, build_dark_palette
from .svg_bundle import DEFAULT_ICO_SIZES, export_icon_to_ico, register_svg_zip
from .svg_icon import SvgSource, create_app_badge_icon

SvgZipRegistration = str | Path | bytes | Sequence[str | Path | bytes] | Mapping[str, str | Path | bytes]

IconColorMode = Literal["neutral", "tinted", "key_color", "custom"]
ThemeAppearance = Literal["dark", "light"]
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


def _normalize_optional_color(raw: Any, fallback: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    qc = QColor(text)
    return qc.name() if qc.isValid() else fallback


@dataclass(frozen=True)
class ThemeConfig:
    """Serializable theme settings (key, background, text, selection, and icon colors)."""

    key_color: str = "#3B82F6"
    background_color: str = "#1E1F22"
    text_color: str = "#E8EAED"
    selection_color: str | None = None
    icon_color_mode: IconColorMode = "tinted"
    custom_icon_color: str | None = None
    recolor_app_icon: bool = True

    def __post_init__(self) -> None:
        for field_name in ("key_color", "background_color", "text_color"):
            raw = getattr(self, field_name)
            qc = QColor(raw)
            if not qc.isValid():
                raise ValueError(f"Invalid {field_name}: {raw!r}")
            object.__setattr__(self, field_name, qc.name())

        if self.selection_color is not None:
            sel_qc = QColor(self.selection_color)
            if not sel_qc.isValid():
                raise ValueError(f"Invalid selection_color: {self.selection_color!r}")
            object.__setattr__(self, "selection_color", sel_qc.name())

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
            "background_color": QColor(self.background_color).name(),
            "text_color": QColor(self.text_color).name(),
            "selection_color": (
                QColor(self.selection_color).name() if self.selection_color is not None else None
            ),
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

        def _read_color(key: str, fallback: str) -> str:
            raw = data.get(key, fallback)
            return str(raw) if raw is not None and QColor(str(raw)).isValid() else fallback

        key_color = _read_color("key_color", fb.key_color)
        background_color = _read_color("background_color", fb.background_color)
        text_color = _read_color("text_color", fb.text_color)

        if "selection_color" in data:
            selection_color = _normalize_optional_color(data.get("selection_color"), fb.selection_color)
        else:
            selection_color = fb.selection_color

        mode_raw = data.get("icon_color_mode", fb.icon_color_mode)
        mode: IconColorMode = mode_raw if mode_raw in VALID_ICON_COLOR_MODES else fb.icon_color_mode

        if "custom_icon_color" in data:
            custom_icon_color = _normalize_optional_color(
                data.get("custom_icon_color"),
                fb.custom_icon_color,
            )
        else:
            custom_icon_color = fb.custom_icon_color

        recolor_app_icon = _parse_bool(
            data.get("recolor_app_icon", fb.recolor_app_icon),
            default=fb.recolor_app_icon,
        )

        return cls(
            key_color=key_color,
            background_color=background_color,
            text_color=text_color,
            selection_color=selection_color,
            icon_color_mode=mode,
            custom_icon_color=custom_icon_color,
            recolor_app_icon=recolor_app_icon,
        )

    def save_to_settings(self, settings: QSettings, *, group: str = "theme") -> None:
        """Persist ThemeConfig into a QSettings group."""
        settings.beginGroup(group)
        try:
            settings.setValue("key_color", QColor(self.key_color).name())
            settings.setValue("background_color", QColor(self.background_color).name())
            settings.setValue("text_color", QColor(self.text_color).name())
            settings.setValue("selection_color", self.selection_color or "")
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
            data: dict[str, Any] = {}
            for key in ("key_color", "background_color", "text_color", "icon_color_mode", "recolor_app_icon"):
                if settings.contains(key):
                    data[key] = settings.value(key)
            for opt_key in ("selection_color", "custom_icon_color"):
                if settings.contains(opt_key):
                    val = settings.value(opt_key)
                    data[opt_key] = val if val else None
        finally:
            settings.endGroup()

        return cls.from_dict(data, defaults=fb)


@dataclass(frozen=True)
class ThemePreset:
    """Named theme preset (dark or light) bundling background, text, key, and selection colors."""

    id: str
    label: str
    config: ThemeConfig
    appearance: ThemeAppearance = "dark"

    @property
    def is_dark(self) -> bool:
        return self.appearance == "dark"


THEME_PRESETS: dict[str, ThemePreset] = {
    preset.id: preset
    for preset in (
        # --- 12 Dark Themes ---
        ThemePreset(
            id="midnight_blue",
            label="Midnight Blue",
            appearance="dark",
            config=ThemeConfig(
                key_color="#3B82F6",
                background_color="#1E1F22",
                text_color="#E8EAED",
                selection_color="#2563EB",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="nordic_slate",
            label="Nordic Slate",
            appearance="dark",
            config=ThemeConfig(
                key_color="#88C0D0",
                background_color="#242933",
                text_color="#ECEFF4",
                selection_color="#5E81AC",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="tokyo_violet",
            label="Tokyo Violet",
            appearance="dark",
            config=ThemeConfig(
                key_color="#A855F7",
                background_color="#1A1B26",
                text_color="#C0CAF5",
                selection_color="#7C3AED",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="forest_emerald",
            label="Forest Emerald",
            appearance="dark",
            config=ThemeConfig(
                key_color="#10B981",
                background_color="#16201C",
                text_color="#E6F2EC",
                selection_color="#059669",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="warm_espresso",
            label="Warm Espresso",
            appearance="dark",
            config=ThemeConfig(
                key_color="#F59E0B",
                background_color="#231F1D",
                text_color="#F2E9DF",
                selection_color="#D97706",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="crimson_obsidian",
            label="Crimson Obsidian",
            appearance="dark",
            config=ThemeConfig(
                key_color="#F43F5E",
                background_color="#141417",
                text_color="#F1F2F6",
                selection_color="#E11D48",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="deep_ocean",
            label="Deep Ocean",
            appearance="dark",
            config=ThemeConfig(
                key_color="#06B6D4",
                background_color="#0F172A",
                text_color="#E2E8F0",
                selection_color="#0284C7",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="dracula_plum",
            label="Dracula Plum",
            appearance="dark",
            config=ThemeConfig(
                key_color="#FF79C6",
                background_color="#21222C",
                text_color="#F8F8F2",
                selection_color="#BD93F9",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="sunset_terracotta",
            label="Sunset Terracotta",
            appearance="dark",
            config=ThemeConfig(
                key_color="#FB923C",
                background_color="#221B1A",
                text_color="#F5EAE6",
                selection_color="#EA580C",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="monokai_olive",
            label="Monokai Olive",
            appearance="dark",
            config=ThemeConfig(
                key_color="#A6E22E",
                background_color="#1E1F1C",
                text_color="#F8F8F2",
                selection_color="#4D7C0F",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="graphite_mono",
            label="Graphite Mono",
            appearance="dark",
            config=ThemeConfig(
                key_color="#9CA3AF",
                background_color="#1C1C1E",
                text_color="#EAEAEA",
                selection_color="#52525B",
                icon_color_mode="neutral",
            ),
        ),
        ThemePreset(
            id="cyber_teal",
            label="Cyber Teal",
            appearance="dark",
            config=ThemeConfig(
                key_color="#14B8A6",
                background_color="#11181C",
                text_color="#E3F2F7",
                selection_color="#0F766E",
                icon_color_mode="tinted",
            ),
        ),
        # --- 6 Light Themes ---
        ThemePreset(
            id="daylight_blue",
            label="Daylight Blue",
            appearance="light",
            config=ThemeConfig(
                key_color="#2563EB",
                background_color="#F3F4F6",
                text_color="#1F2937",
                selection_color="#3B82F6",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="nord_snow",
            label="Nord Snow",
            appearance="light",
            config=ThemeConfig(
                key_color="#5E81AC",
                background_color="#ECEFF4",
                text_color="#2E3440",
                selection_color="#81A1C1",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="mint_breeze",
            label="Mint Breeze",
            appearance="light",
            config=ThemeConfig(
                key_color="#059669",
                background_color="#EEF5F1",
                text_color="#1B2E26",
                selection_color="#10B981",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="warm_paper",
            label="Warm Paper",
            appearance="light",
            config=ThemeConfig(
                key_color="#D97706",
                background_color="#F7F2E8",
                text_color="#332B24",
                selection_color="#F59E0B",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="lavender_mist",
            label="Lavender Mist",
            appearance="light",
            config=ThemeConfig(
                key_color="#7C3AED",
                background_color="#F4F2FA",
                text_color="#26213A",
                selection_color="#8B5CF6",
                icon_color_mode="tinted",
            ),
        ),
        ThemePreset(
            id="rose_blossom",
            label="Rose Blossom",
            appearance="light",
            config=ThemeConfig(
                key_color="#E11D48",
                background_color="#FAF2F4",
                text_color="#341F26",
                selection_color="#F43F5E",
                icon_color_mode="tinted",
            ),
        ),
    )
}


def list_theme_presets(*, appearance: ThemeAppearance | None = None) -> list[ThemePreset]:
    """Return built-in theme presets (all 18 by default, or filtered by 'dark'/'light')."""
    if appearance is None:
        return list(THEME_PRESETS.values())
    return [preset for preset in THEME_PRESETS.values() if preset.appearance == appearance]


def get_theme_preset(name_or_id: str) -> ThemeConfig:
    """Look up a built-in ThemePreset by id (e.g. ``'nordic_slate'``, ``'daylight_blue'``) or label."""
    key = name_or_id.strip().lower().replace(" ", "_").replace("-", "_")
    if key in THEME_PRESETS:
        return THEME_PRESETS[key].config
    for preset in THEME_PRESETS.values():
        if preset.label.lower() == name_or_id.strip().lower():
            return preset.config
    available = ", ".join(THEME_PRESETS.keys())
    raise KeyError(f"Unknown theme preset {name_or_id!r}. Available presets: {available}")


def generate_random_theme_config(
    *,
    appearance: Literal["dark", "light", "auto"] = "dark",
    rng: random.Random | None = None,
    recolor_app_icon: bool = True,
) -> ThemeConfig:
    """Generate a harmonious, high-contrast dark or light ThemeConfig using HSL color theory."""
    r = rng or random.Random()
    resolved_appearance = r.choice(("dark", "light")) if appearance == "auto" else appearance

    key_h = r.uniform(0.0, 1.0)
    sel_shift = r.choice((-0.07, -0.04, 0.0, 0.04, 0.07))
    sel_h = (key_h + sel_shift) % 1.0
    bg_h = (key_h + r.uniform(-0.04, 0.04)) % 1.0

    if resolved_appearance == "dark":
        bg = QColor.fromHslF(bg_h, r.uniform(0.08, 0.24), r.uniform(0.10, 0.16))
        text = QColor.fromHslF(bg_h, r.uniform(0.06, 0.20), r.uniform(0.90, 0.95))
        key = QColor.fromHslF(key_h, r.uniform(0.62, 0.88), r.uniform(0.54, 0.65))
        sel = QColor.fromHslF(sel_h, r.uniform(0.50, 0.78), r.uniform(0.42, 0.54))
    elif resolved_appearance == "light":
        bg = QColor.fromHslF(bg_h, r.uniform(0.10, 0.28), r.uniform(0.94, 0.97))
        text = QColor.fromHslF(bg_h, r.uniform(0.14, 0.28), r.uniform(0.14, 0.21))
        key = QColor.fromHslF(key_h, r.uniform(0.62, 0.84), r.uniform(0.40, 0.50))
        sel = QColor.fromHslF(sel_h, r.uniform(0.54, 0.76), r.uniform(0.48, 0.58))
    else:
        raise ValueError(f"Unsupported appearance: {appearance!r} (expected 'dark', 'light', or 'auto')")

    # Double-check legibility guarantees
    if resolved_appearance == "dark" and relative_luminance(bg) >= 0.35:
        bg = QColor("#1E1F22")
    elif resolved_appearance == "light" and relative_luminance(bg) < 0.35:
        bg = QColor("#F3F4F6")

    return ThemeConfig(
        key_color=key.name(),
        background_color=bg.name(),
        text_color=text.name(),
        selection_color=sel.name(),
        icon_color_mode="tinted",
        recolor_app_icon=recolor_app_icon,
    )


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
    """Single source of truth for applying themes, presets, icon theme colors, and app icons.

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
        icon = self.build_preview_app_icon(
            self._config,
            sizes=tuple(int(s) for s in sizes),
            device_pixel_ratio=1.0,
        )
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

    def apply_preset(self, preset_name_or_id: str, *, save: bool = True) -> QPalette:
        """Apply one of the built-in named ThemePresets (e.g. ``'nordic_slate'``)."""
        preset_cfg = get_theme_preset(preset_name_or_id)
        return self.apply(preset_cfg, save=save)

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
        title: str = "Theme & Color Settings",
        theme_presets: Sequence[ThemePreset] | None = None,
        presets: Sequence[tuple[str, str]] | None = None,
        preview_app_icon_svg: SvgSource | None = None,
        show_theme_presets: bool = True,
        show_randomize: bool = True,
        show_presets: bool = True,
        show_color_fields: bool = True,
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
            theme_presets=tuple(theme_presets) if theme_presets is not None else tuple(list_theme_presets()),
            presets=tuple(presets) if presets is not None else DEFAULT_KEY_COLOR_PRESETS,
            preview_app_icon_svg=preview_app_icon_svg,
            show_theme_presets=show_theme_presets,
            show_randomize=show_randomize,
            show_presets=show_presets,
            show_color_fields=show_color_fields,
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
            background_color=draft.background_color,
            text_color=draft.text_color,
            selection_color=draft.selection_color,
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
        badge_bg = colors.accent if draft.recolor_app_icon else _DEFAULT_APP_BADGE_NEUTRAL_BG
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
    default_preset: str | None = None,
    default_key_color: str | None = None,
    default_background_color: str | None = None,
    default_text_color: str | None = None,
    default_selection_color: str | None = None,
    default_icon_color_mode: IconColorMode | None = None,
    default_custom_icon_color: str | None = None,
    default_recolor_app_icon: bool | None = None,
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
    """Initialize the app's dark theme with application-defined default preset / colors.

    Pass ``default_preset`` (e.g. ``'nordic_slate'`` or ``'tokyo_violet'``) and/or individual
    ``default_*`` color overrides to establish the app's standard theme when no saved settings
    are loaded. Pass ``svg_zips`` to register external SVG ZIP archives right away.
    """
    if default_config is not None:
        resolved_default = default_config
    else:
        base_default = get_theme_preset(default_preset) if default_preset is not None else ThemeConfig()
        updates: dict[str, Any] = {}
        if default_key_color is not None:
            updates["key_color"] = default_key_color
        if default_background_color is not None:
            updates["background_color"] = default_background_color
        if default_text_color is not None:
            updates["text_color"] = default_text_color
        if default_selection_color is not None:
            updates["selection_color"] = default_selection_color
        if default_icon_color_mode is not None:
            updates["icon_color_mode"] = default_icon_color_mode
        if default_custom_icon_color is not None:
            updates["custom_icon_color"] = default_custom_icon_color
        if default_recolor_app_icon is not None:
            updates["recolor_app_icon"] = default_recolor_app_icon
        resolved_default = replace(base_default, **updates) if updates else base_default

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
