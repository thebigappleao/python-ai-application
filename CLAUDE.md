# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

個人用のAIライティングツール（Python + Streamlit + Gemini API）。DB・認証はなし。生成履歴だけはプロジェクト直下の `history.json`（最大200件、gitignore済み）に保存し、それ以外の状態は `st.session_state` に保持する（再読み込みで消える）。
UIの文言・プロンプトは日本語。

## 方針・進め方

- **ユーザーは非エンジニア。** 説明は日本語で、専門用語は避けるか一言で補足する。コードを読んでもらう前提にせず、「何ができるようになったか」「どう操作するか」を中心に伝える。ユーザーに操作してもらうときは、コマンドやクリックする場所をそのまま示す。
- 技術スタックは Python + Streamlit + Gemini API（`google-genai`）に固定する。DB・認証・外部ホスティングは、ユーザーから頼まれない限り追加しない。
- 画面のデザインはシンプルにする。Streamlit 標準の部品と見た目を基本とし、独自CSSや装飾、1画面に詰め込みすぎる配置は避ける。
- 新しいライブラリはなるべく増やさない。追加するときは `requirements.txt` に足し、理由をユーザーに伝える。
- 変更したら AppTest で動作確認してから完了を報告する。実際の Gemini API での確認ができていない場合はそう伝える。
- Streamlit はファイル保存を自動では反映しない。`app.py` だけの変更なら、ブラウザの「Rerun」か再読み込みで反映される。**`writing_tools.py` や `gemini_client.py` を変更したときは、起動中のアプリが古いモジュールを使い続けて `ImportError` などになるため、Claude がアプリを再起動してから完了を報告する**（`taskkill //F //IM streamlit.exe` で止めて、上記の非対話コマンドで起動し直す）。

## コマンド（Windows / プロジェクト直下の `.venv` を使用）

```powershell
# 依存関係
.venv\Scripts\python -m pip install -r requirements.txt

# 起動（http://localhost:8501）
.venv\Scripts\streamlit run app.py
# 非対話で起動する場合（初回の「Email:」入力待ちで止まるのを回避）
.venv\Scripts\streamlit run app.py --server.headless true --browser.gatherUsageStats false
```

- APIキーは `.env` の `GEMINI_API_KEY`（`python-dotenv` で読み込み）。未設定ならサイドバーで入力。
- テストスイート・リンターはない。動作確認は `streamlit.testing.v1.AppTest` で行う：
  - スクリプトはプロジェクト外に置き、`PYTHONPATH=.` を付け、`AppTest.from_file()` には `app.py` の絶対パスを渡す。
  - APIを叩かずに確認するには、AppTest 実行前に `gemini_client.stream_generate` と `gemini_client.list_models` を差し替える（`app.py` は再実行のたびに `from gemini_client import ...` するので反映される）。
  - サイドバーのツール選択ラジオは `format_func` 付きのため、AppTest では `set_value(tool.label)` と表示ラベルで指定する。
  - 日本語出力が文字化けするので `python -X utf8` で実行する。

## アーキテクチャ

3ファイル構成。データの流れ：`writing_tools.py`（入力→プロンプト）→ `app.py`（会話の管理・表示）→ `gemini_client.py`（API呼び出し）。

- **ツールのレジストリ**（`writing_tools.py`）：各ツールは `WritingTool(key, icon, name, description, system_instruction, render)`。`TOOLS` リストに追加するとサイドバーに自動で並ぶ。
  - `render()` はフォームを描画し、必須項目がそろっていれば `Prompt`（`list[str | types.Part]`）、そろっていなければ `None` を返す。毎回の再実行で呼ばれるため副作用を持たせない。
  - ウィジェットの `key` はツールごとに接頭辞（`blog_`、`mail_` など）を付けて重複を避ける。
  - **ツールを切り替えても入力が消えないよう、`app.py` の先頭で `WIDGET_PREFIXES` に当たるキーを毎回 `st.session_state[k] = st.session_state[k]` で引き継いでいる。** そのため：
    - 新しいツールを足したら、その接頭辞を `WIDGET_PREFIXES` に追加する。
    - 初期値はウィジェットの `index` / `value` / `default` 引数ではなく `WIDGET_DEFAULTS` に書く（両方指定すると Streamlit が警告を出す）。
    - `st.file_uploader` など値を代入できないウィジェットのキーは `NON_PERSISTENT_KEYS` に入れる（入れないと例外になる）。
  - プロンプト本文は `_build(task, fields)` で組み立てる（空の項目は自動で省略）。PDFは `types.Part.from_bytes` で直接 Gemini に渡す。
- **会話と修正**（`app.py`）：`st.session_state.conversations[tool.key]` に `types.Content` のリスト（user/model 交互）を保持する。「結果を調整」はこのリストに user ターンを追加して再生成するマルチターン方式。最後の要素が表示中の結果になる。生成のたびに `history.json` を読み直してから先頭に追加する（複数タブで開いても履歴を上書きしないため）。
- **生成の流れ**：ボタンを押す → `generate()` が `st.empty()` に逐次描画 → `save_result()` → `st.rerun()` で結果エリア（ダウンロード・修正UI付き）を描画し直す。生成に失敗した場合は rerun せず、エラーの下に前回の結果を表示し続ける。
- **モデル一覧**（`gemini_client.py`）：`client.models.list()` から `generateContent` 対応の Gemini モデルを動的に取得し（1時間キャッシュ）、TTS/画像/埋め込み系は除外する。失敗時は `FALLBACK_MODELS` を使う。既定は `gemini-2.5-flash`。

## 環境上の制約

- **このPCではスマート アプリ コントロールが pandas の DLL をブロックする。** pandas を読み込む Streamlit API（`st.write_stream`、`st.dataframe`、`st.table`、グラフ系など）は実行時にエラーになるため使わない。ストリーミング表示は `app.py` の `generate()` のように手動で実装している。
- Python 3.14 / Streamlit 1.67 / google-genai 3.x。ボタン類の幅指定は `use_container_width` ではなく `width="stretch"` を使う。
