"""Runtime-recolorable SVG pictogram QIcon with transparent QIconEngine sharing & per-icon overrides."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
import hashlib
from pathlib import Path
from typing import Any
import weakref

from PySide6.QtCore import QByteArray, QFile, QIODevice, QPointF, QRect, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QIconEngine,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
    QPixmapCache,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication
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
_TARGET_ICON_STORE_ATTR = "_pyside6_dark_theme_icons"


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


def _resolve_dpr(device_pixel_ratio: float | None, fallback: float | None = None) -> float:
    """Resolve rendering device pixel ratio."""
    if device_pixel_ratio is not None:
        if device_pixel_ratio <= 0:
            raise ValueError(f"device_pixel_ratio must be positive, got {device_pixel_ratio}")
        return float(device_pixel_ratio)
    if fallback is not None and fallback > 0:
        return float(fallback)

    app = QGuiApplication.instance()
    if isinstance(app, QGuiApplication):
        screen = app.primaryScreen()
        if screen is not None:
            return max(1.0, float(screen.devicePixelRatio()))
    return 1.0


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


def _notify_ui_icon_repaint() -> None:
    """Invalidate Qt's icon pixmap cache and schedule repaint on all live widgets/viewports."""
    QPixmapCache.clear()
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    for widget in app.allWidgets():
        if not _is_qt_object_alive(widget):
            continue
        if widget.isVisible():
            widget.update()
            viewport_fn = getattr(widget, "viewport", None)
            if callable(viewport_fn):
                vp = viewport_fn()
                if vp is not None and _is_qt_object_alive(vp):
                    vp.update()


def _attach_icon_ref(owner: Any, icon: SvgPictogramIcon) -> None:
    """Hold a strong reference on the bound owner so one-liner bind() calls survive GC."""
    try:
        store = getattr(owner, _TARGET_ICON_STORE_ATTR, None)
        if not isinstance(store, list):
            store = []
            setattr(owner, _TARGET_ICON_STORE_ATTR, store)
        if icon not in store:
            store.append(icon)
    except (AttributeError, TypeError):
        # Some non-Python-extensible targets may disallow dynamic attributes; safe to ignore
        pass


def _detach_icon_ref(owner: Any, icon: SvgPictogramIcon) -> None:
    """Release a strong reference previously attached via _attach_icon_ref."""
    try:
        store = getattr(owner, _TARGET_ICON_STORE_ATTR, None)
        if isinstance(store, list):
            store[:] = [item for item in store if item is not icon]
    except (AttributeError, TypeError):
        pass


