# src/components/note_text_dialog.py
"""教材テキストを全画面で開くダイアログ。見出しのアンカーを渡すと、そのセクションまでスクロールして開く。"""
import json
from nicegui import ui
from components.markdown_view import markdown_view
from components.note_files import read_note, resolve_note_file


class NoteTextDialog:
    def __init__(self) -> None:
        self._loaded: tuple[str, int] | None = None
        with ui.dialog().props('maximized') as self.dialog, ui.card().classes('w-full h-full p-0 gap-0'):
            with ui.row().classes('items-center justify-between w-full px-4 py-2 border-b no-wrap'):
                self.title = ui.label('').classes('text-lg font-bold truncate')
                ui.button(icon='close', on_click=self.dialog.close).props('flat round')
            with ui.scroll_area().classes('w-full flex-1') as self.scroll:
                self.markdown = markdown_view().classes('w-full px-4 pb-8')

    def open(self, note_file: str, anchor: str | None = None) -> None:
        path = resolve_note_file(note_file)
        if path is None:
            ui.notify(f'学習テキスト {note_file} が見つかりません', type='warning')
            return
        signature = (path.name, path.stat().st_mtime_ns)
        if self._loaded != signature:
            body = read_note(path).body
            self.markdown.content = body if body.strip() else '*空のマークダウンファイルです*'
            self._loaded = signature
        self.title.text = path.name
        self.dialog.open()
        if anchor:
            self._scroll_to(anchor)
        else:
            self.scroll.scroll_to(percent=0)

    def _scroll_to(self, anchor: str) -> None:
        # 描画が終わるまで少し待ってから、見出しの位置へスクロールする
        ui.run_javascript(f'''
            (() => {{
                const rootId = {json.dumps(self.markdown.html_id)};
                const anchor = {json.dumps(anchor)};
                let tries = 0;
                const tick = () => {{
                    const root = document.getElementById(rootId);
                    const target = root && root.querySelector(`[id="${{CSS.escape(anchor)}}"]`);
                    if (target) {{
                        target.scrollIntoView({{ block: 'start' }});
                        target.animate([{{ backgroundColor: '#fff3bf' }}, {{ backgroundColor: 'transparent' }}], {{ duration: 1600 }});
                    }} else if (tries++ < 40) {{
                        setTimeout(tick, 100);
                    }}
                }};
                setTimeout(tick, 50);
            }})();
        ''')
