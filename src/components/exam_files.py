# src/components/exam_files.py
"""確認テスト（note/exam フォルダの Markdown）の読み込み。

ファイル形式:
    ---
    material: AWS_SAA-C03          # 対象の教材コード
    title: SAA-C03 確認テスト（ネットワーク）
    shuffle: true                  # 出題順・選択肢をシャッフルするか（省略時 true）
    ---

    ## 問題の見出し
    <!-- id: q-sg-stateful -->      # 問題ID（履歴をつなぐため。省略時は見出しから生成）

    問題文（Markdown）

    - [ ] 不正解の選択肢
    - [x] 正解の選択肢              # [x] が2つ以上なら複数選択問題
    （番号付きリスト「1. 2. 3.」＋「解答：2」の書き方にも対応）

    参照: [見出し](../AWS_SAA-C03.md#見出しのアンカー)   # 教材のセクションとの紐づけ（複数可）

    <details>
    <summary>解説</summary>

    解説（Markdown）

    </details>
"""
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from components.markdown_view import MARKDOWN_EXTRAS, add_heading_ids, github_slug, prepare_markdown
from components.note_files import MARKDOWN_SUFFIXES, NOTE_DIR, read_note, resolve_note_file
from nicegui.elements.markdown import prepare_content

EXAM_DIR = NOTE_DIR / 'exam'

_FENCE_RE = re.compile(r'^\s*(```|~~~)')
_QUESTION_RE = re.compile(r'^##[ \t]+(.+?)[ \t#]*$')
_ID_RE = re.compile(r'<!--\s*id\s*:\s*([^\s>]+)\s*-->')
_CHOICE_RE = re.compile(r'^[ ]{0,3}[-*+][ \t]+\[([ xX])\][ \t]+(.+?)\s*$')
_REF_LINE_RE = re.compile(r'^\s*(?:>\s*)?参照\s*[:：]')
_NUMBERED_RE = re.compile(r'^[ ]{0,3}(\d+)[.)][ \t]+(.+?)\s*$')
_ANSWER_RE = re.compile(r'解答\s*[:：]\s*([0-9０-９][0-9０-９,，、\s]*)')
_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)\s]+)\)')
_SUMMARY_RE = re.compile(r'<summary>.*?</summary>', re.DOTALL | re.IGNORECASE)
_HEADING_HTML_RE = re.compile(r'<h([1-6])[^>]* id="([^"]+)"[^>]*>(.*?)</h\1>', re.DOTALL)
_TAG_RE = re.compile(r'<[^>]+>')


@dataclass
class Reference:
    label: str
    note_file: str   # 参照先のファイル名（例: AWS_SAA-C03.md）
    anchor: str      # 見出しのアンカー（例: vpc内のファイアウォール）


@dataclass
class Question:
    key: str                     # ファイルをまたいで一意なキー（"ファイル名#問題ID"）
    qid: str
    title: str
    prompt: str
    choices: list[str]
    correct: list[int]           # 正解の選択肢の番号（0始まり）
    explanation: str = ''
    references: list[Reference] = field(default_factory=list)

    @property
    def multiple(self) -> bool:
        return len(self.correct) > 1


@dataclass
class Exam:
    file: str
    material: str
    title: str
    shuffle: bool
    questions: list[Question]
    warnings: list[str] = field(default_factory=list)


def _extract_refs(line: str, refs: list[Reference]) -> None:
    for label, target in _LINK_RE.findall(line):
        path_part, _, anchor = target.partition('#')
        refs.append(Reference(label=label, note_file=Path(unquote(path_part)).name, anchor=unquote(anchor)))


