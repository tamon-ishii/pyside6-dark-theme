"""ZIP archive SVG loader (zip:// notation), used-SVG tracker, and ICO/PNG/SVG/ZIP exporters."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence
import hashlib
import io
from pathlib import Path, PurePosixPath
import struct
from typing import Literal
import zipfile

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

DEFAULT_ICO_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)
ExportIconFormat = Literal["ico", "png", "svg"]

# Registered ZIP archives:
# - _DEFAULT_ZIPS stores unnamed archives (most-recently registered searched first)
# - _ALIASED_ZIPS stores named archives addressed as zip://<alias>/<inner_path>
_DEFAULT_ZIPS: list[dict[str, bytes]] = []
_ALIASED_ZIPS: dict[str, dict[str, bytes]] = {}

# Used SVG tracker keyed by sha256 digest -> (preferred_entry_name, svg_bytes)
_USED_SVGS: OrderedDict[str, tuple[str, bytes]] = OrderedDict()


def _normalize_zip_entry(name: str) -> str | None:
    """Normalize a ZIP entry path to clean POSIX form, rejecting unsafe paths."""
    cleaned = name.replace("\\", "/").strip("/")
    if not cleaned:
        return None
    parts = PurePosixPath(cleaned).parts
    if any(part in ("", ".", "..") for part in parts):
        return None
    return "/".join(parts)


def _read_zip_svgs(zip_source: str | Path | bytes) -> dict[str, bytes]:
    """Read all .svg entries from a ZIP file path or raw ZIP bytes."""
    if isinstance(zip_source, bytes):
        zf_cm = zipfile.ZipFile(io.BytesIO(zip_source), "r")
    else:
        path = Path(zip_source)
        if not path.is_file():
            raise FileNotFoundError(f"ZIP archive not found: {path}")
        zf_cm = zipfile.ZipFile(path, "r")

    entries: dict[str, bytes] = {}
    with zf_cm as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            normalized = _normalize_zip_entry(info.filename)
            if normalized is None or not normalized.lower().endswith(".svg"):
                continue
            entries[normalized] = zf.read(info)
    return entries


def _lookup_in_archive(archive: dict[str, bytes], inner_path: str) -> tuple[bytes, str] | None:
    """Look up an SVG inside an indexed archive, allowing optional omission of '.svg'."""
    normalized = _normalize_zip_entry(inner_path)
    if normalized is None:
        return None

    candidates = [normalized]
    if not normalized.lower().endswith(".svg"):
        candidates.append(f"{normalized}.svg")

    for candidate in candidates:
        if candidate in archive:
            return archive[candidate], candidate

    # Case-insensitive fallback
    lower_map = {k.lower(): k for k in archive}
    for candidate in candidates:
        matched_key = lower_map.get(candidate.lower())
        if matched_key is not None:
            return archive[matched_key], matched_key

    return None


def register_svg_zip(
    zip_source: str | Path | bytes,
    *,
    alias: str | None = None,
) -> list[str]:
    """Register an external ZIP archive containing SVG icons for ``zip://`` loading.

    Args:
        zip_source: Path to a ``.zip`` file or raw ZIP bytes.
        alias: Optional namespace alias. When omitted, entries can be loaded with
            ``zip://icon.svg`` (or ``zip://subdir/icon.svg``). When provided (e.g.
            ``alias="ui"``), entries can be loaded with ``zip://ui/icon.svg``.

    Returns:
        Sorted list of SVG entry paths discovered inside the ZIP archive.
    """
    entries = _read_zip_svgs(zip_source)
    if alias is not None:
        clean_alias = alias.strip().strip("/")
        if not clean_alias or "/" in clean_alias:
            raise ValueError(f"alias must be a single path segment without '/', got {alias!r}")
        _ALIASED_ZIPS[clean_alias] = entries
    else:
        _DEFAULT_ZIPS.append(entries)
    return sorted(entries.keys())


def unregister_svg_zip(alias: str | None = None) -> None:
    """Unregister a named ZIP archive, or all unnamed default archives when alias is None."""
    if alias is None:
        _DEFAULT_ZIPS.clear()
    else:
        _ALIASED_ZIPS.pop(alias.strip().strip("/"), None)


def clear_registered_svg_zips() -> None:
    """Clear all registered SVG ZIP archives (both default and aliased)."""
    _DEFAULT_ZIPS.clear()
    _ALIASED_ZIPS.clear()


def list_registered_svg_zips(alias: str | None = None) -> list[str]:
    """List available ``zip://`` URIs from registered SVG ZIP archives."""
    uris: list[str] = []
    if alias is not None:
        clean = alias.strip().strip("/")
        archive = _ALIASED_ZIPS.get(clean, {})
        return [f"zip://{clean}/{key}" for key in sorted(archive.keys())]

    seen: set[str] = set()
    for archive in reversed(_DEFAULT_ZIPS):
        for key in sorted(archive.keys()):
            uri = f"zip://{key}"
            if uri not in seen:
                seen.add(uri)
                uris.append(uri)
    for name in sorted(_ALIASED_ZIPS.keys()):
        for key in sorted(_ALIASED_ZIPS[name].keys()):
            uris.append(f"zip://{name}/{key}")
    return uris


