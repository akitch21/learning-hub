# db/utils.py
"""repo 共通の小さなヘルパー。"""
from datetime import date
from typing import Any

UNDECIDED_DUE = '未定'


def to_non_negative_int(value: Any) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def normalize_iso_date(value: Any) -> str | None:
    """'YYYY-MM-DD' 形式なら正規化して返し、不正なら None を返す。"""
    text = str(value or '').strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat() if len(text) >= 10 else None
    except ValueError:
        return None


def id_placeholders(ids: list[int]) -> str:
    return ','.join('?' for _ in ids)
