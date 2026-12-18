# src/components/markdown_view.py
"""アプリ内の Markdown 表示を共通化する（表・コードブロック・Mermaid 図に対応）。"""
import html
import json
import re
import unicodedata
from nicegui import ui
from nicegui.elements.markdown import prepare_content

# ```mermaid のコードブロックを図として描画する（Mermaid 本体は NiceGUI に同梱されているためネット接続は不要）
# alerts: GitHub 形式の注記（> [!NOTE] / [!TIP] / [!IMPORTANT] / [!WARNING] / [!CAUTION]）
MARKDOWN_EXTRAS = ['fenced-code-blocks', 'tables', 'mermaid', 'alerts']

# 図を表示幅に合わせて縮小せず、本来の大きさで描く（はみ出す分は横スクロール）。表示時だけ付け、ファイルは変更しない
_DIAGRAM_TYPES = ('flowchart', 'sequence', 'class', 'state', 'er', 'gantt', 'journey', 'pie', 'mindmap', 'timeline')
_INIT_DIRECTIVE = '%%{init: ' + json.dumps({t: {'useMaxWidth': False} for t in _DIAGRAM_TYPES}) + '}%%'
_MERMAID_BLOCK_RE = re.compile(r'^([ \t]*)```mermaid[ \t]*\r?\n', re.MULTILINE)

_ALERT_KINDS = {
    # 種類: (色, Material Icons のアイコン名)  色は GitHub の表示に合わせている
    'note': ('#0969da', 'info'),
    'tip': ('#1a7f37', 'lightbulb'),
    'important': ('#8250df', 'feedback'),
    'warning': ('#9a6700', 'warning'),
    'caution': ('#cf222e', 'report'),
}
_ALERT_STYLE = '\n'.join(
    f'    .nicegui-markdown .alert.{kind} {{ border-left-color: {color}; }}\n'
    f'    .nicegui-markdown .alert.{kind} > em:first-child {{ color: {color}; }}\n'
    f"    .nicegui-markdown .alert.{kind} > em:first-child::before {{ content: '{icon}'; }}"
    for kind, (color, icon) in _ALERT_KINDS.items()
)

_STYLE = '''
<style>
    .nicegui-markdown .mermaid-pre { overflow-x: auto; background: transparent; }
    .nicegui-markdown :is(h1, h2, h3, h4, h5, h6) { scroll-margin-top: 0.5rem; }
    .nicegui-markdown .alert { margin: 1em 0; padding: 0.5em 1em; border-left: 0.25em solid #d0d7de; }
    .nicegui-markdown .alert > em:first-child {
        display: flex; align-items: center; gap: 0.4em; font-style: normal; font-weight: 600; margin-bottom: 0.25em;
    }
    .nicegui-markdown .alert > em:first-child::before { font-family: 'Material Icons'; font-size: 1.15em; }
    .nicegui-markdown .alert > :last-child { margin-bottom: 0; }
''' + _ALERT_STYLE + '''
</style>
'''
_style_registered = False


def _add_mermaid_directive(content: str) -> str:
    def repl(match: re.Match) -> str:
        rest = content[match.end():match.end() + 200].lstrip()
        if rest.startswith('%%{') or rest.startswith('---'):  # 図側で設定済みなら尊重する
            return match.group(0)
        return f'{match.group(0)}{match.group(1)}{_INIT_DIRECTIVE}\n'
    return _MERMAID_BLOCK_RE.sub(repl, content)


_ALERT_START_RE = re.compile(r'^[ \t]*>[ \t]*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*$', re.IGNORECASE)
_FENCE_RE = re.compile(r'^[ \t]*(```|~~~)')


def _separate_alerts(content: str) -> str:
    """箇条書きの直後に空行なしで書かれた注記（> [!NOTE] など）も、GitHub と同じく注記として表示されるよう空行を補う。"""
    lines = content.split('\n')
    result: list[str] = []
    in_fence = False
    for line in lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence and _ALERT_START_RE.match(line.rstrip('\r')) and result:
            prev = result[-1].strip()
            if prev and not prev.startswith('>'):
                result.append('')
        result.append(line)
    return '\n'.join(result)


def prepare_markdown(content: str) -> str:
    """表示前の整形（ファイルの内容は変更しない）。"""
    return _add_mermaid_directive(_separate_alerts(content))


_HEADING_RE = re.compile(r'<h([1-6])([^>]*)>(.*?)</h\1>', re.DOTALL)
_TAG_RE = re.compile(r'<[^>]+>')


def github_slug(text: str) -> str:
    """GitHub と同じ規則で見出しのアンカー名を作る（小文字化し、文字・数字・-・_ 以外を除き、空白を - に）。"""
    kept = (ch for ch in text.strip().lower() if ch in '-_ ' or unicodedata.category(ch)[0] in 'LNM')
    return ''.join(kept).replace(' ', '-')


def add_heading_ids(rendered_html: str) -> str:
    """見出しに id を付け、目次リンク（[...](#見出し)）で移動できるようにする。重複する見出しは -1, -2 … を付ける。"""
    seen: dict[str, int] = {}

    def repl(match: re.Match) -> str:
        level, attrs, inner = match.groups()
        if ' id=' in attrs:
            return match.group(0)
        base = github_slug(html.unescape(_TAG_RE.sub('', inner)))
        count = seen.get(base, 0)
        seen[base] = count + 1
        slug = base if count == 0 else f'{base}-{count}'
        return f'<h{level}{attrs} id="{html.escape(slug, quote=True)}">{inner}</h{level}>'

    return _HEADING_RE.sub(repl, rendered_html)


# 目次などのページ内リンク（href="#..."）を押したとき、同じ Markdown 表示の中の見出しへスクロールする
_ANCHOR_SCRIPT = '''
<script>
document.addEventListener('click', (event) => {
    const link = event.target.closest('.nicegui-markdown a[href^="#"]');
    if (!link) return;
    const id = decodeURIComponent(link.getAttribute('href').slice(1));
    const root = link.closest('.nicegui-markdown');
    const target = id && root.querySelector(`[id="${CSS.escape(id)}"]`);
    if (!target) return;
    event.preventDefault();
    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
});
</script>
'''


def render_markdown(content: str, extras: list[str] | None = None) -> str:
    """教材表示と見出し抽出で同じ Markdown 拡張を使う。"""
    # NiceGUI 4.2.0 の prepare_content は、キャッシュ可能な (拡張名, 設定) の
    # frozenset を受け取る。文字列を渡すと markdown2 が拡張名を1文字ずつ解釈する。
    frozen_extras = frozenset((extra, None) for extra in (MARKDOWN_EXTRAS if extras is None else extras))
    return add_heading_ids(prepare_content(prepare_markdown(content), frozen_extras))


class MarkdownView(ui.markdown):
    """Mermaid 図・GitHub 形式の注記・目次リンクに対応した Markdown 表示。"""

    def _handle_content_change(self, content: str) -> None:
        rendered = render_markdown(content, list(self.extras))
        if callable(self._sanitize):
            rendered = self._sanitize(rendered)
        if self._props.get('innerHTML') != rendered:
            self._props['innerHTML'] = rendered


def markdown_view(content: str = '') -> ui.markdown:
    """Mermaid 対応の Markdown 表示要素を作る。"""
    global _style_registered
    if not _style_registered:
        ui.add_head_html(_STYLE + _ANCHOR_SCRIPT, shared=True)  # 全ページ共通として1回だけ登録
        _style_registered = True
    return MarkdownView(content, extras=MARKDOWN_EXTRAS)
