# src/pages/member/todo.py
import datetime
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import apply_table_density, require_user_id
from components.materials import GENERAL_MATERIAL, material_options
from db.learning_materials_repo import list_material_codes
from db.todo_repo import (
    DONE_LABEL,
    add_todo_item,
    delete_todo_items,
    list_todo_items,
    toggle_todo_items,
    update_todo_item,
)
from db.utils import UNDECIDED_DUE


class TodoPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.todo_items: list[dict] = []
        self.material_codes: list[str] = []
        self.reload()

    def reload(self) -> None:
        self.todo_items = list_todo_items(self.user_id)
        self.material_codes = list_material_codes(self.user_id)

    def render(self) -> None:
        with member_layout('学習アプリ - TODO', info_text='学習タスクの追加・完了管理・達成率の確認ができます。') as ctx:
            if ctx is None:
                return
            self.settings = ctx.settings
            ui.label('TODO').classes('text-4xl font-bold mb-4')
            self._render_todo_section()

    @staticmethod
    def _calc_rate(done_count: int, total_count: int) -> int:
        return round(done_count / total_count * 100) if total_count > 0 else 0

    def _all_materials(self) -> list[str]:
        todo_mats = {item.get('material', '') for item in self.todo_items if item.get('material')}
        return sorted(todo_mats | set(self.material_codes))

    def _material_options(self) -> list[str]:
        return ['すべて', *self._all_materials()]

    def _dialog_material_options(self, current: str | None = None) -> dict[str, str]:
        """追加・編集ダイアログの教材の選択肢（note フォルダの教材＋一般）。"""
        return material_options(self.user_id, include_general=True, current=current)

    def _filtered_items(self, status_filter: str, material_filter: str, keyword: str) -> list[dict]:
        q = (keyword or '').strip().lower()
        matched: list[dict] = []
        for item in self.todo_items:
            if status_filter != 'すべて' and item.get('done') != status_filter:
                continue
            if material_filter != 'すべて' and item.get('material') != material_filter:
                continue
            if q:
                haystack = f"{item.get('material', '')} {item.get('task', '')} {item.get('due', '')}".lower()
                if q not in haystack:
                    continue
            matched.append(item)
        return matched

    def _filtered_rows(self, status_filter: str, material_filter: str, keyword: str) -> list[dict]:
        today_iso = datetime.date.today().isoformat()
        return [
            {
                **item,
                'overdue': item['done'] != DONE_LABEL and item['due'] != UNDECIDED_DUE and item['due'] < today_iso,
            }
            for item in self._filtered_items(status_filter, material_filter, keyword)
        ]

    def _material_breakdown(self) -> list[dict]:
        breakdown: list[dict] = []
        for mat in sorted({item.get('material') or GENERAL_MATERIAL for item in self.todo_items}):
            items = [i for i in self.todo_items if (i.get('material') or GENERAL_MATERIAL) == mat]
            done_cnt = sum(1 for i in items if i.get('done') == DONE_LABEL)
            breakdown.append(
                {'material': mat, 'done': done_cnt, 'total': len(items), 'rate': self._calc_rate(done_cnt, len(items))}
            )
        return breakdown

    def _render_todo_section(self) -> None:
        filter_state = {'status': 'すべて', 'material': 'すべて', 'keyword': ''}
        editing_id: dict = {'value': None}

        columns = [
            {'name': 'done', 'label': '状態', 'field': 'done', 'align': 'center', 'sortable': True},
            {'name': 'due', 'label': '期限', 'field': 'due', 'align': 'left', 'sortable': True},
            {'name': 'material', 'label': '教材', 'field': 'material', 'align': 'left', 'sortable': True},
            {'name': 'task', 'label': 'タスク', 'field': 'task', 'align': 'left', 'sortable': True},
        ]

        @ui.refreshable
        def summary_section() -> None:
            today_iso = datetime.date.today().isoformat()
            total_cnt = len(self.todo_items)
            done_cnt = sum(1 for i in self.todo_items if i.get('done') == DONE_LABEL)
            overall_rate = self._calc_rate(done_cnt, total_cnt)
            due_today_or_overdue = sum(
                1
                for i in self.todo_items
                if i.get('done') != DONE_LABEL and i.get('due') not in ('', UNDECIDED_DUE) and i['due'] <= today_iso
            )
            visible_items = self._filtered_items(filter_state['status'], filter_state['material'], filter_state['keyword'])
            vis_done = sum(1 for i in visible_items if i.get('done') == DONE_LABEL)
            vis_rate = self._calc_rate(vis_done, len(visible_items))

            with ui.grid(columns=4).classes('w-full gap-3 mb-4'):
                with ui.card().classes('p-3 gap-1'):
                    ui.label('全体達成率').classes('text-xs text-gray-500')
                    ui.label(f'{overall_rate}%').classes('text-2xl font-bold')
                    ui.label(f'{done_cnt} / {total_cnt} 件完了').classes('text-xs text-gray-600')
                    ui.linear_progress(value=overall_rate / 100, show_value=False).props('rounded')
                with ui.card().classes('p-3 gap-1'):
                    ui.label('絞り込み達成率').classes('text-xs text-gray-500')
                    ui.label(f'{vis_rate}%').classes('text-2xl font-bold')
                    ui.label(f'表示中: {vis_done} / {len(visible_items)} 件完了').classes('text-xs text-gray-600')
                with ui.card().classes('p-3 gap-1'):
                    ui.label('未完了タスク').classes('text-xs text-gray-500')
                    ui.label(f'{total_cnt - done_cnt} 件').classes('text-2xl font-bold')
                    ui.label('残りタスク数').classes('text-xs text-gray-600')
                with ui.card().classes('p-3 gap-1'):
                    ui.label('今日までが期限').classes('text-xs text-gray-500')
                    ui.label(f'{due_today_or_overdue} 件').classes(
                        'text-2xl font-bold text-red-600' if due_today_or_overdue > 0 else 'text-2xl font-bold'
                    )
                    ui.label(f'基準日: {today_iso}').classes('text-xs text-gray-600')

            breakdown = self._material_breakdown()
            if breakdown:
                with ui.card().classes('w-full p-3 mb-4 gap-2'):
                    ui.label('教材別 達成率').classes('text-sm font-bold text-gray-700')
                    with ui.grid(columns=3).classes('w-full gap-3'):
                        for row in breakdown:
                            with ui.column().classes('gap-1 p-2 rounded border bg-gray-50'):
                                with ui.row().classes('items-center justify-between w-full'):
                                    ui.badge(row['material']).props('outline')
                                    ui.label(f"{row['rate']}% ({row['done']}/{row['total']})").classes(
                                        'text-xs font-bold text-gray-700'
                                    )
                                ui.linear_progress(value=row['rate'] / 100, show_value=False).props('rounded')

        def refresh_all() -> None:
            self.reload()
            options = self._material_options()
            material_select.options = options
            if filter_state['material'] not in options:
                filter_state['material'] = 'すべて'
                material_select.value = 'すべて'
            material_select.update()
            table.rows = self._filtered_rows(filter_state['status'], filter_state['material'], filter_state['keyword'])
            table.selected = []
            table.update()
            summary_section.refresh()

        # --- 追加・編集ダイアログ（共通） ---
        with ui.dialog() as form_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            form_title = ui.label('タスクの追加').classes('text-lg font-bold')
            undecided_switch = ui.switch('期限を未定にする')
            due_input = ui.input(label='期限').props('outlined dense').classes('w-full')
            with due_input.add_slot('append'):
                with ui.icon('event').classes('cursor-pointer'):
                    with ui.menu() as due_menu:
                        ui.date(on_change=lambda: due_menu.close()).bind_value(due_input)
            due_input.bind_visibility_from(undecided_switch, 'value', backward=lambda v: not v)
            material_input = ui.select(
                options=self._dialog_material_options(),
                label='教材',
                value=GENERAL_MATERIAL,
            ).props('outlined dense').classes('w-full')
            task_input = ui.textarea(label='タスク内容').props('rows=2 outlined dense').classes('w-full')

            def open_form(target: dict | None) -> None:
                opts = self._dialog_material_options(target['material'] if target else None)
                default_value = target['material'] if target else (
                    material_input.value if material_input.value in opts else next(iter(opts))
                )
                material_input.set_options(opts, value=default_value)
                editing_id['value'] = target['id'] if target else None
                form_title.text = 'タスクの編集' if target else 'タスクの追加'
                if target:
                    task_input.value = target['task']
                    undecided_switch.value = target['due'] == UNDECIDED_DUE
                    due_input.value = '' if target['due'] == UNDECIDED_DUE else target['due']
                else:
                    task_input.value = ''
                    undecided_switch.value = False
                    due_input.value = datetime.date.today().isoformat()
                form_dialog.open()

            def submit_form() -> None:
                due_value = UNDECIDED_DUE if undecided_switch.value else (due_input.value or '')
                if editing_id['value'] is None:
                    ok, message, _ = add_todo_item(
                        self.user_id,
                        task=task_input.value or '',
                        material=material_input.value or GENERAL_MATERIAL,
                        due=due_value,
                    )
                else:
                    ok, message = update_todo_item(
                        self.user_id,
                        int(editing_id['value']),
                        task=task_input.value or '',
                        material=material_input.value or GENERAL_MATERIAL,
                        due=due_value,
                    )
                if not ok:
                    ui.notify(message, type='warning')
                    return
                refresh_all()
                form_dialog.close()
                ui.notify(message, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=form_dialog.close).props('flat')
                ui.button('保存', on_click=submit_form)

        # --- 削除確認ダイアログ ---
        with ui.dialog() as delete_dialog, ui.card().classes('p-4 min-w-80 gap-3'):
            ui.label('タスクの削除').classes('text-lg font-bold')
            delete_message = ui.label('').classes('text-sm text-gray-700')

            def confirm_delete() -> None:
                ok, message = delete_todo_items(self.user_id, [row['id'] for row in table.selected])
                delete_dialog.close()
                if not ok:
                    ui.notify(message, type='warning')
                    return
                refresh_all()
                ui.notify(message, type='positive')

            with ui.row().classes('justify-end w-full gap-2'):
                ui.button('キャンセル', on_click=delete_dialog.close).props('flat')
                ui.button('削除する', color='negative', on_click=confirm_delete)

        # --- 操作ハンドラ ---
        def open_edit() -> None:
            if len(table.selected) != 1:
                ui.notify('編集するタスクを1件選択してください', type='warning')
                return
            target = next((i for i in self.todo_items if i['id'] == table.selected[0]['id']), None)
            if target:
                open_form(target)

        def toggle_done_selected() -> None:
            if not table.selected:
                ui.notify('状態を切り替えるタスクを選択してください', type='warning')
                return
            ok, message = toggle_todo_items(self.user_id, [row['id'] for row in table.selected])
            if not ok:
                ui.notify(message, type='warning')
                return
            refresh_all()
            ui.notify(message, type='positive')

        def open_delete() -> None:
            if not table.selected:
                ui.notify('削除するタスクを選択してください', type='warning')
                return
            delete_message.text = f'選択した {len(table.selected)} 件のタスクを削除しますか？この操作は元に戻せません。'
            delete_dialog.open()

        summary_section()

        with ui.card().classes('w-full p-4 gap-4'):
            with ui.row().classes('items-center justify-between w-full flex-wrap gap-3'):
                with ui.row().classes('items-center gap-2 flex-wrap flex-1'):
                    ui.toggle(
                        ['すべて', '未完了', '完了'],
                        value=filter_state['status'],
                        on_change=lambda e: (filter_state.update({'status': e.value or 'すべて'}), refresh_all()),
                    ).props('dense')
                    material_select = ui.select(
                        options=self._material_options(),
                        label='教材',
                        value=filter_state['material'],
                        on_change=lambda e: (filter_state.update({'material': e.value or 'すべて'}), refresh_all()),
                    ).props('outlined dense').classes('w-36')
                    search_input = ui.input(
                        label='キーワード検索',
                        placeholder='タスク内容・期限で検索',
                        on_change=lambda e: (filter_state.update({'keyword': e.value or ''}), refresh_all()),
                    ).props('clearable outlined dense').classes('min-w-48')
                    with search_input.add_slot('prepend'):
                        ui.icon('search')

                with ui.row().classes('gap-2 flex-wrap'):
                    ui.button('タスクを追加', icon='add', on_click=lambda: open_form(None))
                    ui.button('編集', icon='edit', on_click=open_edit).props('outline')
                    ui.button('完了/未完了切替', icon='check_circle', on_click=toggle_done_selected).props('outline')
                    ui.button('削除', icon='delete', on_click=open_delete).props('outline color=negative')

            table = ui.table(
                columns=columns,
                rows=self._filtered_rows(filter_state['status'], filter_state['material'], filter_state['keyword']),
                row_key='id',
                selection='multiple',
                pagination=10,
            ).classes('w-full')
            table.add_slot(
                'body-cell-due',
                '''
                <q-td :props="props">
                    <span :class="props.row.overdue ? 'text-red-600 font-bold' : ''">{{ props.value }}</span>
                </q-td>
                ''',
            )
            apply_table_density(table, self.settings)
            with table.add_slot('no-data'):
                ui.label('タスクがありません。「タスクを追加」から登録してください。').classes('text-gray-500')


@ui.page('/todo')
def todo_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    TodoPage(user_id).render()
