# db/study_plan_repo.py
from datetime import date
from typing import Any
from db.connection import get_connection
from db.schema import init_db
from db.utils import id_placeholders, normalize_iso_date, to_non_negative_int

PLAN_STATUSES = ('未着手', '進行中', '完了')


def _row_to_plan(row) -> dict[str, Any]:
    total_mins = to_non_negative_int(row['minutes'])
    hours_val, mins_val = divmod(total_mins, 60)
    return {
        'id': int(row['id']),
        'startDate': str(row['start_date']),
        'endDate': str(row['end_date']),
        'material': str(row['material'] or '一般'),
        'hours': int(hours_val),
        'minutes': int(mins_val),
        'total_minutes': total_mins,
        'status': str(row['status'] or '未着手'),
        'memo': str(row['memo'] or ''),
    }


def _validate(
    start_date: str,
    end_date: str,
    material: str,
    hours: int,
    minutes: int,
    status: str,
) -> tuple[str | None, dict]:
    cleaned_material = (material or '').strip()
    if not cleaned_material:
        return '教材を入力してください', {}
    start_d = normalize_iso_date(start_date) if (start_date or '').strip() else date.today().isoformat()
    if start_d is None:
        return '開始日は YYYY-MM-DD 形式で入力してください', {}
    end_d = normalize_iso_date(end_date) if (end_date or '').strip() else start_d
    if end_d is None:
        return '終了日は YYYY-MM-DD 形式で入力してください', {}
    if end_d < start_d:
        return '終了日は開始日以降の日付を指定してください', {}
    total_mins = to_non_negative_int(hours) * 60 + min(59, to_non_negative_int(minutes))
    if total_mins <= 0:
        return '学習予定時間を入力してください', {}
    cleaned_status = status if status in PLAN_STATUSES else '未着手'
    return None, {
        'start': start_d,
        'end': end_d,
        'material': cleaned_material,
        'minutes': total_mins,
        'status': cleaned_status,
    }


def _to_result(plan_id: int, v: dict, memo: str) -> dict[str, Any]:
    h_val, m_val = divmod(v['minutes'], 60)
    return {
        'id': int(plan_id),
        'startDate': v['start'],
        'endDate': v['end'],
        'material': v['material'],
        'hours': h_val,
        'minutes': m_val,
        'total_minutes': v['minutes'],
        'status': v['status'],
        'memo': memo,
    }


def list_study_plans(user_id: int) -> list[dict[str, Any]]:
    """ユーザーの学習計画を取得する。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT id, start_date, end_date, material, minutes, status, memo
            FROM study_plans
            WHERE user_id = ?
            ORDER BY start_date ASC, end_date ASC, id ASC
            ''',
            (int(user_id),),
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_plan(r) for r in rows]


def add_study_plan(
    user_id: int,
    start_date: str,
    end_date: str,
    material: str,
    hours: int = 0,
    minutes: int = 0,
    status: str = '未着手',
    memo: str = '',
) -> tuple[bool, str, dict[str, Any] | None]:
    """学習計画を1件追加する。"""
    init_db()
    error, v = _validate(start_date, end_date, material, hours, minutes, status)
    if error:
        return False, error, None
    cleaned_memo = (memo or '').strip()

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                INSERT INTO study_plans (user_id, start_date, end_date, material, minutes, status, memo)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ''',
                (int(user_id), v['start'], v['end'], v['material'], v['minutes'], v['status'], cleaned_memo),
            )
            new_id = int(cur.lastrowid)
    finally:
        conn.close()
    return True, '学習計画を追加しました', _to_result(new_id, v, cleaned_memo)


def update_study_plan(
    user_id: int,
    plan_id: int,
    start_date: str,
    end_date: str,
    material: str,
    hours: int = 0,
    minutes: int = 0,
    status: str = '未着手',
    memo: str = '',
) -> tuple[bool, str, dict[str, Any] | None]:
    """既存の学習計画を更新する。"""
    init_db()
    error, v = _validate(start_date, end_date, material, hours, minutes, status)
    if error:
        return False, error, None
    cleaned_memo = (memo or '').strip()

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                UPDATE study_plans
                SET start_date = ?, end_date = ?, material = ?, minutes = ?, status = ?, memo = ?
                WHERE id = ? AND user_id = ?
                ''',
                (v['start'], v['end'], v['material'], v['minutes'], v['status'], cleaned_memo, int(plan_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '編集対象の学習計画が見つかりません', None
    return True, '学習計画を更新しました', _to_result(int(plan_id), v, cleaned_memo)


def delete_study_plans(user_id: int, plan_ids: list[int] | set[int]) -> tuple[bool, str]:
    """指定されたID群の学習計画を削除する。"""
    ids = [int(i) for i in plan_ids]
    if not ids:
        return False, '削除する学習計画を選択してください'

    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                f'DELETE FROM study_plans WHERE user_id = ? AND id IN ({id_placeholders(ids)})',
                [int(user_id), *ids],
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '削除対象の学習計画が見つかりません'
    return True, '選択した学習計画を削除しました'
