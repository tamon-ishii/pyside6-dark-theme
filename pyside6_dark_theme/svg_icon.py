"""Runtime-recolorable SVG pictogram QIcon with theme color + per-icon overrides."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
import hashlib
from pathlib import Path
from typing import Any
import weakref

from PySide6.QtCore import QByteArray, QFile, QIODevice, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
import shiboken6

from .svg_bundle import (
    DEFAULT_ICO_SIZES,
    ExportIconFormat,
    clear_registered_svg_zips,
    clear_used_svgs,
    export_icon_to_ico,
    export_used_icons,
    export_used_svgs_to_zip,
    is_zip_svg_uri,
    list_registered_svg_zips,
    list_used_svgs,
    load_svg_from_zip_uri,
    record_used_svg,
    register_svg_zip,
    unregister_svg_zip,
)

ColorLike = QColor | str | Qt.GlobalColor
SvgSource = str | Path | bytes | QByteArray

_DEFAULT_THEME_COLOR = "#E8EAED"
_DEFAULT_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64)
_MAX_CACHE_ENTRIES = 512


def _to_qcolor(value: ColorLike) -> QColor:
    """Convert a color-like argument to a valid QColor."""
    color = QColor(value) if not isinstance(value, QColor) else QColor(value)
    if not color.isValid():
        raise ValueError(f"Invalid color value: {value!r}")
    return color


def _dimmed_color(color: QColor, alpha_factor: float) -> QColor:
    """Return a copy of color with alpha multiplied by alpha_factor."""
    dimmed = QColor(color)
    clamped_factor = max(0.0, min(1.0, alpha_factor))
    dimmed.setAlpha(round(color.alpha() * clamped_factor))
    return dimmed


def _resolve_dpr(device_pixel_ratio: float | None) -> float:
    """Resolve rendering device pixel ratio (at least 2.0 by default for crisp HiDPI)."""
    if device_pixel_ratio is not None:
        if device_pixel_ratio <= 0:
            raise ValueError(f"device_pixel_ratio must be positive, got {device_pixel_ratio}")
        return float(device_pixel_ratio)

    app = QGuiApplication.instance()
    if isinstance(app, QGuiApplication):
        screen = app.primaryScreen()
        if screen is not None:
            return max(2.0, float(screen.devicePixelRatio()))
    return 2.0


def _load_svg_source(source: SvgSource) -> tuple[bytes, str | None]:
    """Load raw SVG bytes and optional logical name from file, Qt resource, zip:// URI, or inline SVG."""
    inferred_name: str | None = None

    if isinstance(source, QByteArray):
        data = bytes(source.data())
    elif isinstance(source, bytes):
        data = source
    elif isinstance(source, Path):
        data = source.read_bytes()
        inferred_name = source.name
    elif isinstance(source, str):
        stripped = source.lstrip()
        if stripped.startswith("<") and "<svg" in stripped.lower():
            data = source.encode("utf-8")
        elif is_zip_svg_uri(source):
            data, inferred_name = load_svg_from_zip_uri(source)
        elif source.startswith(":/"):
            qfile = QFile(source)
            if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
                raise FileNotFoundError(f"Qt resource not found: {source!r}")
            try:
                data = bytes(qfile.readAll().data())
            finally:
                qfile.close()
            inferred_name = source[2:].lstrip("/")
        else:
            path = Path(source)
            data = path.read_bytes()
            inferred_name = path.name
    else:
        raise TypeError(f"Unsupported SVG source type: {type(source).__name__}")

    if not data:
        raise ValueError("SVG source is empty")
    return data, inferred_name


