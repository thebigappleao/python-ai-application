"""各ライティングツールの定義（入力フォーム＋プロンプト）。

ツールを追加したいときは render 関数を書いて TOOLS に WritingTool を1つ足すだけでOK。
render 関数は入力フォームを描画し、必須項目がそろっていればプロンプト（パーツのリスト）を、
そろっていなければ None を返す。
"""

from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st
from google.genai import types

Prompt = list[str | types.Part]

TONES = ["丁寧・フォーマル", "フレンドリー", "カジュアル", "専門的・論理的", "熱意のある", "落ち着いた・誠実"]
LANGUAGES = ["英語", "日本語", "中国語（簡体字）", "中国語（繁体字）", "韓国語", "スペイン語", "フランス語", "ドイツ語"]

OUTPUT_RULE = "前置き（「以下が〜です」など）や締めの挨拶は書かず、成果物そのものだけをMarkdownで出力してください。"


@dataclass(frozen=True)
class WritingTool:
    key: str
    icon: str
    name: str
    description: str
    system_instruction: str
    render: Callable[[], Prompt | None]

    @property
    def label(self) -> str:
        return f"{self.icon} {self.name}"


def _build(task: str, fields: dict[str, object]) -> str:
    """タスク説明と入力項目から、AIに渡す指示文を組み立てる（空の項目は省略）。"""
    lines = [task, ""]
    for label, value in fields.items():
        if isinstance(value, list):
            value = "、".join(value)
        text = str(value).strip() if value is not None else ""
        if text:
            lines.append(f"【{label}】\n{text}\n")
    return "\n".join(lines)


# ---------------------------------------------------------------- ブログ記事
def render_blog() -> Prompt | None:
    theme = st.text_input("記事のテーマ *", placeholder="例：初心者向け・新NISAの始め方", key="blog_theme")
    c1, c2 = st.columns(2)
    keywords = c1.text_input("SEOキーワード（カンマ区切り）", placeholder="例：NISA, 始め方, 初心者", key="blog_kw")
    audience = c2.text_input("想定読者", placeholder="例：投資未経験の20〜30代会社員", key="blog_aud")
    c3, c4, c5 = st.columns(3)
    tone = c3.selectbox("トーン", TONES, key="blog_tone")
    style = c4.selectbox("文末", ["です・ます調", "だ・である調"], key="blog_style")
    length = c5.select_slider("目安の文字数", options=[800, 1500, 2000, 3000, 5000, 8000], key="blog_len")
    extras = st.multiselect(
        "記事に含める要素",
        ["タイトル案（3つ）", "導入文", "目次", "まとめ", "FAQ", "メタディスクリプション（120字程度）", "SNS告知文"],
        key="blog_extras",
    )
    notes = st.text_area(
        "盛り込みたい内容・要望・参考メモ", height=120,
        placeholder="例：自分の体験談として月3万円から始めた話を入れたい", key="blog_notes",
    )
    if not theme.strip():
        return None
    return [_build("以下の条件でブログ記事を執筆してください。", {
        "テーマ": theme, "SEOキーワード": keywords, "想定読者": audience, "トーン": tone,
        "文体": style, "目安の文字数": f"約{length}文字（本文）", "含める要素": extras, "要望・メモ": notes,
    })]


# ---------------------------------------------------------------- メール
def render_email() -> Prompt | None:
    mode = st.radio("作成モード", ["返信を作成", "新規メールを作成"], horizontal=True, key="mail_mode")
    if mode == "返信を作成":
        received = st.text_area("受信したメール本文 *", height=200, key="mail_received")
        intent = st.text_area(
            "返信で伝えたいこと（箇条書き・ざっくりでOK）", height=100,
            placeholder="例：日程はOK。ただし資料は金曜までに欲しい", key="mail_intent",
        )
        required = received
    else:
        received = ""
        intent = st.text_area(
            "メールの目的・伝えたいこと *", height=140,
            placeholder="例：来週の打ち合わせ日程を調整したい。候補は火曜午後か木曜午前", key="mail_purpose",
        )
        required = intent
    c1, c2, c3 = st.columns(3)
    relation = c1.selectbox("相手との関係", ["取引先・社外", "顧客", "社内（上司）", "社内（同僚・部下）", "友人・知人"], key="mail_rel")
    tone = c2.selectbox("トーン", TONES, key="mail_tone")
    length = c3.selectbox("長さ", ["簡潔に", "標準", "丁寧に詳しく"], key="mail_len")
    c4, c5, c6 = st.columns(3)
    recipient = c4.text_input("相手の名前", placeholder="例：株式会社〇〇 田中様", key="mail_to")
    sender = c5.text_input("自分の名前・署名", placeholder="例：山田", key="mail_from")
    language = c6.selectbox("言語", ["日本語", "英語"], key="mail_lang")
    patterns = st.slider("作成するパターン数", 1, 3, key="mail_patterns")

    if not required.strip():
        return None
    task = "以下のメールへの返信文を作成してください。" if received else "以下の内容でメールを作成してください。"
    return [_build(task, {
        "受信メール": received, "伝えたいこと": intent, "相手との関係": relation, "相手の名前": recipient,
        "自分の名前": sender, "トーン": tone, "長さ": length, "言語": language,
        "出力形式": f"件名と本文をセットで{patterns}パターン。パターンが複数ある場合はそれぞれ方向性を変えること。",
    })]


