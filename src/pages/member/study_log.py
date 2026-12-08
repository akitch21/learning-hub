# src/pages/member/study_log.py
from collections import defaultdict
from datetime import date
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import apply_table_density, require_user_id
from components.materials import GENERAL_MATERIAL, material_options
from db.learning_materials_repo import list_material_codes
from db.study_log_repo import (
    add_study_log,
    delete_study_logs,
    list_study_logs,
    update_study_log,
)


def date_input(label: str, value: str = '') -> ui.input:
    """カレンダーから選べる日付入力欄。"""
    field = ui.input(label=label, value=value).props('outlined dense').classes('w-full')
    with field.add_slot('append'):
        with ui.icon('event').classes('cursor-pointer'):
            with ui.menu() as menu:
                ui.date(on_change=lambda: menu.close()).bind_value(field)
    return field


class StudyLogPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.filter_state: dict[str, str] = {'material': 'すべて', 'keyword': ''}
        self.study_logs: list[dict] = []
        self.material_codes: list[str] = []
        self.settings: dict = {}
        self.reload()

    def reload(self) -> None:
        self.study_logs = list_study_logs(self.user_id)
        self.material_codes = list_material_codes(self.user_id)

    def render(self) -> None:
        with member_layout('学習アプリ - 学習記録', info_text='日々の学習時間と内容を記録・確認できます。') as ctx:
            if ctx is None:
                return
            self.settings = ctx.settings
            ui.label('学習記録').classes('text-4xl font-bold mb-4')

            with ui.splitter(value=55).classes('w-full h-[560px]') as splitter:
                with splitter.before:
                    with ui.column().classes('p-4 gap-3 w-full h-full'):
                        self._render_log_section()

                with splitter.after:
                    with ui.column().classes('p-4 gap-3 w-full h-full'):
                        ui.label('学習ペース').classes('text-2xl font-bold')
                        self.chart = ui.highchart(self._build_chart_options()).classes('w-full flex-1 min-h-0')
                        self._refresh_chart()

    def _dialog_material_options(self, extra_code: str | None = None) -> dict[str, str]:
        """登録・編集ダイアログ用の教材の選択肢（note フォルダの教材＋一般）。"""
        return material_options(self.user_id, include_general=True, current=extra_code)

    def _filter_material_options(self) -> list[str]:
        """絞り込み用：教材一覧と、記録に使われている教材コード。"""
        log_codes = {(item.get('material') or '').strip() for item in self.study_logs}
        return ['すべて', *sorted((set(self.material_codes) | log_codes) - {''})]

    def _filtered_logs(self) -> list[dict]:
        selected_material = self.filter_state.get('material') or 'すべて'
        keyword = (self.filter_state.get('keyword') or '').strip().lower()

        filtered: list[dict] = []
        for item in self.study_logs:
            mat = item.get('material') or ''
            if selected_material != 'すべて' and mat != selected_material:
                continue
            if keyword:
                haystack = f"{mat} {item.get('section', '')} {item.get('memo', '')} {item.get('date', '')}".lower()
                if keyword not in haystack:
                    continue
            filtered.append(item)
        return filtered

    def _build_chart_options(self) -> dict:
        target_logs = self._filtered_logs()
        dates = sorted({item['date'] for item in target_logs if item.get('date')})
        materials = sorted({item['material'] for item in target_logs if item.get('material')})

        minutes_map: dict[tuple[str, str], int] = defaultdict(int)
        for item in target_logs:
            mat = item.get('material') or '未分類'
            dt = item.get('date') or ''
            total_mins = int(item.get('hours') or 0) * 60 + int(item.get('minutes') or 0)
            minutes_map[(mat, dt)] += total_mins

        series = []
        for mat in materials:
            data = [round(minutes_map[(mat, dt)] / 60, 2) for dt in dates]
            series.append({'name': mat, 'data': data})

        return {
            'title': False,
            'chart': {'type': 'column'},
            'xAxis': {'categories': dates, 'title': {'text': '日付'}},
            'yAxis': {'min': 0, 'title': {'text': '学習時間（時間）'}},
            'tooltip': {'shared': True, 'valueSuffix': ' 時間'},
            'plotOptions': {
                'column': {'stacking': 'normal'},
            },
            'series': series,
        }

    def _refresh_chart(self) -> None:
        if hasattr(self, 'chart'):
            self.chart.options.clear()
            self.chart.options.update(self._build_chart_options())
            self.chart.update()

    def _to_table_rows(self) -> list[dict]:
        return [
            {
                'id': item['id'],
                'date': item['date'],
                'material': item['material'],
                'section': item['section'],
                'duration': f"{item['hours']}時間{item['minutes']}分",
                'memo': item.get('memo', ''),
            }
            for item in self._filtered_logs()
        ]

    def _render_log_section(self) -> None:
        columns = [
            {'name': 'date', 'label': '日付', 'field': 'date', 'align': 'left', 'sortable': True},
            {'name': 'material', 'label': '教材', 'field': 'material', 'align': 'left', 'sortable': True},
            {'name': 'section', 'label': '単元', 'field': 'section', 'align': 'left'},
            {'name': 'duration', 'label': '時間', 'field': 'duration', 'align': 'right'},
            {'name': 'memo', 'label': 'メモ', 'field': 'memo', 'align': 'left', 'style': 'white-space: pre-line'},
        ]

        editing_id = {'value': None}

        def refresh_all(reset_selection: bool = False) -> None:
            self.reload()
            options = self._filter_material_options()
            material_select.options = options
            if self.filter_state['material'] not in options:
                self.filter_state['material'] = 'すべて'
                material_select.value = 'すべて'
            material_select.update()

            table.rows = self._to_table_rows()
            if reset_selection:
                table.selected = []
            table.update()
            self._refresh_chart()

        # --- 編集ダイアログ ---
        with ui.dialog() as edit_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('学習記録の編集').classes('text-lg font-bold')
            edit_date = date_input('日付')
            edit_material = ui.select(
                options=self._dialog_material_options(),
                label='教材',
            ).props('outlined dense').classes('w-full')
            edit_section = ui.input(label='単元').classes('w-full')
            with ui.row().classes('gap-2 w-full'):
                edit_hours = ui.number(label='時間', min=0, max=24, step=1).classes('flex-1')
                edit_minutes = ui.number(label='分', min=0, max=59, step=5).classes('flex-1')
            edit_memo = ui.textarea(label='メモ').props('rows=3').classes('w-full')

            def save_edit() -> None:
                target_id = editing_id['value']
                if target_id is None:
                    return
                ok, msg, _ = update_study_log(
                    self.user_id,
                    log_id=int(target_id),
                    material=edit_material.value or '',
                    section=edit_section.value or '',
                    hours=int(edit_hours.value or 0),
                    minutes=int(edit_minutes.value or 0),
                    memo=edit_memo.value or '',
                    log_date=edit_date.value or '',
                )
                if not ok:
                    ui.notify(msg, type='warning')
                    return
                refresh_all(reset_selection=True)
                edit_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=edit_dialog.close).props('flat')
                ui.button('保存', on_click=save_edit)

        # --- 新規登録ダイアログ ---
        with ui.dialog() as create_log_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('学習記録の登録').classes('text-lg font-bold')
            create_date = date_input('日付', date.today().isoformat())
            initial_dialog_options = self._dialog_material_options()
            create_material = ui.select(
                options=initial_dialog_options,
                label='教材',
                value=next(iter(initial_dialog_options), GENERAL_MATERIAL),
            ).props('outlined dense').classes('w-full')
            create_section = ui.input(label='単元', placeholder='例: 第3章').classes('w-full')
            with ui.row().classes('gap-2 w-full'):
                create_hours = ui.number(label='時間', value=1, min=0, max=24, step=1).classes('flex-1')
                create_minutes = ui.number(label='分', value=0, min=0, max=59, step=5).classes('flex-1')
            create_memo = ui.textarea(label='メモ', placeholder='学習内容のメモ').props('rows=3').classes('w-full')

            def open_create_dialog() -> None:
                options = self._dialog_material_options()
                value = create_material.value if create_material.value in options else next(iter(options))
                create_material.set_options(options, value=value)
                create_log_dialog.open()

            def create_log() -> None:
                ok, msg, _ = add_study_log(
                    self.user_id,
                    material=create_material.value or '',
                    section=create_section.value or '',
                    hours=int(create_hours.value or 0),
                    minutes=int(create_minutes.value or 0),
                    memo=create_memo.value or '',
                    log_date=create_date.value or '',
                )
                if not ok:
                    ui.notify(msg, type='warning')
                    return
                create_section.value = ''
                create_memo.value = ''
                refresh_all(reset_selection=False)
                create_log_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=create_log_dialog.close).props('flat')
                ui.button('追加', on_click=create_log)

        # --- ヘッダー行＋操作ボタン ---
        def open_edit_dialog() -> None:
            if not table.selected:
                ui.notify('編集する記録を1件選択してください', type='warning')
                return
            selected_id = table.selected[0]['id']
            target = next((item for item in self.study_logs if item['id'] == selected_id), None)
            if not target:
                return
            current_mat = (target.get('material') or '').strip()
            options = self._dialog_material_options(extra_code=current_mat or None)
            edit_material.set_options(options, value=current_mat or next(iter(options)))

            editing_id['value'] = selected_id
            edit_date.value = target['date']
            edit_section.value = target['section']
            edit_hours.value = target['hours']
            edit_minutes.value = target['minutes']
            edit_memo.value = target.get('memo', '')
            edit_dialog.open()

        with ui.dialog() as delete_dialog, ui.card().classes('p-4 min-w-80 gap-3'):
            ui.label('学習記録の削除').classes('text-lg font-bold')
            ui.label('選択した記録を削除しますか？この操作は元に戻せません。').classes('text-sm text-gray-700')

            def confirm_delete() -> None:
                selected_ids = [int(row['id']) for row in table.selected if 'id' in row]
                ok, msg = delete_study_logs(self.user_id, selected_ids)
                delete_dialog.close()
                if not ok:
                    ui.notify(msg, type='warning')
                    return
                refresh_all(reset_selection=True)
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full gap-2'):
                ui.button('キャンセル', on_click=delete_dialog.close).props('flat')
                ui.button('削除する', color='negative', on_click=confirm_delete)

        def delete_selected_log() -> None:
            if not table.selected:
                ui.notify('削除する記録を選択してください', type='warning')
                return
            delete_dialog.open()

        with ui.row().classes('items-center justify-between w-full flex-wrap gap-2'):
            ui.label('直近の記録').classes('text-2xl font-bold')
            with ui.row().classes('gap-2 flex-wrap'):
                ui.button('登録する', icon='add', on_click=open_create_dialog)
                ui.button('編集', icon='edit', on_click=open_edit_dialog).props('outline')
                ui.button('削除', icon='delete', on_click=delete_selected_log).props('outline color=negative')

        # --- 教材セレクト＆キーワード検索 ---
        with ui.row().classes('items-center w-full gap-2 flex-wrap'):
            material_select = ui.select(
                options=self._filter_material_options(),
                label='教材',
                value=self.filter_state['material'],
                on_change=lambda e: (
                    self.filter_state.update({'material': e.value or 'すべて'}),
                    refresh_all(reset_selection=True),
                ),
            ).props('outlined dense').classes('w-36')

            search_input = ui.input(
                label='キーワード検索',
                placeholder='単元・メモ・教材で検索',
                value=self.filter_state['keyword'],
                on_change=lambda e: (
                    self.filter_state.update({'keyword': e.value or ''}),
                    refresh_all(reset_selection=True),
                ),
            ).props('clearable outlined dense').classes('flex-1 min-w-48')
            with search_input.add_slot('prepend'):
                ui.icon('search')

        table = ui.table(
            columns=columns,
            rows=self._to_table_rows(),
            row_key='id',
            selection='single',
            pagination=5,
        ).classes('w-full')
        apply_table_density(table, self.settings)
        with table.add_slot('no-data'):
            ui.label('学習記録がありません。「登録する」から追加してください。').classes('text-gray-500')


@ui.page('/study_log')
def studylog_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    StudyLogPage(user_id).render()