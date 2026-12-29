"""Unified SVG icon binder for both QUiLoader (.ui files) and pyside6-uic generated UIs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
import xml.etree.ElementTree as ET

from PySide6.QtCore import QDir, QFile, QIODevice, QObject
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QComboBox,
    QListWidget,
    QTableWidget,
    QTabWidget,
    QToolBox,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from .svg_bundle import is_zip_svg_uri, load_svg_from_zip_uri
from .svg_icon import ColorLike, SvgPictogramIcon, SvgSource

IconSpec = SvgSource | tuple[SvgSource, ColorLike | None]

_BOUND_STORE_ATTR = "_pyside6_dark_theme_bound_icons"
_BOUND_MAP_ATTR = "_pyside6_dark_theme_bound_icon_map"


@dataclass(frozen=True)
class _UiIconEntry:
    kind: str  # "object" | "tab" | "toolbox_page" | "list_item" | "combo_item" | "tree_item" | "table_item" | "window"
    target_name: str
    svg_path: str
    parent_name: str | None = None
    index: int | None = None
    item_path: tuple[int, ...] = ()
    row: int | None = None
    column: int | None = None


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

    def _walk_tree_items(tree_name: str, parent_elem: ET.Element, prefix: tuple[int, ...]) -> None:
        for idx, item_elem in enumerate(parent_elem.findall("item")):
            item_path = (*prefix, idx)
            col = -1
            for prop in item_elem.findall("property"):
                prop_name = prop.attrib.get("name")
                if prop_name == "text":
                    col += 1
                elif prop_name == "icon":
                    iconset = prop.find("iconset")
                    if iconset is None:
                        continue
                    svg_path = _extract_svg_path_from_iconset(iconset)
                    if svg_path is not None:
                        entries.append(
                            _UiIconEntry(
                                kind="tree_item",
                                target_name=tree_name,
                                item_path=item_path,
                                column=max(0, col),
                                svg_path=svg_path,
                            )
                        )
            _walk_tree_items(tree_name, item_elem, item_path)

    def _walk_widget(
        widget_elem: ET.Element,
        *,
        parent_tab_widget: str | None = None,
        parent_toolbox_widget: str | None = None,
    ) -> None:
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

        # 2) Page icon attribute when this widget is a page inside a QTabWidget or QToolBox
        if (parent_tab_widget or parent_toolbox_widget) and w_name:
            for attr in widget_elem.findall("attribute"):
                if attr.attrib.get("name") != "icon":
                    continue
                iconset = attr.find("iconset")
                if iconset is None:
                    continue
                svg_path = _extract_svg_path_from_iconset(iconset)
                if svg_path is not None:
                    if parent_tab_widget:
                        entries.append(
                            _UiIconEntry(
                                kind="tab",
                                target_name=w_name,
                                parent_name=parent_tab_widget,
                                svg_path=svg_path,
                            )
                        )
                    elif parent_toolbox_widget:
                        entries.append(
                            _UiIconEntry(
                                kind="toolbox_page",
                                target_name=w_name,
                                parent_name=parent_toolbox_widget,
                                svg_path=svg_path,
                            )
                        )

        # 3) Direct <item> children for QListWidget, QComboBox, QTreeWidget, QTableWidget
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
        elif w_class == "QTreeWidget" and w_name:
            _walk_tree_items(w_name, widget_elem, ())
        elif w_class == "QTableWidget" and w_name:
            for item_elem in widget_elem.findall("item"):
                row_attr = item_elem.attrib.get("row")
                col_attr = item_elem.attrib.get("column")
                if row_attr is None or col_attr is None:
                    continue
                try:
                    row_idx = int(row_attr)
                    col_idx = int(col_attr)
                except ValueError:
                    continue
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
                                kind="table_item",
                                target_name=w_name,
                                row=row_idx,
                                column=col_idx,
                                svg_path=svg_path,
                            )
                        )

        # 4) Recurse into child widgets (direct or inside <layout>/<item>)
        next_tab_parent = w_name if w_class == "QTabWidget" else None
        next_toolbox_parent = w_name if w_class == "QToolBox" else None
        for child in widget_elem:
            if child.tag == "widget":
                _walk_widget(
                    child,
                    parent_tab_widget=next_tab_parent,
                    parent_toolbox_widget=next_toolbox_parent,
                )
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
        if entry.kind in ("object", "tab", "toolbox_page"):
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

            elif entry.kind == "toolbox_page" and entry.parent_name is not None:
                toolbox = _find_named_object(root, entry.parent_name)
                page = _find_named_object(root, entry.target_name)
                if isinstance(toolbox, QToolBox) and isinstance(page, QWidget):
                    color = _resolve_color_for(page, entry.target_name)
                    ic = _make_icon(entry.svg_path, color)
                    ic.bind_toolbox(toolbox, page)
                    bound_map[entry.target_name] = ic

            elif entry.kind == "list_item" and entry.index is not None:
                lw = _find_named_object(root, entry.target_name)
                if isinstance(lw, QListWidget) and 0 <= entry.index < lw.count():
                    key = f"{entry.target_name}[{entry.index}]"
                    color = _resolve_color_for(lw, key)
                    ic = _make_icon(entry.svg_path, color)
                    idx = entry.index

                    def _apply_list_item(
                        new_icon: SvgPictogramIcon,
                        list_widget: QListWidget = lw,
                        item_idx: int = idx,
                    ) -> None:
                        if 0 <= item_idx < list_widget.count():
                            list_item = list_widget.item(item_idx)
                            if list_item is not None:
                                list_item.setIcon(new_icon)

                    ic.bind_callback(lw, _apply_list_item)
                    bound_map[key] = ic

            elif entry.kind == "combo_item" and entry.index is not None:
                cb = _find_named_object(root, entry.target_name)
                if isinstance(cb, QComboBox) and 0 <= entry.index < cb.count():
                    key = f"{entry.target_name}[{entry.index}]"
                    color = _resolve_color_for(cb, key)
                    ic = _make_icon(entry.svg_path, color)
                    ic.bind_combo_item(cb, entry.index)
                    bound_map[key] = ic

            elif entry.kind == "tree_item" and entry.item_path and entry.column is not None:
                tw = _find_named_object(root, entry.target_name)
                if isinstance(tw, QTreeWidget) and _resolve_tree_item_chain(tw, entry.item_path) is not None:
                    path_str = "/".join(str(i) for i in entry.item_path)
                    col = entry.column
                    key = f"{entry.target_name}[{path_str}]:{col}"
                    short_key = f"{entry.target_name}[{path_str}]"
                    lookup_key = key if key in overrides or col != 0 else (short_key if short_key in overrides else key)
                    color = _resolve_color_for(tw, lookup_key)
                    ic = _make_icon(entry.svg_path, color)
                    item_path = entry.item_path

                    def _apply_tree_item(
                        new_icon: SvgPictogramIcon,
                        tree_widget: QTreeWidget = tw,
                        path_tuple: tuple[int, ...] = item_path,
                        column_idx: int = col,
                    ) -> None:
                        chain = _resolve_tree_item_chain(tree_widget, path_tuple)
                        if chain:
                            chain[-1].setIcon(column_idx, new_icon)

                    ic.bind_callback(tw, _apply_tree_item)
                    bound_map[key] = ic

            elif entry.kind == "table_item" and entry.row is not None and entry.column is not None:
                table = _find_named_object(root, entry.target_name)
                if isinstance(table, QTableWidget) and table.item(entry.row, entry.column) is not None:
                    row_idx = entry.row
                    col_idx = entry.column
                    key = f"{entry.target_name}[{row_idx},{col_idx}]"
                    color = _resolve_color_for(table, key)
                    ic = _make_icon(entry.svg_path, color)

                    def _apply_table_item(
                        new_icon: SvgPictogramIcon,
                        table_widget: QTableWidget = table,
                        r: int = row_idx,
                        c: int = col_idx,
                    ) -> None:
                        table_item = table_widget.item(r, c)
                        if table_item is not None:
                            table_item.setIcon(new_icon)

                    ic.bind_callback(table, _apply_table_item)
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

        # Check if this widget is a page inside a QTabWidget or QToolBox
        parent_tab = _find_parent_tab_widget(obj)
        parent_toolbox = _find_parent_toolbox(obj) if parent_tab is None else None
        if parent_tab is not None and isinstance(obj, QWidget):
            ic.bind_tab(parent_tab, obj)
            bound_map[name] = ic
        elif parent_toolbox is not None and isinstance(obj, QWidget):
            ic.bind_toolbox(parent_toolbox, obj)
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
            parent_toolbox = _find_parent_toolbox(obj) if parent_tab is None else None
            if parent_tab is not None and isinstance(obj, QWidget):
                ic.bind_tab(parent_tab, obj)
                bound_map[obj_name] = ic
            elif parent_toolbox is not None and isinstance(obj, QWidget):
                ic.bind_toolbox(parent_toolbox, obj)
                bound_map[obj_name] = ic
            elif hasattr(obj, "setIcon") and callable(obj.setIcon):
                ic.bind(obj)
                bound_map[obj_name] = ic
            elif hasattr(obj, "setWindowIcon") and callable(obj.setWindowIcon):
                ic.bind_callback(obj, lambda new_icon, target=obj: target.setWindowIcon(new_icon))
                bound_map[obj_name] = ic

    _store_bound_icons(root, created_icons, bound_map)
    return bound_map


def _resolve_tree_item_chain(tree: QTreeWidget, item_path: tuple[int, ...]) -> list[QTreeWidgetItem] | None:
    """Resolve the full ancestor chain for a QTreeWidgetItem path.

    Keeping ancestor Python wrappers alive prevents PySide6/shiboken6 from invalidating
    child wrappers returned by ``QUiLoader``-created ``QTreeWidget`` instances while the
    target item is being accessed.
    """
    if not item_path:
        return None
    item = tree.topLevelItem(item_path[0])
    if item is None:
        return None
    chain: list[QTreeWidgetItem] = [item]
    for child_idx in item_path[1:]:
        child = item.child(child_idx)
        if child is None:
            return None
        chain.append(child)
        item = child
    return chain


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


def _find_parent_toolbox(obj: QObject) -> QToolBox | None:
    """Return the enclosing QToolBox if obj is directly registered as one of its pages."""
    if not isinstance(obj, QWidget):
        return None
    parent = obj.parentWidget()
    while parent is not None:
        if isinstance(parent, QToolBox) and parent.indexOf(obj) >= 0:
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
