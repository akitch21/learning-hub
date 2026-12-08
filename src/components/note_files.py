# src/components/note_files.py
"""note フォルダの学習テキスト（Markdown）と、その先頭のメタデータ（YAML front matter）を扱う。

front matter の例:
    ---
    code: AWS-SAA-C03
    title: AWS Certified Solutions Architect – Associate（SAA-C03）学習ノート
    category: 資格
    ---
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import yaml

# 学習テキストを置くフォルダ。環境変数 STUDY_APP_NOTE_DIR で変更でき、未指定ならプロジェクト直下の note
NOTE_DIR = Path(os.environ.get('STUDY_APP_NOTE_DIR') or Path(__file__).resolve().parents[2] / 'note').resolve()
MARKDOWN_SUFFIXES = ('.md', '.markdown')
METADATA_KEYS = ('code', 'title', 'category')
DEFAULT_CATEGORY = '一般'

_FRONT_MATTER_RE = re.compile(r'\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)', re.DOTALL)
_HEADING_RE = re.compile(r'^#[ \t]+(.+?)[ \t#]*$', re.MULTILINE)
_BOM = '﻿'


@dataclass
class NoteDocument:
    path: Path
    metadata: dict[str, Any] = field(default_factory=dict)
    has_front_matter: bool = False
    front_matter_valid: bool = True
    body: str = ''
    encoding: str = 'utf-8'
    newline: str = '\n'
    bom: bool = False


def list_markdown_files() -> list[Path]:
    if not NOTE_DIR.is_dir():
        return []
    files = [p for p in NOTE_DIR.iterdir() if p.is_file() and p.suffix.lower() in MARKDOWN_SUFFIXES]
    return sorted(files, key=lambda p: p.name.lower())


def resolve_note_file(name_or_path: str | None) -> Path | None:
    """ファイル名（またはパス）が note フォルダ直下の Markdown を指す場合だけ Path を返す。"""
    if not name_or_path:
        return None
    try:
        target = (NOTE_DIR / Path(str(name_or_path)).name).resolve()
    except (OSError, ValueError):
        return None
    if target.parent != NOTE_DIR or target.suffix.lower() not in MARKDOWN_SUFFIXES or not target.is_file():
        return None
    return target


def _read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    for encoding in ('utf-8', 'cp932'):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace'), 'utf-8'


def read_note(path: Path) -> NoteDocument:
    text, encoding = _read_text(path)
    bom = text.startswith(_BOM)
    if bom:
        text = text[1:]
    newline = '\r\n' if '\r\n' in text[:4096] else '\n'
    doc = NoteDocument(path=path, encoding=encoding, newline=newline, bom=bom, body=text)

    match = _FRONT_MATTER_RE.match(text)
    if match:
        doc.has_front_matter = True
        doc.body = text[match.end():].lstrip('\r\n')
        try:
            loaded = yaml.safe_load(match.group(1)) or {}
            if isinstance(loaded, dict):
                doc.metadata = {str(k): v for k, v in loaded.items()}
            else:
                doc.front_matter_valid = False
        except yaml.YAMLError:
            doc.front_matter_valid = False
    return doc


def _guess_metadata(doc: NoteDocument) -> dict[str, str]:
    """front matter が無い（または項目が欠けている）ときの推定値。"""
    heading = _HEADING_RE.search(doc.body)
    return {
        'code': re.sub(r'\s+', '-', doc.path.stem.strip()).upper(),
        'title': heading.group(1).strip() if heading else doc.path.stem,
        'category': DEFAULT_CATEGORY,
    }


def material_fields_from_note(path: Path) -> dict[str, str]:
    """教材フォーム用の値（code/title/category）。front matter の値を優先し、無い項目は推定する。"""
    doc = read_note(path)
    guessed = _guess_metadata(doc)
    result: dict[str, str] = {}
    for key in METADATA_KEYS:
        value = doc.metadata.get(key)
        result[key] = str(value).strip() if value not in (None, '') else guessed[key]
    return result


def strip_front_matter(text: str) -> str:
    """表示用に front matter を取り除いた本文を返す。"""
    if text.startswith(_BOM):
        text = text[1:]
    match = _FRONT_MATTER_RE.match(text)
    return text[match.end():].lstrip('\r\n') if match else text


def ensure_note_metadata(path: Path, values: dict[str, Any]) -> tuple[bool, str]:
    """front matter に足りない項目（code/title/category）だけを追記する。既存の値・本文は変更しない。

    戻り値: (成功したか, メッセージ)。書き込み不要なら (True, '')。
    """
    doc = read_note(path)
    if doc.has_front_matter and not doc.front_matter_valid:
        return False, f'{path.name} のメタデータ（front matter）の書式が不正なため、追記しませんでした'

    missing = {
        key: values[key]
        for key in METADATA_KEYS
        if values.get(key) not in (None, '') and doc.metadata.get(key) in (None, '')
    }
    if not missing:
        return True, ''

    nl = doc.newline
    added_lines = yaml.safe_dump(missing, allow_unicode=True, sort_keys=False, width=1000).rstrip('\n').split('\n')

    text, _ = _read_text(path)
    if text.startswith(_BOM):
        text = text[1:]
    if doc.has_front_matter:
        match = _FRONT_MATTER_RE.match(text)
        assert match is not None
        inner = match.group(1)
        # 値が空のキー（例: "title:"）は置き換え、それ以外は末尾に追記する
        inner_lines = [
            line for line in inner.splitlines()
            if not any(re.match(rf'^{re.escape(k)}\s*:\s*(?:""|\'\'|null|~)?\s*$', line) for k in missing)
        ]
        new_block = nl.join(['---', *inner_lines, *added_lines, '---']) + nl
        new_text = new_block + text[match.end():]
    else:
        new_text = nl.join(['---', *added_lines, '---']) + nl + nl + text

    if doc.bom:
        new_text = _BOM + new_text
    tmp_path = path.with_name(path.name + '.tmp')
    try:
        with open(tmp_path, 'w', encoding=doc.encoding, newline='') as fp:
            fp.write(new_text)
        os.replace(tmp_path, path)
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        return False, f'{path.name} へのメタデータ追記に失敗しました: {exc}'
    return True, f"{path.name} にメタデータ（{', '.join(missing)}）を追記しました"


# --- 教材としての読み込み -------------------------------------------------------------
# ファイルごとに (更新時刻, サイズ) をキーにキャッシュし、変更があったファイルだけ読み直す
_scan_cache: dict[str, tuple[tuple[int, int], dict[str, str], list[str]]] = {}


def _signature(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def scan_note_materials() -> tuple[list[dict[str, str]], list[str]]:
    """note フォルダの Markdown を教材として読み込む。

    戻り値: (教材の一覧 [{note_file, code, title, category}], 警告メッセージの一覧)
    メタデータ（code/title/category）が足りないファイルには、推定値を追記する。
    """
    entries: list[dict[str, str]] = []
    warnings: list[str] = []
    seen_codes: dict[str, str] = {}

    for path in list_markdown_files():
        try:
            sig = _signature(path)
            cached = _scan_cache.get(path.name)
            if cached and cached[0] == sig:
                entry, file_warnings = cached[1], cached[2]
            else:
                fields = material_fields_from_note(path)
                ok, msg = ensure_note_metadata(path, fields)
                file_warnings = [] if ok else [msg]
                entry = {'note_file': path.name, **fields}
                _scan_cache[path.name] = (_signature(path), entry, file_warnings)
        except OSError as exc:
            warnings.append(f'{path.name} を読み込めませんでした: {exc}')
            continue

        warnings.extend(file_warnings)
        code_key = entry['code'].strip().upper()
        if code_key in seen_codes:
            warnings.append(
                f"{path.name} の教材コード「{entry['code']}」は {seen_codes[code_key]} と重複しているため、"
                'このファイルは教材として読み込みませんでした（メタデータの code を変更してください）'
            )
            continue
        seen_codes[code_key] = path.name
        entries.append(entry)
    return entries, warnings
