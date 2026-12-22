"""Runtime-recolorable SVG pictogram QIcon without custom widget/QIconEngine painting."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence
import hashlib
from pathlib import Path
from typing import Any
import weakref

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
import shiboken6

ColorLike = QColor | str | Qt.GlobalColor
SvgSource = str | Path | bytes | QByteArray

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


def _load_svg_bytes(source: SvgSource) -> bytes:
    """Load raw SVG bytes from a file path, inline SVG string, or bytes-like object."""
    if isinstance(source, QByteArray):
        data = bytes(source.data())
    elif isinstance(source, bytes):
        data = source
    elif isinstance(source, Path):
        data = source.read_bytes()
    elif isinstance(source, str):
        stripped = source.lstrip()
        if stripped.startswith("<") and "<svg" in stripped.lower():
            data = source.encode("utf-8")
        else:
            data = Path(source).read_bytes()
    else:
        raise TypeError(f"Unsupported SVG source type: {type(source).__name__}")

    if not data:
        raise ValueError("SVG source is empty")
    return data


class SvgPictogramIcon(QIcon):
    """A QIcon subclass for monochrome SVG pictograms that can be recolored at runtime.

    Instead of subclassing QIconEngine or overriding widget paintEvent (which can cause
    rendering glitches or PySide6 ownership crashes), this class rasterizes the SVG via
    QSvgRenderer onto offscreen HiDPI QPixmaps, tints them with CompositionMode_SourceIn,
    and populates standard QIcon pixmap entries for Normal / Disabled / Active / Selected.

    Use ``bind(widget_or_action)`` if you want ``set_color()`` or ``apply_palette()`` to
    automatically push the updated icon to widgets/actions that already hold this icon.
    """

    _pixmap_cache: OrderedDict[tuple[str, int, int, float], QPixmap] = OrderedDict()

    def __init__(
        self,
        source: SvgSource,
        color: ColorLike = "#E8EAED",
        *,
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

        self._svg_bytes: bytes = _load_svg_bytes(source)
        self._svg_digest: str = hashlib.sha256(self._svg_bytes).hexdigest()

        # Validate SVG upfront so broken paths/markup fail immediately.
        validator = QSvgRenderer(QByteArray(self._svg_bytes))
        if not validator.isValid():
            raise ValueError("Invalid SVG content: QSvgRenderer could not parse the SVG")

        self._sizes: tuple[int, ...] = tuple(int(s) for s in sizes)
        self._device_pixel_ratio: float | None = device_pixel_ratio
        self._disabled_alpha_factor: float = disabled_alpha_factor
        self._bound_targets: list[weakref.ref[Any]] = []

        self._color: QColor = _to_qcolor(color)
        self._disabled_color: QColor = (
            _to_qcolor(disabled_color)
            if disabled_color is not None
            else _dimmed_color(self._color, self._disabled_alpha_factor)
        )
        self._active_color: QColor = (
            _to_qcolor(active_color) if active_color is not None else QColor(self._color)
        )
        self._selected_color: QColor = (
            _to_qcolor(selected_color) if selected_color is not None else QColor(self._color)
        )

        self._rebuild()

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
        """Create an SvgPictogramIcon whose state colors match the given QPalette."""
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
    def clear_cache(cls) -> None:
        """Clear the shared rendered pixmap cache."""
        cls._pixmap_cache.clear()

    @property
    def color(self) -> QColor:
        """Current color for QIcon.Mode.Normal."""
        return QColor(self._color)

    @property
    def disabled_color(self) -> QColor:
        """Current color for QIcon.Mode.Disabled."""
        return QColor(self._disabled_color)

    @property
    def active_color(self) -> QColor:
        """Current color for QIcon.Mode.Active."""
        return QColor(self._active_color)

    @property
    def selected_color(self) -> QColor:
        """Current color for QIcon.Mode.Selected."""
        return QColor(self._selected_color)

    def set_color(
        self,
        color: ColorLike,
        *,
        disabled_color: ColorLike | None = None,
        active_color: ColorLike | None = None,
        selected_color: ColorLike | None = None,
    ) -> SvgPictogramIcon:
        """Change the icon color at runtime and refresh all bound widgets/actions."""
        self._color = _to_qcolor(color)
        self._disabled_color = (
            _to_qcolor(disabled_color)
            if disabled_color is not None
            else _dimmed_color(self._color, self._disabled_alpha_factor)
        )
        self._active_color = (
            _to_qcolor(active_color) if active_color is not None else QColor(self._color)
        )
        self._selected_color = (
            _to_qcolor(selected_color) if selected_color is not None else QColor(self._color)
        )

        self._rebuild()
        self._refresh_bound_targets()
        return self

    def apply_palette(
        self,
        palette: QPalette,
        *,
        role: QPalette.ColorRole = QPalette.ColorRole.WindowText,
        active_role: QPalette.ColorRole | None = None,
        selected_role: QPalette.ColorRole = QPalette.ColorRole.HighlightedText,
    ) -> SvgPictogramIcon:
        """Update the icon's state colors at runtime from a QPalette."""
        return self.set_color(
            palette.color(QPalette.ColorGroup.Active, role),
            disabled_color=palette.color(QPalette.ColorGroup.Disabled, role),
            active_color=palette.color(QPalette.ColorGroup.Active, active_role or role),
            selected_color=palette.color(QPalette.ColorGroup.Active, selected_role),
        )

    def recolored(
        self,
        color: ColorLike,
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

        Whenever ``set_color()`` or ``apply_palette()`` is called later, ``target.setIcon(self)``
        will be invoked automatically. Targets are held via weak references to avoid leaks.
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

    def unbind(self, target: Any) -> None:
        """Stop automatically updating target when this icon is recolored."""
        self._bound_targets = [
            ref
            for ref in self._bound_targets
            if (obj := ref()) is not None and _is_qt_object_alive(obj) and obj is not target
        ]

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
        """Re-apply this icon to all still-alive bound targets."""
        alive: list[weakref.ref[Any]] = []
        for ref in self._bound_targets:
            target = ref()
            if target is None or not _is_qt_object_alive(target):
                continue
            target.setIcon(self)
            alive.append(ref)
        self._bound_targets = alive


def _is_qt_object_alive(obj: Any) -> bool:
    """Safely check whether a wrapped PySide6 object's C++ instance is still alive."""
    try:
        return bool(shiboken6.isValid(obj))
    except TypeError:
        # Pure Python object (not a shiboken6 wrapper)
        return True
