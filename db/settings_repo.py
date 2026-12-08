# db/settings_repo.py
import json
from typing import Any
from db.connection import get_connection
from db.schema import init_db

# 設定の既定値（全ユーザー共通の初期値）
DEFAULT_SETTINGS: dict[str, Any] = {
    'user_name': '',  # 空ならログインユーザー名を表示
    'default_timer_minutes': 25,
    'daily_goal_hours': 2.0,
    'show_burndown_on_planner': True,
    'compact_table_rows': False,
    'show_clock_in_header': True,
    'show_timer_in_header': True,  # 使用中のタイマーをヘッダー右上に表示する
}


def load_settings(user_id: int) -> dict[str, Any]:
    """ユーザーの設定を読み込み、既定値とマージして返す。"""
    init_db()
    merged: dict[str, Any] = dict(DEFAULT_SETTINGS)
    conn = get_connection()
    try:
        rows = conn.execute(
            'SELECT key, value FROM user_settings WHERE user_id = ?',
            (int(user_id),),
        ).fetchall()
    finally:
        conn.close()

    for row in rows:
        key = str(row['key'])
        if key not in DEFAULT_SETTINGS:
            continue
        try:
            merged[key] = json.loads(str(row['value']))
        except json.JSONDecodeError:
            merged[key] = str(row['value'])
    return merged


def save_settings(user_id: int, settings: dict[str, Any]) -> None:
    """設定をユーザー単位で UPSERT 保存する（既知のキーのみ）。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            for key, value in settings.items():
                if key not in DEFAULT_SETTINGS:
                    continue
                conn.execute(
                    '''
                    INSERT INTO user_settings (user_id, key, value)
                    VALUES (?, ?, ?)
                    ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value
                    ''',
                    (int(user_id), str(key), json.dumps(value, ensure_ascii=False)),
                )
    finally:
        conn.close()


def reset_settings(user_id: int) -> dict[str, Any]:
    """ユーザーの設定を既定値に戻す。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            conn.execute('DELETE FROM user_settings WHERE user_id = ?', (int(user_id),))
    finally:
        conn.close()
    return dict(DEFAULT_SETTINGS)
