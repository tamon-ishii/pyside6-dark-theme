# pyside6-dark-theme

PySide6 用の **ダーク＆ライトテーマ（計 18 プリセット）**、色変えダイアログによるリアルタイムカラー変更、Qt Designer（`.ui`）対応、および実行時に色変更できる `QIcon` 互換の SVG ピクトグラムアイコンライブラリです。

## スクリーンショット

### 色変えダイアログ（Dark / Light 18 テーマ & おまかせ配色 & リアルタイムプレビュー）

![色変えダイアログのリアルタイムプレビュー](docs/images/settings_preview.png)

### 代表的なダークテーマ（6 種）

| Midnight Blue (`midnight_blue`) | Nordic Slate (`nordic_slate`) |
| :---: | :---: |
| ![Midnight Blue](docs/images/theme_midnight_blue.png) | ![Nordic Slate](docs/images/theme_nordic_slate.png) |

| Tokyo Violet (`tokyo_violet`) | Forest Emerald (`forest_emerald`) |
| :---: | :---: |
| ![Tokyo Violet](docs/images/theme_tokyo_violet.png) | ![Forest Emerald](docs/images/theme_forest_emerald.png) |

| Warm Espresso (`warm_espresso`) | Dracula Plum (`dracula_plum`) |
| :---: | :---: |
| ![Warm Espresso](docs/images/theme_warm_espresso.png) | ![Dracula Plum](docs/images/theme_dracula_plum.png) |

### 代表的なライトテーマ（4 種）

| Daylight Blue (`daylight_blue`) | Nord Snow (`nord_snow`) |
| :---: | :---: |
| ![Daylight Blue](docs/images/theme_daylight_blue.png) | ![Nord Snow](docs/images/theme_nord_snow.png) |

| Warm Paper (`warm_paper`) | Lavender Mist (`lavender_mist`) |
| :---: | :---: |
| ![Warm Paper](docs/images/theme_warm_paper.png) | ![Lavender Mist](docs/images/theme_lavender_mist.png) |

<details>
<summary>組み込み 18 テーマ一覧（Dark 12 種 + Light 6 種）</summary>

| Preset ID | 種別 | 表示名 | Background | Font | Key | Selection |
| --- | --- | --- | --- | --- | --- | --- |
| `midnight_blue` | Dark | Midnight Blue | `#1E1F22` | `#E8EAED` | `#3B82F6` | `#2563EB` |
| `nordic_slate` | Dark | Nordic Slate | `#242933` | `#ECEFF4` | `#88C0D0` | `#5E81AC` |
| `tokyo_violet` | Dark | Tokyo Violet | `#1A1B26` | `#C0CAF5` | `#A855F7` | `#7C3AED` |
| `forest_emerald` | Dark | Forest Emerald | `#16201C` | `#E6F2EC` | `#10B981` | `#059669` |
| `warm_espresso` | Dark | Warm Espresso | `#231F1D` | `#F2E9DF` | `#F59E0B` | `#D97706` |
| `crimson_obsidian` | Dark | Crimson Obsidian | `#141417` | `#F1F2F6` | `#F43F5E` | `#E11D48` |
| `deep_ocean` | Dark | Deep Ocean | `#0F172A` | `#E2E8F0` | `#06B6D4` | `#0284C7` |
| `dracula_plum` | Dark | Dracula Plum | `#21222C` | `#F8F8F2` | `#FF79C6` | `#BD93F9` |
| `sunset_terracotta` | Dark | Sunset Terracotta | `#221B1A` | `#F5EAE6` | `#FB923C` | `#EA580C` |
| `monokai_olive` | Dark | Monokai Olive | `#1E1F1C` | `#F8F8F2` | `#A6E22E` | `#4D7C0F` |
| `graphite_mono` | Dark | Graphite Mono | `#1C1C1E` | `#EAEAEA` | `#9CA3AF` | `#52525B` |
| `cyber_teal` | Dark | Cyber Teal | `#11181C` | `#E3F2F7` | `#14B8A6` | `#0F766E` |
| `daylight_blue` | Light | Daylight Blue | `#F3F4F6` | `#1F2937` | `#2563EB` | `#3B82F6` |
| `nord_snow` | Light | Nord Snow | `#ECEFF4` | `#2E3440` | `#5E81AC` | `#81A1C1` |
| `mint_breeze` | Light | Mint Breeze | `#EEF5F1` | `#1B2E26` | `#059669` | `#10B981` |
| `warm_paper` | Light | Warm Paper | `#F7F2E8` | `#332B24` | `#D97706` | `#F59E0B` |
| `lavender_mist` | Light | Lavender Mist | `#F4F2FA` | `#26213A` | `#7C3AED` | `#8B5CF6` |
| `rose_blossom` | Light | Rose Blossom | `#FAF2F4` | `#341F26` | `#E11D48` | `#F43F5E` |

