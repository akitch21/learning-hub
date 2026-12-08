# src/pages/member/dashboard.py
from datetime import date
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import apply_table_density, display_name, require_user_id
from db.dashboard_repo import (
    get_daily_study_minutes,
    get_dashboard_summary,
    get_next_material,
    get_recent_study_memos,
    list_dashboard_todos,
)
from db.todo_repo import toggle_todo_items, update_todo_due

WEEKDAY_LABELS = ['月', '火', '水', '木', '金', '土', '日']


def _format_minutes(total_minutes: int) -> str:
    hours, minutes = divmod(max(0, int(total_minutes or 0)), 60)
    if hours > 0 and minutes > 0:
        return f'{hours}時間{minutes}分'
    if hours > 0:
        return f'{hours}時間'
    return f'{minutes}分'


class DashboardPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id

    def _daily_goal_minutes(self, settings: dict) -> int:
        try:
            return max(0, round(float(settings.get('daily_goal_hours') or 0) * 60))
        except (TypeError, ValueError):
            return 0

    def _build_chart_options(self, goal_minutes: int) -> dict:
        daily = get_daily_study_minutes(self.user_id, days=7)
        labels = []
        for item in daily:
            d = date.fromisoformat(item['date'])
            labels.append(f'{d.month}/{d.day}({WEEKDAY_LABELS[d.weekday()]})')
        hours = [round(item['minutes'] / 60, 2) for item in daily]
        series: list[dict] = [
            {
                'name': '学習時間',
                'type': 'bar',
                'data': hours,
                'barMaxWidth': 48,
                'itemStyle': {'color': '#3874c8', 'borderRadius': [4, 4, 0, 0]},
            },
        ]
        if goal_minutes > 0:
            series.append(
                {
                    'name': '目標',
                    'type': 'line',
                    'data': [round(goal_minutes / 60, 2)] * len(daily),
                    'symbol': 'none',
                    'lineStyle': {'type': 'dashed', 'color': '#e57373', 'width': 2},
                    'itemStyle': {'color': '#e57373'},
                }
            )
        return {
            'tooltip': {
                'trigger': 'axis',
                ':valueFormatter': 'v => { const m = Math.round(v * 60); return (m >= 60 ? Math.floor(m / 60) + "時間" : "") + (m % 60 || m === 0 ? (m % 60) + "分" : ""); }',
            },
            # 凡例は右上に置き、グラフ本体（底辺・軸ラベル）と重ならないようにする
            'legend': {'data': [s['name'] for s in series], 'top': 0, 'right': 8},
            'grid': {'left': 8, 'right': 16, 'top': 40, 'bottom': 8, 'containLabel': True},
            'xAxis': {'type': 'category', 'data': labels},
            'yAxis': {'type': 'value', 'name': '時間', 'nameTextStyle': {'align': 'right'}, 'minInterval': 0.5},
            'series': series,
        }

    def render(self) -> None:
        state: dict = {'todos': list_dashboard_todos(self.user_id)}

        columns = [
            {'name': 'done', 'label': '状態', 'field': 'done', 'align': 'center', 'sortable': True},
            {'name': 'task', 'label': 'タスク', 'field': 'task', 'align': 'left', 'sortable': True},
            {'name': 'material', 'label': '教材', 'field': 'material', 'align': 'left', 'sortable': True},
            {'name': 'due', 'label': '期限', 'field': 'due', 'align': 'left', 'sortable': True},
        ]

        with member_layout('学習アプリ - ダッシュボード', info_text='学習の進捗や直近のTODOを確認できます。') as ctx:
            if ctx is None:
                return
            settings = ctx.settings
            goal_minutes = self._daily_goal_minutes(settings)
            ui.label('ダッシュボード').classes('text-4xl font-bold')
            ui.label(f'こんにちは！{display_name(settings)}さん').classes('text-2xl mb-4')

            # ---- KPI ----
            @ui.refreshable
            def kpi_row() -> None:
                s = get_dashboard_summary(self.user_id)
                with ui.grid(columns=4).classes('w-full gap-3 mb-4'):
                    with ui.card().classes('p-3'):
                        ui.label('今日の学習時間').classes('text-xs text-gray-500')
                        ui.label(_format_minutes(s['today_study_minutes'])).classes('text-2xl font-bold')
                        if goal_minutes > 0:
                            rate = min(1.0, s['today_study_minutes'] / goal_minutes)
                            ui.linear_progress(value=rate, show_value=False).props('rounded')
                            ui.label(f'目標 {_format_minutes(goal_minutes)} の {round(rate * 100)}%').classes(
                                'text-xs text-gray-500'
                            )
                    with ui.card().classes('p-3'):
                        ui.label('累計学習時間').classes('text-xs text-gray-500')
                        ui.label(_format_minutes(s['total_study_minutes'])).classes('text-2xl font-bold')
                        ui.label(f"今週 {_format_minutes(s['week_study_minutes'])}").classes('text-xs text-gray-500')
                    with ui.card().classes('p-3'):
                        ui.label('教材 / ノートブック').classes('text-xs text-gray-500')
                        ui.label(f"{s['material_count']} 件 / {s['notebook_count']} 冊").classes(
                            'text-2xl font-bold'
                        )
                        ui.label(f"ノート {s['note_count']} 件").classes('text-xs text-gray-500')
                    with ui.card().classes('p-3'):
                        ui.label('TODO 完了率').classes('text-xs text-gray-500')
                        ui.label(f"{s['todo_rate']}%（{s['todo_done']} / {s['todo_total']} 件）").classes(
                            'text-2xl font-bold'
                        )
                        if s['overdue_count'] > 0:
                            ui.label(f"期限切れ {s['overdue_count']} 件").classes('text-xs text-red-600 font-bold')
                        else:
                            ui.label('期限切れなし').classes('text-xs text-gray-500')

            kpi_row()

            # ---- 直近7日の学習時間 ----
            with ui.card().classes('w-full p-3 mb-4'):
                ui.label('直近7日間の学習時間').classes('text-lg font-bold')
                ui.echart(self._build_chart_options(goal_minutes)).classes('w-full h-64')

            with ui.splitter(value=40).classes('w-full') as splitter:
                with splitter.before:
                    self._render_left_column()

                with splitter.after:
                    with ui.column().classes('p-4 gap-3 w-full'):
                        with ui.row().classes('items-center justify-between w-full'):
                            ui.label('直近のTODO').classes('text-2xl font-bold')
                            ui.button('TODOへ', on_click=lambda: ui.navigate.to('/todo')).props('flat dense')

                        table = ui.table(
                            columns=columns,
                            rows=state['todos'],
                            row_key='id',
                            selection='multiple',
                            pagination=5,
                        ).classes('w-full')
                        apply_table_density(table, settings)
                        with table.add_slot('no-data'):
                            ui.label('TODOはまだありません。').classes('text-gray-500')
                        # 期限切れの行を赤字で表示
                        table.add_slot(
                            'body-cell-due',
                            '''
                            <q-td :props="props">
                                <span :class="props.row.overdue ? 'text-red-600 font-bold' : ''">
                                    {{ props.value }}
                                </span>
                            </q-td>
                            ''',
                        )

                        def reload_todos(clear_selection: bool = True) -> None:
                            state['todos'] = list_dashboard_todos(self.user_id)
                            table.rows = state['todos']
                            if clear_selection:
                                table.selected = []
                            table.update()
                            kpi_row.refresh()

                        # 期限変更ダイアログ
                        with ui.dialog() as due_dialog, ui.card().classes('p-4 gap-2'):
                            due_title = ui.label('期限を変更').classes('text-lg font-bold')
                            due_picker = ui.date(value=date.today().isoformat())
                            with ui.row().classes('justify-end w-full'):
                                ui.button('キャンセル', on_click=due_dialog.close).props('flat')
                                save_due_btn = ui.button('保存')

                        def open_due_dialog() -> None:
                            if len(table.selected) != 1:
                                ui.notify('期限を変更するタスクを1件だけ選択してください', type='warning')
                                return
                            target = table.selected[0]
                            due_title.text = f"期限を変更：{target.get('task', '')}"
                            current_due = str(target.get('due') or '')
                            try:
                                due_picker.value = date.fromisoformat(current_due[:10]).isoformat()
                            except ValueError:
                                due_picker.value = date.today().isoformat()
                            due_dialog.open()

                        def save_due() -> None:
                            if len(table.selected) != 1 or not due_picker.value:
                                due_dialog.close()
                                return
                            target_id = int(table.selected[0]['id'])
                            ok, _ = update_todo_due(self.user_id, target_id, str(due_picker.value))
                            if not ok:
                                ui.notify('期限の更新に失敗しました', type='warning')
                                return
                            due_dialog.close()
                            reload_todos()
                            ui.notify(f'期限を {due_picker.value} に変更しました', type='positive')

                        save_due_btn.on_click(save_due)

                        def select_all_rows() -> None:
                            table.selected = list(table.rows)
                            table.update()

                        def clear_selection() -> None:
                            table.selected = []
                            table.update()

                        def complete_selected() -> None:
                            if not table.selected:
                                ui.notify('タスクを選択してください', type='warning')
                                return
                            selected_ids = [int(row['id']) for row in table.selected if 'id' in row]
                            ok, msg = toggle_todo_items(self.user_id, selected_ids)
                            if not ok:
                                ui.notify(msg, type='warning')
                                return
                            reload_todos()
                            ui.notify(msg, type='positive')

                        with ui.row().classes('gap-2 flex-wrap'):
                            ui.button('期限を変更', icon='event', on_click=open_due_dialog)
                            ui.button('全選択', on_click=select_all_rows).props('outline')
                            ui.button('選択解除', on_click=clear_selection).props('outline')
                            ui.button('完了/未完了にする', icon='task_alt', on_click=complete_selected)

    def _render_left_column(self) -> None:
        next_material = get_next_material(self.user_id)
        recent_memos = get_recent_study_memos(self.user_id, limit=3)

        with ui.column().classes('p-4 gap-3'):
            ui.label('続きの学習をする').classes('text-2xl font-bold')
            if next_material:
                progress = next_material.get('progress', 0) or 0
                ui.badge(next_material.get('code', '教材')).props('outline')
                ui.label(next_material.get('title', '学習教材')).classes('text-base font-bold text-gray-800')
                ui.label(f"進捗: {progress}% ／ 状態: {next_material.get('status', '未着手')}").classes(
                    'text-sm text-gray-600'
                )
                ui.linear_progress(value=progress / 100, show_value=False).props('rounded')
                with ui.row().classes('gap-2 flex-wrap mt-1'):
                    ui.button(
                        '教材を開く',
                        icon='menu_book',
                        on_click=lambda mid=next_material['id']: ui.navigate.to(f'/learning_materials/{mid}'),
                    )
                    ui.button(
                        '教材一覧',
                        icon='list',
                        on_click=lambda: ui.navigate.to('/learning_materials'),
                    ).props('outline')
            else:
                ui.label('教材がありません。note フォルダに Markdown ファイルを置くと教材として表示されます。').classes(
                    'text-sm text-gray-700'
                )
                ui.button('教材一覧へ', icon='menu_book', on_click=lambda: ui.navigate.to('/learning_materials')).props(
                    'outline'
                )

        ui.separator().classes('my-2')

        with ui.column().classes('px-4 pb-4 gap-2 w-full'):
            with ui.row().classes('items-center justify-between w-full'):
                ui.label('直近の学習メモ').classes('text-xl font-bold')
                ui.button('学習記録へ', on_click=lambda: ui.navigate.to('/study_log')).props('flat dense')
            if not recent_memos:
                ui.label('直近の学習メモはまだありません。').classes('text-sm text-gray-500')
            else:
                for item in recent_memos:
                    with ui.card().classes('w-full p-3 gap-1 shadow-none border'):
                        with ui.row().classes('items-center justify-between w-full gap-2'):
                            ui.badge(item['material']).props('outline')
                            ui.label(f"{item['date']}・{_format_minutes(item['minutes'])}").classes(
                                'text-xs text-gray-500'
                            )
                        if item['section']:
                            ui.label(item['section']).classes('text-xs font-bold text-gray-700')
                        ui.label(item['memo']).classes('text-sm text-gray-800')


@ui.page('/dashboard')
def dashboard_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    DashboardPage(user_id).render()