def is_zip_svg_uri(source: str) -> bool:
    """Return True if ``source`` uses ``zip://...`` (or ``zip:/...`` / ``archive.zip!...``) notation."""
    lowered = source.strip().lower()
    if lowered.startswith(("zip://", "zip:/")):
        return True
    return ".zip!" in lowered


def load_svg_from_zip_uri(uri: str) -> tuple[bytes, str]:
    """Load raw SVG bytes and its normalized entry name from a ZIP notation string.

    Supported notations:
      - ``zip://settings.svg`` or ``zip://actions/settings.svg`` (registered default ZIPs)
      - ``zip://settings`` (optional ``.svg`` suffix auto-resolved)
      - ``zip://<alias>/settings.svg`` (registered aliased ZIP)
      - ``path/to/icons.zip!settings.svg`` or ``path/to/icons.zip!/dir/settings.svg``
    """
    stripped = uri.strip()

    # Direct external ZIP notation: "<path_to_zip>!<inner_path>"
    if not stripped.lower().startswith(("zip://", "zip:/")) and ".zip!" in stripped.lower():
        bang_index = stripped.lower().find(".zip!") + 4
        zip_path_str = stripped[:bang_index]
        inner_path = stripped[bang_index + 1 :]
        entries = _read_zip_svgs(zip_path_str)
        found = _lookup_in_archive(entries, inner_path)
        if found is None:
            raise FileNotFoundError(
                f"SVG entry {inner_path!r} not found in ZIP archive {zip_path_str!r}"
            )
        return found

    lowered = stripped.lower()
    if lowered.startswith("zip://"):
        remainder = stripped[6:]
    elif lowered.startswith("zip:/"):
        remainder = stripped[5:]
    else:
        raise ValueError(f"Not a valid ZIP SVG URI: {uri!r}")
    normalized = _normalize_zip_entry(remainder)
    if normalized is None:
        raise ValueError(f"Invalid ZIP SVG URI path: {uri!r}")

    # 1) Try aliased archive first if the first path segment matches a registered alias
    if "/" in normalized:
        first_seg, rest = normalized.split("/", 1)
        if first_seg in _ALIASED_ZIPS:
            found = _lookup_in_archive(_ALIASED_ZIPS[first_seg], rest)
            if found is not None:
                data, entry_name = found
                return data, f"{first_seg}/{entry_name}"

    # 2) Search default registered archives (most-recently registered first)
    for archive in reversed(_DEFAULT_ZIPS):
        found = _lookup_in_archive(archive, normalized)
        if found is not None:
            return found

    # 3) Fallback: search aliased archives directly in case user omitted alias prefix
    for alias_name, archive in _ALIASED_ZIPS.items():
        found = _lookup_in_archive(archive, normalized)
        if found is not None:
            data, entry_name = found
            return data, f"{alias_name}/{entry_name}"

    raise FileNotFoundError(
        f"SVG {uri!r} not found in any registered ZIP archive. "
        "Call register_svg_zip() / SvgPictogramIcon.register_zip() first."
    )


def _ensure_svg_extension(name: str) -> str:
    cleaned = _normalize_zip_entry(name)
    if cleaned is None:
        return "icon.svg"
    if not cleaned.lower().endswith(".svg"):
        cleaned = f"{cleaned}.svg"
    return cleaned


def record_used_svg(svg_bytes: bytes, *, name: str | None = None) -> str:
    """Record an SVG loaded by the application so it can be exported later."""
    digest = hashlib.sha256(svg_bytes).hexdigest()
    auto_name = f"icon_{digest[:8]}.svg"
    preferred = _ensure_svg_extension(name) if name else auto_name

    existing = _USED_SVGS.get(digest)
    if existing is None:
        _USED_SVGS[digest] = (preferred, svg_bytes)
        return preferred

    existing_name, _ = existing
    # Upgrade auto-generated name if a meaningful name is provided later
    if existing_name == auto_name and preferred != auto_name:
        _USED_SVGS[digest] = (preferred, svg_bytes)
        return preferred
    return existing_name


