# src/pages/member/learning_material_detail.py
from nicegui import ui
from components.layout.member_layout import member_layout
from components.note_files import read_note, resolve_note_file
from components.exam_files import exams_for_material, material_sections, section_question_keys, sections_with_descendants
from components.note_text_dialog import NoteTextDialog
from components.session import apply_table_density, require_user_id
from db.exam_repo import exam_stats, latest_results
from db.learning_materials_repo import (
    MATERIAL_STATUSES,
    get_learning_material_by_id,
    update_material_progress,
)
from db.notebook_repo import list_notebooks_with_stats
from db.study_log_repo import list_study_logs
from db.todo_repo import list_todo_items
from pages.member.exam import exam_url


def _format_minutes(total_minutes: int) -> str:
    hours, minutes = divmod(max(0, int(total_minutes or 0)), 60)
    return f'{hours}時間{minutes}分' if hours else f'{minutes}分'


class LearningMaterialDetailPage:
    def __init__(self, user_id: int, material_id: int) -> None:
        self.user_id = user_id
        self.material_id = int(material_id)
        self.settings: dict = {}

    def render(self) -> None:
        material = get_learning_material_by_id(self.user_id, self.material_id)

        with member_layout('学習アプリ - 教材詳細', info_text='選択した教材の進捗や関連データを確認できます。') as ctx:
            if ctx is None:
                return
            self.settings = ctx.settings
            with ui.row().classes('items-center justify-between w-full flex-wrap gap-2 mb-4'):
                ui.button(
                    '教材一覧へ戻る',
                    icon='arrow_back',
                    on_click=lambda: ui.navigate.to('/learning_materials'),
                ).props('outline')

            if not material:
                with ui.card().classes('w-full p-6 gap-3'):
                    ui.label('教材が見つかりません').classes('text-2xl font-bold')
                    ui.label(
                        '指定された教材が存在しないか、note フォルダからファイルが削除された可能性があります。'
                    ).classes('text-gray-600')
                return

            self._render_material_header(material)
            self._render_note_text(material)
            self._render_exams(material)
            self._render_related_data(material['code'])

    def _render_material_header(self, material: dict) -> None:
        state = {'material': dict(material)}
        related_logs = list_study_logs(self.user_id, material=material['code'])
        total_hours_text = _format_minutes(sum(log['total_minutes'] for log in related_logs))

        with ui.dialog() as edit_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('進捗・状態の更新').classes('text-lg font-bold')
            progress_input = ui.number(label='進捗率（%）', min=0, max=100, step=5).classes('w-full')
            status_input = ui.select(list(MATERIAL_STATUSES), label='状態').classes('w-full')

            def open_edit() -> None:
                progress_input.value = state['material']['progress']
                status_input.value = state['material']['status']
                edit_dialog.open()

            def save_progress() -> None:
                cur = state['material']
                ok, msg, updated = update_material_progress(
                    self.user_id,
                    int(cur['id']),
                    status=status_input.value or '未着手',
                    progress=int(progress_input.value or 0),
                )
                if not ok or not updated:
                    ui.notify(msg, type='warning')
                    return
                state['material'] = updated
                header_summary.refresh()
                edit_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=edit_dialog.close).props('flat')
                ui.button('保存', on_click=save_progress)

        @ui.refreshable
        def header_summary() -> None:
            cur = state['material']
            with ui.card().classes('w-full p-4 gap-3 mb-4'):
                with ui.row().classes('items-center justify-between w-full flex-wrap gap-2'):
                    with ui.column().classes('gap-1'):
                        with ui.row().classes('items-center gap-2'):
                            ui.badge(cur['code']).props('outline')
                            ui.badge(cur['category']).props('color=secondary outline')
                            ui.badge(cur['status'])
                        ui.label(cur['title']).classes('text-3xl font-bold')
                        ui.label(
                            f"進捗: {cur['progress']}% ／ 累計学習時間: {total_hours_text} ／ 最終更新: {cur['updatedAt'] or '-'}"
                        ).classes('text-sm text-gray-600')
                    ui.button('進捗を更新', icon='edit', on_click=open_edit).props('outline')
                ui.linear_progress(value=cur['progress'] / 100, show_value=False).props('size=10px rounded')

        header_summary()

    def _render_note_text(self, material: dict) -> None:
        """紐づいた学習テキスト（note フォルダの Markdown）を表示する。"""
        note_file = material.get('noteFile') or ''
        path = resolve_note_file(note_file)
        self.text_dialog = NoteTextDialog()

        with ui.card().classes('w-full p-4 gap-2 mb-4'):
            with ui.row().classes('items-center justify-between w-full'):
                ui.label('学習テキスト').classes('text-xl font-bold')
                if path is not None:
                    ui.button(
                        'テキストを開く', icon='menu_book', on_click=lambda: self.text_dialog.open(note_file)
                    ).props('outline')
            if path is None:
                ui.label(f'{note_file or "ファイル"} が note フォルダに見つかりません。').classes('text-sm text-red-600')
            else:
                meta = read_note(path).metadata
                ui.label(note_file).classes('text-sm font-mono')
                if meta:
                    ui.label(' ／ '.join(f'{k}: {v}' for k, v in meta.items())).classes('text-xs text-gray-500')

    def _render_exams(self, material: dict) -> None:
        """確認テストの一覧・成績と、セクション別の理解度。"""
        code, note_file = material['code'], material['noteFile']
        exams, warnings = exams_for_material(code, note_file)
        all_keys = [q.key for e in exams for q in e.questions]
        latest = latest_results(self.user_id, all_keys)
        stats = exam_stats(self.user_id, code)

        with ui.card().classes('w-full p-4 gap-3 mb-4'):
            ui.label('確認テスト').classes('text-xl font-bold')
            if warnings:
                with ui.column().classes('w-full gap-0 p-3 rounded bg-amber-50 border border-amber-300'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('warning', color='warning')
                        ui.label('テストファイルの注意').classes('font-bold text-amber-800 text-sm')
                    for message in warnings:
                        ui.label(f'・{message}').classes('text-sm text-amber-900')

            if not exams:
                ui.label(
                    f'この教材の確認テストはまだありません。note/exam フォルダに、メタデータへ material: {code} と書いた'
                    ' Markdown ファイルを置くと表示されます。'
                ).classes('text-sm text-gray-500')
                return

            for exam in exams:
                st = stats.get(exam.file)
                wrong = sum(1 for q in exam.questions if latest.get(q.key) is False)
                with ui.row().classes('items-center justify-between w-full p-3 border border-gray-300 rounded gap-3'):
                    with ui.column().classes('gap-0 flex-1 min-w-60'):
                        ui.label(exam.title).classes('font-bold')
                        detail = f'{len(exam.questions)}問 ／ {exam.file}'
                        if st:
                            detail += (
                                f" ／ 受験 {st['attempts']}回 ／ 前回 {st['last_correct']}/{st['last_total']}問"
                                f"（{st['last_rate']}%） ／ 最高 {st['best_rate']}%"
                            )
                        else:
                            detail += ' ／ 未受験'
                        ui.label(detail).classes('text-xs text-gray-500')
                    with ui.row().classes('gap-2'):
                        if wrong:
                            ui.button(
                                f'間違えた問題（{wrong}）',
                                icon='replay',
                                on_click=lambda _, f=exam.file: ui.navigate.to(exam_url(self.material_id, file=f, mode='wrong')),
                            ).props('outline')
                        ui.button(
                            '受験する',
                            icon='quiz',
                            on_click=lambda _, f=exam.file: ui.navigate.to(exam_url(self.material_id, file=f)),
                        )

            self._render_section_understanding(note_file, exams, latest)

    def _render_section_understanding(self, note_file: str, exams: list, latest: dict[str, bool]) -> None:
        sections = material_sections(note_file)
        direct = section_question_keys(exams, note_file)
        if not direct:
            return
        with_desc = sections_with_descendants(sections)

        ui.separator().classes('my-1')
        ui.label('セクション別の理解度').classes('text-lg font-bold')
        ui.label('問題が紐づいているセクションの、最新の回答の正答率です（章は配下のセクションを合算）。').classes(
            'text-xs text-gray-500'
        )
        min_level = min((s['level'] for s in sections if s['level'] > 1), default=2)
        for sec in sections:
            if sec['level'] == 1 or sec['anchor'] == '目次':
                continue
            keys = list(dict.fromkeys(k for a in with_desc.get(sec['anchor'], []) for k in direct.get(a, [])))
            if not keys:
                continue
            answered = [latest[k] for k in keys if k in latest]
            indent = (sec['level'] - min_level) * 1.25
            with ui.row().classes('items-center w-full gap-3 py-1 border-b border-gray-200 no-wrap').style(f'padding-left: {indent}rem'):
                ui.label(sec['title']).classes(
                    'flex-1 truncate ' + ('font-bold' if sec['level'] == min_level else 'text-sm')
                )
                ui.label(f'{len(keys)}問').classes('text-xs text-gray-500 w-10 text-right')
                if answered:
                    rate = round(sum(answered) / len(answered) * 100)
                    color = 'positive' if rate >= 80 else ('warning' if rate >= 50 else 'negative')
                    ui.linear_progress(value=rate / 100, show_value=False, color=color).props('rounded').classes('w-24')
                    ui.label(f'{rate}%').classes('text-sm w-12 text-right')
                else:
                    ui.label('未回答').classes('text-xs text-gray-400 w-36 text-right')
                ui.button(
                    icon='menu_book',
                    on_click=lambda _, a=sec['anchor']: self.text_dialog.open(note_file, a),
                ).props('flat round dense').tooltip('テキストのこのセクションを開く')
                ui.button(
                    icon='quiz',
                    on_click=lambda _, a=sec['anchor']: ui.navigate.to(exam_url(self.material_id, mode='section', section=a)),
                ).props('flat round dense').tooltip('このセクションの問題を解く')

    def _render_related_data(self, code: str) -> None:
        matched_books = [b for b in list_notebooks_with_stats(self.user_id) if b['material'] == code]
        matched_todos = [t for t in list_todo_items(self.user_id) if t['material'] == code]
        matched_logs = list_study_logs(self.user_id, material=code)

        with ui.grid(columns=2).classes('w-full gap-4'):
            with ui.card().classes('p-4 gap-3'):
                with ui.row().classes('items-center justify-between w-full'):
                    ui.label('関連ノートブック').classes('text-xl font-bold')
                    ui.button('ノート一覧へ', on_click=lambda: ui.navigate.to('/notebook')).props('flat dense')
                if not matched_books:
                    ui.label('この教材に紐づくノートブックはありません。').classes('text-sm text-gray-500')
                for book in matched_books:
                    with ui.row().classes('items-center justify-between w-full p-2 border rounded'):
                        with ui.column().classes('gap-0'):
                            ui.label(book['bookName']).classes('font-bold')
                            ui.label(f"ノート数: {book['noteCount']} ／ 更新: {book['updatedAt']}").classes(
                                'text-xs text-gray-500'
                            )
                        ui.button(
                            '開く',
                            on_click=lambda _, bid=book['id']: ui.navigate.to(f'/notebook/{bid}'),
                        ).props('dense outline')

            with ui.card().classes('p-4 gap-3'):
                with ui.row().classes('items-center justify-between w-full'):
                    ui.label('関連TODO').classes('text-xl font-bold')
                    ui.button('TODOへ', on_click=lambda: ui.navigate.to('/todo')).props('flat dense')
                if not matched_todos:
                    ui.label('この教材に紐づくTODOはありません。').classes('text-sm text-gray-500')
                for todo in matched_todos:
                    with ui.row().classes('items-center justify-between w-full p-2 border rounded'):
                        ui.label(todo['task']).classes('text-sm flex-1')
                        ui.label(todo['due']).classes('text-xs text-gray-500')
                        ui.badge(todo['done']).props('outline')

        with ui.card().classes('w-full p-4 gap-3 mt-4'):
            with ui.row().classes('items-center justify-between w-full'):
                ui.label('関連学習記録').classes('text-xl font-bold')
                ui.button('学習記録へ', on_click=lambda: ui.navigate.to('/study_log')).props('flat dense')
            if not matched_logs:
                ui.label('この教材の学習記録はまだありません。').classes('text-sm text-gray-500')
                return
            table = ui.table(
                columns=[
                    {'name': 'date', 'label': '日付', 'field': 'date', 'align': 'left', 'sortable': True},
                    {'name': 'section', 'label': '単元', 'field': 'section', 'align': 'left'},
                    {'name': 'duration', 'label': '時間', 'field': 'duration', 'align': 'right'},
                    {'name': 'memo', 'label': 'メモ', 'field': 'memo', 'align': 'left'},
                ],
                rows=[
                    {
                        'id': log['id'],
                        'date': log['date'],
                        'section': log['section'],
                        'duration': _format_minutes(log['total_minutes']),
                        'memo': log['memo'],
                    }
                    for log in matched_logs
                ],
                row_key='id',
                pagination=5,
            ).classes('w-full')
            apply_table_density(table, self.settings)


@ui.page('/learning_materials/{material_id}')
def learning_material_detail_page(material_id: int) -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    LearningMaterialDetailPage(user_id, material_id).render()
