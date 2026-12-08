# src/components/study_timer_dialog.py
"""学習タイマー（ストップウォッチ／カウントダウン）。

状態は「開始時刻＋それまでの累積秒数」として app.storage.user に保存し、表示のたびに現在時刻から計算する。
そのため、ページ遷移・再読み込み・アプリ再起動をまたいでもタイマーは止まらずに継続する。
"""
import time
from datetime import date
from typing import Any
from nicegui import app, ui
from components.materials import GENERAL_MATERIAL, material_options
from db.settings_repo import save_settings
from db.study_log_repo import add_study_log

MAX_COUNTDOWN_MINUTES = 180


def _format_mmss(total_seconds: float) -> str:
    safe_sec = max(0, int(total_seconds))
    mins, secs = divmod(safe_sec, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f'{hours:02d}:{mins:02d}:{secs:02d}'
    return f'{mins:02d}:{secs:02d}'


def _seconds_to_hm(total_seconds: float, min_one_minute_if_positive: bool = True) -> tuple[int, int]:
    sec = max(0, int(total_seconds))
    if sec == 0:
        return 0, 0
    total_mins = sec // 60
    if min_one_minute_if_positive and total_mins == 0:
        total_mins = 1
    return divmod(total_mins, 60)


def _build_material_options(user_id: int) -> dict[str, str]:
    """note フォルダの教材＋一般。"""
    return material_options(user_id, include_general=True)


def _append_study_log(user_id: int, material_code: str, elapsed_seconds: float, memo_prefix: str) -> bool:
    hours, minutes = _seconds_to_hm(elapsed_seconds, min_one_minute_if_positive=True)
    if hours == 0 and minutes == 0:
        ui.notify('記録できる計測時間がありません（0分）', type='warning')
        return False

    memo = f'{memo_prefix}（{hours}時間{minutes}分）' if hours > 0 else f'{memo_prefix}（{minutes}分）'
    ok, message, _ = add_study_log(
        user_id=user_id,
        material=material_code or GENERAL_MATERIAL,
        section='タイマー学習',
        hours=hours,
        minutes=minutes,
        memo=memo,
        log_date=date.today().isoformat(),
    )
    if not ok:
        ui.notify(message, type='warning')
        return False
    ui.notify(f'{material_code} に {hours}時間{minutes}分 を学習記録へ追加しました', type='positive')
    return True


class TimerStore:
    """タイマー状態の保存と計算。値は毎回 app.storage.user から読むので、別タブとも同期する。"""

    def __init__(self, user_id: int, default_minutes: int) -> None:
        self.key = f'study_timer:{user_id}'
        initial = max(1, min(MAX_COUNTDOWN_MINUTES, int(default_minutes or 25))) * 60
        self._defaults: dict[str, Any] = {
            'material': None,
            'sw_accum': 0.0,          # ストップウォッチ：一時停止までの累積秒
            'sw_started_at': None,    # ストップウォッチ：計測中なら開始時刻（epoch秒）
            'cd_initial': initial,    # カウントダウン：設定秒数
            'cd_accum': 0.0,          # カウントダウン：消化済み秒
            'cd_started_at': None,    # カウントダウン：計測中なら開始時刻
            'cd_finished': False,     # カウントダウンが0になったか（通知済みフラグ）
        }

    @property
    def state(self) -> dict[str, Any]:
        return {**self._defaults, **(app.storage.user.get(self.key) or {})}

    def update(self, **changes: Any) -> None:
        app.storage.user[self.key] = {**self.state, **changes}

    # --- ストップウォッチ ---
    def sw_elapsed(self) -> float:
        s = self.state
        running = s['sw_started_at'] is not None
        return s['sw_accum'] + (time.time() - s['sw_started_at'] if running else 0.0)

    def sw_running(self) -> bool:
        return self.state['sw_started_at'] is not None

    def sw_toggle(self) -> None:
        if self.sw_running():
            self.update(sw_accum=self.sw_elapsed(), sw_started_at=None)
        else:
            self.update(sw_started_at=time.time())

    def sw_reset(self) -> None:
        self.update(sw_accum=0.0, sw_started_at=None)

    # --- カウントダウン ---
    def cd_elapsed(self) -> float:
        s = self.state
        running = s['cd_started_at'] is not None
        elapsed = s['cd_accum'] + (time.time() - s['cd_started_at'] if running else 0.0)
        return min(float(s['cd_initial']), elapsed)

    def cd_remaining(self) -> float:
        return max(0.0, float(self.state['cd_initial']) - self.cd_elapsed())

    def cd_running(self) -> bool:
        return self.state['cd_started_at'] is not None

    def cd_toggle(self) -> None:
        if self.cd_running():
            self.update(cd_accum=self.cd_elapsed(), cd_started_at=None)
        elif self.cd_remaining() <= 0:
            self.update(cd_accum=0.0, cd_started_at=time.time(), cd_finished=False)  # 終了後は最初から
        else:
            self.update(cd_started_at=time.time(), cd_finished=False)

    def cd_reset(self) -> None:
        self.update(cd_accum=0.0, cd_started_at=None, cd_finished=False)

    def cd_set_minutes(self, minutes: float) -> None:
        safe = max(1, min(MAX_COUNTDOWN_MINUTES, int(minutes or 1)))
        self.update(cd_initial=safe * 60, cd_accum=0.0, cd_started_at=None, cd_finished=False)

    def cd_check_finished(self) -> bool:
        """0になった瞬間を1回だけ検出し、停止させる。"""
        if self.cd_running() and self.cd_remaining() <= 0:
            self.update(cd_accum=float(self.state['cd_initial']), cd_started_at=None, cd_finished=True)
            return True
        return False

    def sw_active(self) -> bool:
        return self.sw_running() or self.sw_elapsed() > 0

    def cd_active(self) -> bool:
        return self.cd_running() or self.cd_elapsed() > 0


class StudyTimer:
    """タイマーダイアログと、ヘッダーのミニ表示をまとめて管理する。"""

    def __init__(self, user_id: int, default_minutes: int = 25, show_in_header: bool = True) -> None:
        self.user_id = user_id
        self.store = TimerStore(user_id, default_minutes)
        self.show_in_header = show_in_header
        self._updaters: list = []
        self.dialog = self._build_dialog()
        ui.timer(1.0, self._tick)

    # --- 共通操作 ---
    def material(self) -> str:
        return self.store.state['material'] or GENERAL_MATERIAL

    def record_stopwatch(self) -> None:
        if _append_study_log(self.user_id, self.material(), self.store.sw_elapsed(), 'ストップウォッチ計測'):
            self.store.sw_reset()
        self.refresh()

    def record_countdown(self) -> None:
        if _append_study_log(self.user_id, self.material(), self.store.cd_elapsed(), 'カウントダウン計測'):
            self.store.cd_reset()
        self.refresh()

    def toggle_stopwatch(self) -> None:
        self.store.sw_toggle()
        self.refresh()

    def toggle_countdown(self) -> None:
        self.store.cd_toggle()
        self.refresh()

    def set_header_visible(self, visible: bool) -> None:
        self.show_in_header = bool(visible)
        save_settings(self.user_id, {'show_timer_in_header': self.show_in_header})
        self.refresh()

    def refresh(self) -> None:
        for update in self._updaters:
            update()

    def _tick(self) -> None:
        if self.store.cd_check_finished():
            ui.notify(f'{self.material()} のカウントダウンが終了しました！', type='positive', timeout=0, close_button='OK')
        self.refresh()

    def _material_options(self) -> dict[str, str]:
        """教材の選択肢。保存中の教材が一覧に無い場合（削除済み・教材未登録時の「一般」など）も破綻しないようにする。"""
        options = _build_material_options(self.user_id)
        current = self.store.state['material']
        if current not in options:
            registered = [code for code in options if code != GENERAL_MATERIAL]
            if current in (None, GENERAL_MATERIAL) and registered:
                current = registered[0]
            elif current is None:
                current = next(iter(options), GENERAL_MATERIAL)
            if current not in options:
                options[current] = current
            self.store.update(material=current)
        return options

    # --- ダイアログ ---
    def _build_dialog(self) -> ui.dialog:
        store = self.store
        initial_options = self._material_options()

        with ui.dialog() as dialog, ui.card().classes('p-4 min-w-96 gap-2'):
            with ui.row().classes('items-center justify-between w-full'):
                ui.label('学習タイマー').classes('text-lg font-bold')
                header_switch = ui.switch(
                    '右上に表示',
                    value=self.show_in_header,
                    on_change=lambda e: self.set_header_visible(e.value),
                ).props('dense')

            material_select = ui.select(
                options=initial_options,
                label='対象教材',
                value=self.material(),
                on_change=lambda e: store.update(material=e.value or GENERAL_MATERIAL),
            ).props('outlined dense').classes('w-full')

            def sync_on_open() -> None:
                latest = self._material_options()
                material_select.set_options(latest, value=self.material())
                header_switch.value = self.show_in_header

            dialog.on('show', lambda _: sync_on_open())

            with ui.tabs().classes('w-full mt-1') as tabs:
                sw_tab = ui.tab('stopwatch', label='ストップウォッチ', icon='timer')
                cd_tab = ui.tab('countdown', label='カウントダウン', icon='hourglass_bottom')

            initial_tab = cd_tab if (store.cd_active() and not store.sw_active()) else sw_tab
            with ui.tab_panels(tabs, value=initial_tab).classes('w-full'):
                with ui.tab_panel(sw_tab).classes('items-center gap-3 px-1 py-3'):
                    sw_label = ui.label().classes('text-4xl font-mono font-bold my-1')
                    with ui.row().classes('gap-2 justify-center flex-wrap'):
                        sw_toggle_btn = ui.button(on_click=self.toggle_stopwatch)
                        ui.button('リセット', on_click=lambda: (store.sw_reset(), self.refresh())).props('outline')
                        ui.button('記録に反映', icon='save', on_click=self.record_stopwatch).props(
                            'outline color=primary'
                        )

                with ui.tab_panel(cd_tab).classes('items-center gap-3 px-1 py-3'):
                    cd_label = ui.label().classes('text-4xl font-mono font-bold my-1')

                    def set_minutes(minutes: float) -> None:
                        store.cd_set_minutes(minutes)
                        cd_minutes_input.value = store.state['cd_initial'] // 60
                        self.refresh()

                    with ui.row().classes('gap-1 justify-center flex-wrap'):
                        for m in (5, 15, 25, 50):
                            ui.button(f'{m}分', on_click=lambda _, mins=m: set_minutes(mins)).props(
                                'dense outline size=sm'
                            )
                    with ui.row().classes('items-center gap-2 justify-center'):
                        cd_minutes_input = ui.number(
                            label='分',
                            value=store.state['cd_initial'] // 60,
                            min=1,
                            max=MAX_COUNTDOWN_MINUTES,
                            step=1,
                        ).classes('w-20')
                        ui.button('セット', on_click=lambda: set_minutes(cd_minutes_input.value or 1)).props(
                            'dense flat'
                        )
                    with ui.row().classes('gap-2 justify-center flex-wrap'):
                        cd_toggle_btn = ui.button(on_click=self.toggle_countdown)
                        ui.button('リセット', on_click=lambda: (store.cd_reset(), self.refresh())).props('outline')
                        ui.button('消化分を記録', icon='save', on_click=self.record_countdown).props(
                            'outline color=primary'
                        )

            ui.label('ページを移動してもタイマーは止まりません。').classes('text-xs text-gray-500')
            with ui.row().classes('justify-end w-full'):
                ui.button('閉じる', on_click=dialog.close).props('flat')

        def update_dialog() -> None:
            sw_label.text = _format_mmss(store.sw_elapsed())
            cd_label.text = _format_mmss(store.cd_remaining())
            sw_toggle_btn.text = '一時停止' if store.sw_running() else ('再開' if store.sw_elapsed() > 0 else 'スタート')
            cd_toggle_btn.text = '一時停止' if store.cd_running() else (
                '再開' if 0 < store.cd_elapsed() < store.state['cd_initial'] else 'スタート'
            )

        self._updaters.append(update_dialog)
        update_dialog()
        return dialog

    # --- ヘッダーのミニ表示 ---
    def render_header_display(self) -> None:
        """ヘッダー右上に、使用中のタイマーを表示する（一時停止・再開・記録が可能）。"""
        store = self.store

        def chip(icon: str, tooltip: str, on_toggle, on_record):
            with ui.row().classes(
                'items-center gap-0 rounded-full bg-white/20 pl-2 pr-1 py-0.5 no-wrap'
            ) as row:
                ui.icon(icon, size='xs').classes('text-white')
                time_label = ui.label().classes('text-sm font-mono text-white px-1 cursor-pointer')
                time_label.on('click', self.dialog.open)
                time_label.tooltip(tooltip)
                toggle_btn = ui.button(on_click=on_toggle).props('flat round dense size=sm color=white')
                ui.button(icon='save', on_click=on_record).props('flat round dense size=sm color=white').tooltip(
                    '学習記録に反映'
                )
            return row, time_label, toggle_btn

        sw_row, sw_time, sw_btn = chip('timer', 'ストップウォッチ（クリックで開く）', self.toggle_stopwatch, self.record_stopwatch)
        cd_row, cd_time, cd_btn = chip(
            'hourglass_bottom', 'カウントダウン（クリックで開く）', self.toggle_countdown, self.record_countdown
        )

        def update_header() -> None:
            sw_row.set_visibility(self.show_in_header and store.sw_active())
            cd_row.set_visibility(self.show_in_header and store.cd_active())
            sw_time.text = _format_mmss(store.sw_elapsed())
            cd_time.text = _format_mmss(store.cd_remaining())
            sw_btn.props(f"icon={'pause' if store.sw_running() else 'play_arrow'}")
            cd_btn.props(f"icon={'pause' if store.cd_running() else 'play_arrow'}")

        self._updaters.append(update_header)
        update_header()
