"""Unified SVG icon binder for both QUiLoader (.ui files) and pyside6-uic generated UIs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
import xml.etree.ElementTree as ET

from PySide6.QtCore import QDir, QFile, QIODevice, QObject
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QComboBox, QListWidget, QTabWidget, QWidget

from .svg_bundle import is_zip_svg_uri, load_svg_from_zip_uri
from .svg_icon import ColorLike, SvgPictogramIcon, SvgSource

IconSpec = SvgSource | tuple[SvgSource, ColorLike | None]

_BOUND_STORE_ATTR = "_pyside6_dark_theme_bound_icons"
_BOUND_MAP_ATTR = "_pyside6_dark_theme_bound_icon_map"


@dataclass(frozen=True)
class _UiIconEntry:
    kind: str  # "object" | "tab" | "list_item" | "combo_item" | "window"
    target_name: str
    svg_path: str
    parent_name: str | None = None
    index: int | None = None


def _extract_svg_path_from_iconset(iconset_elem: ET.Element) -> str | None:
    """Extract an SVG path from a Qt Designer <iconset> element, or None if not an SVG."""
    normaloff = iconset_elem.find("normaloff")
    candidates = [
        normaloff.text.strip() if normaloff is not None and normaloff.text else "",
        iconset_elem.text.strip() if iconset_elem.text else "",
    ]
    for raw in candidates:
        if raw and raw.lower().endswith(".svg"):
            return raw
    return None


def _parse_ui_svg_entries(ui_file: str | Path) -> list[_UiIconEntry]:
    """Parse a Qt Designer .ui XML file and collect all .svg icon assignments."""
    ui_path = Path(ui_file)
    tree = ET.parse(ui_path)
    root = tree.getroot()

    entries: list[_UiIconEntry] = []

    def _walk_widget(widget_elem: ET.Element, *, parent_tab_widget: str | None = None) -> None:
        w_class = widget_elem.attrib.get("class", "")
        w_name = widget_elem.attrib.get("name", "")

        # 1) Direct properties on this widget (<property name="icon"> / <property name="windowIcon">)
        for prop in widget_elem.findall("property"):
            prop_name = prop.attrib.get("name")
            if prop_name not in ("icon", "windowIcon"):
                continue
            iconset = prop.find("iconset")
            if iconset is None:
                continue
            svg_path = _extract_svg_path_from_iconset(iconset)
            if svg_path is None or not w_name:
                continue
            entries.append(
                _UiIconEntry(
                    kind="window" if prop_name == "windowIcon" else "object",
                    target_name=w_name,
                    svg_path=svg_path,
                )
            )

        # 2) Tab icon attribute when this widget is a page inside a QTabWidget
        if parent_tab_widget and w_name:
            for attr in widget_elem.findall("attribute"):
                if attr.attrib.get("name") != "icon":
                    continue
                iconset = attr.find("iconset")
                if iconset is None:
                    continue
                svg_path = _extract_svg_path_from_iconset(iconset)
                if svg_path is not None:
                    entries.append(
                        _UiIconEntry(
                            kind="tab",
                            target_name=w_name,
                            parent_name=parent_tab_widget,
                            svg_path=svg_path,
                        )
                    )

        # 3) Direct <item> children for QListWidget and QComboBox
        if w_class in ("QListWidget", "QComboBox") and w_name:
            item_kind = "list_item" if w_class == "QListWidget" else "combo_item"
            for idx, item_elem in enumerate(widget_elem.findall("item")):
                for prop in item_elem.findall("property"):
                    if prop.attrib.get("name") != "icon":
                        continue
                    iconset = prop.find("iconset")
                    if iconset is None:
                        continue
                    svg_path = _extract_svg_path_from_iconset(iconset)
                    if svg_path is not None:
                        entries.append(
                            _UiIconEntry(
                                kind=item_kind,
                                target_name=w_name,
                                index=idx,
                                svg_path=svg_path,
                            )
                        )

        # 4) Recurse into child widgets (direct or inside <layout>/<item>)
        next_tab_parent = w_name if w_class == "QTabWidget" else None
        for child in widget_elem:
            if child.tag == "widget":
                _walk_widget(child, parent_tab_widget=next_tab_parent)
            elif child.tag in ("layout", "item"):
                _walk_container(child)

    def _walk_container(container: ET.Element) -> None:
        for child in container:
            if child.tag == "widget":
                _walk_widget(child)
            elif child.tag in ("layout", "item"):
                _walk_container(child)

    top_widget = root.find("widget")
    if top_widget is not None:
        _walk_widget(top_widget)

    # 5) All <action name="..."> elements anywhere in the .ui file
    for action_elem in root.iter("action"):
        a_name = action_elem.attrib.get("name", "")
        if not a_name:
            continue
        for prop in action_elem.findall("property"):
            if prop.attrib.get("name") != "icon":
                continue
            iconset = prop.find("iconset")
            if iconset is None:
                continue
            svg_path = _extract_svg_path_from_iconset(iconset)
            if svg_path is not None:
                entries.append(_UiIconEntry(kind="object", target_name=a_name, svg_path=svg_path))

    return entries


def extract_ui_svg_map(ui_file: str | Path) -> dict[str, str]:
    """Extract a ``{objectName: svg_path}`` mapping from a Qt Designer ``.ui`` file.

    Useful for ``pyside6-uic`` workflows that want to export icon bindings at build time
    and pass the resulting dictionary into ``bind_ui_icons(widget, icons=...)``.
    """
    mapping: dict[str, str] = {}
    for entry in _parse_ui_svg_entries(ui_file):
        if entry.kind in ("object", "tab"):
            mapping[entry.target_name] = entry.svg_path
    return mapping


def _try_resolve_in_registered_zip(raw_path: str) -> str | None:
    """Try resolving a local/resource SVG path against currently registered ZIP archives."""
    cleaned = raw_path.strip().replace("\\", "/")
    if is_zip_svg_uri(cleaned):
        return cleaned

    if cleaned.startswith(":/"):
        cleaned = cleaned[2:]

    # Strip leading relative navigation segments (e.g. "../icons/settings.svg" -> "icons/settings.svg")
    parts = [p for p in PurePosixPath(cleaned.lstrip("/")).parts if p not in ("", ".", "..")]
    candidates: list[str] = []
    if parts:
        # Try progressively shorter suffixes: "assets/icons/settings.svg", "icons/settings.svg", "settings.svg"
        for start in range(len(parts)):
            candidates.append("zip://" + "/".join(parts[start:]))

    for uri in candidates:
        try:
            load_svg_from_zip_uri(uri)
            return uri
        except (FileNotFoundError, ValueError):
            continue
    return None


def _resolve_svg_source(
    source: SvgSource,
    *,
    prefer_zip: bool,
    base_dir: Path | None,
) -> SvgSource:
    """Resolve an SVG source string/path with optional ZIP preference and .ui-relative lookup."""
    if not isinstance(source, (str, Path)):
        return source

    text = str(source).strip()
    if text.lstrip().startswith("<") and "<svg" in text.lower():
        return text

    if is_zip_svg_uri(text):
        return text

    if prefer_zip:
        zip_uri = _try_resolve_in_registered_zip(text)
        if zip_uri is not None:
            return zip_uri

    if text.startswith(":/"):
        return text

    p = Path(text)
    if p.is_file():
        return p

    if base_dir is not None:
        rel = (base_dir / p).resolve()
        if rel.is_file():
            return rel

    # Fallback: try registered ZIP even when prefer_zip=False if local file doesn't exist
    zip_uri = _try_resolve_in_registered_zip(text)
    if zip_uri is not None:
        return zip_uri

    return source


def _find_named_object(root: QObject, name: str) -> QObject | None:
    if root.objectName() == name:
        return root
    return root.findChild(QObject, name)


def _read_dynamic_property_str(obj: QObject, prop_name: str) -> str | None:
    val = obj.property(prop_name)
    if val is None:
        return None
    text = str(val).strip()
    return text if text else None


def _store_bound_icons(
    root: QObject,
    icons: list[SvgPictogramIcon],
    bound_map: dict[str, SvgPictogramIcon],
) -> None:
    """Keep strong references on root so 1-line bind_ui_icons(win, ...) survives GC safely."""
    existing = getattr(root, _BOUND_STORE_ATTR, None)
    if isinstance(existing, list):
        existing.extend(icons)
    else:
        setattr(root, _BOUND_STORE_ATTR, list(icons))

    existing_map = getattr(root, _BOUND_MAP_ATTR, None)
    if isinstance(existing_map, dict):
        existing_map.update(bound_map)
    else:
        setattr(root, _BOUND_MAP_ATTR, dict(bound_map))


def get_bound_ui_icons(root: QObject) -> dict[str, SvgPictogramIcon]:
    """Return ``{objectName: SvgPictogramIcon}`` previously bound on ``root`` via ``bind_ui_icons`` / ``load_ui``."""
    existing_map = getattr(root, _BOUND_MAP_ATTR, None)
    return dict(existing_map) if isinstance(existing_map, dict) else {}


def bind_ui_icons(
    root: QWidget,
    ui_file: str | Path | None = None,
    *,
    icons: Mapping[str, IconSpec] | None = None,
    color_overrides: Mapping[str, ColorLike] | None = None,
    prefer_zip: bool = True,
    icon_property: str = "svgIcon",
    color_property: str = "svgIconColor",
    base_dir: str | Path | None = None,
) -> dict[str, SvgPictogramIcon]:
    """Bind SVG icons in a loaded UI to ``SvgPictogramIcon`` using one unified interface.

    Works identically for both ``QUiLoader`` and ``pyside6-uic`` generated widgets:
      - Pass ``ui_file="main.ui"`` to automatically detect and bind every ``.svg`` icon set in
        Qt Designer (buttons, actions, tab icons, list/combo items, window icon).
      - Set dynamic properties ``svgIcon`` (and optionally ``svgIconColor``) in Qt Designer so
        ``bind_ui_icons(self)`` works even when ``.ui`` files are not distributed alongside
        compiled ``pyside6-uic`` Python files.
      - Pass ``icons={objectName: source_or_(source, color)}`` and/or
        ``color_overrides={objectName: color}`` for explicit overrides from Python.
      - When ``prefer_zip=True`` (default), local/resource SVG paths from ``.ui`` files
        automatically resolve from registered ZIP archives first, falling back to local files
        or Qt resources.

    Bound icons are attached to ``root``'s lifetime automatically, so callers do not need to
    keep the returned dictionary alive for runtime theme updates to keep working.
    """
    resolved_base_dir: Path | None
    if base_dir is not None:
        resolved_base_dir = Path(base_dir)
    elif ui_file is not None:
        resolved_base_dir = Path(ui_file).resolve().parent
    else:
        resolved_base_dir = None

    overrides = dict(color_overrides or {})
    bound_map: dict[str, SvgPictogramIcon] = {}
    created_icons: list[SvgPictogramIcon] = []

    def _make_icon(source: SvgSource, color: ColorLike | None) -> SvgPictogramIcon:
        resolved_src = _resolve_svg_source(
            source,
            prefer_zip=prefer_zip,
            base_dir=resolved_base_dir,
        )
        ic = SvgPictogramIcon(resolved_src, color=color)
        created_icons.append(ic)
        return ic

    def _resolve_color_for(obj: QObject | None, name: str, explicit_color: ColorLike | None = None) -> ColorLike | None:
        if explicit_color is not None:
            return explicit_color
        if name in overrides:
            return overrides[name]
        if obj is not None:
            prop_color = _read_dynamic_property_str(obj, color_property)
            if prop_color is not None:
                return prop_color
        return None

    # 1) Auto-bind from .ui XML (if provided)
    if ui_file is not None:
        for entry in _parse_ui_svg_entries(ui_file):
            if entry.kind == "object":
                obj = _find_named_object(root, entry.target_name)
                if obj is None or not hasattr(obj, "setIcon"):
                    continue
                color = _resolve_color_for(obj, entry.target_name)
                ic = _make_icon(entry.svg_path, color)
                ic.bind(obj)
                bound_map[entry.target_name] = ic

            elif entry.kind == "window":
                obj = _find_named_object(root, entry.target_name)
                if obj is None or not hasattr(obj, "setWindowIcon"):
                    continue
                color = _resolve_color_for(obj, entry.target_name)
                ic = _make_icon(entry.svg_path, color)
                ic.bind_callback(obj, lambda new_icon, target=obj: target.setWindowIcon(new_icon))
                bound_map[f"{entry.target_name}:windowIcon"] = ic

            elif entry.kind == "tab" and entry.parent_name is not None:
                tab_widget = _find_named_object(root, entry.parent_name)
                page = _find_named_object(root, entry.target_name)
                if isinstance(tab_widget, QTabWidget) and isinstance(page, QWidget):
                    color = _resolve_color_for(page, entry.target_name)
                    ic = _make_icon(entry.svg_path, color)
                    ic.bind_tab(tab_widget, page)
                    bound_map[entry.target_name] = ic

            elif entry.kind == "list_item" and entry.index is not None:
                lw = _find_named_object(root, entry.target_name)
                if isinstance(lw, QListWidget) and 0 <= entry.index < lw.count():
                    item = lw.item(entry.index)
                    if item is not None:
                        key = f"{entry.target_name}[{entry.index}]"
                        color = _resolve_color_for(lw, key)
                        ic = _make_icon(entry.svg_path, color)
                        ic.bind(item)
                        bound_map[key] = ic

            elif entry.kind == "combo_item" and entry.index is not None:
                cb = _find_named_object(root, entry.target_name)
                if isinstance(cb, QComboBox) and 0 <= entry.index < cb.count():
                    key = f"{entry.target_name}[{entry.index}]"
                    color = _resolve_color_for(cb, key)
                    ic = _make_icon(entry.svg_path, color)
                    idx = entry.index
                    ic.bind_callback(cb, lambda new_icon, combo=cb, i=idx: combo.setItemIcon(i, new_icon))
                    bound_map[key] = ic

    # 2) Auto-bind from Qt Designer dynamic properties (svgIcon / svgIconColor) on widget tree
    all_objects: list[QObject] = [root, *root.findChildren(QObject)]
    for obj in all_objects:
        svg_prop = _read_dynamic_property_str(obj, icon_property)
        if svg_prop is None:
            continue
        name = obj.objectName() or f"obj_{id(obj)}"
        color = _resolve_color_for(obj, name)
        ic = _make_icon(svg_prop, color)

        # Check if this widget is a page inside a QTabWidget
        parent_tab = _find_parent_tab_widget(obj)
        if parent_tab is not None and isinstance(obj, QWidget):
            ic.bind_tab(parent_tab, obj)
            bound_map[name] = ic
        elif hasattr(obj, "setIcon") and callable(obj.setIcon):
            ic.bind(obj)
            bound_map[name] = ic
        elif hasattr(obj, "setWindowIcon") and callable(obj.setWindowIcon):
            ic.bind_callback(obj, lambda new_icon, target=obj: target.setWindowIcon(new_icon))
            bound_map[name] = ic

    # 3) Explicit Python-side icon mapping (highest precedence)
    if icons:
        for obj_name, spec in icons.items():
            if isinstance(spec, tuple):
                src, explicit_color = spec
            else:
                src, explicit_color = spec, None

            obj = _find_named_object(root, obj_name)
            if obj is None:
                continue

            color = _resolve_color_for(obj, obj_name, explicit_color=explicit_color)
            ic = _make_icon(src, color)

            parent_tab = _find_parent_tab_widget(obj)
            if parent_tab is not None and isinstance(obj, QWidget):
                ic.bind_tab(parent_tab, obj)
                bound_map[obj_name] = ic
            elif hasattr(obj, "setIcon") and callable(obj.setIcon):
                ic.bind(obj)
                bound_map[obj_name] = ic
            elif hasattr(obj, "setWindowIcon") and callable(obj.setWindowIcon):
                ic.bind_callback(obj, lambda new_icon, target=obj: target.setWindowIcon(new_icon))
                bound_map[obj_name] = ic

    _store_bound_icons(root, created_icons, bound_map)
    return bound_map


def _find_parent_tab_widget(obj: QObject) -> QTabWidget | None:
    """Return the enclosing QTabWidget if obj is directly registered as one of its tab pages."""
    if not isinstance(obj, QWidget):
        return None
    parent = obj.parentWidget()
    while parent is not None:
        if isinstance(parent, QTabWidget) and parent.indexOf(obj) >= 0:
            return parent
        parent = parent.parentWidget()
    return None


def load_ui(
    ui_file: str | Path,
    parent: QWidget | None = None,
    *,
    loader: QUiLoader | None = None,
    icons: Mapping[str, IconSpec] | None = None,
    color_overrides: Mapping[str, ColorLike] | None = None,
    prefer_zip: bool = True,
    icon_property: str = "svgIcon",
    color_property: str = "svgIconColor",
) -> QWidget:
    """Load a Qt Designer ``.ui`` file via QUiLoader and automatically bind its SVG icons.

    This is a one-line convenience wrapper around ``QUiLoader.load()`` + ``bind_ui_icons()``.
    """
    path = Path(ui_file)
    if not path.is_file():
        raise FileNotFoundError(f"UI file not found: {path}")

    qfile = QFile(str(path))
    if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(f"Failed to open UI file: {path}")

    try:
        ui_loader = loader or QUiLoader()
        if loader is None:
            ui_loader.setWorkingDirectory(QDir(str(path.resolve().parent)))
        widget = ui_loader.load(qfile, parent)
    finally:
        qfile.close()

    if widget is None:
        raise RuntimeError(f"QUiLoader failed to load UI file: {path}")

    bind_ui_icons(
        widget,
        ui_file=path,
        icons=icons,
        color_overrides=color_overrides,
        prefer_zip=prefer_zip,
        icon_property=icon_property,
        color_property=color_property,
    )
    return widget
