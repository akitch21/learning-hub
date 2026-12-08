# src/pages/member/notebook_detail.py
from nicegui import ui
from components.layout.member_layout import member_layout
from components.note_files import NOTE_DIR, list_markdown_files, read_note, resolve_note_file
from components.markdown_view import markdown_view
from components.session import require_user_id
from db.learning_materials_repo import list_learning_materials
from db.notebook_repo import (
    create_note,
    delete_note,
    get_notebook,
    list_notes_by_book,
    update_note,
)


class NotebookDetailPage:
    def __init__(self, user_id: int, book_id: int) -> None:
        self.user_id = user_id
        self.book_id = int(book_id)

    def render(self) -> None:
        book = get_notebook(self.user_id, self.book_id)

        with member_layout('学習アプリ - ノート詳細', info_text='ノートブック内のノートを確認・編集できます。') as ctx:
            if ctx is None:
                return
            with ui.row().classes('items-center justify-between w-full flex-wrap gap-2 mb-4'):
                ui.button('一覧へ戻る', icon='arrow_back', on_click=lambda: ui.navigate.to('/notebook')).props('outline')

            if not book:
                with ui.card().classes('w-full p-6 gap-3'):
                    ui.label('ノートブックが見つかりません').classes('text-2xl font-bold')
                    ui.label('指定されたノートブックが存在しないか、削除された可能性があります。').classes('text-gray-600')
                return

            ui.label(book['bookName']).classes('text-3xl font-bold')
            with ui.row().classes('items-center gap-3 text-sm text-gray-600 mb-4'):
                ui.badge(book.get('material', '一般')).props('outline')
                ui.label(f"最終更新日: {book.get('updatedAt', '-')}")

            self._render_notes_workspace(book)

    def _render_notes_workspace(self, book: dict) -> None:
        notes = list_notes_by_book(self.user_id, self.book_id)
        selected_note_id = {'value': notes[0]['id'] if notes else None}

        text_card_state = {
            'visible': False,
            'x': 100,
            'y': 90,
            'width': 520,
            'height': 460,
            'current_title': '学習テキスト',
            'current_content': '',
        }

        editor_card_state = {
            'floating': False,
            'x': 360,
            'y': 100,
            'width': 760,
            'height': 560,
        }

        def reload_notes_from_db(preferred_id: int | None = None) -> None:
            fresh = list_notes_by_book(self.user_id, self.book_id)
            notes[:] = fresh

            if preferred_id is not None and any(n['id'] == preferred_id for n in fresh):
                selected_note_id['value'] = preferred_id
            elif fresh:
                selected_note_id['value'] = fresh[0]['id']
            else:
                selected_note_id['value'] = None

        def get_current_note() -> dict | None:
            return next((n for n in notes if n['id'] == selected_note_id['value']), None)

        def sync_preview(text: str) -> None:
            preview_md.content = text if text.strip() else '*プレビューがここに表示されます*'

        def load_note_into_editor() -> None:
            current = get_current_note()
            if current:
                title_input.value = current['title']
                content_area.value = current['content']
                sync_preview(current['content'])
            else:
                title_input.value = ''
                content_area.value = ''
                sync_preview('')

        def save_current_note() -> None:
            current = get_current_note()
            if not current:
                ui.notify('編集するノートを選択してください', type='warning')
                return

            ok, message, updated = update_note(
                self.user_id,
                note_id=int(current['id']),
                title=title_input.value or '',
                content=content_area.value or '',
            )
            if not ok or not updated:
                ui.notify(message, type='warning')
                return

            reload_notes_from_db(preferred_id=int(current['id']))
            load_note_into_editor()
            refresh_note_list.refresh()
            ui.notify(message, type='positive')

        def add_new_note() -> None:
            default_title = f'新しいノート {len(notes) + 1}'
            ok, message, created = create_note(
                self.user_id,
                book_id=self.book_id,
                title=default_title,
                content='',
            )
            if not ok or not created:
                ui.notify(message, type='warning')
                return

            reload_notes_from_db(preferred_id=int(created['id']))
            load_note_into_editor()
            refresh_note_list.refresh()
            ui.notify(message, type='positive')

        def confirm_delete_note() -> None:
            current = get_current_note()
            delete_note_dialog.close()
            if not current:
                return
            ok, message = delete_note(self.user_id, int(current['id']))
            if not ok:
                ui.notify(message, type='warning')
                return
            reload_notes_from_db()
            load_note_into_editor()
            refresh_note_list.refresh()
            ui.notify(message, type='positive')

        def open_delete_note_dialog() -> None:
            current = get_current_note()
            if not current:
                ui.notify('削除するノートを選択してください', type='warning')
                return
            delete_note_message.text = f"「{current['title']}」を削除しますか？この操作は元に戻せません。"
            delete_note_dialog.open()

        with ui.dialog() as delete_note_dialog, ui.card().classes('p-4 min-w-80 gap-3'):
            ui.label('ノートの削除').classes('text-lg font-bold')
            delete_note_message = ui.label('').classes('text-sm text-gray-700')
            with ui.row().classes('justify-end w-full gap-2'):
                ui.button('キャンセル', on_click=delete_note_dialog.close).props('flat')
                ui.button('削除する', color='negative', on_click=confirm_delete_note)

        def select_note(note_id: int) -> None:
            selected_note_id['value'] = note_id
            load_note_into_editor()
            refresh_note_list.refresh()

        def insert_snippet(prefix: str, suffix: str = '', placeholder: str = 'テキスト') -> None:
            current_text = content_area.value or ''
            updated = f'{current_text}{prefix}{placeholder}{suffix}'
            content_area.value = updated
            sync_preview(updated)

        def apply_view_mode(mode: str) -> None:
            editor_box.set_visibility(mode in ('分割', '編集のみ'))
            preview_box.set_visibility(mode in ('分割', 'プレビュー'))

        def build_md_file_options() -> dict[str, str]:
            return {p.name: p.name for p in list_markdown_files()}

        def init_card_drag(card_tag: str, handle_tag: str, init_x: int, init_y: int) -> None:
            """data属性で指定したカードとハンドルをpointerイベントでドラッグ移動可能にする。"""
            js_code = f'''
            (() => {{
                const card = document.querySelector('[data-drag-card="{card_tag}"]');
                const handle = document.querySelector('[data-drag-handle="{handle_tag}"]');
                if (!card || !handle) return;

                if (!card.dataset.posX) card.dataset.posX = String({init_x});
                if (!card.dataset.posY) card.dataset.posY = String({init_y});

                const applyPos = (x, y) => {{
                    card.dataset.posX = String(x);
                    card.dataset.posY = String(y);
                    card.style.setProperty('transform', `translate3d(${{x}}px, ${{y}}px, 0)`, 'important');
                }};

                applyPos(Number(card.dataset.posX), Number(card.dataset.posY));

                if (handle.dataset.dragReady === '1') return;
                handle.dataset.dragReady = '1';

                let activePointerId = null;
                let startX = 0;
                let startY = 0;
                let origX = 0;
                let origY = 0;

                handle.addEventListener('pointerdown', (e) => {{
                    if (e.target.closest('button')) return;
                    if (card.dataset.floatingActive === '0') return;
                    activePointerId = e.pointerId;
                    startX = e.clientX;
                    startY = e.clientY;
                    origX = Number(card.dataset.posX || {init_x});
                    origY = Number(card.dataset.posY || {init_y});
                    document.body.style.userSelect = 'none';
                    try {{ handle.setPointerCapture(e.pointerId); }} catch (_) {{}}
                    e.preventDefault();
                }});

                handle.addEventListener('pointermove', (e) => {{
                    if (activePointerId !== e.pointerId) return;
                    const dx = e.clientX - startX;
                    const dy = e.clientY - startY;
                    const nextX = Math.max(8, Math.round(origX + dx));
                    const nextY = Math.max(8, Math.round(origY + dy));
                    applyPos(nextX, nextY);
                }});

                const finishDrag = (e) => {{
                    if (activePointerId !== e.pointerId) return;
                    activePointerId = null;
                    document.body.style.userSelect = '';
                    try {{ handle.releasePointerCapture(e.pointerId); }} catch (_) {{}}
                }};

                handle.addEventListener('pointerup', finishDrag);
                handle.addEventListener('pointercancel', finishDrag);
            }})();
            '''
            ui.run_javascript(js_code)

        # --- 学習テキストカード（教材閲覧用） ---
        def apply_text_card_style() -> None:
            text_card.style(
                f"position: fixed !important; left: 0px !important; top: 0px !important; margin: 0 !important; "
                f"width: {text_card_state['width']}px; height: {text_card_state['height']}px; "
                f"min-width: 320px; min-height: 220px; "
                f"resize: both; overflow: auto; z-index: 1400;"
            )

        def open_selected_markdown_card() -> None:
            if not md_file_select.value:
                ui.notify('開くマークダウンファイルを選択してください', type='warning')
                return
            target_path = resolve_note_file(md_file_select.value)
            if target_path is None:
                ui.notify('選択したファイルが見つかりません', type='negative')
                return

            # 先頭のメタデータ（front matter）は表示・追記の対象から外す
            raw_text = read_note(target_path).body

            text_card_state['current_title'] = target_path.name
            text_card_state['current_content'] = raw_text
            text_card_state['visible'] = True

            text_card_title.text = target_path.name
            text_card_md.content = raw_text if raw_text.strip() else '*空のマークダウンファイルです*'
            text_card.set_visibility(True)
            apply_text_card_style()
            ui.run_javascript(
                '(() => { const c = document.querySelector(\'[data-drag-card="text_card"]\'); if (c) c.dataset.floatingActive = "1"; })()'
            )
            init_card_drag('text_card', 'text_handle', text_card_state['x'], text_card_state['y'])

        def close_text_card() -> None:
            text_card_state['visible'] = False
            text_card.set_visibility(False)

        def append_text_card_to_note() -> None:
            current = get_current_note()
            if not current:
                ui.notify('反映先のノートを選択してください', type='warning')
                return
            incoming = (text_card_state['current_content'] or '').strip()
            if not incoming:
                ui.notify('反映するテキストが空です', type='warning')
                return
            existing = content_area.value or ''
            merged = f'{existing}\n\n{incoming}'.strip() if existing.strip() else incoming
            content_area.value = merged
            sync_preview(merged)
            ui.notify(f"「{text_card_state['current_title']}」をノート本文に追記しました", type='positive')

        # --- ノート編集カード（通常表示 / フローティングカード切り替え） ---
        def apply_editor_layout_mode(floating: bool) -> None:
            editor_card_state['floating'] = floating

            if floating:
                editor_card.classes(
                    remove='w-full p-4 gap-3 bg-white border rounded shadow-sm',
                    add='p-3 gap-2 bg-white border border-blue-300 rounded shadow-2xl flex flex-col',
                )
                editor_card.style(
                    f"position: fixed !important; left: 0px !important; top: 0px !important; margin: 0 !important; "
                    f"width: {editor_card_state['width']}px; height: {editor_card_state['height']}px; "
                    f"min-width: 400px; min-height: 300px; "
                    f"resize: both; overflow: auto; z-index: 1450;"
                )
                editor_drag_handle.set_visibility(True)
                editor_resize_hint.set_visibility(True)
                toggle_float_btn.text = '通常表示に戻す'
                toggle_float_btn.props('icon=vertical_split outline dense')
                ui.run_javascript(
                    '(() => { const c = document.querySelector(\'[data-drag-card="editor_card"]\'); if (c) c.dataset.floatingActive = "1"; })()'
                )
                init_card_drag('editor_card', 'editor_handle', editor_card_state['x'], editor_card_state['y'])
            else:
                editor_card.classes(
                    remove='p-3 gap-2 bg-white border border-blue-300 rounded shadow-2xl flex flex-col',
                    add='w-full p-4 gap-3 bg-white border rounded shadow-sm',
                )
                editor_card.style(
                    'position: static !important; left: auto !important; top: auto !important; margin: 0 !important; '
                    'transform: none !important; width: 100%; height: auto; '
                    'min-width: 0; min-height: 0; resize: none; overflow: visible; z-index: auto;'
                )
                editor_drag_handle.set_visibility(False)
                editor_resize_hint.set_visibility(False)
                toggle_float_btn.text = 'カードで編集'
                toggle_float_btn.props('icon=picture_in_picture_alt outline dense')
                ui.run_javascript(
                    '(() => { const c = document.querySelector(\'[data-drag-card="editor_card"]\'); if (c) c.dataset.floatingActive = "0"; })()'
                )

        # --- 学習テキスト（教材）フローティングカード ---
        with ui.card().props('data-drag-card="text_card"').classes(
            'p-3 shadow-2xl border border-blue-300 bg-white flex flex-col gap-2'
        ) as text_card:
            text_card.set_visibility(False)
            apply_text_card_style()

            with ui.row().props('data-drag-handle="text_handle"').classes(
                'items-center justify-between w-full px-2 py-1.5 rounded bg-blue-50 cursor-move select-none shrink-0'
            ) as text_drag_handle:
                with ui.row().classes('items-center gap-2 min-w-0'):
                    ui.icon('drag_indicator', size='sm').classes('text-gray-500')
                    text_card_title = ui.label('学習テキスト').classes('font-bold text-sm truncate')

                with ui.row().classes('items-center gap-1 shrink-0'):
                    ui.button(
                        'ノートに追記',
                        icon='playlist_add',
                        on_click=append_text_card_to_note,
                    ).props('dense flat size=sm')
                    ui.button(
                        icon='close',
                        on_click=close_text_card,
                    ).props('flat round dense size=sm')

            with ui.column().classes('w-full flex-1 min-h-0 overflow-y-auto px-2 py-1'):
                text_card_md = markdown_view().classes('w-full text-sm')

            ui.label('右下をドラッグしてサイズ変更できます').classes('text-[11px] text-gray-400 text-right shrink-0')

        @ui.refreshable
        def refresh_note_list() -> None:
            if not notes:
                ui.label('まだノートがありません。「ノート追加」から作成してください。').classes('text-sm text-gray-500')
                return
            for note in notes:
                is_selected = note['id'] == selected_note_id['value']
                active_cls = 'bg-blue-50 border-blue-400' if is_selected else 'bg-white border-gray-200'
                with ui.card().classes(f'w-full p-3 border cursor-pointer {active_cls}').props('flat bordered') as card:
                    card.on('click', lambda _, nid=note['id']: select_note(nid))
                    ui.label(note['title']).classes('font-bold')
                    ui.label(f"更新: {note['updatedAt']}").classes('text-xs text-gray-500')

        # 分割パネルは z-index:0 で独自の重なり順を作るため、中の「カードで編集」が分割線や左メニューの下に隠れてしまう。
        # このページの分割パネルだけ重なり順の区切りを外し、フローティングカードが最前面に出るようにする。
        ui.add_css('.notes-splitter > .q-splitter__panel { z-index: auto; }')
        with ui.splitter(value=30).classes('w-full min-h-[520px] notes-splitter') as splitter:
            with splitter.before:
                with ui.column().classes('p-4 gap-3 w-full'):
                    with ui.row().classes('items-center justify-between w-full'):
                        ui.label('ノート一覧').classes('text-xl font-bold')
                        ui.button('ノート追加', icon='add', on_click=add_new_note).props('dense')
                    refresh_note_list()

            with splitter.after:
                with ui.column().classes('p-4 gap-3 w-full'):
                    # --- note ディレクトリのマークダウン選択＆カード表示 ---
                    initial_options = build_md_file_options()
                    # ノートブックの教材に対応する学習テキストを最初から選んでおく
                    linked_file = next(
                        (m['noteFile'] for m in list_learning_materials(self.user_id) if m['code'] == book.get('material')),
                        None,
                    )
                    initial_value = linked_file if linked_file in initial_options else next(iter(initial_options), None)

                    with ui.card().classes('w-full p-3 bg-gray-50 border').props('flat bordered'):
                        with ui.row().classes('items-center justify-between w-full flex-wrap gap-2'):
                            with ui.row().classes('items-center gap-2 flex-wrap flex-1'):
                                ui.icon('menu_book').classes('text-blue-600')
                                md_file_select = ui.select(
                                    options=initial_options,
                                    label=f'学習テキスト（{NOTE_DIR.name} フォルダ）',
                                    value=initial_value,
                                ).props('outlined dense').classes('min-w-64 flex-1')

                                def reload_md_list() -> None:
                                    opts = build_md_file_options()
                                    md_file_select.options = opts
                                    if md_file_select.value not in opts:
                                        md_file_select.value = next(iter(opts.keys()), None)
                                    md_file_select.update()
                                    ui.notify(f'note フォルダを更新しました（{len(opts)}件）')

                                ui.button(icon='refresh', on_click=reload_md_list).props('flat round dense').tooltip('ファイル一覧を更新')

                            ui.button(
                                'カードで開く',
                                icon='open_in_new',
                                on_click=open_selected_markdown_card,
                            ).props('dense')

                    # --- ノート編集エリア（通常表示 ⇄ フローティングカード切り替え） ---
                    with ui.column().props('data-drag-card="editor_card"').classes(
                        'w-full p-4 gap-3 bg-white border rounded shadow-sm'
                    ) as editor_card:
                        with ui.row().props('data-drag-handle="editor_handle"').classes(
                            'items-center justify-between w-full px-2 py-1.5 rounded bg-blue-50 cursor-move select-none shrink-0'
                        ) as editor_drag_handle:
                            with ui.row().classes('items-center gap-2'):
                                ui.icon('drag_indicator', size='sm').classes('text-gray-500')
                                ui.label('ノート編集（ドラッグ移動・右下でサイズ変更可）').classes('font-bold text-sm')
                            ui.button(
                                icon='close',
                                on_click=lambda: apply_editor_layout_mode(False),
                            ).props('flat round dense size=sm').tooltip('通常表示に戻す')

                        editor_drag_handle.set_visibility(False)

                        with ui.row().classes('items-center justify-between w-full flex-wrap gap-2 shrink-0'):
                            ui.label('ノート編集').classes('text-xl font-bold')
                            with ui.row().classes('items-center gap-2 flex-wrap'):
                                toggle_float_btn = ui.button(
                                    'カードで編集',
                                    icon='picture_in_picture_alt',
                                    on_click=lambda: apply_editor_layout_mode(not editor_card_state['floating']),
                                ).props('outline dense')
                                ui.button('保存', icon='save', on_click=save_current_note).props('dense')
                                ui.button(icon='delete', on_click=open_delete_note_dialog).props(
                                    'dense flat color=negative'
                                ).tooltip('このノートを削除')

                        title_input = ui.input(label='タイトル').props('dense').classes('w-full shrink-0')

                        with ui.row().classes('items-center justify-between w-full flex-wrap gap-2 shrink-0'):
                            ui.toggle(
                                ['分割', '編集のみ', 'プレビュー'],
                                value='分割',
                                on_change=lambda e: apply_view_mode(e.value or '分割'),
                            ).props('dense')

                            with ui.row().classes('gap-1 flex-wrap'):
                                ui.button('H2', on_click=lambda: insert_snippet('\n## ', '\n', '見出し')).props('dense flat')
                                ui.button('太字', on_click=lambda: insert_snippet('**', '**', '強調')).props('dense flat')
                                ui.button('箇条書き', on_click=lambda: insert_snippet('\n- ', '\n', '項目')).props('dense flat')
                                ui.button('コード', on_click=lambda: insert_snippet('\n```python\n', '\n```\n', 'code')).props('dense flat')

                        with ui.row().classes('w-full gap-3 items-stretch flex-nowrap flex-1 min-h-0'):
                            with ui.column().classes('flex-1 min-w-0') as editor_box:
                                content_area = ui.textarea(
                                    label='本文（Markdown）',
                                    on_change=lambda e: sync_preview(e.value or ''),
                                ).props('rows=14 outlined').classes('w-full font-mono')

                            with ui.column().classes('flex-1 min-w-0 p-3 border rounded bg-gray-50 overflow-y-auto max-h-[380px]') as preview_box:
                                preview_md = markdown_view().classes('w-full')

                        editor_resize_hint = ui.label('右下をドラッグしてサイズ変更できます').classes(
                            'text-[11px] text-gray-400 text-right shrink-0'
                        )
                        editor_resize_hint.set_visibility(False)

                    load_note_into_editor()


@ui.page('/notebook/{book_id}')
def notebook_detail_page(book_id: int) -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    NotebookDetailPage(user_id, book_id).render()