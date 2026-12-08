# db/study_log_repo.py
from datetime import date
from typing import Any
from db.connection import get_connection
from db.schema import init_db
from db.utils import id_placeholders, normalize_iso_date, to_non_negative_int

MAX_MINUTES_PER_LOG = 24 * 60


def _row_to_log(row) -> dict[str, Any]:
    total_mins = to_non_negative_int(row['minutes'])
    hours_val, mins_val = divmod(total_mins, 60)
    return {
        'id': int(row['id']),
        'date': str(row['date']),
        'material': str(row['material']),
        'section': str(row['section'] or ''),
        'hours': int(hours_val),
        'minutes': int(mins_val),
        'total_minutes': total_mins,
        'memo': str(row['memo'] or ''),
    }


def _validate(material: str, hours: int, minutes: int, log_date: str | None) -> tuple[str | None, dict]:
    cleaned_material = (material or '').strip()
    if not cleaned_material:
        return '教材を選択してください', {}
    cleaned_date = normalize_iso_date(log_date) if (log_date or '').strip() else date.today().isoformat()
    if cleaned_date is None:
        return '日付は YYYY-MM-DD 形式で入力してください', {}
    if cleaned_date > date.today().isoformat():
        return '未来の日付は記録できません', {}
    total_mins = to_non_negative_int(hours) * 60 + to_non_negative_int(minutes)
    if total_mins <= 0:
        return '学習時間を入力してください', {}
    if total_mins > MAX_MINUTES_PER_LOG:
        return '1件あたりの学習時間は24時間以内で入力してください', {}
    return None, {'material': cleaned_material, 'date': cleaned_date, 'minutes': total_mins}


def list_study_logs(
    user_id: int,
    material: str | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    """条件指定でユーザーの学習記録を取得する。"""
    init_db()
    clauses: list[str] = ['user_id = ?']
    params: list[Any] = [int(user_id)]

    if material and material != 'すべて':
        clauses.append('material = ?')
        params.append(material.strip())

    if keyword and keyword.strip():
        like_q = f'%{keyword.strip()}%'
        clauses.append('(material LIKE ? OR section LIKE ? OR memo LIKE ? OR date LIKE ?)')
        params.extend([like_q, like_q, like_q, like_q])

    sql = f'''
        SELECT id, date, material, section, minutes, memo
        FROM study_logs
        WHERE {' AND '.join(clauses)}
        ORDER BY date DESC, id DESC
    '''
    conn = get_connection()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [_row_to_log(r) for r in rows]


def add_study_log(
    user_id: int,
    material: str,
    section: str = '',
    hours: int = 0,
    minutes: int = 0,
    memo: str = '',
    log_date: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """学習記録を1件追加する。"""
    init_db()
    error, v = _validate(material, hours, minutes, log_date)
    if error:
        return False, error, None
    cleaned_section = (section or '').strip()
    cleaned_memo = (memo or '').strip()

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                INSERT INTO study_logs (user_id, date, material, section, minutes, memo)
                VALUES (?, ?, ?, ?, ?, ?)
                ''',
                (int(user_id), v['date'], v['material'], cleaned_section, v['minutes'], cleaned_memo),
            )
            new_id = int(cur.lastrowid)
    finally:
        conn.close()

    h_val, m_val = divmod(v['minutes'], 60)
    return True, '学習記録を追加しました', {
        'id': new_id,
        'date': v['date'],
        'material': v['material'],
        'section': cleaned_section,
        'hours': h_val,
        'minutes': m_val,
        'total_minutes': v['minutes'],
        'memo': cleaned_memo,
    }


def update_study_log(
    user_id: int,
    log_id: int,
    material: str,
    section: str = '',
    hours: int = 0,
    minutes: int = 0,
    memo: str = '',
    log_date: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """既存の学習記録を更新する。"""
    init_db()
    error, v = _validate(material, hours, minutes, log_date)
    if error:
        return False, error, None
    cleaned_section = (section or '').strip()
    cleaned_memo = (memo or '').strip()

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                UPDATE study_logs
                SET date = ?, material = ?, section = ?, minutes = ?, memo = ?
                WHERE id = ? AND user_id = ?
                ''',
                (v['date'], v['material'], cleaned_section, v['minutes'], cleaned_memo, int(log_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '編集対象の記録が見つかりません', None
    h_val, m_val = divmod(v['minutes'], 60)
    return True, '学習記録を更新しました', {
        'id': int(log_id),
        'date': v['date'],
        'material': v['material'],
        'section': cleaned_section,
        'hours': h_val,
        'minutes': m_val,
        'total_minutes': v['minutes'],
        'memo': cleaned_memo,
    }


def delete_study_logs(user_id: int, log_ids: list[int] | set[int]) -> tuple[bool, str]:
    """指定されたID群の学習記録を削除する。"""
    ids = [int(i) for i in log_ids]
    if not ids:
        return False, '削除する記録を選択してください'

    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                f'DELETE FROM study_logs WHERE user_id = ? AND id IN ({id_placeholders(ids)})',
                [int(user_id), *ids],
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '削除対象の記録が見つかりません'
    return True, '選択した記録を削除しました'