# ---------------------------------------------------------------- 要約
def render_summary() -> Prompt | None:
    text = st.text_area("要約したい文章", height=220, key="sum_text")
    file = st.file_uploader("またはファイルをアップロード（.txt / .md / .pdf）", type=["txt", "md", "pdf"], key="sum_file")
    c1, c2 = st.columns(2)
    fmt = c1.selectbox(
        "要約の形式",
        ["箇条書き", "3行要約", "段落（文章）", "TL;DR＋詳細", "要点＋アクションアイテム（議事録向け）", "図解向けの構造化（見出し付き）"],
        key="sum_fmt",
    )
    length = c2.selectbox("要約の長さ", ["ごく短く", "標準", "詳しめ"], key="sum_len")
    focus = st.text_input("特に注目してほしい観点（任意）", placeholder="例：コスト面、自分がやるべきこと", key="sum_focus")

    if not text.strip() and file is None:
        return None
    instruction = _build("以下の文章（または添付ファイル）を要約してください。", {
        "形式": fmt, "長さ": length, "注目する観点": focus, "対象の文章": text,
    })
    parts: Prompt = [instruction]
    if file is not None:
        data = file.getvalue()
        if file.name.lower().endswith(".pdf"):
            parts.append(types.Part.from_bytes(data=data, mime_type="application/pdf"))
        else:
            parts.append(f"【添付ファイル：{file.name}】\n{data.decode('utf-8', errors='replace')}")
    return parts


# ---------------------------------------------------------------- 校正・リライト
REWRITE_MODES = {
    "校正（誤字脱字・文法チェック）": "誤字脱字・文法の誤り・表記ゆれ・不自然な表現を修正してください。最初に修正後の全文を示し、その後に「修正箇所」として 修正前 / 修正後 / 理由 の表を付けてください。",
    "読みやすくリライト": "意味を変えずに、より読みやすく分かりやすい文章にリライトしてください。",
    "簡潔にする": "冗長な表現を削り、要点が伝わる簡潔な文章にしてください。",
    "丁寧な敬語にする": "ビジネスで使える丁寧で自然な敬語に書き換えてください。誤った敬語も直してください。",
    "カジュアルにする": "親しみやすいカジュアルな文章に書き換えてください。",
    "内容を膨らませる": "元の主旨を保ちつつ、具体例や説明を加えて内容を充実させてください。",
    "箇条書き → 文章": "箇条書きやメモを、自然につながった文章にしてください。",
    "文章 → 箇条書き": "文章を要点ごとに整理した箇条書きにしてください。",
}


def render_rewrite() -> Prompt | None:
    text = st.text_area("対象の文章 *", height=220, key="rw_text")
    c1, c2 = st.columns(2)
    mode = c1.selectbox("やりたいこと", list(REWRITE_MODES), key="rw_mode")
    audience = c2.text_input("読み手（任意）", placeholder="例：社内の役員、小学生", key="rw_aud")
    notes = st.text_input("その他の要望（任意）", placeholder="例：300字以内に", key="rw_notes")
    if not text.strip():
        return None
    return [_build(REWRITE_MODES[mode], {"読み手": audience, "要望": notes, "対象の文章": text})]


