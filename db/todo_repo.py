# db/todo_repo.py
from typing import Any
from db.connection import get_connection
from db.schema import init_db
from db.utils import UNDECIDED_DUE, id_placeholders, normalize_iso_date

DONE_LABEL = '完了'
UNDONE_LABEL = '未完了'


def _normalize_done(value: Any) -> str:
    if isinstance(value, bool):
        return DONE_LABEL if value else UNDONE_LABEL
    text = (str(value) if value is not None else '').strip()
    if text in (DONE_LABEL, 'true', 'True', '1', 'done'):
        return DONE_LABEL
    return UNDONE_LABEL


def _normalize_due(value: Any) -> str | None:
    """期限を 'YYYY-MM-DD' か '未定' に正規化する。不正な入力は None。"""
    text = str(value or '').strip()
    if not text or text == UNDECIDED_DUE:
        return UNDECIDED_DUE
    return normalize_iso_date(text)


def _row_to_todo(row) -> dict[str, Any]:
    return {
        'id': int(row['id']),
        'due': str(row['due']),
        'material': str(row['material']),
        'task': str(row['task']),
        'done': _normalize_done(row['done']),
    }


def list_todo_items(user_id: int) -> list[dict[str, Any]]:
    """ユーザーのTODOを全件取得する。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            'SELECT id, due, material, task, done FROM todo_items WHERE user_id = ? ORDER BY id ASC',
            (int(user_id),),
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_todo(row) for row in rows]


def add_todo_item(
    user_id: int,
    task: str,
    material: str = '一般',
    due: str | None = None,
    done: str | bool = UNDONE_LABEL,
) -> tuple[bool, str, dict[str, Any] | None]:
    """TODOを1件追加する。"""
    init_db()
    cleaned_task = (task or '').strip()
    if not cleaned_task:
        return False, 'タスク内容を入力してください', None
    cleaned_due = _normalize_due(due)
    if cleaned_due is None:
        return False, '期限は YYYY-MM-DD 形式で入力してください', None

    cleaned_material = (material or '').strip() or '一般'
    normalized_done = _normalize_done(done)

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                INSERT INTO todo_items (user_id, due, material, task, done)
                VALUES (?, ?, ?, ?, ?)
                ''',
                (int(user_id), cleaned_due, cleaned_material, cleaned_task, normalized_done),
            )
            new_id = int(cur.lastrowid)
    finally:
        conn.close()

    return True, 'タスクを追加しました', {
        'id': new_id,
        'due': cleaned_due,
        'material': cleaned_material,
        'task': cleaned_task,
        'done': normalized_done,
    }


def update_todo_item(
    user_id: int,
    todo_id: int,
    task: str,
    material: str,
    due: str | None,
) -> tuple[bool, str]:
    """TODOの内容・教材・期限を更新する。"""
    init_db()
    cleaned_task = (task or '').strip()
    if not cleaned_task:
        return False, 'タスク内容を入力してください'
    cleaned_due = _normalize_due(due)
    if cleaned_due is None:
        return False, '期限は YYYY-MM-DD 形式で入力してください'
    cleaned_material = (material or '').strip() or '一般'

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'UPDATE todo_items SET task = ?, material = ?, due = ? WHERE id = ? AND user_id = ?',
                (cleaned_task, cleaned_material, cleaned_due, int(todo_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '対象のタスクが見つかりません'
    return True, 'タスクを更新しました'


def toggle_todo_items(user_id: int, todo_ids: list[int] | set[int]) -> tuple[bool, str]:
    """指定されたID群の完了／未完了を反転する。"""
    ids = [int(i) for i in todo_ids]
    if not ids:
        return False, '状態を切り替えるタスクを選択してください'

    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            f'SELECT id, done FROM todo_items WHERE user_id = ? AND id IN ({id_placeholders(ids)})',
            [int(user_id), *ids],
        ).fetchall()
        if not rows:
            return False, '対象のタスクが見つかりません'

        with conn:
            for row in rows:
                next_status = UNDONE_LABEL if _normalize_done(row['done']) == DONE_LABEL else DONE_LABEL
                conn.execute(
                    'UPDATE todo_items SET done = ? WHERE id = ? AND user_id = ?',
                    (next_status, int(row['id']), int(user_id)),
                )
    finally:
        conn.close()

    return True, '選択したタスクの状態を更新しました'


def delete_todo_items(user_id: int, todo_ids: list[int] | set[int]) -> tuple[bool, str]:
    """指定されたID群のTODOを削除する。"""
    ids = [int(i) for i in todo_ids]
    if not ids:
        return False, '削除するタスクを選択してください'

    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                f'DELETE FROM todo_items WHERE user_id = ? AND id IN ({id_placeholders(ids)})',
                [int(user_id), *ids],
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '削除対象のタスクが見つかりません'
    return True, '選択したタスクを削除しました'


def update_todo_due(user_id: int, todo_id: int, new_due: str) -> tuple[bool, str]:
    """指定されたIDのTODOの期限を更新する。"""
    cleaned_due = _normalize_due(new_due)
    if cleaned_due is None:
        return False, '期限は YYYY-MM-DD 形式で入力してください'

    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'UPDATE todo_items SET due = ? WHERE id = ? AND user_id = ?',
                (cleaned_due, int(todo_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '対象のTODOが見つかりません'
    return True, f'期限を {cleaned_due} に変更しました'
