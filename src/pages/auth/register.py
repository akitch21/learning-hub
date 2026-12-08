# pages/auth/register.py
from nicegui import ui
from db.auth import register_user


class RegisterView:
    def render(self) -> None:
        with ui.column().classes('w-screen min-h-screen items-center justify-center bg-slate-50 p-4'):
            with ui.card().classes('w-full max-w-md p-6 gap-4 shadow-md border border-slate-200 rounded-xl bg-white'):
                with ui.column().classes('gap-1'):
                    ui.label('新規登録').classes('text-2xl font-bold text-slate-800')
                    ui.label('新しいアカウントを作成して学習を始めましょう。').classes(
                        'text-sm text-slate-500'
                    )

                username_input = ui.input(
                    label='ユーザーネーム',
                    placeholder='ユーザーネームを入力',
                ).props('outlined dense').classes('w-full')
                with username_input.add_slot('prepend'):
                    ui.icon('person').classes('text-slate-400')

                password_input = ui.input(
                    label='パスワード',
                    placeholder='8文字以上で入力',
                    password=True,
                    password_toggle_button=True,
                ).props('outlined dense').classes('w-full')
                with password_input.add_slot('prepend'):
                    ui.icon('lock').classes('text-slate-400')

                confirm_password_input = ui.input(
                    label='確認用パスワード',
                    placeholder='もう一度パスワードを入力',
                    password=True,
                    password_toggle_button=True,
                ).props('outlined dense').classes('w-full')
                with confirm_password_input.add_slot('prepend'):
                    ui.icon('lock_reset').classes('text-slate-400')

                def handle_register() -> None:
                    pw = password_input.value or ''
                    confirm_pw = confirm_password_input.value or ''
                    if pw != confirm_pw:
                        ui.notify('パスワードと確認用パスワードが一致しません', type='warning')
                        return

                    ok, message = register_user(username_input.value or '', pw)
                    if not ok:
                        ui.notify(message, type='warning')
                        return

                    ui.notify(message, type='positive')
                    ui.navigate.to('/login')

                confirm_password_input.on('keydown.enter', lambda _: handle_register())

                ui.button(
                    '新規登録',
                    icon='person_add',
                    on_click=handle_register,
                ).classes('w-full mt-1').props('unelevated')

                ui.separator().classes('my-1')

                with ui.row().classes('w-full items-center justify-center gap-1 text-sm text-slate-600'):
                    ui.label('すでにアカウントをお持ちの方は')
                    ui.link('ログインはこちら', '/login').classes('font-bold text-blue-600 no-underline hover:underline')


@ui.page('/register')
def register_page() -> None:
    RegisterView().render()