class SvgPictogramIcon(QIcon):
    """A QIcon subclass for monochrome SVG pictograms with shared theme color and per-icon overrides.

    Color precedence:
      1. Per-icon explicit color (passed via ``color=...`` or ``set_color(...)``) always wins.
      2. Shared theme color (configured via ``SvgPictogramIcon.set_theme_color(...)`` or
         ``set_theme_palette(...)``) is used whenever no per-icon override is set, and updates
         all theme-following icons (and their bound widgets/actions) automatically at runtime.

    SVG sources can be local file paths, Qt resource paths (``:/...``), registered ZIP archive
    URIs (``zip://...``), or inline SVG strings/bytes.
    """

    _pixmap_cache: OrderedDict[tuple[str, int, int, float], QPixmap] = OrderedDict()
    _instances: list[weakref.ref[SvgPictogramIcon]] = []

    _theme_color: QColor = QColor(_DEFAULT_THEME_COLOR)
    _theme_disabled_color: QColor | None = None
    _theme_active_color: QColor | None = None
    _theme_selected_color: QColor | None = None

    def __init__(
        self,
        source: SvgSource,
        color: ColorLike | None = None,
        *,
        name: str | None = None,
        disabled_color: ColorLike | None = None,
        active_color: ColorLike | None = None,
        selected_color: ColorLike | None = None,
        sizes: Sequence[int] = _DEFAULT_SIZES,
        device_pixel_ratio: float | None = None,
        disabled_alpha_factor: float = 0.42,
    ) -> None:
        super().__init__()
        if not sizes:
            raise ValueError("sizes must contain at least one positive integer")
        if any(size <= 0 for size in sizes):
            raise ValueError(f"All icon sizes must be positive, got {sizes!r}")

        self._svg_bytes, inferred_name = _load_svg_source(source)
        self._svg_digest: str = hashlib.sha256(self._svg_bytes).hexdigest()

        # Validate SVG upfront so broken paths/markup fail immediately.
        validator = QSvgRenderer(QByteArray(self._svg_bytes))
        if not validator.isValid():
            raise ValueError("Invalid SVG content: QSvgRenderer could not parse the SVG")

        self._svg_name: str = record_used_svg(self._svg_bytes, name=name or inferred_name)

        self._sizes: tuple[int, ...] = tuple(int(s) for s in sizes)
        self._device_pixel_ratio: float | None = device_pixel_ratio
        self._disabled_alpha_factor: float = disabled_alpha_factor
        self._bound_targets: list[weakref.ref[Any]] = []
        self._bound_tabs: list[tuple[weakref.ref[Any], weakref.ref[Any]]] = []
        self._bound_callbacks: list[tuple[weakref.ref[Any], Callable[[SvgPictogramIcon], None]]] = []

        # Per-icon color overrides (None means fall back to the shared theme color)
        self._color_override: QColor | None = _to_qcolor(color) if color is not None else None
        self._disabled_color_override: QColor | None = (
            _to_qcolor(disabled_color) if disabled_color is not None else None
        )
        self._active_color_override: QColor | None = (
            _to_qcolor(active_color) if active_color is not None else None
        )
        self._selected_color_override: QColor | None = (
            _to_qcolor(selected_color) if selected_color is not None else None
        )

        self._color: QColor = QColor()
        self._disabled_color: QColor = QColor()
        self._active_color: QColor = QColor()
        self._selected_color: QColor = QColor()

        self._register_instance(self)
        self._apply_effective_colors()

    @classmethod
    def _register_instance(cls, instance: SvgPictogramIcon) -> None:
        """Track live instances via weakrefs so theme color changes refresh them automatically."""
        cls._instances = [ref for ref in cls._instances if ref() is not None]
        cls._instances.append(weakref.ref(instance))

    @classmethod
    def theme_color(cls) -> QColor:
        """Return the current shared icon theme color."""
        return QColor(cls._theme_color)

    @classmethod
    def set_theme_color(
        cls,
        color: ColorLike,
        *,
        disabled_color: ColorLike | None = None,
        active_color: ColorLike | None = None,
        selected_color: ColorLike | None = None,
    ) -> None:
        """Set the shared theme color for all icons that do not specify an individual color.

        Icons with per-icon color overrides keep their individual colors.
        """
        cls._theme_color = _to_qcolor(color)
        cls._theme_disabled_color = (
            _to_qcolor(disabled_color) if disabled_color is not None else None
        )
        cls._theme_active_color = _to_qcolor(active_color) if active_color is not None else None
        cls._theme_selected_color = (
            _to_qcolor(selected_color) if selected_color is not None else None
        )
        cls._refresh_theme_followers()

    @classmethod
    def set_theme_palette(
        cls,
        palette: QPalette,
        *,
        role: QPalette.ColorRole = QPalette.ColorRole.WindowText,
        active_role: QPalette.ColorRole | None = None,
        selected_role: QPalette.ColorRole = QPalette.ColorRole.HighlightedText,
        color_override: ColorLike | None = None,
    ) -> None:
        """Sync the shared icon theme color with a QPalette.

        If ``color_override`` is provided, it is used for Normal/Active while Disabled and
        Selected still follow the palette.
        """
        normal = (
            _to_qcolor(color_override)
            if color_override is not None
            else palette.color(QPalette.ColorGroup.Active, role)
        )
        active = (
            _to_qcolor(color_override)
            if color_override is not None and active_role is None
            else palette.color(QPalette.ColorGroup.Active, active_role or role)
        )
        cls.set_theme_color(
            normal,
            disabled_color=palette.color(QPalette.ColorGroup.Disabled, role),
            active_color=active,
            selected_color=palette.color(QPalette.ColorGroup.Active, selected_role),
        )

    @classmethod
    def reset_theme_color(cls) -> None:
        """Reset the shared icon theme color back to its built-in default."""
        cls.set_theme_color(_DEFAULT_THEME_COLOR)

    @classmethod
    def _refresh_theme_followers(cls) -> None:
        """Rebuild every live icon that inherits at least one color from the shared theme."""
        alive: list[weakref.ref[SvgPictogramIcon]] = []
        for ref in cls._instances:
            icon = ref()
            if icon is None or not _is_qt_object_alive(icon):
                continue
            alive.append(ref)
            if icon._depends_on_theme():
                icon._apply_effective_colors()
                icon._refresh_bound_targets()
        cls._instances = alive

    @classmethod
    def from_palette(
        cls,
        source: SvgSource,
        palette: QPalette,
        *,
        role: QPalette.ColorRole = QPalette.ColorRole.WindowText,
        active_role: QPalette.ColorRole | None = None,
        selected_role: QPalette.ColorRole = QPalette.ColorRole.HighlightedText,
        sizes: Sequence[int] = _DEFAULT_SIZES,
        device_pixel_ratio: float | None = None,
    ) -> SvgPictogramIcon:
        """Create an SvgPictogramIcon with explicit per-icon colors taken from a QPalette."""
        normal = palette.color(QPalette.ColorGroup.Active, role)
        disabled = palette.color(QPalette.ColorGroup.Disabled, role)
        active = palette.color(QPalette.ColorGroup.Active, active_role or role)
        selected = palette.color(QPalette.ColorGroup.Active, selected_role)
        return cls(
            source,
            color=normal,
            disabled_color=disabled,
            active_color=active,
            selected_color=selected,
            sizes=sizes,
            device_pixel_ratio=device_pixel_ratio,
        )

    @classmethod
    def register_zip(cls, zip_source: str | Path | bytes, *, alias: str | None = None) -> list[str]:
        """Register an external ZIP file so its SVGs can be loaded via ``zip://...`` notation."""
        return register_svg_zip(zip_source, alias=alias)

    @classmethod
    def unregister_zip(cls, alias: str | None = None) -> None:
        """Unregister a named ZIP archive (or all unnamed default ZIPs when alias is None)."""
        unregister_svg_zip(alias=alias)

    @classmethod
    def clear_registered_zips(cls) -> None:
        """Clear all registered SVG ZIP archives."""
        clear_registered_svg_zips()

    @classmethod
    def list_registered_zip_svgs(cls, alias: str | None = None) -> list[str]:
        """List available ``zip://...`` URIs from registered SVG ZIP archives."""
        return list_registered_svg_zips(alias=alias)

    @classmethod
    def list_used_svgs(cls) -> dict[str, bytes]:
        """Return ``{entry_name: svg_bytes}`` for all SVGs loaded during this session."""
        return list_used_svgs()

    @classmethod
    def clear_used_svgs(cls) -> None:
        """Clear the tracked list of used SVG icons."""
        clear_used_svgs()

    @classmethod
    def export_used_svgs_to_zip(
        cls,
        output_zip: str | Path,
        *,
        include_ico: bool = False,
        ico_color: ColorLike | None = None,
        ico_sizes: Sequence[int] = DEFAULT_ICO_SIZES,
    ) -> list[str]:
        """Export all used SVGs into a ZIP archive (and optionally matching .ico files)."""
        resolved = _to_qcolor(ico_color) if ico_color is not None else None
        return export_used_svgs_to_zip(
            output_zip,
            include_ico=include_ico,
            ico_color=resolved,
            ico_sizes=ico_sizes,
        )

    @classmethod
    def export_used_icons(
        cls,
        output_dir: str | Path,
        *,
        format: ExportIconFormat = "ico",
        color: ColorLike | None = None,
        sizes: Sequence[int] = DEFAULT_ICO_SIZES,
        png_size: int = 64,
    ) -> list[Path]:
        """Export all used SVGs to ``output_dir`` as ``.ico``, ``.png``, or ``.svg`` files."""
        resolved = _to_qcolor(color) if color is not None else None
        return export_used_icons(
            output_dir,
            format=format,
            color=resolved,
            sizes=sizes,
            png_size=png_size,
        )

    @classmethod
    def clear_cache(cls) -> None:
        """Clear the shared rendered pixmap cache."""
        cls._pixmap_cache.clear()

    @property
    def svg_name(self) -> str:
        """Logical archive/file name assigned to this SVG for export."""
        return self._svg_name

    @property
    def uses_theme_color(self) -> bool:
        """True when this icon follows the shared theme color (no per-icon primary override)."""
        return self._color_override is None

    def export_ico(
        self,
        output_path: str | Path,
        *,
        sizes: Sequence[int] = DEFAULT_ICO_SIZES,
        mode: QIcon.Mode = QIcon.Mode.Normal,
    ) -> Path:
        """Export this icon in its current color as a multi-size ``.ico`` file."""
        return export_icon_to_ico(self, output_path, sizes=sizes, mode=mode)

    def export_png(
        self,
        output_path: str | Path,
        *,
        size: int = 64,
        mode: QIcon.Mode = QIcon.Mode.Normal,
    ) -> Path:
        """Export this icon in its current color as a transparent PNG file."""
        from .svg_bundle import _pixmap_to_png_bytes, _render_svg_pixmap_exact

        mode_colors = {
            QIcon.Mode.Normal: self._color,
            QIcon.Mode.Disabled: self._disabled_color,
            QIcon.Mode.Active: self._active_color,
            QIcon.Mode.Selected: self._selected_color,
        }
        pm = _render_svg_pixmap_exact(self._svg_bytes, int(size), mode_colors[mode])
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_pixmap_to_png_bytes(pm))
        return path

    def export_svg(self, output_path: str | Path) -> Path:
        """Export the raw SVG source of this icon to a ``.svg`` file."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self._svg_bytes)
        return path

    @property
    def color(self) -> QColor:
        """Current effective color for QIcon.Mode.Normal."""
        return QColor(self._color)

    @property
    def disabled_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Disabled."""
        return QColor(self._disabled_color)

    @property
    def active_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Active."""
        return QColor(self._active_color)

    @property
    def selected_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Selected."""
        return QColor(self._selected_color)

    def set_color(
        self,
        color: ColorLike | None,
        *,
        disabled_color: ColorLike | None = None,
        active_color: ColorLike | None = None,
        selected_color: ColorLike | None = None,
    ) -> SvgPictogramIcon:
        """Set a per-icon color override at runtime (takes precedence over the theme color).

        Pass ``color=None`` to clear the per-icon override and follow the shared theme color.
        """
        self._color_override = _to_qcolor(color) if color is not None else None
        self._disabled_color_override = (
            _to_qcolor(disabled_color) if disabled_color is not None else None
        )
        self._active_color_override = (
            _to_qcolor(active_color) if active_color is not None else None
        )
        self._selected_color_override = (
            _to_qcolor(selected_color) if selected_color is not None else None
        )

        self._apply_effective_colors()
        self._refresh_bound_targets()
        return self

    def reset_to_theme(self) -> SvgPictogramIcon:
        """Clear all per-icon color overrides so this icon follows the shared theme color."""
        return self.set_color(None)

    def apply_palette(
        self,
        palette: QPalette,
        *,
        role: QPalette.ColorRole = QPalette.ColorRole.WindowText,
        active_role: QPalette.ColorRole | None = None,
        selected_role: QPalette.ColorRole = QPalette.ColorRole.HighlightedText,
    ) -> SvgPictogramIcon:
        """Update this icon's per-icon colors at runtime from a QPalette."""
        return self.set_color(
            palette.color(QPalette.ColorGroup.Active, role),
            disabled_color=palette.color(QPalette.ColorGroup.Disabled, role),
            active_color=palette.color(QPalette.ColorGroup.Active, active_role or role),
            selected_color=palette.color(QPalette.ColorGroup.Active, selected_role),
        )

    def recolored(
        self,
        color: ColorLike | None,
        *,
        disabled_color: ColorLike | None = None,
        active_color: ColorLike | None = None,
        selected_color: ColorLike | None = None,
    ) -> SvgPictogramIcon:
        """Return a new SvgPictogramIcon with different colors without mutating self."""
        return SvgPictogramIcon(
            self._svg_bytes,
            color=color,
            disabled_color=disabled_color,
            active_color=active_color,
            selected_color=selected_color,
            sizes=self._sizes,
            device_pixel_ratio=self._device_pixel_ratio,
            disabled_alpha_factor=self._disabled_alpha_factor,
        )

    def bind(self, target: Any) -> SvgPictogramIcon:
        """Apply this icon to target (e.g., QPushButton, QToolButton, QAction) and track it.

        Whenever this icon's effective color changes (via ``set_color()``, ``reset_to_theme()``,
        or a shared theme update), ``target.setIcon(self)`` is invoked automatically.
        Targets are held via weak references to avoid leaks.
        """
        if not hasattr(target, "setIcon") or not callable(target.setIcon):
            raise TypeError(f"Target {target!r} does not have a callable setIcon() method")

        target.setIcon(self)

        # Avoid duplicate registrations while pruning expired references
        alive: list[weakref.ref[Any]] = []
        already_bound = False
        for ref in self._bound_targets:
            obj = ref()
            if obj is None or not _is_qt_object_alive(obj):
                continue
            alive.append(ref)
            if obj is target:
                already_bound = True

        if not already_bound:
            alive.append(weakref.ref(target))
        self._bound_targets = alive
        return self

    def bind_tab(self, tab_widget: Any, page: Any) -> SvgPictogramIcon:
        """Bind this icon to a QTabWidget tab identified by its page widget.

        Because the tab index is resolved dynamically via ``tab_widget.indexOf(page)``,
        reordering or removing other tabs will never break icon updates.
        """
        if not hasattr(tab_widget, "indexOf") or not hasattr(tab_widget, "setTabIcon"):
            raise TypeError(f"{tab_widget!r} must provide indexOf() and setTabIcon()")

        index = tab_widget.indexOf(page)
        if index >= 0:
            tab_widget.setTabIcon(index, self)

        alive: list[tuple[weakref.ref[Any], weakref.ref[Any]]] = []
        already_bound = False
        for tab_ref, page_ref in self._bound_tabs:
            tw = tab_ref()
            pg = page_ref()
            if tw is None or pg is None or not _is_qt_object_alive(tw) or not _is_qt_object_alive(pg):
                continue
            alive.append((tab_ref, page_ref))
            if tw is tab_widget and pg is page:
                already_bound = True

        if not already_bound:
            alive.append((weakref.ref(tab_widget), weakref.ref(page)))
        self._bound_tabs = alive
        return self

    def bind_callback(
        self,
        owner: Any,
        callback: Callable[[SvgPictogramIcon], None],
    ) -> SvgPictogramIcon:
        """Register an arbitrary setter callback tied to ``owner``'s lifetime.

        Immediately invokes ``callback(self)`` and re-invokes it on color/theme updates
        while ``owner`` remains alive.
        """
        callback(self)
        alive: list[tuple[weakref.ref[Any], Callable[[SvgPictogramIcon], None]]] = []
        for owner_ref, cb in self._bound_callbacks:
            obj = owner_ref()
            if obj is None or not _is_qt_object_alive(obj):
                continue
            alive.append((owner_ref, cb))
        alive.append((weakref.ref(owner), callback))
        self._bound_callbacks = alive
        return self

    def unbind(self, target: Any) -> None:
        """Stop automatically updating target (widget, action, tab page, or callback owner)."""
        self._bound_targets = [
            ref
            for ref in self._bound_targets
            if (obj := ref()) is not None and _is_qt_object_alive(obj) and obj is not target
        ]
        self._bound_tabs = [
            (tab_ref, page_ref)
            for tab_ref, page_ref in self._bound_tabs
            if (tw := tab_ref()) is not None
            and (pg := page_ref()) is not None
            and _is_qt_object_alive(tw)
            and _is_qt_object_alive(pg)
            and tw is not target
            and pg is not target
        ]
        self._bound_callbacks = [
            (owner_ref, cb)
            for owner_ref, cb in self._bound_callbacks
            if (obj := owner_ref()) is not None and _is_qt_object_alive(obj) and obj is not target
        ]

    def _depends_on_theme(self) -> bool:
        """Return True if any mode color is inherited from the shared theme."""
        return self._color_override is None

    def _apply_effective_colors(self) -> None:
        """Resolve effective mode colors (per-icon override > shared theme) and rebuild."""
        if self._color_override is not None:
            normal = QColor(self._color_override)
            disabled = (
                QColor(self._disabled_color_override)
                if self._disabled_color_override is not None
                else _dimmed_color(normal, self._disabled_alpha_factor)
            )
            active = (
                QColor(self._active_color_override)
                if self._active_color_override is not None
                else QColor(normal)
            )
            selected = (
                QColor(self._selected_color_override)
                if self._selected_color_override is not None
                else QColor(normal)
            )
        else:
            cls = type(self)
            normal = QColor(cls._theme_color)
            disabled = (
                QColor(self._disabled_color_override)
                if self._disabled_color_override is not None
                else (
                    QColor(cls._theme_disabled_color)
                    if cls._theme_disabled_color is not None
                    else _dimmed_color(normal, self._disabled_alpha_factor)
                )
            )
            active = (
                QColor(self._active_color_override)
                if self._active_color_override is not None
                else (
                    QColor(cls._theme_active_color)
                    if cls._theme_active_color is not None
                    else QColor(normal)
                )
            )
            selected = (
                QColor(self._selected_color_override)
                if self._selected_color_override is not None
                else (
                    QColor(cls._theme_selected_color)
                    if cls._theme_selected_color is not None
                    else QColor(normal)
                )
            )

        self._color = normal
        self._disabled_color = disabled
        self._active_color = active
        self._selected_color = selected
        self._rebuild()

    def _rebuild(self) -> None:
        """Render tinted pixmaps for all modes and sizes, then swap into self."""
        dpr = _resolve_dpr(self._device_pixel_ratio)
        renderer = QSvgRenderer(QByteArray(self._svg_bytes))

        rebuilt = QIcon()
        mode_colors: tuple[tuple[QIcon.Mode, QColor], ...] = (
            (QIcon.Mode.Normal, self._color),
            (QIcon.Mode.Disabled, self._disabled_color),
            (QIcon.Mode.Active, self._active_color),
            (QIcon.Mode.Selected, self._selected_color),
        )

        for mode, color in mode_colors:
            for logical_size in self._sizes:
                pixmap = self._render_tinted_pixmap(renderer, logical_size, color, dpr)
                rebuilt.addPixmap(pixmap, mode, QIcon.State.Off)
                rebuilt.addPixmap(pixmap, mode, QIcon.State.On)

        self.swap(rebuilt)

    def _render_tinted_pixmap(
        self,
        renderer: QSvgRenderer,
        logical_size: int,
        color: QColor,
        dpr: float,
    ) -> QPixmap:
        """Render the SVG to a HiDPI QPixmap and tint it with CompositionMode_SourceIn."""
        cache_key = (self._svg_digest, color.rgba(), logical_size, dpr)
        cached = self._pixmap_cache.get(cache_key)
        if cached is not None and not cached.isNull():
            self._pixmap_cache.move_to_end(cache_key)
            return cached

        pixel_size = max(1, round(logical_size * dpr))
        pixmap = QPixmap(QSize(pixel_size, pixel_size))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)

        # Preserve SVG aspect ratio centered within the square logical bounds
        default_size = renderer.defaultSize()
        if default_size.isValid() and default_size.width() > 0 and default_size.height() > 0:
            fitted = QSizeF(default_size).scaled(
                QSizeF(logical_size, logical_size),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            offset = QPointF(
                (logical_size - fitted.width()) / 2.0,
                (logical_size - fitted.height()) / 2.0,
            )
            bounds = QRectF(offset, fitted)
        else:
            bounds = QRectF(0.0, 0.0, float(logical_size), float(logical_size))

        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            renderer.render(painter, bounds)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(), color)
        finally:
            painter.end()

        self._pixmap_cache[cache_key] = pixmap
        if len(self._pixmap_cache) > _MAX_CACHE_ENTRIES:
            self._pixmap_cache.popitem(last=False)

        return pixmap

    def _refresh_bound_targets(self) -> None:
        """Re-apply this icon to all still-alive bound targets, tabs, and callbacks."""
        alive: list[weakref.ref[Any]] = []
        for ref in self._bound_targets:
            target = ref()
            if target is None or not _is_qt_object_alive(target):
                continue
            target.setIcon(self)
            alive.append(ref)
        self._bound_targets = alive

        alive_tabs: list[tuple[weakref.ref[Any], weakref.ref[Any]]] = []
        for tab_ref, page_ref in self._bound_tabs:
            tw = tab_ref()
            pg = page_ref()
            if tw is None or pg is None or not _is_qt_object_alive(tw) or not _is_qt_object_alive(pg):
                continue
            index = tw.indexOf(pg)
            if index >= 0:
                tw.setTabIcon(index, self)
            alive_tabs.append((tab_ref, page_ref))
        self._bound_tabs = alive_tabs

        alive_callbacks: list[tuple[weakref.ref[Any], Callable[[SvgPictogramIcon], None]]] = []
        for owner_ref, cb in self._bound_callbacks:
            owner = owner_ref()
            if owner is None or not _is_qt_object_alive(owner):
                continue
            cb(self)
            alive_callbacks.append((owner_ref, cb))
        self._bound_callbacks = alive_callbacks


