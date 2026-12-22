# pyside6-dark-theme

カスタムペイント（`paintEvent` オーバーライドや `QProxyStyle` / `QIconEngine` サブクラス化）を一切使わず、**`QPalette` の書き換えだけで構成した PySide6 用ダークテーマ**と、**実行時に色変更できる SVG ピクトグラムアイコンクラス**を提供します。

## 特徴

- **純粋な `QPalette` ベースのダークテーマ (`dark_theme.py`)**
  - 既存の `QPalette` を取得し、`Active` / `Inactive` / `Disabled` の各 `ColorGroup` と全 `ColorRole`（`Light` / `Midlight` / `Mid` / `Dark` / `Shadow` のベベル・枠線ロールや Qt 6.6+ の `Accent` を含む）をダーク配色に書き換えます。
  - デフォルトで Qt 標準の `Fusion` スタイルを使用するため、OS ごとの描画差やカスタムペイント由来のバグを避けられます。
  - `DarkThemeColors` でアクセントカラーや背景色を簡単にカスタマイズできます。
- **実行時に色変更できる SVG ピクトグラムアイコン (`SvgPictogramIcon`)**
  - `QIcon` のサブクラスとして、`QPushButton` / `QAction` / `QToolButton` などにそのまま渡せます。
  - PySide6 でクラッシュや描画キャッシュ不整合の原因になりやすい `QIconEngine` サブクラス化は行わず、`QSvgRenderer` + `CompositionMode_SourceIn` で HiDPI 対応の `QPixmap` を生成して標準 `QIcon` に登録します。
  - `set_color()` / `apply_palette()` で実行時に色を変更でき、`bind(widget_or_action)` しておけば紐付け済み UI のアイコンも自動で再適用されます。

## インストール

```bash
git clone https://github.com/tamon-ishii/pyside6-dark-theme.git
cd pyside6-dark-theme
pip install -e .
```

## 使い方

### 1. ダークテーマの適用

```python
import sys
from PySide6.QtWidgets import QApplication
from pyside6_dark_theme import DarkThemeColors, apply_dark_theme

app = QApplication(sys.argv)

# 現在のパレットを取得し、ダークテーマとして書き換えて適用
palette = apply_dark_theme(app)

# アクセントカラー等をカスタマイズする場合
custom_palette = apply_dark_theme(
    app,
    colors=DarkThemeColors(highlight="#10B981", accent="#10B981"),
)
```

既存の `QPalette` だけを書き換えて受け取りたい場合は `build_dark_palette()` を使います：

```python
from pyside6_dark_theme import build_dark_palette

dark_palette = build_dark_palette(app.palette())
app.setPalette(dark_palette)
```

### 2. SVG ピクトグラムアイコンの実行時色変更

```python
from PySide6.QtWidgets import QPushButton
from pyside6_dark_theme import SvgPictogramIcon

# ファイルパスまたはインライン SVG 文字列から生成
icon = SvgPictogramIcon("icons/settings.svg", color="#E8EAED")

# ボタンや QAction にバインド
button = QPushButton("Settings")
icon.bind(button)

# 実行時に色を変更（bind 済みの button にも自動反映）
icon.set_color("#38BDF8")

# QPalette の Active / Disabled / Selected 色に自動同期
icon.apply_palette(app.palette())

# 元を変えずに色違いのコピーを作る
red_icon = icon.recolored("#F87171")
```

## デモの実行・テスト

```bash
# インタラクティブデモの起動
python examples/demo.py

# 自動テスト（ヘッドレス実行可）
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```
