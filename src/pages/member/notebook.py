# src/pages/member/notebook.py
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import require_user_id
from components.materials import GENERAL_MATERIAL, material_options
from db.notebook_repo import (
    create_notebook_record,
    delete_notebooks_by_ids,
    list_notebooks_with_stats,
    update_notebook_record,
)


class NotebookPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.notebooks: list[dict] = []
        self.reload()

    def reload(self) -> None:
        self.notebooks = list_notebooks_with_stats(self.user_id)

    def _dialog_material_options(self, extra: str | None = None) -> dict[str, str]:
        """作成・編集ダイアログの教材の選択肢（note フォルダの教材＋一般）。"""
        return material_options(self.user_id, include_general=True, current=extra)

    def render(self) -> None:
        with member_layout('学習アプリ - ノート', info_text='教材やテーマごとのノートブックを管理できます。') as ctx:
            if ctx is None:
                return
            ui.label('ノートブック一覧').classes('text-4xl font-bold mb-4')
            self._render_notebook_section()

    def _material_options(self) -> list[str]:
        materials = sorted({item.get('material', '') for item in self.notebooks if item.get('material')})
        return ['すべて', *materials]

    def _filtered_notebooks(self, keyword: str, material: str) -> list[dict]:
        q = keyword.strip().lower()
        result: list[dict] = []
        for item in self.notebooks:
            if material != 'すべて' and item.get('material') != material:
                continue
            if q:
                haystack = f"{item.get('bookName', '')} {item.get('material', '')}".lower()
                if q not in haystack:
                    continue
            result.append(item)
        return result

    def _render_notebook_section(self) -> None:
        search_state = {'keyword': '', 'material': 'すべて'}

        def refresh_grid() -> None:
            self.reload()
            options = self._material_options()
            material_select.options = options
            if search_state['material'] not in options:
                search_state['material'] = 'すべて'
                material_select.value = 'すべて'
            material_select.update()
            grid.options['rowData'] = self._filtered_notebooks(
                search_state['keyword'],
                search_state['material'],
            )
            grid.update()

        async def get_selected_rows() -> list[dict]:
            rows = await grid.get_selected_rows()
            return rows or []

        # --- 作成・編集ダイアログ（共通） ---
        editing_id: dict = {'value': None}
        with ui.dialog() as create_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            form_title = ui.label('新規ノートブック作成').classes('text-lg font-bold')
            book_name_input = ui.input(label='ブック名', placeholder='例: 第1章のまとめ').props(
                'outlined dense'
            ).classes('w-full')
            material_input = ui.select(
                options=self._dialog_material_options(),
                label='教材',
                value=GENERAL_MATERIAL,
            ).props('outlined dense').classes('w-full')

            def open_form(target: dict | None) -> None:
                editing_id['value'] = target['id'] if target else None
                form_title.text = 'ノートブックの編集' if target else '新規ノートブック作成'
                material_input.set_options(
                    self._dialog_material_options(target['material'] if target else None),
                    value=target['material'] if target else GENERAL_MATERIAL,
                )
                book_name_input.value = target['bookName'] if target else ''
                create_dialog.open()

            def create_notebook() -> None:
                if editing_id['value'] is None:
                    ok, message, _ = create_notebook_record(
                        self.user_id,
                        book_name=book_name_input.value or '',
                        material=material_input.value or GENERAL_MATERIAL,
                    )
                else:
                    ok, message = update_notebook_record(
                        self.user_id,
                        int(editing_id['value']),
                        book_name=book_name_input.value or '',
                        material=material_input.value or GENERAL_MATERIAL,
                    )
                if not ok:
                    ui.notify(message, type='warning')
                    return
                refresh_grid()
                create_dialog.close()
                ui.notify(message, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=create_dialog.close).props('flat')
                ui.button('保存', on_click=create_notebook)

        async def open_edit_dialog() -> None:
            selected = await get_selected_rows()
            if len(selected) != 1:
                ui.notify('編集するノートブックを1件選択してください', type='warning')
                return
            open_form(selected[0])

        # --- 削除確認ダイアログ ---
        pending_delete_ids: list[int] = []

        with ui.dialog() as delete_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
            ui.label('ノートブックの削除確認').classes('text-lg font-bold')
            delete_message = ui.label('').classes('text-sm text-gray-700')

            def confirm_delete() -> None:
                if not pending_delete_ids:
                    delete_dialog.close()
                    return
                ok, message = delete_notebooks_by_ids(self.user_id, pending_delete_ids)
                pending_delete_ids.clear()
                if not ok:
                    ui.notify(message, type='warning')
                    delete_dialog.close()
                    return

                refresh_grid()
                delete_dialog.close()
                ui.notify(message, type='positive')

            with ui.row().classes('justify-end w-full mt-2 gap-2'):
                ui.button('キャンセル', on_click=delete_dialog.close).props('flat')
                ui.button('削除する', color='negative', on_click=confirm_delete)

        async def open_delete_dialog() -> None:
            selected = await get_selected_rows()
            if not selected:
                ui.notify('削除するノートブックを選択してください', type='warning')
                return
            selected_ids = [int(row['id']) for row in selected if 'id' in row]
            if not selected_ids:
                return
            pending_delete_ids[:] = selected_ids
            if len(selected) == 1:
                book_name = selected[0].get('bookName', '選択したノートブック')
                delete_message.text = f"「{book_name}」を削除しますか？この操作は元に戻せません。"
            else:
                delete_message.text = f"選択した {len(selected)} 件のノートブックを削除しますか？この操作は元に戻せません。"
            delete_dialog.open()

        async def open_selected_notebook() -> None:
            selected = await get_selected_rows()
            if not selected:
                ui.notify('開くノートブックを1件選択してください', type='warning')
                return
            target = selected[0]
            book_id = target.get('id')
            if book_id is None:
                ui.notify('ノートブックIDが見つかりません', type='warning')
                return
            ui.navigate.to(f'/notebook/{book_id}')

        def on_keyword_change(e) -> None:
            search_state['keyword'] = e.value or ''
            refresh_grid()

        def on_material_change(e) -> None:
            search_state['material'] = e.value or 'すべて'
            refresh_grid()

        # --- 検索バー＋操作ボタン ---
        with ui.row().classes('items-center justify-between w-full flex-wrap gap-3 mb-3'):
            with ui.row().classes('items-center gap-3 flex-wrap flex-1'):
                search_input = ui.input(
                    label='検索',
                    placeholder='ブック名・教材で検索',
                    on_change=on_keyword_change,
                ).props('clearable outlined dense').classes('min-w-64')
                with search_input.add_slot('prepend'):
                    ui.icon('search')

                material_select = ui.select(
                    options=self._material_options(),
                    label='教材',
                    value='すべて',
                    on_change=on_material_change,
                ).props('outlined dense').classes('w-40')

            with ui.row().classes('gap-2 flex-wrap'):
                ui.button('新規作成', icon='add', on_click=lambda: open_form(None))
                ui.button('開く', icon='open_in_new', on_click=open_selected_notebook).props('outline')
                ui.button('編集', icon='edit', on_click=open_edit_dialog).props('outline')
                ui.button('削除', icon='delete', on_click=open_delete_dialog).props('outline color=negative')

        grid = ui.aggrid(
            {
                'columnDefs': [
                    {'headerName': 'ブック名', 'field': 'bookName', 'flex': 2, 'sortable': True, 'filter': True},
                    {'headerName': '教材', 'field': 'material', 'flex': 1, 'sortable': True, 'filter': True},
                    {'headerName': 'ノート数', 'field': 'noteCount', 'width': 120, 'sortable': True},
                    {'headerName': '最終更新日', 'field': 'updatedAt', 'width': 150, 'sortable': True},
                ],
                'rowData': self._filtered_notebooks(
                    search_state['keyword'],
                    search_state['material'],
                ),
                'rowSelection': 'multiple',
                'defaultColDef': {'resizable': True},
                'domLayout': 'autoHeight',
                'pagination': True,
                'paginationPageSize': 15,
                'overlayNoRowsTemplate': 'ノートブックがありません。「新規作成」から作成してください。',
            }
        ).classes('w-full h-[340px]')
        grid.on('cellDoubleClicked', lambda e: ui.navigate.to(f"/notebook/{e.args['data']['id']}"))


@ui.page('/notebook')
def notebook_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    NotebookPage(user_id).render()