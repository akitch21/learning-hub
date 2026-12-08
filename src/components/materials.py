# src/components/materials.py
"""note フォルダの教材と、ユーザーごとの教材データ（進捗）をつなぐ。"""
from components.note_files import scan_note_materials
from db.learning_materials_repo import list_learning_materials, sync_materials

GENERAL_MATERIAL = '一般'
GENERAL_LABEL = '一般（特定の教材に紐づけない）'


def sync_note_materials(user_id: int) -> list[str]:
    """note フォルダを読み込み、ユーザーの教材一覧へ反映する。戻り値は警告メッセージ。"""
    entries, warnings = scan_note_materials()
    sync_materials(user_id, entries)
    return warnings


def material_options(
    user_id: int,
    *,
    include_general: bool = True,
    current: str | None = None,
) -> dict[str, str]:
    """教材の選択肢 {教材コード: 表示名}。current が一覧に無い（削除済みの教材など）場合も選択肢に残す。"""
    options = {m['code']: f"{m['code']} - {m['title']}" for m in list_learning_materials(user_id)}
    if include_general:
        options[GENERAL_MATERIAL] = GENERAL_LABEL
    if current and current not in options:
        options[current] = f'{current}（教材一覧にありません）'
    return options


def material_titles(user_id: int) -> dict[str, str]:
    """教材コード → 教材名。"""
    return {m['code']: m['title'] for m in list_learning_materials(user_id)}