</details>

## 特徴

- **色変えダイアログでリアルタイムにプレビュー＆変更**
  - `open_color_settings_dialog()` を 1 行呼ぶだけで、18 テーマ（Dark 12 + Light 6）・おまかせ配色・キーカラー・背景色・フォント色・選択色・アイコンカラーをダイアログ内でリアルタイムにプレビューし、そのままアプリ全体へ一括適用できます。
- **Qt Designer からさまざまな方法で簡単に適用**
  - `QUiLoader`（`load_ui()`）でも `pyside6-uic`（`bind_ui_icons()`）でも同じインターフェイスで `.ui` 内の SVG アイコンを自動バインドできます。
  - Designer で普通にアイコンを設定する方式、動的プロパティ（`svgIcon` / `svgIconColor`）で指定する方式、Python 側から `color_overrides` / `icons` で上書きする方式、登録済み ZIP から自動解決する方式など、開発スタイルに合わせて柔軟に選べます。
- **アプリ標準カラーの初期化 & 辞書での保存・ロード**
  - `init_theme()` でアプリ固有の標準テーマを初期化でき、`to_dict()` / `load_dict()` で JSON・YAML・TOML 等への保存と復元が簡単に行えます。
- **実行時に色変更できる SVG アイコン & ZIP / `.ico` エクスポート**
  - `QIcon` 互換の SVG ピクトグラムアイコンを、`tabs.addTab(page, icon, "Tab")` や `btn.setIcon(icon)` など標準の Qt API に直接渡した場合でもリアルタイムに色追従させつつ、個別色指定を優先維持できます。
  - 外部 ZIP の登録（`zip://...` 記法）でのロードや、使用中 SVG の ZIP / マルチサイズ `.ico` / `.png` への書き出しにも対応しています。

## インストール

```bash
git clone https://github.com/tamon-ishii/pyside6-dark-theme.git
cd pyside6-dark-theme
pip install -e .
```

## 使い方

### 1. アプリ標準の初期化・色変えダイアログ・辞書での保存/ロード

```python
import json
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QPushButton
from pyside6_dark_theme import (
    SvgPictogramIcon,
    generate_random_theme_config,
    init_theme,
    open_color_settings_dialog,
)

app = QApplication(sys.argv)
config_path = Path("theme.json")

# 保存ファイルがなければ None -> 下の default_* がアプリの標準になる
saved_dict = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else None

manager = init_theme(
    app,
    default_preset="nordic_slate",        # 18 テーマ（Dark/Light）からアプリ標準を指定
    # default_background_color="#1A1B26",
    # default_text_color="#E8EAED",
    # default_key_color="#10B981",
    # default_selection_color="#059669",
    config_dict=saved_dict,               # 保存済み辞書があればロード（欠損キーはアプリ標準で補完）
    svg_zips="assets/icons.zip",          # 外部 SVG ZIP を登録（リストや {alias: path} 辞書も可）
    app_icon_svg="zip://app_logo.svg",    # 登録済み ZIP からアプリアイコンもロード可能
)

window = QMainWindow()

# color を省略するとテーマカラーに追従（setIcon / addTab への直接渡し・bind() のどちらも自動更新）
settings_icon = SvgPictogramIcon("zip://settings.svg")
btn_settings = QPushButton("Theme Settings...")
btn_settings.setIcon(settings_icon)

def on_open_settings() -> None:
    # 色変えダイアログを 1 行で起動（Restore Defaults もアプリ標準へ戻る）
    updated_dict = open_color_settings_dialog(
        manager,
        parent=window,
        show_theme_presets=True,
        show_randomize=True,
        show_color_fields=True,
    )
    if updated_dict is not None:
        config_path.write_text(json.dumps(updated_dict, indent=2), encoding="utf-8")

btn_settings.clicked.connect(on_open_settings)

# 実行時にプリセット切替・おまかせ配色・辞書ロード・アプリ標準へリセット
# manager.apply_preset("warm_paper")
# manager.apply(generate_random_theme_config(appearance="dark"))
# manager.load_dict({"background_color": "#F3F4F6", "text_color": "#1F2937", "key_color": "#2563EB"})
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

### 3. Qt Designer (`.ui`) のアイコン自動バインド（`QUiLoader` / `pyside6-uic` 共通）

`QUiLoader` でも `pyside6-uic` でも、同じ **`bind_ui_icons()`**（および `QUiLoader` 向け 1 行ラッパー **`load_ui()`**）で `.ui` 内の `.svg` アイコンを自動バインドできます。

```python
from pyside6_dark_theme import bind_ui_icons, get_bound_ui_icons, load_ui

