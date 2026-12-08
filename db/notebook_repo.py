# db/notebook_repo.py
from datetime import date
from typing import Any
from db.connection import get_connection
from db.schema import init_db
from db.utils import id_placeholders


def _row_to_note(row) -> dict[str, Any]:
    return {
        'id': int(row['id']),
        'book_id': int(row['book_id']),
        'title': str(row['title']),
        'updatedAt': str(row['updated_at']),
        'content': str(row['content']),
    }


def list_notebooks_with_stats(user_id: int) -> list[dict[str, Any]]:
    """ユーザーのノートブックを、ノート件数・最新更新日つきで返す。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT
                b.id,
                b.book_name,
                b.material,
                b.updated_at AS book_updated_at,
                COUNT(n.id) AS note_count,
                MAX(n.updated_at) AS latest_note_updated_at
            FROM notebooks b
            LEFT JOIN notebook_notes n ON n.book_id = b.id
            WHERE b.user_id = ?
            GROUP BY b.id, b.book_name, b.material, b.updated_at
            ORDER BY b.id DESC
            ''',
            (int(user_id),),
        ).fetchall()
    finally:
        conn.close()

    result: list[dict[str, Any]] = []
    for row in rows:
        book_updated = str(row['book_updated_at'])
        latest_note = str(row['latest_note_updated_at']) if row['latest_note_updated_at'] else None
        result.append(
            {
                'id': int(row['id']),
                'bookName': str(row['book_name']),
                'material': str(row['material']),
                'updatedAt': max(book_updated, latest_note) if latest_note else book_updated,
                'noteCount': int(row['note_count']),
            }
        )
    return result


def get_notebook(user_id: int, book_id: int) -> dict[str, Any] | None:
    """ノートブックを1件取得する（他ユーザーのものは取得できない）。"""
    return next((b for b in list_notebooks_with_stats(user_id) if b['id'] == int(book_id)), None)


def create_notebook_record(
    user_id: int,
    book_name: str,
    material: str = '一般',
) -> tuple[bool, str, dict[str, Any] | None]:
    """新しいノートブックを作成する。"""
    init_db()
    cleaned_name = (book_name or '').strip()
    if not cleaned_name:
        return False, 'ブック名を入力してください', None

    cleaned_material = (material or '').strip() or '一般'
    today_str = date.today().isoformat()

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'INSERT INTO notebooks (user_id, book_name, material, updated_at) VALUES (?, ?, ?, ?)',
                (int(user_id), cleaned_name, cleaned_material, today_str),
            )
            new_id = int(cur.lastrowid)
    finally:
        conn.close()

    return True, 'ノートブックを作成しました', {
        'id': new_id,
        'bookName': cleaned_name,
        'material': cleaned_material,
        'updatedAt': today_str,
        'noteCount': 0,
    }


def update_notebook_record(
    user_id: int,
    book_id: int,
    book_name: str,
    material: str,
) -> tuple[bool, str]:
    """ノートブック名・教材を変更する。"""
    init_db()
    cleaned_name = (book_name or '').strip()
    if not cleaned_name:
        return False, 'ブック名を入力してください'
    cleaned_material = (material or '').strip() or '一般'

    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'UPDATE notebooks SET book_name = ?, material = ?, updated_at = ? WHERE id = ? AND user_id = ?',
                (cleaned_name, cleaned_material, date.today().isoformat(), int(book_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, 'ノートブックが見つかりません'
    return True, 'ノートブックを更新しました'


def delete_notebooks_by_ids(user_id: int, book_ids: list[int] | set[int]) -> tuple[bool, str]:
    """指定されたノートブックと、その中のノートを削除する。"""
    ids = [int(i) for i in book_ids]
    if not ids:
        return False, '削除するノートブックを選択してください'

    init_db()
    ph = id_placeholders(ids)
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                f'DELETE FROM notebook_notes WHERE user_id = ? AND book_id IN ({ph})',
                [int(user_id), *ids],
            )
            cur = conn.execute(
                f'DELETE FROM notebooks WHERE user_id = ? AND id IN ({ph})',
                [int(user_id), *ids],
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '削除対象のノートブックが見つかりません'
    return True, '選択したノートブックを削除しました'


def list_notes_by_book(user_id: int, book_id: int) -> list[dict[str, Any]]:
    """指定ノートブックのノート一覧を取得する。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT id, book_id, title, updated_at, content
            FROM notebook_notes
            WHERE book_id = ? AND user_id = ?
            ORDER BY updated_at DESC, id DESC
            ''',
            (int(book_id), int(user_id)),
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_note(row) for row in rows]


def _owns_book(conn, user_id: int, book_id: int) -> bool:
    return conn.execute(
        'SELECT 1 FROM notebooks WHERE id = ? AND user_id = ?',
        (int(book_id), int(user_id)),
    ).fetchone() is not None


def create_note(
    user_id: int,
    book_id: int,
    title: str,
    content: str = '',
) -> tuple[bool, str, dict[str, Any] | None]:
    """ノートを作成する。"""
    init_db()
    cleaned_title = (title or '').strip() or '無題のノート'
    cleaned_content = content if content is not None else ''
    today_str = date.today().isoformat()

    conn = get_connection()
    try:
        if not _owns_book(conn, user_id, book_id):
            return False, 'ノートブックが見つかりません', None
        with conn:
            cur = conn.execute(
                '''
                INSERT INTO notebook_notes (user_id, book_id, title, updated_at, content)
                VALUES (?, ?, ?, ?, ?)
                ''',
                (int(user_id), int(book_id), cleaned_title, today_str, cleaned_content),
            )
            new_id = int(cur.lastrowid)
            conn.execute('UPDATE notebooks SET updated_at = ? WHERE id = ?', (today_str, int(book_id)))
    finally:
        conn.close()

    return True, '新しいノートを追加しました', {
        'id': new_id,
        'book_id': int(book_id),
        'title': cleaned_title,
        'updatedAt': today_str,
        'content': cleaned_content,
    }


def update_note(
    user_id: int,
    note_id: int,
    title: str,
    content: str,
) -> tuple[bool, str, dict[str, Any] | None]:
    """ノートのタイトル・本文を更新する。"""
    init_db()
    cleaned_title = (title or '').strip() or '無題のノート'
    cleaned_content = content if content is not None else ''
    today_str = date.today().isoformat()

    conn = get_connection()
    try:
        existing = conn.execute(
            'SELECT id, book_id FROM notebook_notes WHERE id = ? AND user_id = ?',
            (int(note_id), int(user_id)),
        ).fetchone()
        if not existing:
            return False, '編集するノートが見つかりません', None

        book_id = int(existing['book_id'])
        with conn:
            conn.execute(
                'UPDATE notebook_notes SET title = ?, content = ?, updated_at = ? WHERE id = ?',
                (cleaned_title, cleaned_content, today_str, int(note_id)),
            )
            conn.execute('UPDATE notebooks SET updated_at = ? WHERE id = ?', (today_str, book_id))
    finally:
        conn.close()

    return True, 'ノートを保存しました', {
        'id': int(note_id),
        'book_id': book_id,
        'title': cleaned_title,
        'updatedAt': today_str,
        'content': cleaned_content,
    }


def delete_note(user_id: int, note_id: int) -> tuple[bool, str]:
    """ノートを1件削除する。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'DELETE FROM notebook_notes WHERE id = ? AND user_id = ?',
                (int(note_id), int(user_id)),
            )
    finally:
        conn.close()

    if cur.rowcount == 0:
        return False, '削除するノートが見つかりません'
    return True, 'ノートを削除しました'