def clear_used_svgs() -> None:
    """Clear the tracked list of used SVG icons."""
    _USED_SVGS.clear()


def list_used_svgs() -> dict[str, bytes]:
    """Return a deduplicated mapping of ``entry_name -> svg_bytes`` for all used SVGs."""
    result: dict[str, bytes] = {}
    used_lower: set[str] = set()

    for _digest, (raw_name, svg_bytes) in _USED_SVGS.items():
        candidate = raw_name
        if candidate.lower() in used_lower:
            p = PurePosixPath(raw_name)
            stem = p.stem
            suffix = p.suffix or ".svg"
            parent = "" if str(p.parent) == "." else f"{p.parent}/"
            counter = 2
            while True:
                candidate = f"{parent}{stem}_{counter}{suffix}"
                if candidate.lower() not in used_lower:
                    break
                counter += 1
        used_lower.add(candidate.lower())
        result[candidate] = svg_bytes

    return result


def _pixmap_to_png_bytes(pixmap: QPixmap) -> bytes:
    """Encode a QPixmap into PNG bytes using Qt's built-in QBuffer."""
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    try:
        ok = pixmap.save(buf, "PNG")
    finally:
        buf.close()
    if not ok or ba.isEmpty():
        raise RuntimeError("Failed to encode QPixmap to PNG")
    return bytes(ba.data())


def _render_svg_pixmap_exact(svg_bytes: bytes, size: int, color: QColor) -> QPixmap:
    """Render an SVG directly at exact pixel size (1x DPR) tinted with color."""
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError("Invalid SVG bytes for export")

    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)

    default_size = renderer.defaultSize()
    if default_size.isValid() and default_size.width() > 0 and default_size.height() > 0:
        fitted = QSizeF(default_size).scaled(
            QSizeF(size, size),
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        offset = QPointF((size - fitted.width()) / 2.0, (size - fitted.height()) / 2.0)
        bounds = QRectF(offset, fitted)
    else:
        bounds = QRectF(0.0, 0.0, float(size), float(size))

    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        renderer.render(painter, bounds)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), color)
    finally:
        painter.end()

    return pixmap


def build_ico_bytes(pixmaps: Sequence[QPixmap]) -> bytes:
    """Encode one or more QPixmaps into a standard multi-size PNG-in-ICO binary."""
    if not pixmaps:
        raise ValueError("At least one QPixmap is required to build an ICO file")

    png_entries: list[tuple[int, int, bytes]] = []
    for pm in pixmaps:
        if pm.isNull():
            continue
        png_data = _pixmap_to_png_bytes(pm)
        png_entries.append((pm.width(), pm.height(), png_data))

    if not png_entries:
        raise ValueError("No non-null QPixmaps available to build an ICO file")

    count = len(png_entries)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    directory_parts: list[bytes] = []
    payload_parts: list[bytes] = []

    for width, height, png_data in png_entries:
        ico_w = width if 0 < width < 256 else 0
        ico_h = height if 0 < height < 256 else 0
        entry = struct.pack(
            "<BBBBHHII",
            ico_w,
            ico_h,
            0,  # color count
            0,  # reserved
            1,  # planes
            32,  # bits per pixel
            len(png_data),
            offset,
        )
        directory_parts.append(entry)
        payload_parts.append(png_data)
        offset += len(png_data)

    return header + b"".join(directory_parts) + b"".join(payload_parts)


