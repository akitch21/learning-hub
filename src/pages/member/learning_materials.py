# src/pages/member/learning_materials.py
from nicegui import ui
from components.layout.member_layout import member_layout
from components.materials import sync_note_materials
from components.note_files import NOTE_DIR
from components.session import apply_table_density, require_user_id
from db.learning_materials_repo import MATERIAL_STATUSES, list_learning_materials, update_material_progress


class LearningMaterialsPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.materials: list[dict] = []
        self.warnings: list[str] = []
        self.settings: dict = {}
        self.reload(rescan=True)

    def reload(self, rescan: bool = False) -> None:
        if rescan:
            self.warnings = sync_note_materials(self.user_id)
        self.materials = list_learning_materials(self.user_id)

    def render(self) -> None:
        with member_layout('学習アプリ - 学習教材一覧', info_text='note フォルダの学習テキストが教材として表示されます。') as ctx:
            if ctx is None:
                return
            self.settings = ctx.settings
            ui.label('学習教材一覧').classes('text-4xl font-bold mb-1')
            ui.label(
                f'教材は {NOTE_DIR} にある Markdown ファイルから自動で読み込まれます。'
                '教材コード・教材名・カテゴリは各ファイル先頭のメタデータ（code / title / category）で変更できます。'
            ).classes('text-sm text-gray-600 mb-4')
            with ui.card().classes('w-full p-4 gap-4'):
                self._render_materials_section()

    def _filtered_materials(self, keyword: str, status_filter: str) -> list[dict]:
        q = keyword.strip().lower()
        rows: list[dict] = []
        for item in self.materials:
            if status_filter != 'すべて' and item.get('status') != status_filter:
                continue
            if q:
                haystack = f"{item['code']} {item['title']} {item['category']} {item['noteFile']}".lower()
                if q not in haystack:
                    continue
            rows.append(dict(item))
        return rows

    def _render_materials_section(self) -> None:
        filter_state = {'keyword': '', 'status': 'すべて'}
        editing: dict = {'material': None}

        columns = [
            {'name': 'code', 'label': '教材コード', 'field': 'code', 'align': 'left', 'sortable': True},
            {'name': 'title', 'label': '教材名', 'field': 'title', 'align': 'left', 'sortable': True},
            {'name': 'category', 'label': 'カテゴリ', 'field': 'category', 'align': 'left', 'sortable': True},
            {'name': 'progress', 'label': '進捗', 'field': 'progress', 'align': 'left', 'sortable': True},
            {'name': 'status', 'label': '状態', 'field': 'status', 'align': 'center', 'sortable': True},
            {'name': 'noteFile', 'label': 'ファイル', 'field': 'noteFile', 'align': 'left', 'sortable': True},
            {'name': 'updatedAt', 'label': '進捗更新日', 'field': 'updatedAt', 'align': 'left', 'sortable': True},
        ]

        @ui.refreshable
        def warnings_card() -> None:
            if not self.warnings:
                return
            with ui.card().classes('w-full p-3 gap-1 bg-amber-50 border border-amber-300 shadow-none'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('warning', color='warning')
                    ui.label('読み込み時の注意').classes('font-bold text-amber-800')
                for message in self.warnings:
                    ui.label(f'・{message}').classes('text-sm text-amber-900')

        def refresh_table(rescan: bool = False) -> None:
            self.reload(rescan=rescan)
            table.rows = self._filtered_materials(filter_state['keyword'], filter_state['status'])
            table.selected = []
            table.update()
            warnings_card.refresh()

        def rescan() -> None:
            refresh_table(rescan=True)
            ui.notify(f'note フォルダを読み込みました（教材 {len(self.materials)} 件）', type='positive')

        def selected_material() -> dict | None:
            if len(table.selected) != 1:
                return None
            return next((m for m in self.materials if m['id'] == table.selected[0]['id']), None)

        # --- 進捗・状態の更新ダイアログ ---
        with ui.dialog() as edit_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('進捗・状態の更新').classes('text-lg font-bold')
            edit_title_label = ui.label('').classes('text-sm font-bold text-gray-700')
            with ui.row().classes('w-full gap-2 items-center'):
                progress_input = ui.number(label='進捗率（%）', min=0, max=100, step=5).props('outlined dense').classes(
                    'flex-1'
                )
                status_input = ui.select(list(MATERIAL_STATUSES), label='状態').props('outlined dense').classes('flex-1')
            ui.label('進捗100%にすると状態は自動で「完了」になります').classes('text-xs text-gray-500')

            def save_progress() -> None:
                target = editing['material']
                if not target:
                    return
                ok, msg, _ = update_material_progress(
                    self.user_id,
                    target['id'],
                    status=status_input.value or '未着手',
                    progress=int(progress_input.value or 0),
                )
                if not ok:
                    ui.notify(msg, type='warning')
                    return
                refresh_table()
                edit_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=edit_dialog.close).props('flat')
                ui.button('保存', on_click=save_progress)

        def open_edit_dialog() -> None:
            target = selected_material()
            if not target:
                ui.notify('進捗を更新する教材を1件選択してください', type='warning')
                return
            editing['material'] = target
            edit_title_label.text = f"{target['code']} - {target['title']}"
            progress_input.value = target['progress']
            status_input.value = target['status']
            edit_dialog.open()

        def open_selected_material() -> None:
            target = selected_material()
            if not target:
                ui.notify('開く教材を1件選択してください', type='warning')
                return
            ui.navigate.to(f"/learning_materials/{target['id']}")

        warnings_card()

        # --- フィルタ＆操作バー ---
        with ui.row().classes('items-center justify-between w-full flex-wrap gap-3'):
            with ui.row().classes('items-center gap-3 flex-wrap flex-1'):
                search_input = ui.input(
                    label='検索',
                    placeholder='教材コード・教材名・カテゴリ・ファイル名',
                    on_change=lambda e: (filter_state.update({'keyword': e.value or ''}), refresh_table()),
                ).props('clearable outlined dense').classes('min-w-60')
                with search_input.add_slot('prepend'):
                    ui.icon('search')
                ui.toggle(
                    ['すべて', *MATERIAL_STATUSES],
                    value='すべて',
                    on_change=lambda e: (filter_state.update({'status': e.value or 'すべて'}), refresh_table()),
                ).props('dense')

            with ui.row().classes('gap-2 flex-wrap'):
                ui.button('開く', icon='open_in_new', on_click=open_selected_material)
                ui.button('進捗更新', icon='edit', on_click=open_edit_dialog).props('outline')
                ui.button('note フォルダを再読み込み', icon='refresh', on_click=rescan).props('outline no-caps')

        table = ui.table(
            columns=columns,
            rows=self._filtered_materials(filter_state['keyword'], filter_state['status']),
            row_key='id',
            selection='single',
            pagination=10,
        ).classes('w-full')
        table.add_slot(
            'body-cell-progress',
            '''
            <q-td :props="props">
                <div class="row items-center no-wrap q-gutter-sm" style="min-width: 140px">
                    <q-linear-progress :value="props.value / 100" rounded size="8px" style="width: 90px" />
                    <span>{{ props.value }}%</span>
                </div>
            </q-td>
            ''',
        )
        table.on('rowDblclick', lambda e: ui.navigate.to(f"/learning_materials/{e.args[1]['id']}"))
        apply_table_density(table, self.settings)
        with table.add_slot('no-data'):
            ui.label(f'教材がありません。{NOTE_DIR} に Markdown ファイル（.md）を置くと教材として表示されます。').classes(
                'text-gray-500'
            )


@ui.page('/learning_materials')
def learning_materials_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    LearningMaterialsPage(user_id).render()
