# db/auth.py
from datetime import datetime
import hashlib
import hmac
import secrets
import sqlite3
from db.connection import get_connection
from db.schema import USER_OWNED_TABLES, assign_orphan_rows, init_db


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = salt_hex or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100_000,
    ).hex()
    return f'{salt}${digest}'


def _verify_password(password: str, stored_hash: str) -> bool:
    if '$' not in stored_hash:
        return False
    salt_hex, expected_digest = stored_hash.split('$', 1)
    actual_digest = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt_hex.encode('utf-8'),
        100_000,
    ).hex()
    return hmac.compare_digest(actual_digest, expected_digest)


def register_user(username: str, password: str) -> tuple[bool, str]:
    init_db()
    clean_username = (username or '').strip()
    if not clean_username:
        return False, 'ユーザーネームを入力してください'
    if len(password or '') < 8:
        return False, 'パスワードは8文字以上で入力してください'

    conn = get_connection()
    try:
        existing = conn.execute(
            'SELECT id, is_deleted FROM users WHERE username = ?',
            (clean_username,),
        ).fetchone()
        if existing:
            if int(existing['is_deleted']) == 1:
                return False, '削除済みのユーザーネームです。別のユーザーネームを指定してください'
            return False, 'このユーザーネームはすでに登録されています'

        now_str = datetime.now().isoformat(timespec='seconds')
        pw_hash = _hash_password(password)
        with conn:
            conn.execute(
                '''
                INSERT INTO users (username, password_hash, is_deleted, created_at)
                VALUES (?, ?, 0, ?)
                ''',
                (clean_username, pw_hash, now_str),
            )
        # ユーザー分離前のデータが残っていれば、最初のユーザーに引き継ぐ
        assign_orphan_rows(conn)
        return True, '新規登録が完了しました'
    except sqlite3.IntegrityError:
        return False, 'このユーザーネームはすでに登録されています'
    finally:
        conn.close()


def authenticate_user(username: str, password: str) -> tuple[bool, str, dict | None]:
    init_db()
    clean_username = (username or '').strip()
    if not clean_username or not (password or ''):
        return False, 'ユーザーネームとパスワードを入力してください', None

    conn = get_connection()
    try:
        row = conn.execute(
            'SELECT id, username, password_hash, is_deleted FROM users WHERE username = ?',
            (clean_username,),
        ).fetchone()
        if not row:
            return False, 'ユーザーネームまたはパスワードが正しくありません', None
        if int(row['is_deleted']) == 1:
            return False, 'このアカウントは削除されています', None
        if not _verify_password(password, row['password_hash']):
            return False, 'ユーザーネームまたはパスワードが正しくありません', None

        return True, 'ログインしました', {
            'id': int(row['id']),
            'username': str(row['username']),
        }
    finally:
        conn.close()


def change_user_password(
    username: str,
    current_password: str,
    new_password: str,
    confirm_password: str,
) -> tuple[bool, str]:
    clean_username = (username or '').strip()
    if not current_password or not new_password or not confirm_password:
        return False, 'すべてのパスワード項目を入力してください'
    if len(new_password) < 8:
        return False, '新しいパスワードは8文字以上で入力してください'
    if new_password != confirm_password:
        return False, '新しいパスワードと確認用パスワードが一致しません'
    if new_password == current_password:
        return False, '現在と同じパスワードは設定できません'

    init_db()
    conn = get_connection()
    try:
        row = conn.execute(
            'SELECT id, password_hash, is_deleted FROM users WHERE username = ?',
            (clean_username,),
        ).fetchone()
        if not row or int(row['is_deleted']) == 1:
            return False, '有効なアカウントが見つかりません'
        if not _verify_password(current_password, row['password_hash']):
            return False, '現在のパスワードが正しくありません'

        new_hash = _hash_password(new_password)
        with conn:
            conn.execute(
                'UPDATE users SET password_hash = ? WHERE id = ?',
                (new_hash, int(row['id'])),
            )
        return True, 'パスワードを変更しました'
    finally:
        conn.close()


def delete_user_account(username: str) -> tuple[bool, str]:
    init_db()
    clean_username = (username or '').strip()
    if not clean_username:
        return False, '対象ユーザーが特定できません'

    conn = get_connection()
    try:
        row = conn.execute(
            'SELECT id, is_deleted FROM users WHERE username = ?',
            (clean_username,),
        ).fetchone()
        if not row:
            return False, 'アカウントが見つかりません'
        if int(row['is_deleted']) == 1:
            return False, 'すでにアカウントは削除されています'

        # ユーザーのデータを削除し、ユーザー自体は論理削除（同名での再登録を防ぐ）してパスワードも無効化する
        user_id = int(row['id'])
        disabled_hash = f'deleted${secrets.token_hex(16)}'
        with conn:
            for table in (*USER_OWNED_TABLES, 'user_settings'):
                conn.execute(f'DELETE FROM {table} WHERE user_id = ?', (user_id,))
            conn.execute(
                'UPDATE users SET is_deleted = 1, password_hash = ? WHERE id = ?',
                (disabled_hash, int(row['id'])),
            )
        return True, 'アカウントを削除しました'
    finally:
        conn.close()

def get_active_user_id(username: str) -> int | None:
    """有効なユーザーのIDを返す（存在しない・削除済みなら None）。"""
    clean_username = (username or '').strip()
    if not clean_username:
        return None
    init_db()
    conn = get_connection()
    try:
        row = conn.execute(
            'SELECT id FROM users WHERE username = ? AND is_deleted = 0',
            (clean_username,),
        ).fetchone()
    finally:
        conn.close()
    return int(row['id']) if row else None
