"""AIライティングツール（Streamlit + Gemini API）

起動: streamlit run app.py
"""

import json
import os
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from google.genai import types

from gemini_client import default_model_index, describe_error, list_models, stream_generate
from writing_tools import NON_PERSISTENT_KEYS, TOOL_MAP, TOOLS, WIDGET_PREFIXES, Prompt, WritingTool

load_dotenv()
st.set_page_config(page_title="AIライティングツール", page_icon="✍️", layout="wide")

HISTORY_PAGE = "history"
HISTORY_FILE = Path(__file__).parent / "history.json"
HISTORY_LIMIT = 200  # 保存する履歴の最大件数（古いものから削除）
QUICK_REFINES = ["もっと短く", "もっと詳しく", "より丁寧に", "よりカジュアルに", "別のパターンも"]

st.session_state.setdefault("conversations", {})  # tool_key -> list[types.Content]

# Streamlit は画面に出ていない入力欄の値を捨ててしまうため、
# ツールを切り替えても入力内容が残るよう、毎回の実行の最初に値を引き継ぎ直す
for _key in list(st.session_state.keys()):
    if isinstance(_key, str) and _key.startswith(WIDGET_PREFIXES) and _key not in NON_PERSISTENT_KEYS:
        st.session_state[_key] = st.session_state[_key]