class _SvgIconState:
    """Mutable shared state referenced by both SvgPictogramIcon and its cloned QIconEngines.

    Because QIcon copies share or clone _SharedSvgIconEngine pointing to the exact same
    _SvgIconState object, changing colors at runtime transparently updates every widget
    (QTabWidget, QPushButton, QAction, QComboBox, QListWidget, QTreeWidget, QToolBox, etc.)
    even when passed directly via standard Qt APIs such as ``addTab(page, icon, text)``
    or ``setIcon(icon)``.
    """

    def __init__(
        self,
        svg_bytes: bytes,
        svg_digest: str,
        svg_name: str,
        *,
        sizes: tuple[int, ...],
        device_pixel_ratio: float | None,
        disabled_alpha_factor: float,
        color_override: QColor | None,
        disabled_color_override: QColor | None,
        active_color_override: QColor | None,
        selected_color_override: QColor | None,
    ) -> None:
        self.svg_bytes = svg_bytes
        self.svg_digest = svg_digest
        self.svg_name = svg_name
        self.sizes = sizes
        self.device_pixel_ratio = device_pixel_ratio
        self.disabled_alpha_factor = disabled_alpha_factor

        self.color_override = color_override
        self.disabled_color_override = disabled_color_override
        self.active_color_override = active_color_override
        self.selected_color_override = selected_color_override

    def depends_on_theme(self) -> bool:
        return self.color_override is None

    def effective_colors(self) -> tuple[QColor, QColor, QColor, QColor]:
        """Resolve (normal, disabled, active, selected) using override > shared theme precedence."""
        if self.color_override is not None:
            normal = QColor(self.color_override)
            disabled = (
                QColor(self.disabled_color_override)
                if self.disabled_color_override is not None
                else _dimmed_color(normal, self.disabled_alpha_factor)
            )
            active = (
                QColor(self.active_color_override)
                if self.active_color_override is not None
                else QColor(normal)
            )
            selected = (
                QColor(self.selected_color_override)
                if self.selected_color_override is not None
                else QColor(normal)
            )
            return normal, disabled, active, selected

        normal = QColor(SvgPictogramIcon._theme_color)
        disabled = (
            QColor(self.disabled_color_override)
            if self.disabled_color_override is not None
            else (
                QColor(SvgPictogramIcon._theme_disabled_color)
                if SvgPictogramIcon._theme_disabled_color is not None
                else _dimmed_color(normal, self.disabled_alpha_factor)
            )
        )
        active = (
            QColor(self.active_color_override)
            if self.active_color_override is not None
            else (
                QColor(SvgPictogramIcon._theme_active_color)
                if SvgPictogramIcon._theme_active_color is not None
                else QColor(normal)
            )
        )
        selected = (
            QColor(self.selected_color_override)
            if self.selected_color_override is not None
            else (
                QColor(SvgPictogramIcon._theme_selected_color)
                if SvgPictogramIcon._theme_selected_color is not None
                else QColor(normal)
            )
        )
        return normal, disabled, active, selected

    def color_for_mode(self, mode: QIcon.Mode) -> QColor:
        normal, disabled, active, selected = self.effective_colors()
        if mode == QIcon.Mode.Disabled:
            return disabled
        if mode == QIcon.Mode.Active:
            return active
        if mode == QIcon.Mode.Selected:
            return selected
        return normal

    def render_pixmap(self, size: QSize, mode: QIcon.Mode, scale: float) -> QPixmap:
        """Render or retrieve a cached tinted HiDPI QPixmap for the requested size and mode."""
        logical_w = max(1, size.width())
        logical_h = max(1, size.height())
        dpr = _resolve_dpr(self.device_pixel_ratio, fallback=scale)
        color = self.color_for_mode(mode)

        cache_key = (self.svg_digest, color.rgba(), logical_w, logical_h, round(dpr, 3))
        cached = SvgPictogramIcon._pixmap_cache.get(cache_key)
        if cached is not None and not cached.isNull():
            SvgPictogramIcon._pixmap_cache.move_to_end(cache_key)
            return cached

        pixel_w = max(1, round(logical_w * dpr))
        pixel_h = max(1, round(logical_h * dpr))
        pixmap = QPixmap(QSize(pixel_w, pixel_h))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)

        renderer = QSvgRenderer(QByteArray(self.svg_bytes))
        default_size = renderer.defaultSize()
        if default_size.isValid() and default_size.width() > 0 and default_size.height() > 0:
            fitted = QSizeF(default_size).scaled(
                QSizeF(float(logical_w), float(logical_h)),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            offset = QPointF(
                (logical_w - fitted.width()) / 2.0,
                (logical_h - fitted.height()) / 2.0,
            )
            bounds = QRectF(offset, fitted)
        else:
            bounds = QRectF(0.0, 0.0, float(logical_w), float(logical_h))

        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            renderer.render(painter, bounds)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(QRectF(0.0, 0.0, float(logical_w), float(logical_h)), color)
        finally:
            painter.end()

        SvgPictogramIcon._pixmap_cache[cache_key] = pixmap
        if len(SvgPictogramIcon._pixmap_cache) > _MAX_CACHE_ENTRIES:
            SvgPictogramIcon._pixmap_cache.popitem(last=False)

        return pixmap


class _SharedSvgIconEngine(QIconEngine):
    """Minimal QIconEngine delegating rendering to a shared _SvgIconState pixmap cache."""

    def __init__(self, state: _SvgIconState) -> None:
        super().__init__()
        self._state = state

    def clone(self) -> QIconEngine:
        return _SharedSvgIconEngine(self._state)

    def isNull(self) -> bool:
        return False

    def iconName(self) -> str:
        return self._state.svg_name

    def availableSizes(
        self,
        mode: QIcon.Mode = QIcon.Mode.Normal,
        state: QIcon.State = QIcon.State.Off,
    ) -> list[QSize]:
        return [QSize(s, s) for s in self._state.sizes]

    def actualSize(
        self,
        size: QSize,
        mode: QIcon.Mode,
        state: QIcon.State,
    ) -> QSize:
        return QSize(max(1, size.width()), max(1, size.height()))

    def scaledPixmap(
        self,
        size: QSize,
        mode: QIcon.Mode,
        state: QIcon.State,
        scale: float,
    ) -> QPixmap:
        return self._state.render_pixmap(size, mode, scale)

    def pixmap(
        self,
        size: QSize,
        mode: QIcon.Mode,
        state: QIcon.State,
    ) -> QPixmap:
        scale = self._state.device_pixel_ratio if self._state.device_pixel_ratio is not None else 1.0
        return self._state.render_pixmap(size, mode, scale)

    def paint(
        self,
        painter: QPainter,
        rect: QRect,
        mode: QIcon.Mode,
        state: QIcon.State,
    ) -> None:
        if rect.width() <= 0 or rect.height() <= 0:
            return
        device = painter.device()
        dev_dpr = float(device.devicePixelRatioF()) if device is not None else 1.0
        pm = self._state.render_pixmap(rect.size(), mode, dev_dpr)
        painter.drawPixmap(rect, pm)


class SvgPictogramIcon(QIcon):
    """A QIcon subclass for monochrome SVG pictograms with live runtime recoloring.

    Because this icon uses a lightweight shared-state ``QIconEngine``, even standard Qt calls
    that copy ``QIcon`` values (such as ``tabs.addTab(page, icon, "Tab")``, ``btn.setIcon(icon)``,
    ``combo.addItem(icon, text)``, ``menu.addAction(icon, text)``, or ``QTreeWidgetItem.setIcon``)
    automatically reflect runtime color and theme changes without losing synchronization.

    Color precedence:
      1. Per-icon explicit color (passed via ``color=...`` or ``set_color(...)``) always wins.
      2. Shared theme color (configured via ``SvgPictogramIcon.set_theme_color(...)`` or
         ``set_theme_palette(...)``) is used whenever no per-icon override is set.

    SVG sources can be local file paths, Qt resource paths (``:/...``), registered ZIP archive
    URIs (``zip://...``), or inline SVG strings/bytes.
    """

    _pixmap_cache: OrderedDict[tuple[str, int, int, int, float], QPixmap] = OrderedDict()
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
        if not sizes:
            raise ValueError("sizes must contain at least one positive integer")
        if any(size <= 0 for size in sizes):
            raise ValueError(f"All icon sizes must be positive, got {sizes!r}")

        svg_bytes, inferred_name = _load_svg_source(source)
        svg_digest = hashlib.sha256(svg_bytes).hexdigest()

        # Validate SVG upfront so broken paths/markup fail immediately.
        validator = QSvgRenderer(QByteArray(svg_bytes))
        if not validator.isValid():
            raise ValueError("Invalid SVG content: QSvgRenderer could not parse the SVG")

        svg_name = record_used_svg(svg_bytes, name=name or inferred_name)

        self._state = _SvgIconState(
            svg_bytes,
            svg_digest,
            svg_name,
            sizes=tuple(int(s) for s in sizes),
            device_pixel_ratio=device_pixel_ratio,
            disabled_alpha_factor=disabled_alpha_factor,
            color_override=_to_qcolor(color) if color is not None else None,
            disabled_color_override=_to_qcolor(disabled_color) if disabled_color is not None else None,
            active_color_override=_to_qcolor(active_color) if active_color is not None else None,
            selected_color_override=_to_qcolor(selected_color) if selected_color is not None else None,
        )

        # Backwards-compatible internal attributes used by exporters/tests
        self._svg_bytes: bytes = svg_bytes
        self._svg_digest: str = svg_digest
        self._svg_name: str = svg_name
        self._sizes: tuple[int, ...] = self._state.sizes
        self._device_pixel_ratio: float | None = device_pixel_ratio
        self._disabled_alpha_factor: float = disabled_alpha_factor

        self._bound_targets: list[weakref.ref[Any]] = []
        self._bound_tabs: list[tuple[weakref.ref[Any], weakref.ref[Any]]] = []
        self._bound_callbacks: list[tuple[weakref.ref[Any], Callable[[SvgPictogramIcon], None]]] = []

        super().__init__(_SharedSvgIconEngine(self._state))
        self._register_instance(self)

    @classmethod
    def _register_instance(cls, instance: SvgPictogramIcon) -> None:
        """Track live instances via weakrefs so bound callbacks refresh on theme changes."""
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
        _notify_ui_icon_repaint()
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
        """Notify all live bound targets/callbacks of theme-following icons."""
        alive: list[weakref.ref[SvgPictogramIcon]] = []
        for ref in cls._instances:
            icon = ref()
            if icon is None or not _is_qt_object_alive(icon):
                continue
            alive.append(ref)
            if icon._depends_on_theme():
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
        """Clear the shared rendered pixmap cache and Qt's QPixmapCache."""
        cls._pixmap_cache.clear()
        QPixmapCache.clear()

    @property
    def svg_name(self) -> str:
        """Logical archive/file name assigned to this SVG for export."""
        return self._svg_name

    @property
    def uses_theme_color(self) -> bool:
        """True when this icon follows the shared theme color (no per-icon primary override)."""
        return self._state.color_override is None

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

        pm = _render_svg_pixmap_exact(self._svg_bytes, int(size), self._state.color_for_mode(mode))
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
        return self._state.effective_colors()[0]

    @property
    def disabled_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Disabled."""
        return self._state.effective_colors()[1]

    @property
    def active_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Active."""
        return self._state.effective_colors()[2]

    @property
    def selected_color(self) -> QColor:
        """Current effective color for QIcon.Mode.Selected."""
        return self._state.effective_colors()[3]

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
        Updates all widgets holding this icon (both direct Qt calls and bound targets).
        """
        self._state.color_override = _to_qcolor(color) if color is not None else None
        self._state.disabled_color_override = (
            _to_qcolor(disabled_color) if disabled_color is not None else None
        )
        self._state.active_color_override = (
            _to_qcolor(active_color) if active_color is not None else None
        )
        self._state.selected_color_override = (
            _to_qcolor(selected_color) if selected_color is not None else None
        )

        _notify_ui_icon_repaint()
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
            name=self._svg_name,
            disabled_color=disabled_color,
            active_color=active_color,
            selected_color=selected_color,
            sizes=self._sizes,
            device_pixel_ratio=self._device_pixel_ratio,
            disabled_alpha_factor=self._disabled_alpha_factor,
        )

    def bind(self, target: Any, *, column: int = 0) -> SvgPictogramIcon:
        """Apply this icon to target (e.g., QPushButton, QAction, QListWidgetItem, QTreeWidgetItem).

        Automatically handles 2-argument ``QTreeWidgetItem.setIcon(column, icon)`` as well as
        standard 1-argument ``setIcon(icon)``, and keeps a lifetime-safe reference on ``target``.
        """
        from PySide6.QtWidgets import QTreeWidgetItem

        if isinstance(target, QTreeWidgetItem):
            return self.bind_tree_item(target, column=column)

        if not hasattr(target, "setIcon") or not callable(target.setIcon):
            raise TypeError(f"Target {target!r} does not have a callable setIcon() method")

        target.setIcon(self)
        _attach_icon_ref(target, self)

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
        """Bind this icon to a QTabWidget tab identified by its page widget."""
        if not hasattr(tab_widget, "indexOf") or not hasattr(tab_widget, "setTabIcon"):
            raise TypeError(f"{tab_widget!r} must provide indexOf() and setTabIcon()")

        index = tab_widget.indexOf(page)
        if index >= 0:
            tab_widget.setTabIcon(index, self)
        _attach_icon_ref(tab_widget, self)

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

    def bind_toolbox(self, toolbox: Any, page: Any) -> SvgPictogramIcon:
        """Bind this icon to a QToolBox page identified by its page widget."""
        if not hasattr(toolbox, "indexOf") or not hasattr(toolbox, "setItemIcon"):
            raise TypeError(f"{toolbox!r} must provide indexOf() and setItemIcon()")

        def _apply(icon: SvgPictogramIcon) -> None:
            if _is_qt_object_alive(toolbox) and _is_qt_object_alive(page):
                idx = toolbox.indexOf(page)
                if idx >= 0:
                    toolbox.setItemIcon(idx, icon)

        return self.bind_callback(toolbox, _apply)

    def bind_tree_item(self, item: Any, *, column: int = 0) -> SvgPictogramIcon:
        """Bind this icon to a QTreeWidgetItem column (default column 0)."""
        if not hasattr(item, "setIcon") or not callable(item.setIcon):
            raise TypeError(f"Tree item {item!r} does not have a callable setIcon(column, icon)")

        col = int(column)
        return self.bind_callback(item, lambda icon, target=item, c=col: target.setIcon(c, icon))

    def bind_combo_item(self, combo: Any, index: int) -> SvgPictogramIcon:
        """Bind this icon to a QComboBox item by index."""
        if not hasattr(combo, "setItemIcon") or not hasattr(combo, "count"):
            raise TypeError(f"{combo!r} must provide count() and setItemIcon()")

        idx = int(index)

        def _apply(icon: SvgPictogramIcon) -> None:
            if _is_qt_object_alive(combo) and 0 <= idx < combo.count():
                combo.setItemIcon(idx, icon)

        return self.bind_callback(combo, _apply)

    def bind_callback(
        self,
        owner: Any,
        callback: Callable[[SvgPictogramIcon], None],
    ) -> SvgPictogramIcon:
        """Register an arbitrary setter callback tied to ``owner``'s lifetime."""
        callback(self)
        _attach_icon_ref(owner, self)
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
        _detach_icon_ref(target, self)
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
        return self._state.depends_on_theme()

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
    dpr = _resolve_dpr(device_pixel_ratio, fallback=2.0)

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
            fg_painter.fillRect(QRectF(0.0, 0.0, float(logical_size), float(logical_size)), fg)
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
