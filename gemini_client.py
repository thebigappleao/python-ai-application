"""Gemini API との通信をまとめたモジュール。"""

from collections.abc import Iterator

import streamlit as st
from google import genai
from google.genai import errors, types

# モデル一覧が取得できなかったときに使う候補
FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"]
PREFERRED_DEFAULT = "gemini-2.5-flash"

# テキスト生成に向かないモデルを一覧から除外するためのキーワード
_EXCLUDE_KEYWORDS = ("tts", "image", "embedding", "live", "audio", "aqa", "robotics", "computer-use")


@st.cache_resource(show_spinner=False)
def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


@st.cache_data(ttl=3600, show_spinner=False)
def list_models(api_key: str) -> list[str]:
    """APIキーで利用できるテキスト生成モデルの一覧を返す。失敗時は既定の候補を返す。"""
    try:
        names = []
        for model in get_client(api_key).models.list():
            name = (model.name or "").removeprefix("models/")
            actions = model.supported_actions or []
            if (
                "gemini" in name
                and "generateContent" in actions
                and not any(k in name for k in _EXCLUDE_KEYWORDS)
            ):
                names.append(name)
        return sorted(set(names), reverse=True) or FALLBACK_MODELS
    except Exception:
        return FALLBACK_MODELS


def default_model_index(models: list[str]) -> int:
    return models.index(PREFERRED_DEFAULT) if PREFERRED_DEFAULT in models else 0


def stream_generate(
    api_key: str,
    model: str,
    system_instruction: str,
    contents: list[types.Content],
    temperature: float,
) -> Iterator[str]:
    """Gemini の応答をテキストのチャンクとして順次返す。"""
    response = get_client(api_key).models.generate_content_stream(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        ),
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


def describe_error(e: Exception) -> str:
    """例外をユーザー向けのメッセージに変換する。"""
    if isinstance(e, errors.APIError):
        if e.code in (401, 403) or "API key" in str(e):
            return "APIキーが無効です。キーを確認してください。"
        if e.code == 429:
            return "利用上限（レート制限）に達しました。少し時間をおいて再度お試しください。"
        if e.code == 404:
            return "指定したモデルが見つかりません。サイドバーで別のモデルを選んでください。"
        return f"Gemini APIエラー（{e.code}）: {e.message}"
    return f"エラーが発生しました: {e}"
