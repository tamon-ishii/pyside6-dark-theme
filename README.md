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
    app_icon_svg="icons/app_logo.svg",
)

window = QMainWindow()

# color を省略するとテーマカラーに追従（bind で自動更新）
settings_icon = SvgPictogramIcon("icons/settings.svg")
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
delete_icon = SvgPictogramIcon("icons/trash.svg", color="#F87171")
```

### 2. 低レベル API（パレット書き換え・アイコン単体利用）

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