def create_app_badge_icon(
    source: SvgSource,
    background_color: ColorLike,
    *,
    name: str | None = None,
    foreground_color: ColorLike | None = None,
    sizes: Sequence[int] = (16, 24, 32, 48, 64, 128, 256),
    corner_radius_ratio: float = 0.22,
    padding_ratio: float = 0.20,
    device_pixel_ratio: float | None = None,
) -> QIcon:
    """Create a 2-layer app icon (rounded key-color badge + auto-contrasting SVG pictogram).

    Supports local files, Qt resources (``:/...``), registered ZIP URIs (``zip://...``),
    or inline SVG strings. Returns a standard ``QIcon`` populated with multi-size HiDPI
    ``QPixmap`` entries suitable for ``QApplication.setWindowIcon()`` and ``export_icon_to_ico()``.
    """
    from .color_utils import contrasting_text_color

    svg_bytes, inferred_name = _load_svg_source(source)
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError("Invalid SVG content for app badge icon")
    record_used_svg(svg_bytes, name=name or inferred_name)

    bg = _to_qcolor(background_color)
    fg = _to_qcolor(foreground_color) if foreground_color is not None else contrasting_text_color(bg)
    dpr = _resolve_dpr(device_pixel_ratio)

    icon = QIcon()
    for logical_size in sizes:
        pixel_size = max(1, round(logical_size * dpr))

        # 1) Render tinted pictogram on transparent offscreen pixmap
        inner_size = max(1.0, logical_size * (1.0 - 2.0 * padding_ratio))
        fg_pixmap = QPixmap(QSize(pixel_size, pixel_size))
        fg_pixmap.setDevicePixelRatio(dpr)
        fg_pixmap.fill(Qt.GlobalColor.transparent)

        default_size = renderer.defaultSize()
        if default_size.isValid() and default_size.width() > 0 and default_size.height() > 0:
            fitted = QSizeF(default_size).scaled(
                QSizeF(inner_size, inner_size),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
        else:
            fitted = QSizeF(inner_size, inner_size)

        offset = QPointF(
            (logical_size - fitted.width()) / 2.0,
            (logical_size - fitted.height()) / 2.0,
        )
        fg_bounds = QRectF(offset, fitted)

        fg_painter = QPainter(fg_pixmap)
        try:
            fg_painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            renderer.render(fg_painter, fg_bounds)
            fg_painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            fg_painter.fillRect(fg_pixmap.rect(), fg)
        finally:
            fg_painter.end()

        # 2) Compose rounded badge background + foreground pictogram
        badge_pixmap = QPixmap(QSize(pixel_size, pixel_size))
        badge_pixmap.setDevicePixelRatio(dpr)
        badge_pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(badge_pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            radius = logical_size * corner_radius_ratio
            path = QPainterPath()
            path.addRoundedRect(QRectF(0.0, 0.0, float(logical_size), float(logical_size)), radius, radius)
            painter.fillPath(path, bg)
            painter.drawPixmap(0, 0, fg_pixmap)
        finally:
            painter.end()

        icon.addPixmap(badge_pixmap)

    return icon


def _is_qt_object_alive(obj: Any) -> bool:
    """Safely check whether a wrapped PySide6 object's C++ instance is still alive."""
    try:
        return bool(shiboken6.isValid(obj))
    except TypeError:
        # Pure Python object (not a shiboken6 wrapper)
        return True
