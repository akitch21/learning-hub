# main.py
import logging
import os
import secrets
import sys
import time
from pathlib import Path

# 日付の判定（今日の学習時間など）を日本時間で行う。サーバー（Railway など）は UTC で動くことが多いため。
# 環境変数 TZ で上書きできる。Windows には time.tzset が無いので、ローカルでは OS の設定がそのまま使われる。
os.environ.setdefault('TZ', 'Asia/Tokyo')
if hasattr(time, 'tzset'):
    time.tzset()

# プロジェクトルート（db パッケージがある場所）と src を import パスに追加
SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
for p in (str(ROOT_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# 本番環境（Railway など、PORT が渡される環境）かどうか
IS_PRODUCTION = 'PORT' in os.environ or 'RAILWAY_ENVIRONMENT' in os.environ

# ログイン状態などの保存先。未指定なら DB と同じフォルダ（STUDY_APP_DB を Volume に置けば一緒に永続化される）
if 'NICEGUI_STORAGE_PATH' not in os.environ and os.environ.get('STUDY_APP_DB'):
    os.environ['NICEGUI_STORAGE_PATH'] = str(Path(os.environ['STUDY_APP_DB']).resolve().parent / '.nicegui')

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

    if IS_PRODUCTION:
        logging.warning(
            '環境変数 STUDY_APP_SECRET が未設定です。%s に秘密鍵を保存します（Volume 上でないと再デプロイで全員ログアウトされます）',
            DB_DIR,
        )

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
        # Railway は PORT を渡し、外部から 0.0.0.0 で受ける必要がある。ローカルでは従来どおり 127.0.0.1:8080
        host=os.environ.get('HOST') or ('0.0.0.0' if IS_PRODUCTION else '127.0.0.1'),
        port=int(os.environ.get('PORT') or 8080),
        reload=not IS_PRODUCTION,
        show=not IS_PRODUCTION,
    )