# パターン A: QUiLoader で .ui を読み込みつつ全 .svg アイコンを自動バインド（1 行）
window = load_ui(
    "forms/main.ui",
    color_overrides={"btnDelete": "#F87171"},  # 個別色優先（テーマ変更で上書きされない）
)

# パターン B: pyside6-uic で生成した UI に同じ関数でバインド
self.ui.setupUi(self)
bind_ui_icons(
    self,
    ui_file="forms/main.ui",                   # .ui が手元にある場合（Designer で普通に貼った .svg を自動検出）
    color_overrides={"btnDelete": "#F87171"},
)

# パターン C: .ui を配布しない pyside6-uic 構成（Designer の動的プロパティ svgIcon / svgIconColor を自動検出）
self.ui.setupUi(self)
bind_ui_icons(
    self,
    icons={"btnCustom": ("zip://star.svg", "#F59E0B")},  # Python 側からの上書きも可能
)

# バインド後に個別色を変更・テーマ復帰することも可能
get_bound_ui_icons(window)["btnDelete"].set_color("#C084FC")
get_bound_ui_icons(window)["btnDelete"].reset_to_theme()
```

- **ZIP との自動連携**: `prefer_zip=True`（デフォルト）により、Designer 上でローカルの `icons/settings.svg` を指定していても、実行時に `register_svg_zip("icons.zip")` していれば自動で ZIP 内の `settings.svg` から読み込みます。
- **個別色指定の優先順位**: 引数 `icons` のタプル色 > `color_overrides` > Designer 動的プロパティ `svgIconColor` > 共有テーマカラー。

### 4. シンプル API（テーマ適用・アイコン単体利用）

```python
from pyside6_dark_theme import DarkThemeColors, SvgPictogramIcon, apply_theme

# テーマのみ直接適用する場合
apply_theme(app, DarkThemeColors(highlight="#10B981", icon="#CBD5E1"))

# 共有アイコンテーマカラーを直接変更
SvgPictogramIcon.set_theme_color("#38BDF8")

# 個別上書きとテーマ追従への復帰
delete_icon.set_color("#C084FC")
delete_icon.reset_to_theme()
```

## サンプル一覧

| サンプル | 内容 | 実行コマンド |
| --- | --- | --- |
| [`examples/demo.py`](examples/demo.py) | メインデモ（Dark / Light 18 テーマ、色変えダイアログのリアルタイムプレビュー、おまかせ配色、JSON 保存/ロード、2 層アプリアイコン、個別色優先） | `python examples/demo.py` |
| [`examples/ui_binding_demo/demo_quiloader.py`](examples/ui_binding_demo/demo_quiloader.py) | `QUiLoader` + `load_ui()` による `.ui` 内 SVG アイコン自動バインド、Designer 動的プロパティ `svgIconColor` / `color_overrides` の動作確認 | `python examples/ui_binding_demo/demo_quiloader.py` |
| [`examples/ui_binding_demo/demo_uic.py`](examples/ui_binding_demo/demo_uic.py) | `pyside6-uic` で生成した UI クラスに対する `bind_ui_icons()` 統一バインド、テーマ切替、個別色変更・テーマ復帰の動作確認 | `python examples/ui_binding_demo/demo_uic.py` |

### `examples/ui_binding_demo/` の関連ファイル
- [`examples/ui_binding_demo/sample_window.ui`](examples/ui_binding_demo/sample_window.ui) — Qt Designer 用サンプル `.ui`（ボタン・タブ・リスト項目への `.svg` 指定と `svgIconColor` 動的プロパティの例）
- [`examples/ui_binding_demo/ui_sample_window.py`](examples/ui_binding_demo/ui_sample_window.py) — `pyside6-uic sample_window.ui` で生成した Python UI コード
- `examples/ui_binding_demo/icons/` — サンプル SVG ピクトグラム（`home.svg`, `settings.svg`, `star.svg`, `trash.svg`）

## テスト

```bash
# 自動テスト（ヘッドレス実行可）
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```