def _parse_question(file: str, title: str, lines: list[str], warnings: list[str]) -> Question | None:
    """1問分を解析する。

    選択肢: チェックボックス（- [ ] / - [x]、[x] が正解）。無ければ番号付きリスト（1. 2. …）と「解答：2」（複数は「解答：1, 3」）。
    参照:   「参照: [見出し](ファイル.md#アンカー)」の行（<details> や注記の中でも可）。
    解説:   <details> の中身。
    """
    qid = ''
    prompt: list[str] = []
    after: list[str] = []
    checkbox_choices: list[str] = []
    checkbox_correct: list[int] = []
    numbered: list[str] = []
    answer_numbers: list[int] = []
    refs: list[Reference] = []
    explanation: list[str] = []
    in_details = in_fence = False

    def take_answer(line: str) -> bool:
        match = _ANSWER_RE.search(line)
        if not match:
            return False
        digits = match.group(1).translate(str.maketrans('０１２３４５６７８９', '0123456789'))
        answer_numbers.extend(int(n) for n in re.findall(r'\d+', digits))
        return True

    for line in lines:
        if not in_fence and re.search(r'<details', line, re.IGNORECASE):
            in_details = True
            line = re.sub(r'<details[^>]*>', '', line, flags=re.IGNORECASE)
        if in_details:
            closing = re.search(r'</details>', line, re.IGNORECASE)
            line = re.sub(r'</details>', '', line, flags=re.IGNORECASE)
            if _REF_LINE_RE.match(line):
                _extract_refs(line, refs)
            elif not take_answer(line):
                explanation.append(line)
            if closing:
                in_details = False
            continue
        if _FENCE_RE.match(line):
            in_fence = not in_fence
        if not in_fence:
            id_match = _ID_RE.search(line)
            if id_match:
                qid = id_match.group(1)
                continue
            choice = _CHOICE_RE.match(line)
            if choice:
                if choice.group(1).lower() == 'x':
                    checkbox_correct.append(len(checkbox_choices))
                checkbox_choices.append(choice.group(2))
                continue
            numbered_match = _NUMBERED_RE.match(line)
            if numbered_match and not checkbox_choices:
                numbered.append(numbered_match.group(2))
                continue
            if _REF_LINE_RE.match(line):
                _extract_refs(line, refs)
                continue
            if take_answer(line):
                continue
        (after if (checkbox_choices or numbered) else prompt).append(line)

    if checkbox_choices:
        choices, correct = checkbox_choices, checkbox_correct
    else:
        choices = numbered
        correct = sorted({n - 1 for n in answer_numbers if 1 <= n <= len(numbered)})
        if numbered and answer_numbers and len(correct) != len(set(answer_numbers)):
            warnings.append(f'{file}「{title}」: 解答の番号が選択肢の範囲外です')

    if not qid:
        qid = github_slug(title)
        warnings.append(f'{file}「{title}」: 問題ID（<!-- id: ... -->）がないため見出しから作りました。見出しを変えると解答履歴が引き継がれません')
    if len(choices) < 2:
        warnings.append(f'{file}「{title}」: 選択肢（- [ ] / - [x]、または 1. 2. …）が2つ以上ないため、出題しません')
        return None
    if not correct:
        warnings.append(f'{file}「{title}」: 正解（- [x]、または「解答：番号」）がないため、出題しません')
        return None

    explanation_text = _SUMMARY_RE.sub('', '\n'.join(explanation))
    # 解答行や参照行を取り除いた結果、空になった注記の行（「>」だけ）を消す
    explanation_text = re.sub(r'(?m)^\s*>\s*$\n?', '', explanation_text).strip()
    explanation_text = re.sub(r'^\*\*\s*\*\*$', '', explanation_text, flags=re.M).strip()
    extra = '\n'.join(after).strip()
    return Question(
        key=f'{file}#{qid}',
        qid=qid,
        title=title,
        prompt='\n'.join(prompt).strip(),
        choices=choices,
        correct=correct,
        explanation='\n\n'.join(t for t in (extra, explanation_text) if t),
        references=refs,
    )


def parse_exam(path: Path) -> Exam:
    doc = read_note(path)
    warnings: list[str] = []
    meta = doc.metadata
    material = str(meta.get('material') or '').strip()
    title = str(meta.get('title') or '').strip() or path.stem
    if not doc.front_matter_valid:
        warnings.append(f'{path.name}: メタデータ（front matter）の書式が不正です')
    if not material:
        warnings.append(f'{path.name}: メタデータに material（対象の教材コード）がありません')

    questions: list[Question] = []
    current_title: str | None = None
    current_lines: list[str] = []
    in_fence = False

    def flush() -> None:
        if current_title is not None:
            question = _parse_question(path.name, current_title, current_lines, warnings)
            if question:
                questions.append(question)

    for line in doc.body.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
        heading = None if in_fence else _QUESTION_RE.match(line)
        if heading:
            flush()
            current_title, current_lines = heading.group(1).strip(), []
        elif current_title is not None:
            current_lines.append(line)
    flush()

    seen: set[str] = set()
    for q in questions:
        if q.qid in seen:
            warnings.append(f'{path.name}: 問題ID「{q.qid}」が重複しています（解答履歴が混ざります）')
        seen.add(q.qid)
    if not questions:
        warnings.append(f'{path.name}: 出題できる問題がありません')

    shuffle = meta.get('shuffle')
    return Exam(
        file=path.name,
        material=material,
        title=title,
        shuffle=True if shuffle is None else bool(shuffle),
        questions=questions,
        warnings=warnings,
    )