def write_ico_file(pixmaps: Sequence[QPixmap], output_path: str | Path) -> Path:
    """Write a multi-size PNG-in-ICO file to disk."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_ico_bytes(pixmaps))
    return path


def export_svg_bytes_to_ico(
    svg_bytes: bytes,
    output_path: str | Path,
    *,
    color: QColor | str = "#E8EAED",
    sizes: Sequence[int] = DEFAULT_ICO_SIZES,
) -> Path:
    """Render SVG bytes cleanly at each target size and write a multi-size ``.ico`` file."""
    qc = QColor(color)
    if not qc.isValid():
        raise ValueError(f"Invalid color: {color!r}")
    pixmaps = [_render_svg_pixmap_exact(svg_bytes, int(s), qc) for s in sizes]
    return write_ico_file(pixmaps, output_path)


def export_icon_to_ico(
    icon: QIcon,
    output_path: str | Path,
    *,
    sizes: Sequence[int] = DEFAULT_ICO_SIZES,
    mode: QIcon.Mode = QIcon.Mode.Normal,
    state: QIcon.State = QIcon.State.Off,
) -> Path:
    """Export any QIcon (including SvgPictogramIcon or 2-layer app badge icon) to ``.ico``."""
    # If this is an SvgPictogramIcon, render crisp vector pixmaps directly at every ICO size
    svg_bytes = getattr(icon, "_svg_bytes", None)
    if isinstance(svg_bytes, bytes):
        mode_color_map = {
            QIcon.Mode.Normal: getattr(icon, "color", None),
            QIcon.Mode.Disabled: getattr(icon, "disabled_color", None),
            QIcon.Mode.Active: getattr(icon, "active_color", None),
            QIcon.Mode.Selected: getattr(icon, "selected_color", None),
        }
        chosen_color = mode_color_map.get(mode) or getattr(icon, "color", QColor("#E8EAED"))
        return export_svg_bytes_to_ico(svg_bytes, output_path, color=chosen_color, sizes=sizes)

    pixmaps: list[QPixmap] = []
    for size in sizes:
        pm = icon.pixmap(QSize(int(size), int(size)), mode, state)
        if not pm.isNull():
            if pm.width() != size or pm.height() != size:
                pm = pm.scaled(
                    int(size),
                    int(size),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            pixmaps.append(pm)
    return write_ico_file(pixmaps, output_path)


def export_used_svgs_to_zip(
    output_zip: str | Path,
    *,
    include_ico: bool = False,
    ico_color: QColor | str | None = None,
    ico_sizes: Sequence[int] = DEFAULT_ICO_SIZES,
    compression: int = zipfile.ZIP_DEFLATED,
) -> list[str]:
    """Export all used SVG icons into a ZIP archive (re-loadable via ``register_svg_zip``).

    When ``include_ico=True``, also includes a matching ``.ico`` file for each SVG inside
    the archive under ``icons/<name>.ico``.
    """
    from .svg_icon import SvgPictogramIcon

    used = list_used_svgs()
    path = Path(output_zip)
    path.parent.mkdir(parents=True, exist_ok=True)

    resolved_ico_color = QColor(ico_color) if ico_color is not None else SvgPictogramIcon.theme_color()
    written: list[str] = []

    with zipfile.ZipFile(path, "w", compression=compression) as zf:
        for entry_name, svg_bytes in used.items():
            zf.writestr(entry_name, svg_bytes)
            written.append(entry_name)
            if include_ico:
                ico_entry = f"icons/{PurePosixPath(entry_name).with_suffix('.ico')}"
                pixmaps = [
                    _render_svg_pixmap_exact(svg_bytes, int(s), resolved_ico_color)
                    for s in ico_sizes
                ]
                zf.writestr(ico_entry, build_ico_bytes(pixmaps))
                written.append(ico_entry)

    return written


def export_used_icons(
    output_dir: str | Path,
    *,
    format: ExportIconFormat = "ico",
    color: QColor | str | None = None,
    sizes: Sequence[int] = DEFAULT_ICO_SIZES,
    png_size: int = 64,
) -> list[Path]:
    """Export all used SVGs into ``output_dir`` as ``.ico``, ``.png``, or ``.svg`` files."""
    from .svg_icon import SvgPictogramIcon

    if format not in ("ico", "png", "svg"):
        raise ValueError(f"Unsupported export format: {format!r} (expected 'ico', 'png', or 'svg')")

    used = list_used_svgs()
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    resolved_color = QColor(color) if color is not None else SvgPictogramIcon.theme_color()

    written_paths: list[Path] = []
    for entry_name, svg_bytes in used.items():
        rel = Path(entry_name)
        if format == "svg":
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(svg_bytes)
        elif format == "ico":
            target = (root / rel).with_suffix(".ico")
            export_svg_bytes_to_ico(svg_bytes, target, color=resolved_color, sizes=sizes)
        else:
            target = (root / rel).with_suffix(".png")
            target.parent.mkdir(parents=True, exist_ok=True)
            pm = _render_svg_pixmap_exact(svg_bytes, int(png_size), resolved_color)
            target.write_bytes(_pixmap_to_png_bytes(pm))
        written_paths.append(target)

    return written_paths
