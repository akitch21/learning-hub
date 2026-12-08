# src/pages/member/planner.py
from datetime import date, timedelta
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import apply_table_density, require_user_id
from components.materials import material_options, material_titles
from db.learning_materials_repo import list_material_codes
from db.study_log_repo import list_study_logs
from db.study_plan_repo import (
    PLAN_STATUSES,
    add_study_plan,
    delete_study_plans,
    list_study_plans,
    update_study_plan,
)


def date_input(label: str, value: str = '') -> ui.input:
    """カレンダーから選べる日付入力欄。"""
    field = ui.input(label=label, value=value).props('outlined dense').classes('flex-1')
    with field.add_slot('append'):
        with ui.icon('event').classes('cursor-pointer'):
            with ui.menu() as menu:
                ui.date(on_change=lambda: menu.close()).bind_value(field)
    return field


class PlannerPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.study_plans: list[dict] = []
        self.study_logs: list[dict] = []
        self.material_codes: list[str] = []
        self.settings: dict = {}
        self.reload()

    def reload(self) -> None:
        self.study_plans = list_study_plans(self.user_id)
        self.study_logs = list_study_logs(self.user_id)
        self.material_codes = list_material_codes(self.user_id)
        self.material_titles = material_titles(self.user_id)

    def _dialog_material_options(self, extra: str | None = None) -> dict[str, str]:
        """計画の教材の選択肢（note フォルダの教材）。"""
        return material_options(self.user_id, include_general=False, current=extra)

    def render(self) -> None:
        with member_layout('学習アプリ - 学習計画表', info_text='教材ごとの学習期間と予定・実績の進捗を視覚化できます。') as ctx:
            if ctx is None:
                return
            self.settings = ctx.settings
            ui.label('学習計画表').classes('text-4xl font-bold mb-4')
            self._render_planner_section()

    def _parse_iso_date(self, value: str | None) -> date | None:
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    def _plan_minutes(self, plan: dict) -> int:
        return max(0, int(plan.get('hours') or 0)) * 60 + max(0, min(59, int(plan.get('minutes') or 0)))

    def _build_burndown_series(self, selected_ids: set[int]) -> tuple[list[str], list[float], list[float]]:
        """選択された学習計画を対象に、日付ごとの（X軸日付ラベル, 理想残時間, 実績/完了反映後の残時間）を返す。"""
        target_plans = [p for p in self.study_plans if p.get('id') in selected_ids]
        total_minutes = sum(self._plan_minutes(p) for p in target_plans)
        total_hours = round(total_minutes / 60, 2)

        start_dates = [d for p in target_plans if (d := self._parse_iso_date(p.get('startDate'))) is not None]
        end_dates = [d for p in target_plans if (d := self._parse_iso_date(p.get('endDate'))) is not None]

        if not target_plans or not start_dates or not end_dates:
            today_str = date.today().strftime('%m/%d')
            return [today_str], [0.0], [0.0]

        min_date = min(start_dates)
        max_date = max(end_dates)
        if max_date < min_date:
            max_date = min_date

        day_count = (max_date - min_date).days + 1
        dates_list = [min_date + timedelta(days=i) for i in range(day_count)]
        labels = [d.strftime('%m/%d') for d in dates_list]

        if day_count == 1:
            ideal_series = [0.0]
        else:
            ideal_series = [
                round(total_hours * (1 - i / (day_count - 1)), 2)
                for i in range(day_count)
            ]

        completed_done_mins_by_date: dict[date, int] = {}
        unscheduled_done_mins = 0
        for p in target_plans:
            if p.get('status') == '完了':
                mins = self._plan_minutes(p)
                ed = self._parse_iso_date(p.get('endDate')) or self._parse_iso_date(p.get('startDate'))
                if ed is not None:
                    completed_done_mins_by_date[ed] = completed_done_mins_by_date.get(ed, 0) + mins
                else:
                    unscheduled_done_mins += mins

        today = date.today()
        actual_series: list[float] = []
        cumulative_done_mins = unscheduled_done_mins
        last_known_remaining = round(max(0, total_minutes - cumulative_done_mins) / 60, 2)

        for d in dates_list:
            if d <= today:
                cumulative_done_mins += completed_done_mins_by_date.get(d, 0)
                rem_hours = round(max(0, total_minutes - cumulative_done_mins) / 60, 2)
                last_known_remaining = rem_hours
                actual_series.append(rem_hours)
            else:
                actual_series.append(last_known_remaining)

        return labels, ideal_series, actual_series

    def _material_options(self) -> list[str]:
        plan_materials = {item.get('material', '') for item in self.study_plans if item.get('material')}
        log_materials = {log.get('material', '') for log in self.study_logs if log.get('material')}
        materials = sorted(plan_materials | log_materials)
        return ['すべて', *materials]

    def _format_duration_from_minutes(self, total_minutes: int) -> str:
        mins = max(0, int(total_minutes or 0))
        h, m = divmod(mins, 60)
        if h > 0 and m > 0:
            return f'{h}時間{m}分'
        if h > 0:
            return f'{h}時間'
        return f'{m}分'

    def _format_duration(self, hours: int, minutes: int) -> str:
        total = max(0, int(hours or 0)) * 60 + max(0, min(59, int(minutes or 0)))
        return self._format_duration_from_minutes(total)

    def _plan_select_options(self) -> dict[int, str]:
        return {
            p['id']: (
                f"{p.get('material', '')} "
                f"({p.get('startDate', '')}〜{p.get('endDate', '')} / "
                f"{self._format_duration(p.get('hours', 0), p.get('minutes', 0))} / "
                f"{p.get('status', '')})"
            )
            for p in self.study_plans
            if 'id' in p
        }

    def _build_material_progress_rows(self) -> list[dict]:
        planned_mins_by_mat: dict[str, int] = {}
        count_by_mat: dict[str, int] = {}
        done_count_by_mat: dict[str, int] = {}
        actual_mins_by_mat: dict[str, int] = {}

        for plan in self.study_plans:
            mat = plan.get('material') or '一般'
            mins = self._plan_minutes(plan)
            planned_mins_by_mat[mat] = planned_mins_by_mat.get(mat, 0) + mins
            count_by_mat[mat] = count_by_mat.get(mat, 0) + 1
            if plan.get('status') == '完了':
                done_count_by_mat[mat] = done_count_by_mat.get(mat, 0) + 1

        for log in self.study_logs:
            mat = log.get('material') or '一般'
            mins = max(0, int(log.get('hours') or 0)) * 60 + max(0, min(59, int(log.get('minutes') or 0)))
            actual_mins_by_mat[mat] = actual_mins_by_mat.get(mat, 0) + mins

        all_materials = sorted(set(planned_mins_by_mat) | set(actual_mins_by_mat))
        rows: list[dict] = []
        for mat in all_materials:
            p_mins = planned_mins_by_mat.get(mat, 0)
            a_mins = actual_mins_by_mat.get(mat, 0)
            rate = round((a_mins / p_mins) * 100) if p_mins > 0 else (100 if a_mins > 0 else 0)
            rows.append(
                {
                    'material': mat,
                    'planCount': f"{done_count_by_mat.get(mat, 0)} / {count_by_mat.get(mat, 0)} 件完了",
                    'plannedLabel': self._format_duration_from_minutes(p_mins),
                    'actualLabel': self._format_duration_from_minutes(a_mins),
                    'plannedHoursNum': round(p_mins / 60, 1),
                    'actualHoursNum': round(a_mins / 60, 1),
                    'achievementRate': f'{rate}%',
                }
            )
        return rows

    def _filtered_plans(self, keyword: str, material: str, status: str) -> list[dict]:
        q = keyword.strip().lower()
        rows: list[dict] = []
        for item in self.study_plans:
            if material != 'すべて' and item.get('material') != material:
                continue
            if status != 'すべて' and item.get('status') != status:
                continue
            if q:
                haystack = f"{item.get('material', '')} {item.get('memo', '')}".lower()
                if q not in haystack:
                    continue
            start_d = item.get('startDate', '-')
            end_d = item.get('endDate', '-')
            rows.append(
                {
                    'id': item['id'],
                    'startDate': start_d,
                    'endDate': end_d,
                    'period': f'{start_d} 〜 {end_d}',
                    'material': item['material'],
                    'materialTitle': self.material_titles.get(item['material'], ''),
                    'plannedDuration': self._format_duration(item.get('hours', 0), item.get('minutes', 0)),
                    'status': item['status'],
                    'memo': item.get('memo', ''),
                }
            )
        rows.sort(key=lambda r: (r['startDate'], r['endDate']))
        return rows

    def _render_planner_section(self) -> None:
        filter_state = {'keyword': '', 'material': 'すべて', 'status': 'すべて'}
        pending_delete_ids: list[int] = []
        editing_id = {'value': None}
        burndown_selected_ids: list[int] = [p['id'] for p in self.study_plans if 'id' in p]

        columns = [
            {'name': 'period', 'label': '学習期間（開始 〜 終了）', 'field': 'period', 'align': 'left', 'sortable': True},
            {'name': 'material', 'label': '教材', 'field': 'material', 'align': 'left', 'sortable': True},
            {'name': 'materialTitle', 'label': '教材名', 'field': 'materialTitle', 'align': 'left'},
            {'name': 'plannedDuration', 'label': '学習予定時間', 'field': 'plannedDuration', 'align': 'right', 'sortable': True},
            {'name': 'status', 'label': '状態', 'field': 'status', 'align': 'center', 'sortable': True},
            {'name': 'memo', 'label': 'メモ', 'field': 'memo', 'align': 'left'},
        ]

        summary_columns = [
            {'name': 'material', 'label': '教材', 'field': 'material', 'align': 'left', 'sortable': True},
            {'name': 'planCount', 'label': '計画消化', 'field': 'planCount', 'align': 'center', 'sortable': True},
            {'name': 'plannedLabel', 'label': '予定時間', 'field': 'plannedLabel', 'align': 'right', 'sortable': True},
            {'name': 'actualLabel', 'label': '実績時間', 'field': 'actualLabel', 'align': 'right', 'sortable': True},
            {'name': 'achievementRate', 'label': '時間達成率', 'field': 'achievementRate', 'align': 'right', 'sortable': True},
        ]

        def sync_burndown_selection() -> None:
            valid_ids = [p['id'] for p in self.study_plans if 'id' in p]
            valid_set = set(valid_ids)
            burndown_selected_ids[:] = [pid for pid in burndown_selected_ids if pid in valid_set]

        @ui.refreshable
        def summary_cards() -> None:
            total_minutes = sum(self._plan_minutes(p) for p in self.study_plans)
            completed_count = sum(1 for p in self.study_plans if p.get('status') == '完了')
            with ui.grid(columns=3).classes('w-full gap-3 mb-4'):
                with ui.card().classes('p-3'):
                    ui.label('登録計画数').classes('text-xs text-gray-500')
                    ui.label(f'{len(self.study_plans)} 件').classes('text-2xl font-bold')
                with ui.card().classes('p-3'):
                    ui.label('完了済み').classes('text-xs text-gray-500')
                    ui.label(f'{completed_count} / {len(self.study_plans)} 件').classes('text-2xl font-bold')
                with ui.card().classes('p-3'):
                    ui.label('合計学習予定時間').classes('text-xs text-gray-500')
                    ui.label(self._format_duration_from_minutes(total_minutes)).classes('text-2xl font-bold')

        @ui.refreshable
        def burndown_card() -> None:
            sync_burndown_selection()
            selected_set = set(burndown_selected_ids)
            bd_labels, bd_ideal, bd_actual = self._build_burndown_series(selected_set)
            selected_total_mins = sum(
                self._plan_minutes(p) for p in self.study_plans if p.get('id') in selected_set
            )

            def select_all_plans() -> None:
                burndown_selected_ids[:] = [p['id'] for p in self.study_plans if 'id' in p]
                burndown_card.refresh()

            def clear_all_plans() -> None:
                burndown_selected_ids.clear()
                burndown_card.refresh()

            def on_plan_select_change(e) -> None:
                raw_values = e.value or []
                burndown_selected_ids[:] = [int(v) for v in raw_values]
                burndown_card.refresh()

            with ui.card().classes('w-full p-4 gap-3 mb-4'):
                with ui.row().classes('items-center justify-between w-full flex-wrap gap-2'):
                    with ui.column().classes('gap-0'):
                        ui.label('バーンダウンチャート（残り学習予定時間）').classes('text-lg font-bold')
                        ui.label(
                            f"対象計画: {len(burndown_selected_ids)} / {len(self.study_plans)} 件（対象予定合計: {self._format_duration_from_minutes(selected_total_mins)}）"
                        ).classes('text-xs text-gray-500')
                    with ui.row().classes('gap-2'):
                        ui.button('全選択', icon='done_all', on_click=select_all_plans).props('dense outline')
                        ui.button('選択解除', icon='clear_all', on_click=clear_all_plans).props('dense outline')

                ui.select(
                    options=self._plan_select_options(),
                    label='表示する学習計画を選択（複数選択可）',
                    value=list(burndown_selected_ids),
                    multiple=True,
                    on_change=on_plan_select_change,
                ).props('outlined dense use-chips clearable').classes('w-full')

                ui.highchart(
                    {
                        'chart': {'type': 'line', 'height': 280},
                        'title': {'text': ''},
                        'xAxis': {'categories': bd_labels, 'title': {'text': '日付'}},
                        'yAxis': {'min': 0, 'title': {'text': '残り予定時間（h）'}},
                        'tooltip': {'shared': True, 'valueSuffix': ' h'},
                        'series': [
                            {
                                'name': '理想残時間',
                                'data': bd_ideal,
                                'color': '#90a4ae',
                                'dashStyle': 'Dash',
                                'marker': {'enabled': False},
                            },
                            {
                                'name': '現在残時間（完了反映）',
                                'data': bd_actual,
                                'color': '#3874c8',
                                'lineWidth': 3,
                            },
                        ],
                    }
                ).classes('w-full')

        @ui.refreshable
        def progress_visuals() -> None:
            mat_rows = self._build_material_progress_rows()
            categories = [r['material'] for r in mat_rows]
            planned_series = [r['plannedHoursNum'] for r in mat_rows]
            actual_series = [r['actualHoursNum'] for r in mat_rows]

            status_counts = {
                '未着手': sum(1 for p in self.study_plans if p.get('status') == '未着手'),
                '進行中': sum(1 for p in self.study_plans if p.get('status') == '進行中'),
                '完了': sum(1 for p in self.study_plans if p.get('status') == '完了'),
            }

            if self.settings.get('show_burndown_on_planner', True):
                burndown_card()

            with ui.grid(columns=2).classes('w-full gap-4 mb-4'):
                with ui.card().classes('p-4 gap-2'):
                    ui.label('教材別 予定 vs 実績時間（時間）').classes('text-lg font-bold')
                    ui.highchart(
                        {
                            'chart': {'type': 'column', 'height': 260},
                            'title': {'text': ''},
                            'xAxis': {'categories': categories},
                            'yAxis': {'min': 0, 'title': {'text': '時間（h）'}},
                            'tooltip': {'shared': True, 'valueSuffix': ' h'},
                            'plotOptions': {'column': {'borderRadius': 4}},
                            'series': [
                                {'name': '学習予定', 'data': planned_series, 'color': '#3874c8'},
                                {'name': '学習実績', 'data': actual_series, 'color': '#2e7d32'},
                            ],
                        }
                    ).classes('w-full')

                with ui.card().classes('p-4 gap-2'):
                    ui.label('計画ステータスの内訳').classes('text-lg font-bold')
                    ui.highchart(
                        {
                            'chart': {'type': 'bar', 'height': 260},
                            'title': {'text': ''},
                            'xAxis': {'categories': ['未着手', '進行中', '完了']},
                            'yAxis': {'min': 0, 'allowDecimals': False, 'title': {'text': '件数'}},
                            'legend': {'enabled': False},
                            'plotOptions': {'bar': {'borderRadius': 4, 'colorByPoint': True}},
                            'colors': ['#90a4ae', '#1e88e5', '#43a047'],
                            'series': [
                                {
                                    'name': '件数',
                                    'data': [
                                        status_counts['未着手'],
                                        status_counts['進行中'],
                                        status_counts['完了'],
                                    ],
                                }
                            ],
                        }
                    ).classes('w-full')

            with ui.card().classes('w-full p-4 gap-2 mb-4'):
                ui.label('教材別 進捗集計表').classes('text-lg font-bold')
                ui.table(
                    columns=summary_columns,
                    rows=mat_rows,
                    row_key='material',
                ).classes('w-full')

        def refresh_all() -> None:
            self.reload()
            sync_burndown_selection()
            options = self._material_options()
            material_select.options = options
            if filter_state['material'] not in options:
                filter_state['material'] = 'すべて'
                material_select.value = 'すべて'
            material_select.update()
            table.rows = self._filtered_plans(
                filter_state['keyword'],
                filter_state['material'],
                filter_state['status'],
            )
            table.selected = []
            table.update()
            summary_cards.refresh()
            progress_visuals.refresh()

        def validate_dates(start_str: str, end_str: str) -> bool:
            if start_str and end_str and end_str < start_str:
                ui.notify('終了日は開始日以降の日付を指定してください', type='warning')
                return False
            return True

        # --- 計画追加ダイアログ ---
        today_str = date.today().isoformat()
        with ui.dialog() as create_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('学習計画の追加').classes('text-lg font-bold')
            with ui.row().classes('w-full gap-2'):
                start_date_input = date_input('学習開始日', today_str)
                end_date_input = date_input('終了日', today_str)
            material_input = ui.select(
                options=self._dialog_material_options(),
                label='教材（note フォルダの学習教材）',
            ).props('outlined dense').classes('w-full')
            ui.label('学習予定時間').classes('text-sm text-gray-600 -mb-1')
            with ui.row().classes('w-full gap-2'):
                hours_input = ui.number(label='時間', value=1, min=0, max=200, step=1).classes('flex-1')
                minutes_input = ui.number(label='分', value=0, min=0, max=55, step=5).classes('flex-1')
            status_input = ui.select(list(PLAN_STATUSES), label='状態', value='未着手').classes('w-full')
            memo_input = ui.input(label='メモ', placeholder='例: 第3章の演習問題を解く').classes('w-full')

            def create_plan() -> None:
                ok, msg, created = add_study_plan(
                    self.user_id,
                    start_date=start_date_input.value or today_str,
                    end_date=end_date_input.value or start_date_input.value or today_str,
                    material=material_input.value or '',
                    hours=int(hours_input.value or 0),
                    minutes=int(minutes_input.value or 0),
                    status=status_input.value or '未着手',
                    memo=memo_input.value or '',
                )
                if not ok or not created:
                    ui.notify(msg, type='warning')
                    return
                burndown_selected_ids.append(int(created['id']))
                memo_input.value = ''
                refresh_all()
                create_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=create_dialog.close).props('flat')
                ui.button('追加', on_click=create_plan)

        def open_create_dialog() -> None:
            opts = self._dialog_material_options()
            if not opts:
                ui.notify('教材がありません。note フォルダに Markdown ファイルを置くと教材として選べます。', type='warning')
                return
            value = material_input.value if material_input.value in opts else next(iter(opts))
            material_input.set_options(opts, value=value)
            create_dialog.open()

        # --- 計画編集ダイアログ ---
        with ui.dialog() as edit_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('学習計画の編集').classes('text-lg font-bold')
            with ui.row().classes('w-full gap-2'):
                edit_start_date = date_input('学習開始日')
                edit_end_date = date_input('終了日')
            edit_material = ui.select(
                options=self._dialog_material_options(),
                label='教材（note フォルダの学習教材）',
            ).props('outlined dense').classes('w-full')
            ui.label('学習予定時間').classes('text-sm text-gray-600 -mb-1')
            with ui.row().classes('w-full gap-2'):
                edit_hours = ui.number(label='時間', min=0, max=200, step=1).classes('flex-1')
                edit_minutes = ui.number(label='分', min=0, max=55, step=5).classes('flex-1')
            edit_status = ui.select(list(PLAN_STATUSES), label='状態').classes('w-full')
            edit_memo = ui.input(label='メモ').classes('w-full')

            def save_edit() -> None:
                target_id = editing_id['value']
                if target_id is None:
                    return
                ok, msg, _ = update_study_plan(
                    self.user_id,
                    plan_id=int(target_id),
                    start_date=edit_start_date.value or '',
                    end_date=edit_end_date.value or '',
                    material=edit_material.value or '',
                    hours=int(edit_hours.value or 0),
                    minutes=int(edit_minutes.value or 0),
                    status=edit_status.value or '未着手',
                    memo=edit_memo.value or '',
                )
                if not ok:
                    ui.notify(msg, type='warning')
                    return
                refresh_all()
                edit_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=edit_dialog.close).props('flat')
                ui.button('保存', on_click=save_edit)

        def open_edit_dialog() -> None:
            if not table.selected:
                ui.notify('編集する計画を1件選択してください', type='warning')
                return
            selected_id = table.selected[0]['id']
            target = next((item for item in self.study_plans if item['id'] == selected_id), None)
            if not target:
                return
            editing_id['value'] = selected_id
            edit_material.set_options(self._dialog_material_options(target['material']), value=target['material'])
            edit_start_date.value = target.get('startDate', '')
            edit_end_date.value = target.get('endDate', '')
            edit_hours.value = target['hours']
            edit_minutes.value = target['minutes']
            edit_status.value = target['status']
            edit_memo.value = target.get('memo', '')
            edit_dialog.open()

        # --- 削除確認ダイアログ ---
        with ui.dialog() as delete_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('学習計画の削除確認').classes('text-lg font-bold')
            delete_message = ui.label('').classes('text-sm text-gray-700')

            def confirm_delete() -> None:
                if not pending_delete_ids:
                    delete_dialog.close()
                    return
                ids_set = set(pending_delete_ids)
                ok, msg = delete_study_plans(self.user_id, pending_delete_ids)
                pending_delete_ids.clear()
                if not ok:
                    ui.notify(msg, type='warning')
                    delete_dialog.close()
                    return
                burndown_selected_ids[:] = [pid for pid in burndown_selected_ids if pid not in ids_set]
                refresh_all()
                delete_dialog.close()
                ui.notify(msg, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=delete_dialog.close).props('flat')
                ui.button('削除する', color='negative', on_click=confirm_delete)

        def open_delete_dialog() -> None:
            if not table.selected:
                ui.notify('削除する計画を選択してください', type='warning')
                return
            ids = [row['id'] for row in table.selected if 'id' in row]
            if not ids:
                return
            pending_delete_ids[:] = ids
            if len(table.selected) == 1:
                row = table.selected[0]
                delete_message.text = f"「{row['period']}（{row['material']}）」の計画を削除しますか？"
            else:
                delete_message.text = f"選択した {len(table.selected)} 件の学習計画を削除しますか？"
            delete_dialog.open()

        summary_cards()
        progress_visuals()

        with ui.card().classes('w-full p-4 gap-4'):
            with ui.row().classes('items-center justify-between w-full flex-wrap gap-3'):
                with ui.row().classes('items-center gap-3 flex-wrap flex-1'):
                    search_input = ui.input(
                        label='検索',
                        placeholder='教材・メモで検索',
                        on_change=lambda e: (filter_state.update({'keyword': e.value or ''}), refresh_all()),
                    ).props('clearable outlined dense').classes('min-w-56')
                    with search_input.add_slot('prepend'):
                        ui.icon('search')

                    material_select = ui.select(
                        options=self._material_options(),
                        label='教材',
                        value='すべて',
                        on_change=lambda e: (filter_state.update({'material': e.value or 'すべて'}), refresh_all()),
                    ).props('outlined dense').classes('w-36')

                    ui.toggle(
                        ['すべて', '未着手', '進行中', '完了'],
                        value='すべて',
                        on_change=lambda e: (filter_state.update({'status': e.value or 'すべて'}), refresh_all()),
                    ).props('dense')

                with ui.row().classes('gap-2 flex-wrap'):
                    ui.button('計画を追加', icon='add', on_click=open_create_dialog)
                    ui.button('編集', icon='edit', on_click=open_edit_dialog).props('outline')
                    ui.button('削除', icon='delete', on_click=open_delete_dialog).props('outline color=negative')

            table = ui.table(
                columns=columns,
                rows=self._filtered_plans(
                    filter_state['keyword'],
                    filter_state['material'],
                    filter_state['status'],
                ),
                row_key='id',
                selection='single',
                pagination=8,
            ).classes('w-full')
            apply_table_density(table, self.settings)
            with table.add_slot('no-data'):
                ui.label('学習計画がありません。「計画を追加」から登録してください。').classes('text-gray-500')


@ui.page('/planner')
def planner_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    PlannerPage(user_id).render()