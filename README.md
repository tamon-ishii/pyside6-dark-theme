# pyside6-dark-theme

カスタムペイント（`paintEvent` オーバーライドや `QProxyStyle` / `QIconEngine` サブクラス化）を一切使わず、**`QPalette` の書き換えだけで構成した PySide6 用ダークテーマ**、**キーカラー管理＆リアルタイムプレビュー付き設定画面**、および**テーマカラー連動＋個別色優先対応の SVG ピクトグラムアイコンクラス**を提供します。

## 特徴

- **純粋な `QPalette` ベースのダークテーマ (`dark_theme.py`)**
  - 既存の `QPalette` を取得し、`Active` / `Inactive` / `Disabled` の各 `ColorGroup` と全 `ColorRole`（`Light`〜`Shadow` のベベル・枠線ロールや Qt 6.6+ の `Accent` を含む）をダーク配色に書き換えます。
  - デフォルトで Qt 標準の `Fusion` スタイルを使用するため、OS ごとの描画差やカスタムペイント由来のバグを避けられます。
- **キーカラー管理 & リアルタイムローカルプレビュー設定画面 (`theme_manager.py`, `settings_dialog.py`)**
  - 単一の `key_color` から WCAG コントラスト基準に沿って `Highlight` / `HighlightedText`（白・黒自動判定） / `Inactive Highlight` / `Link` / `Accent` / アイコンテーマカラーを自動生成します。
  - `ThemeSettingsDialog` は設定画面内のローカルプレビュー領域のみ 30ms デバウンスでリアルタイム更新し、`Apply` / `OK` 確定時のみアプリ全体・登録済みアイコン・2 層アプリアイコンへ一括反映します（キャンセル時はアプリ本体無傷）。
  - `QSettings` への保存・復元に対応しています。
- **`QIcon` 互換の SVG ピクトグラムアイコン (`svg_icon.py`)**
  - `QIcon` を継承しつつ `QIconEngine` サブクラス化は避け、`QSvgRenderer` + `CompositionMode_SourceIn` で HiDPI `QPixmap` を生成して標準 `QIcon` に登録します。
  - **優先順位**：個別指定色（`color=...` / `set_color(...)`） > 共有アイコンテーマカラー（`neutral` / `tinted` / `key_color` / `custom`）。
  - `bind()`（`QPushButton` / `QAction` / `QListWidgetItem` 等）、`bind_tab()`（`QTabWidget`）、`bind_callback()` で安全に弱参照管理し、テーマ変更時に一括更新できます。
  - `create_app_badge_icon()` により、キーカラーの角丸バッジ背景＋輝度自動判定ピクトグラムの 2 層アプリアイコンを生成できます。

## インストール

```bash
git clone https://github.com/tamon-ishii/pyside6-dark-theme.git
cd pyside6-dark-theme
pip install -e .
```

## 使い方

### 1. 辞書での設定保存・ロードと、オプションのカラー設定ダイアログ（推奨）

```python
import json
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QPushButton
from pyside6_dark_theme import (
    SvgPictogramIcon,
    ThemeManager,
    open_color_settings_dialog,
)

app = QApplication(sys.argv)
config_path = Path("theme.json")

# 起動時: ファイルから読み込んだ辞書をそのままロードして適用
saved_dict = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else None
manager = ThemeManager(
    app,
    config_dict=saved_dict,
    app_icon_svg="icons/app_logo.svg",
)

window = QMainWindow()

# color を省略するとテーマカラーに追従（bind で自動更新）
settings_icon = SvgPictogramIcon("icons/settings.svg")
btn_settings = QPushButton("Theme Settings...")
settings_icon.bind(btn_settings)

def on_open_settings() -> None:
    # オプションのカラー設定ダイアログを 1 行で起動（表示項目もオプションで切替可）
    updated_dict = open_color_settings_dialog(
        manager,
        parent=window,
        show_app_icon_option=True,
    )
    if updated_dict is not None:
        # 返ってきた辞書（または manager.to_dict()）をそのまま JSON 等へ保存
        config_path.write_text(json.dumps(updated_dict, indent=2), encoding="utf-8")

btn_settings.clicked.connect(on_open_settings)

# 実行時に任意の辞書をロードして反映することも可能
# manager.load_dict({"key_color": "#10B981", "icon_color_mode": "tinted"})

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
# インタラクティブデモの起動（設定ダイアログのリアルタイムプレビューを試せます）
python examples/demo.py

# 自動テスト（ヘッドレス実行可）
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```
