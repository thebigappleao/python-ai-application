"""AIライティングツールの機械的なセキュリティチェック（標準ライブラリのみ）。

使い方: python -X utf8 scan.py <プロジェクトのフォルダ>
結果は「手がかり」。該当箇所は必ず人（Claude）が開いて判断すること。
"""

import re
import sys
import tomllib
from pathlib import Path

SKIP_DIRS = {".venv", "venv", "__pycache__", ".git", ".claude", ".agents", "node_modules"}
KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{30,}")
RISKY_PATTERNS = {
    r"unsafe_allow_html\s*=\s*True": "HTMLをそのまま表示している（AIの出力やアップロード内容に仕込まれたHTMLが動く恐れ）",
    r"\bst\.html\(": "st.html でHTMLを表示している",
    r"components\.v1|components\.html\(": "Streamlit components でHTMLを埋め込んでいる",
    r"\beval\(|\bexec\(": "文字列をプログラムとして実行している",
    r"\bsubprocess\.|\bos\.system\(|\bos\.popen\(": "外部コマンドを実行している",
    r"\bpickle\.load|\bmarshal\.load": "pickle などで外部データを読み込んでいる",
    r"\bprint\([^)]*api_key|logging\.[a-z]+\([^)]*api_key": "APIキーを表示・ログ出力している可能性",
}
NEED_IGNORE = [".env", "history.json", ".streamlit/secrets.toml"]

findings: list[tuple[str, str, str]] = []  # (区分, 対象, 内容)


def add(level: str, target: str, msg: str) -> None:
    findings.append((level, target, msg))


def iter_files(root: Path):
    for p in root.rglob("*"):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            yield p


def main(root: Path) -> None:
    # 1. .gitignore
    gi = root / ".gitignore"
    ignored = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    ignored = {line.strip().lstrip("/") for line in ignored if line.strip() and not line.startswith("#")}
    for name in NEED_IGNORE:
        if name not in ignored:
            add("要確認", ".gitignore", f"{name} が含まれていない")
        else:
            add("OK", ".gitignore", f"{name} は除外済み")

    # 2. APIキーの直書き（.env 本体は除く）
    for p in iter_files(root):
        if p.name == ".env" or p.suffix in {".pyc", ".png", ".jpg", ".pdf"}:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = p.relative_to(root).as_posix()
        if KEY_PATTERN.search(text):
            where = "（history.json に保存されている）" if p.name == "history.json" else ""
            add("要確認", rel, f"APIキーらしき文字列がある{where}")
        if p.suffix == ".py":
            for pat, msg in RISKY_PATTERNS.items():
                for m in re.finditer(pat, text):
                    line = text.count("\n", 0, m.start()) + 1
                    add("要確認", f"{rel}:{line}", msg)

    # 3. .env.example が空欄か
    ex = root / ".env.example"
    if ex.exists():
        for line in ex.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#") and line.split("=", 1)[1].strip():
                add("要確認", ".env.example", f"値が入っている行がある: {line.split('=', 1)[0]}=…")

    # 4. Streamlit の公開範囲・アップロード上限
    cfg = root / ".streamlit" / "config.toml"
    server = {}
    if cfg.exists():
        try:
            server = tomllib.loads(cfg.read_text(encoding="utf-8")).get("server", {})
        except tomllib.TOMLDecodeError as e:
            add("要確認", ".streamlit/config.toml", f"読み込めない: {e}")
    address = server.get("address")
    if address in ("localhost", "127.0.0.1", "::1"):
        add("OK", ".streamlit/config.toml", f"server.address = {address}（このPCからのみ）")
    else:
        add("要確認", ".streamlit/config.toml",
            f"server.address が {address or '未指定'}（このままだと同じネットワークの他のPCからも開ける）")
    add("情報", ".streamlit/config.toml", f"server.maxUploadSize = {server.get('maxUploadSize', '未指定（既定200MB）')}")

    # 5. requirements.txt のバージョン指定
    req = root / "requirements.txt"
    if req.exists():
        for line in req.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line and "==" not in line and "<" not in line:
                add("情報", "requirements.txt", f"上限なしの指定: {line}（更新で予期せず変わりうる）")

    # 6. history.json の状態
    hist = root / "history.json"
    if hist.exists():
        add("情報", "history.json", f"存在する（{hist.stat().st_size:,} バイト、入力と結果が平文で保存）")

    for level in ("要確認", "情報", "OK"):
        items = [f for f in findings if f[0] == level]
        if items:
            print(f"## {level}（{len(items)}件）")
            for _, target, msg in items:
                print(f"- {target}: {msg}")
            print()


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
