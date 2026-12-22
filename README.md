# pyside6-dark-theme

`QPalette` ベースの PySide6 用ダークテーマ、キーカラー連動＆リアルタイムプレビュー付き設定ダイアログ、および実行時に色変更できる `QIcon` 互換の SVG ピクトグラムアイコンライブラリです。

## スクリーンショット

### 1. 標準ダークテーマ（Blue キーカラー / Tinted アイコンモード）

![標準ダークテーマ画面](docs/images/demo_default.png)

### 2. カラー設定ダイアログ（ローカルリアルタイムプレビュー）

![カラー設定ダイアログのローカルプレビュー](docs/images/settings_preview.png)

### 3. キーカラー適用後（Emerald 適用 / 個別色指定の Delete アイコンは維持）

![Emerald キーカラー適用後](docs/images/demo_applied.png)

## 主な機能

- **ダークテーマ (`dark_theme.py`)**
  - 既存の `QPalette` を取得し、`Active` / `Inactive` / `Disabled` の各 `ColorGroup` と全 `ColorRole` をダーク配色へ書き換えます。
- **キーカラー管理 & アプリ標準の初期化 (`theme_manager.py`)**
  - `init_theme(app, default_key_color=..., default_icon_color_mode=...)` でアプリ固有の標準キーカラー・アイコンモードを設定できます。
  - 保存設定をロードしないとき（`config_dict=None` 等）はそのデフォルトがアプリの標準として適用され、設定リセット時もアプリ標準へ戻ります。
  - `manager.to_dict()` / `manager.load_dict(data)` で JSON / YAML / TOML などの設定ファイルへ簡単に保存・復元できます（`QSettings` にも対応）。
  - 単一のキーカラーから WCAG 輝度基準で `Highlight` / `HighlightedText`（白・黒自動判定） / `Link` / `Accent` / アイコンテーマカラーを自動生成します。
- **オプションのカラー設定ダイアログ (`settings_dialog.py`)**
  - `open_color_settings_dialog(manager, parent=...)` で 1 行呼び出し可能。ダイアログ内のローカルプレビュー領域でキーカラー・アイコン・2 層アプリアイコンをリアルタイム確認でき、`Apply` / `OK` 確定時のみアプリ全体へ反映されます。
  - `show_presets`, `show_icon_mode`, `show_app_icon_option`, `show_preview` で表示項目をカスタマイズできます。
- **実行時に色変更できる SVG ピクトグラムアイコン (`svg_icon.py`)**
  - `QIcon` サブクラスとしてそのまま利用でき、`bind()` / `bind_tab()` / `bind_callback()` でテーマ変更時に UI へ自動反映できます。
  - **色の優先順位**：個別指定色（`color=...` / `set_color(...)`） > 共有アイコンテーマカラー（`neutral` / `tinted` / `key_color` / `custom`）。
  - `create_app_badge_icon()` で、キーカラーの角丸バッジ背景＋輝度自動判定ピクトグラムの 2 層アプリアイコンを生成できます。
- **ZIP アーカイブからの SVG ロード (`zip://...` 記法) & icon / ZIP エクスポート (`svg_bundle.py`)**
  - `register_svg_zip("icons.zip")`（エイリアス登録や `init_theme(..., svg_zips=...)` にも対応）で外部 ZIP を登録し、`zip://settings.svg` / `zip://ui/logo.svg` 記法で SVG を直接ロードできます（Qt リソース `:/...` やローカルファイルと混在可能）。
  - アプリ内で使用した SVG は自動追跡され、`export_used_svgs_to_zip()` でそのまま再ロード可能な ZIP へ、`export_used_icons()` / `icon.export_ico()` / `manager.export_app_icon_ico()` でマルチサイズ `.ico` / `.png` / `.svg` へ書き出せます。

## インストール

```bash
git clone https://github.com/tamon-ishii/pyside6-dark-theme.git
cd pyside6-dark-theme
pip install -e .
```

## 使い方

### 1. アプリ標準の初期化・辞書での保存/ロード・設定ダイアログ

