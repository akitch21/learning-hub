# db/learning_materials_repo.py
"""学習教材（note フォルダの Markdown と 1:1）の、ユーザーごとの進捗を扱う。

教材そのもの（コード・教材名・カテゴリ）は note フォルダのメタデータが正。
このテーブルはユーザーごとの進捗・状態を保持し、sync_materials で note フォルダの内容と同期する。
"""
from datetime import date
from typing import Any
from db.connection import get_connection
from db.schema import init_db

MATERIAL_STATUSES = ('未着手', '学習中', '完了')
RELATED_TABLES = ('todo_items', 'study_logs', 'notebooks', 'study_plans', 'exam_attempts')

_COLUMNS = 'id, code, title, category, status, progress, updated_at, note_file'


def _clamp_progress(value: Any) -> int:
    try:
        num = int(float(value))
    except (TypeError, ValueError):
        num = 0
    return max(0, min(100, num))


def _resolve_status(status: str | None, progress: int) -> tuple[str, int]:
    """状態と進捗の整合を取る。完了なら100%、100%なら完了、未着手で進捗ありなら学習中。"""
    cleaned = (status or '').strip()
    if cleaned not in MATERIAL_STATUSES:
        cleaned = '学習中' if progress > 0 else '未着手'
    if cleaned == '完了' or progress >= 100:
        return '完了', 100
    if cleaned == '未着手' and progress > 0:
        return '学習中', progress
    return cleaned, progress


def _row_to_material(row) -> dict[str, Any]:
    return {
        'id': int(row['id']),
        'code': str(row['code']),
        'title': str(row['title']),
        'category': str(row['category'] or '一般'),
        'status': str(row['status'] or '未着手'),
        'progress': _clamp_progress(row['progress']),
        'updatedAt': str(row['updated_at'] or ''),
        'noteFile': str(row['note_file'] or ''),
    }


def sync_materials(user_id: int, entries: list[dict[str, str]]) -> None:
    """note フォルダの教材一覧（note_file/code/title/category）とユーザーの教材行を同期する。

    - 新しいファイル → 教材行を追加（未着手・0%）
    - ファイル名が変わったが教材コードが同じ → 既存の行（進捗）を引き継ぐ
    - メタデータの教材コードが変わった → TODO・学習記録などの教材コードも追従
    - ファイルが無くなった → 紐づけを外して非表示（進捗と関連データは残す）
    """
    init_db()
    uid = int(user_id)
    conn = get_connection()
    try:
        rows = conn.execute(f'SELECT {_COLUMNS} FROM learning_materials WHERE user_id = ?', (uid,)).fetchall()
        by_file = {str(r['note_file']): r for r in rows if r['note_file']}
        by_code = {str(r['code']).upper(): r for r in rows}
        current_files = {e['note_file'] for e in entries}
        used_ids: set[int] = set()
        today_str = date.today().isoformat()

        with conn:
            for entry in entries:
                note_file = entry['note_file']
                code = (entry.get('code') or '').strip().upper()
                title = (entry.get('title') or '').strip() or note_file
                category = (entry.get('category') or '').strip() or '一般'
                if not code:
                    continue

                row = by_file.get(note_file)
                if row is None:
                    candidate = by_code.get(code)
                    if candidate is not None and candidate['note_file'] not in current_files:
                        row = candidate  # ファイル名の変更、または紐づけ前の教材
                if row is None:
                    cur = conn.execute(
                        '''
                        INSERT INTO learning_materials
                            (user_id, code, title, category, status, progress, updated_at, note_file)
                        VALUES (?, ?, ?, ?, '未着手', 0, ?, ?)
                        ''',
                        (uid, code, title, category, today_str, note_file),
                    )
                    used_ids.add(int(cur.lastrowid))
                    continue

                used_ids.add(int(row['id']))
                old_code = str(row['code'])
                if old_code.upper() != code:
                    other = by_code.get(code)
                    if other is not None and int(other['id']) != int(row['id']):
                        code = old_code  # 別の教材がそのコードを使っている場合は変更しない
                if (old_code, str(row['title']), str(row['category']), str(row['note_file'])) == (
                    code, title, category, note_file
                ):
                    continue
                conn.execute(
                    'UPDATE learning_materials SET code = ?, title = ?, category = ?, note_file = ? WHERE id = ?',
                    (code, title, category, note_file, int(row['id'])),
                )
                if old_code != code:
                    for table in RELATED_TABLES:
                        conn.execute(
                            f'UPDATE {table} SET material = ? WHERE user_id = ? AND material = ?',
                            (code, uid, old_code),
                        )

            for r in rows:
                if r['note_file'] and r['note_file'] not in current_files and int(r['id']) not in used_ids:
                    conn.execute("UPDATE learning_materials SET note_file = '' WHERE id = ?", (int(r['id']),))
    finally:
        conn.close()


def list_learning_materials(
    user_id: int,
    status: str | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    """ユーザーの教材（note フォルダに存在するもの）を取得する。"""
    init_db()
    clauses: list[str] = ['user_id = ?', "note_file != ''"]
    params: list[Any] = [int(user_id)]
    if status and status != 'すべて':
        clauses.append('status = ?')
        params.append(status.strip())
    if keyword and keyword.strip():
        like_q = f'%{keyword.strip()}%'
        clauses.append('(code LIKE ? OR title LIKE ? OR category LIKE ? OR note_file LIKE ?)')
        params.extend([like_q] * 4)

    conn = get_connection()
    try:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM learning_materials WHERE {' AND '.join(clauses)} ORDER BY code ASC",
            params,
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_material(r) for r in rows]


def list_material_codes(user_id: int) -> list[str]:
    return [m['code'] for m in list_learning_materials(user_id)]


def get_learning_material_by_id(user_id: int, material_id: int) -> dict[str, Any] | None:
    """教材を1件取得する（他ユーザーのもの・ファイルが無くなったものは取得できない）。"""
    init_db()
    conn = get_connection()
    try:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM learning_materials WHERE id = ? AND user_id = ? AND note_file != ''",
            (int(material_id), int(user_id)),
        ).fetchone()
    finally:
        conn.close()
    return _row_to_material(row) if row else None


def update_material_progress(
    user_id: int,
    material_id: int,
    status: str,
    progress: int,
) -> tuple[bool, str, dict[str, Any] | None]:
    """教材の進捗・状態を更新する。"""
    cleaned_status, clamped_progress = _resolve_status(status, _clamp_progress(progress))
    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                'UPDATE learning_materials SET status = ?, progress = ?, updated_at = ? WHERE id = ? AND user_id = ?',
                (cleaned_status, clamped_progress, date.today().isoformat(), int(material_id), int(user_id)),
            )
    finally:
        conn.close()
    if cur.rowcount == 0:
        return False, '教材が見つかりません', None
    return True, '進捗を更新しました', get_learning_material_by_id(user_id, material_id)
