# main.py
import os
import secrets
import sys
from pathlib import Path

# プロジェクトルート（db パッケージがある場所）と src を import パスに追加
SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
for p in (str(ROOT_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nicegui import ui  # noqa: E402
from db.schema import init_db  # noqa: E402
import pages.index  # noqa: E402,F401  トップページ（/）
import pages.auth.login  # noqa: E402,F401
import pages.auth.register  # noqa: E402,F401
import pages.member.dashboard  # noqa: E402,F401
import pages.member.study_log  # noqa: E402,F401
import pages.member.todo  # noqa: E402,F401
import pages.member.notebook  # noqa: E402,F401
import pages.member.planner  # noqa: E402,F401
import pages.member.setting  # noqa: E402,F401
import pages.member.learning_materials  # noqa: E402,F401
import pages.member.learning_material_detail  # noqa: E402,F401
import pages.member.notebook_detail  # noqa: E402,F401
import pages.member.exam  # noqa: E402,F401

init_db()


def _load_storage_secret() -> str:
    """セッション署名用の秘密鍵。環境変数 STUDY_APP_SECRET があれば使い、なければ初回起動時に生成してDBと同じフォルダに保存する。"""
    env_secret = os.environ.get('STUDY_APP_SECRET')
    if env_secret:
        return env_secret
    from db.connection import DB_DIR

    secret_file = DB_DIR / '.storage_secret'
    if secret_file.exists():
        saved = secret_file.read_text(encoding='utf-8').strip()
        if saved:
            return saved
    DB_DIR.mkdir(parents=True, exist_ok=True)
    new_secret = secrets.token_urlsafe(32)
    secret_file.write_text(new_secret, encoding='utf-8')
    return new_secret


if __name__ in {'__main__', '__mp_main__'}:
    # app.storage.user を使うには storage_secret が必須
    ui.run(
        title='学習アプリ',
        storage_secret=_load_storage_secret(),
    )
