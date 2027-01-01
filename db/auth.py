# db/auth.py
from datetime import datetime
import hashlib
import hmac
import secrets
import sqlite3
import logging
from db.auth_limits import login_limits, registration_limits
from db.connection import get_connection
from db.schema import USER_OWNED_TABLES, assign_orphan_rows, init_db


# Two-field hashes created by older releases used 100,000 iterations.
LEGACY_ITERATIONS = 100_000
PASSWORD_ITERATIONS = 600_000
MAX_PASSWORD_BYTES = 4096
MAX_USERNAME_LENGTH = 256
logger = logging.getLogger(__name__)
_INVALID_LOGIN = 'ユーザーネームまたはパスワードが正しくありません'
_THROTTLED = '試行回数が多すぎます。少し時間をおいて再試行してください'


def _derive_password(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac(
        'sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations,
    ).hex()


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = salt_hex or secrets.token_hex(16)
    digest = _derive_password(password, salt, PASSWORD_ITERATIONS)
    return f'pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${digest}'


def _parse_hash(stored_hash: str) -> tuple[int, str, str] | None:
    parts = stored_hash.split('$')
    if len(parts) == 2:
        iterations, salt, digest = LEGACY_ITERATIONS, *parts
    elif len(parts) == 4 and parts[0] == 'pbkdf2_sha256' and parts[1] == str(PASSWORD_ITERATIONS):
        iterations, salt, digest = PASSWORD_ITERATIONS, parts[2], parts[3]
    else:
        return None
    if len(salt) != 32 or len(digest) != 64:
        return None
    if any(ch not in '0123456789abcdef' for ch in salt + digest):
        return None
    return iterations, salt, digest


def _verify_password(password: str, stored_hash: str) -> bool:
    parsed = _parse_hash(stored_hash)
    if parsed is None or len(password.encode('utf-8')) > MAX_PASSWORD_BYTES:
        return False
    iterations, salt, expected_digest = parsed
    return hmac.compare_digest(_derive_password(password, salt, iterations), expected_digest)


def _needs_rehash(stored_hash: str) -> bool:
    parsed = _parse_hash(stored_hash)
    return parsed is not None and parsed[0] < PASSWORD_ITERATIONS


def register_user(username: str, password: str) -> tuple[bool, str]:
    init_db()
    clean_username = (username or '').strip()
    if not clean_username:
        return False, 'ユーザーネームを入力してください'
    if len(clean_username) > MAX_USERNAME_LENGTH or len((password or '').encode('utf-8')) > MAX_PASSWORD_BYTES:
        return False, '入力が長すぎます'
    if len(password or '') < 8:
        return False, 'パスワードは8文字以上で入力してください'

    if not registration_limits.allow('register'):
        logger.warning('Registration rate limit reached')
        return False, _THROTTLED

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

    if len(clean_username) > MAX_USERNAME_LENGTH or len(password.encode('utf-8')) > MAX_PASSWORD_BYTES:
        return False, _INVALID_LOGIN, None
    if not login_limits.allow(clean_username):
        logger.warning('Login rate limit reached')
        return False, _THROTTLED, None

    conn = get_connection()
    try:
        row = conn.execute(
            'SELECT id, username, password_hash, is_deleted FROM users WHERE username = ?',
            (clean_username,),
        ).fetchone()
        if not row or int(row['is_deleted']) == 1:
            # Similar work to a current-format password check; do not expose account status.
            _derive_password(password, '0' * 32, PASSWORD_ITERATIONS)
            return False, _INVALID_LOGIN, None
        if not _verify_password(password, row['password_hash']):
            return False, _INVALID_LOGIN, None

        if _needs_rehash(row['password_hash']):
            # Upgrade after successful login; a concurrent password change must not be overwritten.
            with conn:
                changed = conn.execute(
                    'UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ? AND is_deleted = 0',
                    (_hash_password(password), int(row['id']), row['password_hash']),
                ).rowcount
            if changed != 1:
                return False, _INVALID_LOGIN, None

        login_limits.reset_key(clean_username)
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
    if max(len(current_password.encode('utf-8')), len(new_password.encode('utf-8'))) > MAX_PASSWORD_BYTES:
        return False, '入力が長すぎます'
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
        if not login_limits.allow(clean_username):
            return False, _THROTTLED
        if not _verify_password(current_password, row['password_hash']):
            return False, '現在のパスワードが正しくありません'

        new_hash = _hash_password(new_password)
        with conn:
            changed = conn.execute(
                'UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ? AND is_deleted = 0',
                (new_hash, int(row['id']), row['password_hash']),
            ).rowcount
        if changed != 1:
            return False, 'アカウントの状態が変わりました。再試行してください'
        login_limits.reset_key(clean_username)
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
