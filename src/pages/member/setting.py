# src/pages/member/setting.py
import asyncio
from nicegui import ui
from components.layout.member_layout import member_layout
from components.session import current_username, logout, require_user_id
from db.auth import change_user_password, delete_user_account
from db.settings_repo import DEFAULT_SETTINGS, load_settings, reset_settings, save_settings

REDIRECT_AFTER_DELETE = '/login'


def _get_target_username() -> str:
    return current_username() or ''


class SettingPage:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id

    def render(self) -> None:
        current_settings = load_settings(self.user_id)

        with member_layout('学習アプリ - 設定', info_text='表示名やタイマーの初期値、アカウント設定などを管理できます。') as ctx:
            if ctx is None:
                return
            target_username = _get_target_username()

            ui.label('設定').classes('text-4xl font-bold mb-4')

            with ui.column().classes('w-full max-w-3xl gap-4'):
                # --- ユーザー・表示設定 ---
                with ui.card().classes('w-full p-4 gap-3'):
                    ui.label('プロフィール・表示設定').classes('text-xl font-bold')
                    name_input = ui.input(
                        label='表示名（ダッシュボードの挨拶に表示）',
                        value=str(current_settings.get('user_name') or ''),
                        placeholder=f'未入力ならユーザー名（{target_username}）を表示',
                    ).props('outlined dense').classes('w-full max-w-md')

                    compact_switch = ui.switch(
                        'テーブルや一覧をコンパクトに表示する',
                        value=bool(current_settings.get('compact_table_rows')),
                    )
                    burndown_switch = ui.switch(
                        '学習計画表にバーンダウンチャートを表示する',
                        value=bool(current_settings.get('show_burndown_on_planner', True)),
                    )
                    timer_header_switch = ui.switch(
                        '使用中のタイマーを画面右上に表示する',
                        value=bool(current_settings.get('show_timer_in_header', True)),
                    )

                # --- タイマー・学習目標設定 ---
                with ui.card().classes('w-full p-4 gap-3'):
                    ui.label('タイマー・学習目標').classes('text-xl font-bold')
                    with ui.row().classes('gap-4 flex-wrap items-center'):
                        timer_minutes_input = ui.number(
                            label='タイマーの初期分数（分）',
                            value=int(current_settings.get('default_timer_minutes') or 25),
                            min=1,
                            max=180,
                            step=5,
                        ).props('outlined dense').classes('w-48')

                        daily_goal_input = ui.number(
                            label='1日の目標学習時間（時間）',
                            value=float(current_settings.get('daily_goal_hours') or 2.0),
                            min=0.5,
                            max=16.0,
                            step=0.5,
                        ).props('outlined dense').classes('w-52')

                # --- 表示・タイマー設定の保存／リセット（SQLite永続化） ---
                def save_settings() -> None:
                    new_settings = {
                        'user_name': (name_input.value or '').strip()[:30],
                        'default_timer_minutes': max(
                            1, min(180, int(timer_minutes_input.value or DEFAULT_SETTINGS['default_timer_minutes']))
                        ),
                        'daily_goal_hours': max(
                            0.5, min(16.0, float(daily_goal_input.value or DEFAULT_SETTINGS['daily_goal_hours']))
                        ),
                        'show_burndown_on_planner': bool(burndown_switch.value),
                        'compact_table_rows': bool(compact_switch.value),
                        'show_timer_in_header': bool(timer_header_switch.value),
                    }
                    save_settings(self.user_id, new_settings)
                    ui.notify('設定を保存しました（タイマーやヘッダーには次のページ表示から反映されます）', type='positive')

                def reset_settings() -> None:
                    defaults = reset_settings(self.user_id)
                    name_input.value = str(defaults['user_name'])
                    timer_minutes_input.value = int(defaults['default_timer_minutes'])
                    daily_goal_input.value = float(defaults['daily_goal_hours'])
                    burndown_switch.value = bool(defaults['show_burndown_on_planner'])
                    compact_switch.value = bool(defaults['compact_table_rows'])
                    timer_header_switch.value = bool(defaults['show_timer_in_header'])

                    ui.notify('設定を初期値に戻しました')

                with ui.row().classes('justify-end w-full gap-2'):
                    ui.button('初期値に戻す', icon='restart_alt', on_click=reset_settings).props('outline')
                    ui.button('設定を保存', icon='save', on_click=save_settings)

                # --- アカウントパスワードの変更 ---
                with ui.card().classes('w-full p-4 gap-3'):
                    ui.label('アカウントパスワードの変更').classes('text-xl font-bold')
                    ui.label(f"対象アカウント: {target_username or '未特定'}").classes(
                        'text-sm text-gray-600'
                    )

                    current_password_input = ui.input(
                        label='現在のパスワード',
                        password=True,
                        password_toggle_button=True,
                    ).props('outlined dense').classes('w-full max-w-md')

                    new_password_input = ui.input(
                        label='新しいパスワード（8文字以上）',
                        password=True,
                        password_toggle_button=True,
                    ).props('outlined dense').classes('w-full max-w-md')

                    confirm_password_input = ui.input(
                        label='新しいパスワード（確認用）',
                        password=True,
                        password_toggle_button=True,
                    ).props('outlined dense').classes('w-full max-w-md')

                    def change_password() -> None:
                        username = _get_target_username()
                        if not username:
                            ui.notify('対象ユーザーを特定できません。再ログインしてください。', type='warning')
                            return

                        ok, message = change_user_password(
                            username=username,
                            current_password=current_password_input.value or '',
                            new_password=new_password_input.value or '',
                            confirm_password=confirm_password_input.value or '',
                        )
                        if not ok:
                            ui.notify(message, type='warning')
                            return

                        current_password_input.value = ''
                        new_password_input.value = ''
                        confirm_password_input.value = ''
                        ui.notify(message, type='positive')

                    with ui.row().classes('justify-end w-full mt-1'):
                        ui.button('パスワードを変更', icon='lock_reset', on_click=change_password)

                # --- アカウント削除 ---
                async def execute_account_deletion(
                    confirm_phrase: str,
                    redirect_path: str = REDIRECT_AFTER_DELETE,
                ) -> None:
                    if (confirm_phrase or '').strip() != '削除する':
                        ui.notify('確認用に「削除する」と正確に入力してください', type='warning')
                        return

                    username = _get_target_username()
                    if not username:
                        ui.notify('対象ユーザーを特定できません', type='warning')
                        return

                    ok, message = delete_user_account(username)
                    if not ok:
                        ui.notify(message, type='warning')
                        return

                    logout()
                    confirm_phrase_input.value = ''
                    delete_account_dialog.close()
                    account_status_label.text = '状態: 削除済み'
                    account_status_label.classes('text-sm font-bold text-red-600', remove='text-gray-600')

                    ui.notify(f'{message}。移動します...', type='negative')
                    await asyncio.sleep(1.0)
                    ui.navigate.to(redirect_path)

                with ui.dialog() as delete_account_dialog, ui.card().classes('p-4 min-w-96 gap-3'):
                    ui.label('アカウント削除の最終確認').classes('text-lg font-bold text-red-600')
                    ui.label(
                        'アカウントを削除すると、学習記録・TODO・教材・ノート・計画・設定がすべて削除されます。元に戻すことはできません。'
                    ).classes('text-sm text-gray-700')
                    confirm_phrase_input = ui.input(
                        label='確認のため「削除する」と入力してください',
                        placeholder='削除する',
                    ).props('outlined dense').classes('w-full')

                    with ui.row().classes('justify-end w-full mt-2 gap-2'):
                        ui.button('キャンセル', on_click=delete_account_dialog.close).props('flat')
                        ui.button(
                            '完全に削除する',
                            icon='delete_forever',
                            color='negative',
                            on_click=lambda: execute_account_deletion(confirm_phrase_input.value or ''),
                        )

                def open_delete_account_dialog() -> None:
                    username = _get_target_username()
                    if not username:
                        ui.notify('対象ユーザーを特定できません', type='warning')
                        return
                    confirm_phrase_input.value = ''
                    delete_account_dialog.open()

                with ui.card().classes('w-full p-4 gap-3 border border-red-200'):
                    ui.label('アカウント削除').classes('text-xl font-bold text-red-600')
                    account_status_label = ui.label(
                        '状態: 有効' if target_username else '状態: 未確認'
                    ).classes('text-sm text-gray-600')
                    ui.label(
                        'アカウントを削除すると、登録したすべての学習データと設定が削除されます。'
                    ).classes('text-sm text-gray-700')

                    with ui.row().classes('justify-end w-full mt-1'):
                        ui.button(
                            'アカウントを削除',
                            icon='person_remove',
                            color='negative',
                            on_click=open_delete_account_dialog,
                        ).props('outline')


@ui.page('/setting')
def setting_page() -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    SettingPage(user_id).render()