# db/schema.py
import sqlite3
import threading
from db.connection import get_connection

# ユーザーごとに所有されるテーブル
USER_OWNED_TABLES = (
    'todo_items',
    'study_logs',
    'notebooks',
    'notebook_notes',
    'learning_materials',
    'study_plans',
    'exam_attempts',
    'exam_answers',
)

_init_lock = threading.Lock()
_initialized = False


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(r['name']) for r in conn.execute(f'PRAGMA table_info({table})').fetchall()}


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
    return row is not None


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER NOT NULL,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS todo_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            due TEXT NOT NULL,
            material TEXT NOT NULL,
            task TEXT NOT NULL,
            done TEXT NOT NULL DEFAULT '未完了'
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS study_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            date TEXT NOT NULL,
            material TEXT NOT NULL,
            section TEXT NOT NULL DEFAULT '',
            minutes INTEGER NOT NULL,
            memo TEXT NOT NULL DEFAULT ''
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS notebooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            book_name TEXT NOT NULL,
            material TEXT NOT NULL DEFAULT '一般',
            updated_at TEXT NOT NULL
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS notebook_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            book_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT ''
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS learning_materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            code TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT '一般',
            status TEXT NOT NULL DEFAULT '未着手',
            progress INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            note_file TEXT NOT NULL DEFAULT ''
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS study_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            material TEXT NOT NULL DEFAULT '一般',
            minutes INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT '未着手',
            memo TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def _create_exam_tables(conn: sqlite3.Connection) -> None:
    """確認テストの受験記録。問題そのものは note/exam の Markdown が正で、ここには結果だけを保存する。"""
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS exam_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            material TEXT NOT NULL,
            exam_file TEXT NOT NULL DEFAULT '',
            exam_title TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'all',
            started_at TEXT NOT NULL,
            finished_at TEXT,
            total INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS exam_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            attempt_id INTEGER NOT NULL,
            question_key TEXT NOT NULL,
            selected TEXT NOT NULL,
            is_correct INTEGER NOT NULL,
            answered_at TEXT NOT NULL
        )
        '''
    )
    conn.execute('CREATE INDEX IF NOT EXISTS idx_exam_answers_question ON exam_answers(user_id, question_key)')


def _migrate(conn: sqlite3.Connection) -> None:
    """旧バージョンで作成されたDBを現在のスキーマへ移行する。"""
    # study_logs: studied_at → date、section 列の追加
    log_cols = _columns(conn, 'study_logs')
    if 'date' not in log_cols and 'studied_at' in log_cols:
        conn.execute('ALTER TABLE study_logs RENAME COLUMN studied_at TO date')
    if 'section' not in log_cols:
        conn.execute("ALTER TABLE study_logs ADD COLUMN section TEXT NOT NULL DEFAULT ''")

    # learning_materials: 紐づく学習テキスト（note フォルダの Markdown ファイル名）
    if 'note_file' not in _columns(conn, 'learning_materials'):
        conn.execute("ALTER TABLE learning_materials ADD COLUMN note_file TEXT NOT NULL DEFAULT ''")

    # 各テーブルに user_id 列を追加
    for table in USER_OWNED_TABLES:
        if 'user_id' not in _columns(conn, table):
            conn.execute(f'ALTER TABLE {table} ADD COLUMN user_id INTEGER')
        conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{table}_user ON {table}(user_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_notebook_notes_book ON notebook_notes(book_id)')


def assign_orphan_rows(conn: sqlite3.Connection | None = None) -> None:
    """user_id が未設定の既存データ（ユーザー分離前のデータ）を、最初に登録された有効ユーザーへ紐づける。"""
    own_conn = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute('SELECT MIN(id) AS uid FROM users WHERE is_deleted = 0').fetchone()
        if not row or row['uid'] is None:
            return
        owner_id = int(row['uid'])
        with conn:
            # ノートは所属ノートブックの持ち主に合わせる
            conn.execute(
                '''
                UPDATE notebook_notes
                SET user_id = (SELECT b.user_id FROM notebooks b WHERE b.id = notebook_notes.book_id)
                WHERE user_id IS NULL
                '''
            )
            for table in USER_OWNED_TABLES:
                conn.execute(f'UPDATE {table} SET user_id = ? WHERE user_id IS NULL', (owner_id,))
            # 旧 app_settings（全員共通の設定）は最初のユーザーの設定として引き継ぐ
            if _table_exists(conn, 'app_settings'):
                conn.execute(
                    '''
                    INSERT OR IGNORE INTO user_settings (user_id, key, value)
                    SELECT ?, key, value FROM app_settings
                    ''',
                    (owner_id,),
                )
    finally:
        if own_conn:
            conn.close()


def init_db() -> None:
    """テーブル作成とマイグレーション。プロセス内で1回だけ実行される。"""
    global _initialized
    if _initialized:
        return
    with _init_lock:
        if _initialized:
            return
        conn = get_connection()
        try:
            with conn:
                _create_tables(conn)
                _create_exam_tables(conn)
                _migrate(conn)
            assign_orphan_rows(conn)
        finally:
            conn.close()
        _initialized = True
