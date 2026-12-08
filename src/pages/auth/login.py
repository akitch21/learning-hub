# pages/auth/login.py
from nicegui import app, ui
from components.session import current_user_id, login, sanitize_next_path
from db.auth import authenticate_user


class LoginView:
    def render(self, next_param: str | None = None) -> None:
        if current_user_id() is not None:
            stored_next = app.storage.user.pop('next_path', None)
            ui.navigate.to(sanitize_next_path(next_param or stored_next, default='/dashboard'))
            return

        with ui.column().classes('w-screen min-h-screen items-center justify-center bg-slate-50 p-4'):
            with ui.card().classes('w-full max-w-md p-6 gap-4 shadow-md border border-slate-200 rounded-xl bg-white'):
                with ui.column().classes('gap-1'):
                    ui.label('ログイン').classes('text-2xl font-bold text-slate-800')
                    ui.label('学習アプリを利用するにはアカウント情報を入力してください。').classes(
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
                    placeholder='パスワードを入力',
                    password=True,
                    password_toggle_button=True,
                ).props('outlined dense').classes('w-full')
                with password_input.add_slot('prepend'):
                    ui.icon('lock').classes('text-slate-400')

                def handle_login() -> None:
                    ok, message, user = authenticate_user(
                        username_input.value or '',
                        password_input.value or '',
                    )
                    if not ok or not user:
                        ui.notify(message, type='negative')
                        return

                    login(user)
                    stored_next = app.storage.user.pop('next_path', None)
                    redirect_to = sanitize_next_path(next_param or stored_next, default='/dashboard')

                    ui.notify(message, type='positive')
                    ui.navigate.to(redirect_to)

                password_input.on('keydown.enter', lambda _: handle_login())

                ui.button(
                    'ログイン',
                    icon='login',
                    on_click=handle_login,
                ).classes('w-full mt-1').props('unelevated')

                ui.separator().classes('my-1')

                with ui.row().classes('w-full items-center justify-center gap-1 text-sm text-slate-600'):
                    ui.label('アカウントをお持ちでない方は')
                    ui.link('新規登録はこちら', '/register').classes('font-bold text-blue-600 no-underline hover:underline')


@ui.page('/login')
def login_page(next: str | None = None) -> None:
    LoginView().render(next_param=next)