```python
import json
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QPushButton
from pyside6_dark_theme import (
    SvgPictogramIcon,
    init_theme,
    open_color_settings_dialog,
)

app = QApplication(sys.argv)
config_path = Path("theme.json")

# 保存ファイルがなければ None -> 下の default_* がアプリの標準になる
saved_dict = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else None

manager = init_theme(
    app,
    default_key_color="#10B981",          # アプリ標準のキーカラー
    default_icon_color_mode="tinted",     # アプリ標準のアイコン連動モード
    default_recolor_app_icon=True,
    config_dict=saved_dict,               # 保存済み辞書があればロード（欠損キーはアプリ標準で補完）
    svg_zips="assets/icons.zip",          # 外部 SVG ZIP を登録（リストや {alias: path} 辞書も可）
    app_icon_svg="zip://app_logo.svg",    # 登録済み ZIP からアプリアイコンもロード可能
)

window = QMainWindow()

# color を省略するとテーマカラーに追従（bind で自動更新）
settings_icon = SvgPictogramIcon("zip://settings.svg")
btn_settings = QPushButton("Theme Settings...")
settings_icon.bind(btn_settings)

def on_open_settings() -> None:
    # オプションのカラー設定ダイアログを 1 行で起動（Restore Defaults もアプリ標準へ戻る）
    updated_dict = open_color_settings_dialog(
        manager,
        parent=window,
        show_app_icon_option=True,
    )
    if updated_dict is not None:
        config_path.write_text(json.dumps(updated_dict, indent=2), encoding="utf-8")

btn_settings.clicked.connect(on_open_settings)

# 実行時に任意の辞書をロードして反映 / アプリ標準へリセット
# manager.load_dict({"key_color": "#38BDF8", "icon_color_mode": "key_color"})
# manager.reset_to_defaults()

# color を個別指定したアイコンは、テーマカラーを変えても個別色が優先される
delete_icon = SvgPictogramIcon("zip://trash.svg", color="#F87171")
```

### 2. ZIP からの SVG ロード & 使用中 SVG の `.ico` / ZIP エクスポート

```python
from pyside6_dark_theme import (
    SvgPictogramIcon,
    export_used_icons,
    export_used_svgs_to_zip,
    register_svg_zip,
)

# 外部 ZIP を登録（デフォルト登録 / エイリアス付き登録）
register_svg_zip("assets/icons.zip")
register_svg_zip("assets/brand.zip", alias="brand")

# zip:// 記法でロード（拡張子 .svg の省略も可）
icon_settings = SvgPictogramIcon("zip://settings.svg")
icon_save = SvgPictogramIcon("zip://actions/save")
icon_logo = SvgPictogramIcon("zip://brand/logo.svg")

# 使用中の全 SVG を ZIP にエクスポート（そのまま register_svg_zip() で再ロード可能）
# include_ico=True にすると各アイコンのマルチサイズ .ico も同梱
export_used_svgs_to_zip("dist/used_icons.zip", include_ico=True)

# 使用中の全 SVG をフォルダへ .ico / .png / .svg で一括エクスポート
export_used_icons("dist/icons_ico", format="ico")
export_used_icons("dist/icons_png", format="png", png_size=64)

# 単体アイコンや 2 層アプリアイコンをマルチサイズ .ico へエクスポート
icon_settings.export_ico("dist/settings.ico")
manager.export_app_icon_ico("dist/app.ico")
```

### 3. 低レベル API（パレット書き換え・アイコン単体利用）

```python
from pyside6_dark_theme import DarkThemeColors, SvgPictogramIcon, apply_dark_theme

# パレット書き換えのみ行う場合
palette = apply_dark_theme(app, DarkThemeColors(highlight="#10B981", icon="#CBD5E1"))

# 共有アイコンテーマカラーを直接変更
SvgPictogramIcon.set_theme_color("#38BDF8")

# 個別上書きとテーマ追従への復帰
delete_icon.set_color("#C084FC")
delete_icon.reset_to_theme()
```

## デモの実行・テスト

```bash
# インタラクティブデモの起動
python examples/demo.py

# 自動テスト（ヘッドレス実行可）
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```
