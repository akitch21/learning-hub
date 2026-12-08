# src/components/session.py
"""ログインセッション（app.storage.user）まわりの共通処理。"""
from urllib.parse import quote, unquote
from nicegui import app, ui
from db.auth import get_active_user_id

DEFAULT_AFTER_LOGIN = '/dashboard'


def sanitize_next_path(target: str | None, default: str = DEFAULT_AFTER_LOGIN) -> str:
    """内部相対パスのみを許可し、不正なURLは default にフォールバックする。"""
    if not target or not isinstance(target, str):
        return default
    cleaned = unquote(target).strip()
    if not cleaned.startswith('/') or cleaned.startswith('//'):
        return default
    if cleaned.startswith(('/login', '/register')):
        return default
    return cleaned


def current_username() -> str | None:
    username = app.storage.user.get('username')
    if isinstance(username, str) and username.strip():
        return username.strip()
    return None


def current_user_id() -> int | None:
    """ログイン中かつ有効（削除されていない）ユーザーのIDを返す。"""
    username = current_username()
    if not username:
        return None
    user_id = get_active_user_id(username)
    if user_id is None:
        # アカウント削除済みなどでセッションが無効になった
        logout()
        return None
    if app.storage.user.get('user_id') != user_id:
        app.storage.user['user_id'] = user_id
    return user_id


def login(user: dict) -> None:
    app.storage.user['username'] = user['username']
    app.storage.user['user_id'] = int(user['id'])


def logout() -> None:
    for key in ('username', 'user_id', 'next_path'):
        app.storage.user.pop(key, None)


def redirect_to_login_with_next() -> None:
    request = ui.context.client.request
    current_path = sanitize_next_path(request.url.path)
    query_str = request.url.query
    safe_next = sanitize_next_path(f'{current_path}?{query_str}' if query_str else current_path)
    app.storage.user['next_path'] = safe_next
    ui.navigate.to(f'/login?next={quote(safe_next, safe="")}')


def require_user_id() -> int | None:
    """ログインユーザーIDを返す。未ログインならログイン画面へ遷移させて None を返す。

    ログイン中なら、note フォルダの教材をユーザーの教材一覧へ同期してから返す（変更があったファイルだけ読み直す）。
    """
    user_id = current_user_id()
    if user_id is None:
        redirect_to_login_with_next()
        return None
    from components.materials import sync_note_materials  # 循環 import を避けるためここで読み込む

    sync_note_materials(user_id)
    return user_id


def display_name(settings: dict | None = None) -> str:
    """設定の表示名を優先し、未設定ならユーザー名を返す。"""
    name = (settings or {}).get('user_name')
    if isinstance(name, str) and name.strip():
        return name.strip()
    return current_username() or 'ゲスト'


def apply_table_density(table: ui.table, settings: dict | None) -> ui.table:
    """設定「コンパクト表示」がオンならテーブルを詰めて表示する。"""
    if (settings or {}).get('compact_table_rows'):
        table.props('dense')
    return table
