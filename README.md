# ✍️ AIライティングツール

Python + Streamlit + Gemini API で作った、個人用のAIライティングツールです。

## 機能

| ツール | できること |
|---|---|
| 📝 ブログ記事作成 | テーマ・キーワード・読者・文字数などを指定して記事を執筆 |
| ✉️ メール作成・返信 | 受信メールへの返信／新規メール。相手との関係や長さ、複数パターンに対応 |
| 📋 要約 | テキストや .txt / .md / .pdf を、箇条書き・3行・議事録形式などで要約 |
| 🖊️ 校正・リライト | 誤字脱字チェック（修正箇所の表付き）、敬語化、簡潔化、箇条書き⇔文章 など |
| 🌐 翻訳 | 8言語。訳し方の指定や「訳のポイント」の解説付きも可 |
| 📣 SNS投稿作成 | X / Instagram / Threads / LinkedIn / Facebook 向けに複数案 |
| 💡 タイトル・キャッチコピー | 記事タイトル・件名・コピーなどを大量提案し、おすすめ上位3つを提示 |
| 🧠 アイデア出し・構成案 | ネタ出し、記事の見出し構成、企画書・プレゼンの骨子 |
| 💬 フリー入力 | 上記以外の文章作成を自由に依頼 |

すべてのツール共通：

- 生成結果をリアルタイムに表示（ストリーミング）
- **結果の調整**：「もっと短く」などのボタンや追加の指示で、会話の流れを保ったまま修正
- 文字数表示、コピー用テキスト、Markdown保存
- 🕘 **履歴**：生成結果を一覧・検索・JSON保存。`history.json` に自動保存されるので、再起動しても残ります（最大200件）
- ツールを切り替えても、入力途中の内容は残ります（アップロードしたファイルを除く）
- サイドバーでモデルと創造性（temperature）を変更可能

## セットアップ

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env   # .env を開いて GEMINI_API_KEY を記入
```

APIキーは [Google AI Studio](https://aistudio.google.com/apikey) で取得できます。
`.env` を作らない場合は、起動後にサイドバーから入力することもできます。

## 起動

```powershell
.venv\Scripts\streamlit run app.py
```

## ファイル構成

```
app.py            画面（サイドバー、結果表示、修正、履歴）
writing_tools.py  各ツールの入力フォームとプロンプト
gemini_client.py  Gemini API の呼び出し
```

### ツールを追加するには

`writing_tools.py` に入力フォームを描画してプロンプトを返す `render_xxx()` 関数を書き、
`TOOLS` リストに `WritingTool(...)` を1つ追加するだけで、サイドバーに表示されます。
入力欄の `key` に付けた接頭辞は `WIDGET_PREFIXES` にも追加してください（切り替え時に入力を残すため）。