# ---------------------------------------------------------------- 履歴（history.json に保存）
def load_history() -> list[dict]:
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def write_history(history: list[dict]) -> None:
    try:
        HISTORY_FILE.write_text(json.dumps(history[:HISTORY_LIMIT], ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        st.warning(f"履歴をファイルに保存できませんでした: {e}")


# ---------------------------------------------------------------- ヘルパー
def to_content(role: str, prompt: Prompt) -> types.Content:
    parts = [types.Part.from_text(text=p) if isinstance(p, str) else p for p in prompt]
    return types.Content(role=role, parts=parts)


def prompt_preview(prompt: Prompt, limit: int = 120) -> str:
    text = " ".join(p for p in prompt if isinstance(p, str)).replace("\n", " ")
    if any(not isinstance(p, str) for p in prompt):
        text += " ［添付ファイルあり］"
    return text[:limit] + ("…" if len(text) > limit else "")


def generate(tool: WritingTool, contents: list[types.Content], settings: dict) -> str | None:
    """ストリーミングで生成結果を表示し、全文を返す。失敗時は None。"""
    # st.write_stream は内部で pandas を読み込むため、環境依存の問題を避けて自前で逐次表示する
    text = ""
    with st.container(border=True):
        placeholder = st.empty()
        placeholder.markdown("⏳ 生成中…")
        try:
            for chunk in stream_generate(
                settings["api_key"], settings["model"], tool.system_instruction, contents, settings["temperature"],
            ):
                text += chunk
                placeholder.markdown(text + " ▌")
        except Exception as e:
            placeholder.empty()
            st.error(describe_error(e))
            return None
        placeholder.markdown(text)
    if not text.strip():
        st.error("応答が空でした。入力内容を変えるか、別のモデルでお試しください。")
        return None
    return text


def save_result(tool: WritingTool, contents: list[types.Content], text: str, request: str) -> None:
    st.session_state.conversations[tool.key] = contents + [to_content("model", [text])]
    # 別タブで追加された履歴を消さないよう、ファイルを読み直してから先頭に追加する
    write_history([{
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tool": tool.label,
        "request": request,
        "result": text,
    }] + load_history())


# ---------------------------------------------------------------- サイドバー
def render_sidebar() -> tuple[str, dict]:
    with st.sidebar:
        st.title("✍️ AIライティング")

        env_key = os.getenv("GEMINI_API_KEY", "").strip()
        if env_key:
            api_key = env_key
            st.caption("✅ `.env` の APIキーを使用中")
        else:
            api_key = st.text_input("Gemini APIキー", type="password", help="`.env` に GEMINI_API_KEY を書いておくと入力不要になります")
            st.caption("[APIキーを取得する（Google AI Studio）](https://aistudio.google.com/apikey)")

        options = [t.key for t in TOOLS] + [HISTORY_PAGE]
        history_count = len(load_history())
        page = st.radio(
            "ツール",
            options,
            format_func=lambda k: f"🕘 履歴（{history_count}）" if k == HISTORY_PAGE else TOOL_MAP[k].label,
            label_visibility="collapsed",
        )

        st.divider()
        with st.expander("⚙️ モデル設定"):
            models = list_models(api_key) if api_key else ["gemini-2.5-flash"]
            model = st.selectbox("モデル", models, index=default_model_index(models))
            temperature = st.slider(
                "創造性（temperature）", 0.0, 2.0, 0.8, 0.1,
                help="低いほど堅実で安定、高いほど自由で多様な文章になります",
            )

    return page, {"api_key": api_key, "model": model, "temperature": temperature}


# ---------------------------------------------------------------- ツール画面
def render_tool(tool: WritingTool, settings: dict) -> None:
    st.header(tool.label)
    st.caption(tool.description)

    with st.container(border=True):
        prompt = tool.render()
        clicked = st.button("✨ 生成する", type="primary", width="stretch")

    if clicked:
        if not settings["api_key"]:
            st.error("サイドバーで Gemini APIキーを入力してください。")
        elif prompt is None:
            st.warning("「*」の付いた必須項目を入力してください。")
        else:
            contents = [to_content("user", prompt)]
            text = generate(tool, contents, settings)
            if text:
                save_result(tool, contents, text, prompt_preview(prompt))
                st.rerun()
            # 失敗したときは、エラーの下に前回の結果をそのまま表示し続ける

    conversation = st.session_state.conversations.get(tool.key)
    if conversation:
        render_result(tool, conversation, settings)


def render_result(tool: WritingTool, conversation: list[types.Content], settings: dict) -> None:
    result = conversation[-1].parts[0].text
    revisions = len(conversation) // 2 - 1

    st.subheader("📄 生成結果" + (f"（修正 {revisions} 回目）" if revisions else ""))
    with st.container(border=True):
        st.markdown(result)

    c1, c2, c3 = st.columns([2, 1, 1])
    c1.caption(f"{len(result):,} 文字（記号・改行含む）")
    c2.download_button(
        "⬇️ Markdownで保存", result, file_name=f"{tool.key}_{datetime.now():%Y%m%d_%H%M%S}.md",
        mime="text/markdown", width="stretch",
    )
    if c3.button("🗑️ クリア", width="stretch"):
        del st.session_state.conversations[tool.key]
        st.rerun()

    with st.expander("📋 コピー用テキスト（右上のボタンでコピー）"):
        st.code(result, language=None, wrap_lines=True)

    # ---- 追加の指示で修正（会話の流れを保ったまま再生成）
    st.markdown("##### 🔁 結果を調整する")
    instruction = None
    cols = st.columns(len(QUICK_REFINES))
    for col, label in zip(cols, QUICK_REFINES):
        if col.button(label, key=f"quick_{tool.key}_{label}", width="stretch"):
            instruction = f"{label}してください。" if label != "別のパターンも" else "方向性を変えた別のパターンを作成してください。"

    with st.form(f"refine_{tool.key}", clear_on_submit=True, border=False):
        f1, f2 = st.columns([5, 1])
        custom = f1.text_input("追加の指示", placeholder="例：もっと具体例を増やして／2段落目を書き直して", label_visibility="collapsed")
        if f2.form_submit_button("修正する", width="stretch") and custom.strip():
            instruction = custom.strip()

    if instruction:
        contents = conversation + [to_content("user", [instruction])]
        text = generate(tool, contents, settings)
        if text:
            save_result(tool, contents, text, f"（修正）{instruction}")
            st.rerun()


# ---------------------------------------------------------------- 履歴画面
def render_history() -> None:
    st.header("🕘 生成履歴")
    history = load_history()
    if not history:
        st.info("まだ履歴はありません。生成した文章は自動で保存され、アプリを再起動しても残ります。")
        return
    st.caption(f"新しい順に最大 {HISTORY_LIMIT} 件まで、`history.json` に自動保存しています。")

    c1, c2 = st.columns(2)
    c1.download_button(
        "⬇️ 履歴をすべて保存（JSON）", json.dumps(history, ensure_ascii=False, indent=2),
        file_name=f"history_{datetime.now():%Y%m%d_%H%M%S}.json", mime="application/json", width="stretch",
    )
    if c2.button("🗑️ 履歴をすべて削除", width="stretch"):
        write_history([])
        st.rerun()

    query = st.text_input("🔍 履歴を検索", placeholder="キーワードで絞り込み")
    for item in history:
        if query and query not in item["result"] and query not in item["request"]:
            continue
        with st.expander(f"{item['time']}｜{item['tool']}｜{item['request'][:40]}"):
            st.caption(f"依頼内容: {item['request']}")
            st.markdown(item["result"])
            st.code(item["result"], language=None, wrap_lines=True)


# ---------------------------------------------------------------- メイン
page, settings = render_sidebar()
if page == HISTORY_PAGE:
    render_history()
else:
    render_tool(TOOL_MAP[page], settings)
