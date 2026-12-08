# db/connection.py
import os
import sqlite3
from pathlib import Path

# DBファイルの場所。環境変数 STUDY_APP_DB で上書きでき、未指定ならこのファイルと同じフォルダに作成する
DB_PATH = Path(os.environ.get('STUDY_APP_DB') or Path(__file__).resolve().parent / 'study_app.db')
DB_DIR = DB_PATH.parent


def get_connection() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON;')
    conn.execute('PRAGMA journal_mode = WAL;')
    return conn