# ---------------------------------------------------------------- 翻訳
def render_translate() -> Prompt | None:
    text = st.text_area("翻訳したい文章 *", height=200, key="tr_text")
    c1, c2 = st.columns(2)
    target = c1.selectbox("翻訳先の言語", LANGUAGES, key="tr_lang")
    style = c2.selectbox("訳し方", ["自然な意訳", "原文に忠実（直訳寄り）", "ビジネス文書向け", "カジュアルな会話調"], key="tr_style")
    notes = st.checkbox("訳のポイントや注意すべき表現の解説を付ける（日本語）", key="tr_notes")
    if not text.strip():
        return None
    extra = "翻訳文の後に「訳のポイント」として、ニュアンスの違いや言い換え候補を日本語で簡潔に解説してください。" if notes else "翻訳文のみを出力してください。"
    return [_build(f"以下の文章を{target}に翻訳してください。{extra}", {"訳し方": style, "原文": text})]


# ---------------------------------------------------------------- SNS投稿
PLATFORM_RULES = {
    "X（Twitter）": "1投稿あたり全角140字以内",
    "Instagram": "キャプションとして。冒頭1〜2行で惹きつけ、改行を活用",
    "Threads": "500字以内。会話のきっかけになるように",
    "LinkedIn": "ビジネス向け。学びや知見が伝わる構成で",
    "Facebook": "親しみやすく、読みやすい長さで",
}


def render_sns() -> Prompt | None:
    content = st.text_area("投稿したい内容・伝えたいこと *", height=140,
                           placeholder="例：新しいブログ記事『NISAの始め方』を公開した", key="sns_content")
    c1, c2, c3 = st.columns(3)
    platform = c1.selectbox("プラットフォーム", list(PLATFORM_RULES), key="sns_platform")
    purpose = c2.selectbox("目的", ["告知・宣伝", "情報共有・学び", "共感・日常", "集客・誘導", "問いかけ・エンゲージメント"], key="sns_purpose")
    count = c3.slider("案の数", 1, 5, key="sns_count")
    c4, c5 = st.columns(2)
    hashtags = c4.checkbox("ハッシュタグを付ける", key="sns_tags")
    emoji = c5.checkbox("絵文字を使う", key="sns_emoji")
    if not content.strip():
        return None
    return [_build(f"{platform}向けの投稿文を{count}案作成してください。", {
        "内容": content, "目的": purpose, "文字数などのルール": PLATFORM_RULES[platform],
        "ハッシュタグ": "付ける（3〜5個）" if hashtags else "付けない", "絵文字": "適度に使う" if emoji else "使わない",
    })]


# ---------------------------------------------------------------- タイトル・キャッチコピー
def render_title() -> Prompt | None:
    c1, c2 = st.columns(2)
    kind = c1.selectbox("作りたいもの", ["ブログ記事タイトル", "キャッチコピー", "メール件名", "YouTube動画タイトル", "見出し・小見出し", "商品名・サービス名"], key="tt_kind")
    count = c2.slider("案の数", 5, 20, key="tt_count")
    content = st.text_area("内容・特徴・ターゲットなど *", height=140, key="tt_content")
    angles = st.multiselect("使いたい切り口（任意）", ["数字を入れる", "疑問形", "ベネフィット訴求", "好奇心を刺激", "意外性・逆説", "限定・緊急性", "シンプル・短く"], key="tt_angles")
    if not content.strip():
        return None
    return [_build(f"{kind}の案を{count}個考えてください。案は番号付きの表（案 / 切り口 / ねらい）で示し、最後におすすめ上位3つとその理由を書いてください。", {
        "内容": content, "切り口": angles,
    })]


# ---------------------------------------------------------------- アイデア出し・構成案
def render_idea() -> Prompt | None:
    c1, c2 = st.columns(2)
    kind = c1.selectbox("やりたいこと", ["ブログのネタ出し", "記事の構成案（見出し）", "ブレインストーミング", "企画書・提案書の骨子", "プレゼンの構成"], key="idea_kind")
    count = c2.slider("アイデアの数（ネタ出し・ブレスト時）", 3, 30, key="idea_count")
    topic = st.text_area("テーマ・ジャンル・目的 *", height=120, placeholder="例：30代向けのお金と暮らしのブログ", key="idea_topic")
    notes = st.text_input("前提・条件（任意）", placeholder="例：検索需要がありそうなもの、専門知識なしで書けるもの", key="idea_notes")
    if not topic.strip():
        return None
    return [_build(f"「{kind}」をお願いします。ネタ出し・ブレストの場合は{count}個出してください。構成案の場合は見出し（H2/H3）と各見出しで書く内容の要点を示してください。", {
        "テーマ": topic, "前提・条件": notes,
    })]


