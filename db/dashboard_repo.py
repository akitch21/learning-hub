# db/dashboard_repo.py
"""ダッシュボード表示用の集計クエリをまとめたリポジトリ。"""
from datetime import date, timedelta
from typing import Any
from db.connection import get_connection
from db.schema import init_db

DONE_LABEL = '完了'


def _to_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _scalar(conn, sql: str, params: tuple = ()) -> int:
    row = conn.execute(sql, params).fetchone()
    return _to_int(row[0]) if row else 0


def get_dashboard_summary(user_id: int, today: date | None = None) -> dict[str, Any]:
    """KPIカード用の集計値を返す。"""
    init_db()
    today = today or date.today()
    today_iso = today.isoformat()
    week_start_iso = (today - timedelta(days=today.weekday())).isoformat()  # 月曜始まり

    uid = int(user_id)
    conn = get_connection()
    try:
        total_minutes = _scalar(conn, 'SELECT COALESCE(SUM(minutes), 0) FROM study_logs WHERE user_id = ?', (uid,))
        today_minutes = _scalar(
            conn,
            'SELECT COALESCE(SUM(minutes), 0) FROM study_logs WHERE user_id = ? AND date = ?',
            (uid, today_iso),
        )
        week_minutes = _scalar(
            conn,
            'SELECT COALESCE(SUM(minutes), 0) FROM study_logs WHERE user_id = ? AND date >= ? AND date <= ?',
            (uid, week_start_iso, today_iso),
        )
        material_count = _scalar(
            conn, "SELECT COUNT(*) FROM learning_materials WHERE user_id = ? AND note_file != ''", (uid,)
        )
        notebook_count = _scalar(conn, 'SELECT COUNT(*) FROM notebooks WHERE user_id = ?', (uid,))
        note_count = _scalar(conn, 'SELECT COUNT(*) FROM notebook_notes WHERE user_id = ?', (uid,))
        todo_total = _scalar(conn, 'SELECT COUNT(*) FROM todo_items WHERE user_id = ?', (uid,))
        todo_done = _scalar(
            conn, 'SELECT COUNT(*) FROM todo_items WHERE user_id = ? AND done = ?', (uid, DONE_LABEL)
        )
        # 期限が YYYY-MM-DD 形式で今日より前、かつ未完了のもの（「未定」などは除外）
        overdue_count = _scalar(
            conn,
            '''
            SELECT COUNT(*) FROM todo_items
            WHERE user_id = ? AND done != ?
              AND due GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' AND due < ?
            ''',
            (uid, DONE_LABEL, today_iso),
        )
    finally:
        conn.close()

    todo_rate = round(todo_done / todo_total * 100) if todo_total else 0
    return {
        'total_study_minutes': total_minutes,
        'today_study_minutes': today_minutes,
        'week_study_minutes': week_minutes,
        'material_count': material_count,
        'notebook_count': notebook_count,
        'note_count': note_count,
        'todo_total': todo_total,
        'todo_done': todo_done,
        'todo_rate': todo_rate,
        'overdue_count': overdue_count,
    }


def get_next_material(user_id: int) -> dict[str, Any] | None:
    """「続きの学習」に出す教材を1件返す（学習中 → 未着手 → その他 の順、更新日の新しい順）。"""
    init_db()
    conn = get_connection()
    try:
        row = conn.execute(
            '''
            SELECT id, code, title, category, status, progress, updated_at
            FROM learning_materials
            WHERE user_id = ? AND note_file != ''
            ORDER BY
                CASE status WHEN '学習中' THEN 0 WHEN '未着手' THEN 1 ELSE 2 END,
                updated_at DESC,
                id DESC
            LIMIT 1
            ''',
            (int(user_id),),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        return None
    return {
        'id': int(row['id']),
        'code': str(row['code']),
        'title': str(row['title']),
        'category': str(row['category']),
        'status': str(row['status']),
        'progress': min(100, _to_int(row['progress'])),
        'updatedAt': str(row['updated_at'] or ''),
    }


def get_recent_study_memos(user_id: int, limit: int = 3) -> list[dict[str, Any]]:
    """メモ or 単元が入っている直近の学習記録を返す。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT id, date, material, section, minutes, memo
            FROM study_logs
            WHERE user_id = ?
              AND (TRIM(COALESCE(memo, '')) != '' OR TRIM(COALESCE(section, '')) != '')
            ORDER BY date DESC, id DESC
            LIMIT ?
            ''',
            (int(user_id), int(limit)),
        ).fetchall()
    finally:
        conn.close()

    memos: list[dict[str, Any]] = []
    for row in rows:
        section = str(row['section'] or '').strip()
        memo = str(row['memo'] or '').strip()
        memos.append(
            {
                'id': int(row['id']),
                'date': str(row['date'] or '-'),
                'material': str(row['material'] or '教材未設定'),
                'section': section,
                'memo': memo or section,
                'minutes': _to_int(row['minutes']),
            }
        )
    return memos


def get_daily_study_minutes(user_id: int, days: int = 7, today: date | None = None) -> list[dict[str, Any]]:
    """直近 days 日分（今日を含む）の日別学習時間（分）を古い順に返す。0分の日も含む。"""
    init_db()
    today = today or date.today()
    days = max(1, int(days))
    start = today - timedelta(days=days - 1)

    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT SUBSTR(date, 1, 10) AS d, COALESCE(SUM(minutes), 0) AS total
            FROM study_logs
            WHERE user_id = ? AND SUBSTR(date, 1, 10) BETWEEN ? AND ?
            GROUP BY d
            ''',
            (int(user_id), start.isoformat(), today.isoformat()),
        ).fetchall()
    finally:
        conn.close()

    by_date = {str(r['d']): _to_int(r['total']) for r in rows}
    result: list[dict[str, Any]] = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        result.append({'date': d, 'minutes': by_date.get(d, 0)})
    return result


def list_dashboard_todos(user_id: int, today: date | None = None) -> list[dict[str, Any]]:
    """ダッシュボード用TODO一覧。未完了を先頭に、期限の近い順（「未定」は最後）で返す。"""
    init_db()
    today_iso = (today or date.today()).isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT id, due, material, task, done
            FROM todo_items
            WHERE user_id = ?
            ORDER BY
                CASE WHEN done = ? THEN 1 ELSE 0 END,
                CASE WHEN due GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' THEN 0 ELSE 1 END,
                due ASC,
                id ASC
            ''',
            (int(user_id), DONE_LABEL),
        ).fetchall()
    finally:
        conn.close()

    items: list[dict[str, Any]] = []
    for row in rows:
        due = str(row['due'] or '')
        done = DONE_LABEL if str(row['done']) == DONE_LABEL else '未完了'
        is_dated = len(due) >= 10 and due[4] == '-' and due[7] == '-'
        items.append(
            {
                'id': int(row['id']),
                'due': due,
                'material': str(row['material'] or ''),
                'task': str(row['task'] or ''),
                'done': done,
                'overdue': bool(done != DONE_LABEL and is_dated and due[:10] < today_iso),
            }
        )
    return items
