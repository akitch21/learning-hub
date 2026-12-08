# src/components/layout/member_layout.py
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from nicegui import ui
from components.session import (
    current_user_id,
    current_username,
    logout,
    redirect_to_login_with_next,
    sanitize_next_path,  # noqa: F401  既存コードからの import 互換のため
)
from components.page_help import COMMON_HELP, COMMON_TIPS, PageHelp, help_for_path
from components.study_timer_dialog import StudyTimer
from db.settings_repo import load_settings, save_settings

NAV_ITEMS = (
    ('dashboard', 'ダッシュボード', '/dashboard'),
    ('edit_note', '学習記録', '/study_log'),
    ('task_alt', 'TODO', '/todo'),
    ('book', 'ノート', '/notebook'),
    ('menu_book', '学習教材', '/learning_materials'),
    ('calendar_month', '計画表', '/planner'),
)
# サイドバーの一番下（フッター）に置く項目
FOOTER_NAV_ITEMS = (
    ('settings', '設定', '/setting'),
)
SIDEBAR_WIDTH = 220  # 一番長い項目「ダッシュボード」が収まる幅


@dataclass
class MemberContext:
    user_id: int
    username: str
    settings: dict = field(default_factory=dict)


def _has_active_user() -> bool:
    return current_user_id() is not None


def _format_current_clock() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _logout_and_redirect() -> None:
    logout()
    ui.navigate.to('/login')


def _build_info_dialog(page_help: PageHelp) -> ui.dialog:
    """インフォメーション（この画面の使い方）のダイアログ。"""

    def section(title: str, items: tuple[str, ...], ordered: bool = False) -> None:
        if not items:
            return
        ui.label(title).classes('text-sm font-bold text-gray-800 mt-3')
        with ui.column().classes('gap-1 w-full'):
            for i, item in enumerate(items, start=1):
                with ui.row().classes('gap-2 no-wrap items-start w-full'):
                    ui.label(f'{i}.' if ordered else '・').classes('text-sm text-gray-500 shrink-0 w-4')
                    ui.label(item).classes('text-sm text-gray-700')

    with ui.dialog() as dialog, ui.card().classes('p-0 gap-0 w-full max-w-xl'):
        with ui.row().classes('items-center justify-between w-full px-5 pt-4 no-wrap'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('info', color='primary')
                ui.label(page_help.title).classes('text-lg font-bold')
            ui.button(icon='close', on_click=dialog.close).props('flat round dense')
        with ui.scroll_area().classes('w-full').style('height: min(70vh, 560px)'):
            with ui.column().classes('w-full gap-0 px-5 pb-5'):
                ui.label(page_help.summary).classes('text-sm text-gray-700')
                section('この画面でできること', page_help.features)
                section('使い方', page_help.steps, ordered=True)
                section('ヒント', page_help.tips)

                ui.separator().classes('my-4')
                ui.label('画面右上のボタン').classes('text-sm font-bold text-gray-800')
                with ui.column().classes('gap-2 w-full mt-1'):
                    for icon, text in COMMON_HELP:
                        with ui.row().classes('gap-2 no-wrap items-start w-full'):
                            ui.icon(icon, size='xs').classes('text-gray-600 mt-0.5 shrink-0')
                            ui.label(text).classes('text-sm text-gray-700')
                section('ほかの画面でも使える操作', COMMON_TIPS)
    return dialog


@contextmanager
def member_layout(title: str = '学習アプリ', info_text: str = '学習アプリの各機能を利用できます。'):
    """ログイン必須ページの共通レイアウト。with ... as ctx で MemberContext（未ログイン時は None）を受け取れる。"""
    user_id = current_user_id()
    if user_id is None:
        redirect_to_login_with_next()
        yield None
        return

    settings = load_settings(user_id)
    ctx = MemberContext(user_id=user_id, username=current_username() or '', settings=settings)

    ui.add_head_html('''
        <style>
            .nav-link { font-size: 18px !important; line-height: 1.7; text-decoration: none; }
            .nav-link:hover { opacity: 0.75; }
        </style>
    ''')

    info_dialog = _build_info_dialog(help_for_path(ui.context.client.request.url.path, info_text))

    study_timer = StudyTimer(
        user_id=user_id,
        default_minutes=int(settings.get('default_timer_minutes') or 25),
        show_in_header=bool(settings.get('show_timer_in_header', True)),
    )

    clock_state = {'visible': bool(settings.get('show_clock_in_header', True))}

    with ui.header(elevated=True).style('background-color: #3874c8').classes('items-center justify-between px-4'):
        ui.button(on_click=lambda: left_drawer.toggle(), icon='menu').props('flat color=white')
        ui.label(title).classes('text-lg font-bold')

        with ui.row().classes('items-center gap-2 no-wrap'):
            # 使用中のタイマー（ページを移動しても継続）
            study_timer.render_header_display()

            clock_label = ui.label(_format_current_clock()).classes('text-sm font-mono text-white whitespace-nowrap')
            clock_label.set_visibility(clock_state['visible'])

            def toggle_clock_visibility() -> None:
                clock_state['visible'] = not clock_state['visible']
                save_settings(user_id, {'show_clock_in_header': clock_state['visible']})
                clock_label.set_visibility(clock_state['visible'])
                if clock_state['visible']:
                    clock_label.text = _format_current_clock()
                    toggle_clock_btn.props('icon=schedule')
                else:
                    toggle_clock_btn.props('icon=visibility_off')

            toggle_clock_btn = ui.button(
                on_click=toggle_clock_visibility,
                icon='schedule' if clock_state['visible'] else 'visibility_off',
            ).props('flat round color=white size=sm')
            toggle_clock_btn.tooltip('現在時刻の表示／非表示')

            ui.button(on_click=study_timer.dialog.open, icon='timer').props('flat round color=white').tooltip('学習タイマー')
            ui.button(on_click=info_dialog.open, icon='info').props('flat round color=white').tooltip('この画面の使い方')
            ui.label(ctx.username).classes('text-sm text-white hidden sm:block')

    def update_clock() -> None:
        if clock_state['visible']:
            clock_label.text = _format_current_clock()

    ui.timer(1.0, update_clock)

    with ui.left_drawer().style('background-color: #ebf1fa').props(f'bordered width={SIDEBAR_WIDTH}') as left_drawer:
        with ui.column().classes('w-full h-full gap-0 no-wrap'):
            ui.label('メニュー').classes('font-bold text-2xl mb-4')
            with ui.grid().classes('grid-cols-[auto_1fr] items-center gap-x-3 gap-y-3 w-full'):
                for icon, label, path in NAV_ITEMS:
                    ui.icon(icon, size='sm')
                    ui.link(label, path).classes('nav-link')

            ui.space()

            # フッター：設定・ログアウト
            with ui.grid().classes(
                'grid-cols-[auto_1fr] items-center gap-x-3 gap-y-3 w-full pt-4 mt-4 border-t border-blue-200'
            ):
                for icon, label, path in FOOTER_NAV_ITEMS:
                    ui.icon(icon, size='sm')
                    ui.link(label, path).classes('nav-link')
                ui.icon('logout', size='sm')
                ui.link('ログアウト', '#').on('click', lambda _: _logout_and_redirect()).classes('nav-link')

    with ui.page_scroller(position='bottom-right', x_offset=20, y_offset=20):
        ui.button(icon='arrow_upward').props('round').tooltip('ページ上部へ')

    with ui.column().classes('w-full p-4'):
        yield ctx
