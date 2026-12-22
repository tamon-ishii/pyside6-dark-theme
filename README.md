# pyside6-dark-theme

カスタムペイント（`paintEvent` オーバーライドや `QProxyStyle` / `QIconEngine` サブクラス化）を一切使わず、**`QPalette` の書き換えだけで構成した PySide6 用ダークテーマ**と、**アイコンのテーマカラー管理＋個別色優先に対応した SVG ピクトグラムアイコンクラス**を提供します。

## 特徴

- **純粋な `QPalette` ベースのダークテーマ (`dark_theme.py`)**
  - 既存の `QPalette` を取得し、`Active` / `Inactive` / `Disabled` の各 `ColorGroup` と全 `ColorRole`（`Light` / `Midlight` / `Mid` / `Dark` / `Shadow` のベベル・枠線ロールや Qt 6.6+ の `Accent` を含む）をダーク配色に書き換えます。
  - デフォルトで Qt 標準の `Fusion` スタイルを使用するため、OS ごとの描画差やカスタムペイント由来のバグを避けられます。
  - `DarkThemeColors` で背景色・アクセントカラー・アイコンのテーマカラー (`icon`) をカスタマイズできます。
- **テーマカラー＆個別色優先対応の SVG ピクトグラムアイコン (`SvgPictogramIcon`)**
  - `QIcon` のサブクラスとして、`QPushButton` / `QAction` / `QToolButton` / `QListWidgetItem` などにそのまま渡せます。
  - PySide6 でクラッシュや描画キャッシュ不整合の原因になりやすい `QIconEngine` サブクラス化は行わず、`QSvgRenderer` + `CompositionMode_SourceIn` で HiDPI 対応の `QPixmap` を生成して標準 `QIcon` に登録します。
  - **優先順位**：個別指定色（`color=...` / `set_color(...)`） > 共有テーマカラー（`SvgPictogramIcon.set_theme_color(...)` / `set_theme_palette(...)`）。
  - テーマカラーを実行時に変更すると、個別色を指定していない全アイコンと `bind()` 済み UI が自動で更新され、個別指定したアイコンの色はそのまま維持されます。

## インストール

```bash
git clone https://github.com/tamon-ishii/pyside6-dark-theme.git
cd pyside6-dark-theme
pip install -e .
```

## 使い方

### 1. ダークテーマとアイコンテーマカラーの適用

```python
import sys
from PySide6.QtWidgets import QApplication
from pyside6_dark_theme import DarkThemeColors, apply_dark_theme

app = QApplication(sys.argv)

# 現在のパレットを取得し、ダークテーマとして書き換えて適用
# （デフォルトで SvgPictogramIcon のテーマカラーもパレットに同期されます）
palette = apply_dark_theme(app)

# アクセントカラーやアイコン専用テーマカラーをカスタマイズする場合
custom_palette = apply_dark_theme(
    app,
    colors=DarkThemeColors(
        highlight="#10B981",
        accent="#10B981",
        icon="#CBD5E1",
    ),
)
```

既存の `QPalette` だけを書き換えて受け取りたい場合は `build_dark_palette()` を使います：

```python
from pyside6_dark_theme import build_dark_palette

dark_palette = build_dark_palette(app.palette())
app.setPalette(dark_palette)
```

### 2. アイコンのテーマカラーと個別色優先

```python
from PySide6.QtWidgets import QPushButton
from pyside6_dark_theme import SvgPictogramIcon

# 1) color を省略すると、共有テーマカラーに自動追従します
settings_icon = SvgPictogramIcon("icons/settings.svg")
search_icon = SvgPictogramIcon("icons/search.svg")

# 2) color を個別指定すると、テーマカラーより優先されます
delete_icon = SvgPictogramIcon("icons/trash.svg", color="#F87171")

btn_settings = QPushButton("Settings")
btn_delete = QPushButton("Delete")
settings_icon.bind(btn_settings)
delete_icon.bind(btn_delete)

# テーマカラーを実行時に変更：
# -> settings_icon / search_icon は #38BDF8 に自動更新
# -> delete_icon は個別指定の #F87171 のまま維持
SvgPictogramIcon.set_theme_color("#38BDF8")

# 個別アイコンの色を後から変更・またはテーマ追従へ復帰
delete_icon.set_color("#C084FC")   # 個別色を上書き
delete_icon.reset_to_theme()       # 個別指定を解除してテーマカラーに追従
```

## デモの実行・テスト

```bash
# インタラクティブデモの起動
python examples/demo.py

# 自動テスト（ヘッドレス実行可）
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```