# --- 読み込み（変更があったファイルだけ読み直す） -----------------------------------------
_exam_cache: dict[str, tuple[tuple[int, int], Exam]] = {}
_section_cache: dict[str, tuple[tuple[int, int], list[dict]]] = {}


def _signature(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def list_exam_files() -> list[Path]:
    if not EXAM_DIR.is_dir():
        return []
    return sorted(
        (p for p in EXAM_DIR.iterdir() if p.is_file() and p.suffix.lower() in MARKDOWN_SUFFIXES),
        key=lambda p: p.name.lower(),
    )


def load_exam(path: Path) -> Exam:
    sig = _signature(path)
    cached = _exam_cache.get(path.name)
    if cached and cached[0] == sig:
        return cached[1]
    exam = parse_exam(path)
    _exam_cache[path.name] = (sig, exam)
    return exam


def resolve_exam_file(name: str | None) -> Path | None:
    """ファイル名が note/exam 直下の Markdown を指す場合だけ Path を返す。"""
    if not name:
        return None
    target = (EXAM_DIR / Path(str(name)).name).resolve()
    if target.parent != EXAM_DIR.resolve() or target.suffix.lower() not in MARKDOWN_SUFFIXES or not target.is_file():
        return None
    return target


def material_sections(note_file: str) -> list[dict]:
    """教材テキストの見出し一覧 [{level, title, anchor}]。アンカーはアプリの目次リンクと同じ規則で作る。"""
    path = resolve_note_file(note_file)
    if path is None:
        return []
    sig = _signature(path)
    cached = _section_cache.get(path.name)
    if cached and cached[0] == sig:
        return cached[1]
    rendered = add_heading_ids(prepare_content(prepare_markdown(read_note(path).body), ' '.join(MARKDOWN_EXTRAS)))
    sections = [
        {'level': int(level), 'anchor': html.unescape(anchor), 'title': html.unescape(_TAG_RE.sub('', inner)).strip()}
        for level, anchor, inner in _HEADING_HTML_RE.findall(rendered)
    ]
    _section_cache[path.name] = (sig, sections)
    return sections


def exams_for_material(code: str, note_file: str) -> tuple[list[Exam], list[str]]:
    """教材のテスト一覧と、警告（書式の問題・参照リンク切れ）を返す。"""
    exams: list[Exam] = []
    warnings: list[str] = []
    anchors_by_file: dict[str, set[str]] = {}
    for path in list_exam_files():
        try:
            exam = load_exam(path)
        except OSError as exc:
            warnings.append(f'{path.name} を読み込めませんでした: {exc}')
            continue
        if exam.material.upper() != code.upper():
            continue
        exams.append(exam)
        warnings.extend(exam.warnings)
        for q in exam.questions:
            for ref in q.references:
                if ref.note_file not in anchors_by_file:
                    anchors_by_file[ref.note_file] = {s['anchor'] for s in material_sections(ref.note_file)}
                anchors = anchors_by_file[ref.note_file]
                if not anchors and resolve_note_file(ref.note_file) is None:
                    warnings.append(f'{exam.file}「{q.title}」: 参照先のファイル {ref.note_file} が見つかりません')
                elif ref.anchor and ref.anchor not in anchors:
                    warnings.append(f'{exam.file}「{q.title}」: 参照先の見出し「#{ref.anchor}」が {ref.note_file} にありません')
    return exams, warnings


def unmatched_exam_warnings(material_codes: set[str]) -> list[str]:
    """どの教材にも対応しないテストファイルの警告。"""
    codes = {c.upper() for c in material_codes}
    result = []
    for path in list_exam_files():
        try:
            exam = load_exam(path)
        except OSError:
            continue
        if exam.material and exam.material.upper() not in codes:
            result.append(f'{path.name}: material「{exam.material}」に対応する教材がありません')
    return result


def section_question_keys(exams: list[Exam], note_file: str) -> dict[str, list[str]]:
    """教材の見出しアンカー → その見出しを参照している問題キー。"""
    result: dict[str, list[str]] = {}
    for exam in exams:
        for q in exam.questions:
            for ref in q.references:
                if ref.note_file == note_file and ref.anchor:
                    result.setdefault(ref.anchor, [])
                    if q.key not in result[ref.anchor]:
                        result[ref.anchor].append(q.key)
    return result


def sections_with_descendants(sections: list[dict]) -> dict[str, list[str]]:
    """見出しアンカー → 自分と配下の見出しアンカー（章ごとの集計用）。"""
    result: dict[str, list[str]] = {}
    for i, sec in enumerate(sections):
        anchors = [sec['anchor']]
        for child in sections[i + 1:]:
            if child['level'] <= sec['level']:
                break
            anchors.append(child['anchor'])
        result[sec['anchor']] = anchors
    return result