# ---------------------------------------------------------------- フリー
def render_free() -> Prompt | None:
    prompt = st.text_area("AIへの依頼内容 *", height=220, placeholder="例：退職の挨拶文を書いて。社内向け、3年間お世話になった", key="free_prompt")
    return [prompt] if prompt.strip() else None


BASE = "あなたは日本語の文章に精通したプロのライター兼編集者です。"

TOOLS: list[WritingTool] = [
    WritingTool("blog", "📝", "ブログ記事作成", "テーマを入れるだけで、構成の整った読みやすいブログ記事を作成します。",
                BASE + "SEOと読みやすさを両立し、見出し（##, ###）で構造化された記事を書きます。事実が不確かな数値や固有情報は断定せず、必要なら「要確認」と注記してください。" + OUTPUT_RULE, render_blog),
    WritingTool("email", "✉️", "メール作成・返信", "受信メールへの返信や、新規メールの文面を作成します。",
                BASE + "ビジネスメールの作法に精通しており、相手との関係に合った自然で失礼のない文面を書きます。件名は「件名：」で示し、本文と区別してください。" + OUTPUT_RULE, render_email),
    WritingTool("summary", "📋", "要約", "長い文章やPDFを、目的に合った形式で要約します。",
                BASE + "情報を正確に保ったまま要点を抽出します。原文にない情報は加えないでください。" + OUTPUT_RULE, render_summary),
    WritingTool("rewrite", "🖊️", "校正・リライト", "誤字脱字チェック、言い換え、敬語変換、簡潔化などを行います。",
                BASE + "原文の意図を尊重しながら、指示どおりに文章を改善します。" + OUTPUT_RULE, render_rewrite),
    WritingTool("translate", "🌐", "翻訳", "ニュアンスを汲んだ自然な翻訳を行います。",
                "あなたはプロの翻訳者です。文脈とニュアンスを汲み取り、ネイティブが読んで自然な訳文を作ります。" + OUTPUT_RULE, render_translate),
    WritingTool("sns", "📣", "SNS投稿作成", "X・Instagramなど、媒体に合わせた投稿文を作成します。",
                BASE + "各SNSの文化や文字数制限を理解し、反応を得やすい投稿文を書きます。案ごとに見出し（### 案1 など）を付けてください。" + OUTPUT_RULE, render_sns),
    WritingTool("title", "💡", "タイトル・キャッチコピー", "記事タイトル、キャッチコピー、メール件名などを大量に提案します。",
                "あなたは経験豊富なコピーライターです。読み手の心を動かす、短く印象的な言葉を考えます。" + OUTPUT_RULE, render_title),
    WritingTool("idea", "🧠", "アイデア出し・構成案", "ブログのネタ出しや記事・企画書の構成づくりを手伝います。",
                BASE + "編集者・企画者として、具体的で実行しやすいアイデアや論理的な構成を提案します。" + OUTPUT_RULE, render_idea),
    WritingTool("free", "💬", "フリー入力", "上記に当てはまらない文章作成を自由に依頼できます。",
                BASE + "依頼に対して、そのまま使える質の高い文章を作成します。", render_free),
]

TOOL_MAP = {t.key: t for t in TOOLS}

# ツールを切り替えても入力内容を残すウィジェットのキー接頭辞（新しいツールを足したらここにも追加）
WIDGET_PREFIXES = ("blog_", "mail_", "sum_", "rw_", "tr_", "sns_", "tt_", "idea_", "free_")
# 値を引き継げないウィジェット（ファイルアップロードは Streamlit の仕様で値を設定できない）
NON_PERSISTENT_KEYS = {"sum_file"}

# 入力欄の初期値。値を引き継ぐ仕組みと両立させるため、ウィジェットの index/value/default ではなくここで指定する
WIDGET_DEFAULTS = {
    "blog_tone": TONES[1],
    "blog_len": 2000,
    "blog_extras": ["タイトル案（3つ）", "導入文", "まとめ", "メタディスクリプション（120字程度）"],
    "mail_len": "標準",
    "sum_len": "標準",
    "sns_count": 3,
    "sns_tags": True,
    "sns_emoji": True,
    "tt_count": 10,
    "idea_count": 10,
}
