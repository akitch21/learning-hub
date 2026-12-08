# db/exam_repo.py
"""確認テストの受験記録。"""
import json
from datetime import datetime
from typing import Any
from db.connection import get_connection
from db.schema import init_db


def _now() -> str:
    return datetime.now().isoformat(timespec='seconds')


def start_attempt(user_id: int, material: str, exam_file: str, exam_title: str, mode: str, total: int) -> int:
    """受験を開始し、受験IDを返す。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                '''
                INSERT INTO exam_attempts (user_id, material, exam_file, exam_title, mode, started_at, total)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ''',
                (int(user_id), material, exam_file, exam_title, mode, _now(), int(total)),
            )
            return int(cur.lastrowid)
    finally:
        conn.close()


def record_answer(user_id: int, attempt_id: int, question_key: str, selected: list[int], is_correct: bool) -> None:
    """1問分の解答を記録する（回答した時点で保存するので、途中でやめても残る）。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            owned = conn.execute(
                'SELECT 1 FROM exam_attempts WHERE id = ? AND user_id = ?', (int(attempt_id), int(user_id))
            ).fetchone()
            if not owned:
                return
            conn.execute(
                '''
                INSERT INTO exam_answers (user_id, attempt_id, question_key, selected, is_correct, answered_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ''',
                (int(user_id), int(attempt_id), question_key, json.dumps(sorted(selected)), int(bool(is_correct)), _now()),
            )
            conn.execute(
                '''
                UPDATE exam_attempts
                SET correct = (SELECT COUNT(*) FROM exam_answers WHERE attempt_id = ? AND is_correct = 1)
                WHERE id = ?
                ''',
                (int(attempt_id), int(attempt_id)),
            )
    finally:
        conn.close()


def finish_attempt(user_id: int, attempt_id: int) -> dict[str, Any] | None:
    """受験を終了し、結果（total/correct/経過秒）を返す。"""
    init_db()
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                'UPDATE exam_attempts SET finished_at = ? WHERE id = ? AND user_id = ? AND finished_at IS NULL',
                (_now(), int(attempt_id), int(user_id)),
            )
        row = conn.execute(
            'SELECT * FROM exam_attempts WHERE id = ? AND user_id = ?', (int(attempt_id), int(user_id))
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    started = datetime.fromisoformat(row['started_at'])
    finished = datetime.fromisoformat(row['finished_at'])
    return {
        'total': int(row['total']),
        'correct': int(row['correct']),
        'seconds': max(0, int((finished - started).total_seconds())),
    }


def latest_results(user_id: int, question_keys: list[str]) -> dict[str, bool]:
    """問題キー → 最新の解答が正解だったか（未解答の問題は含まない）。"""
    if not question_keys:
        return {}
    init_db()
    keys = list(dict.fromkeys(question_keys))
    placeholders = ','.join('?' for _ in keys)
    conn = get_connection()
    try:
        rows = conn.execute(
            f'''
            SELECT a.question_key, a.is_correct
            FROM exam_answers a
            JOIN (
                SELECT question_key, MAX(id) AS max_id
                FROM exam_answers
                WHERE user_id = ? AND question_key IN ({placeholders})
                GROUP BY question_key
            ) latest ON latest.max_id = a.id
            ''',
            [int(user_id), *keys],
        ).fetchall()
    finally:
        conn.close()
    return {str(r['question_key']): bool(r['is_correct']) for r in rows}


def exam_stats(user_id: int, material: str) -> dict[str, dict[str, Any]]:
    """テストファイル → {attempts, last_correct, last_total, best_rate, last_at}（最後まで解いた受験のみ）。"""
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            '''
            SELECT exam_file, total, correct, finished_at
            FROM exam_attempts
            WHERE user_id = ? AND material = ? AND finished_at IS NOT NULL AND mode = 'all' AND total > 0
            ORDER BY id ASC
            ''',
            (int(user_id), material),
        ).fetchall()
    finally:
        conn.close()
    stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = stats.setdefault(str(r['exam_file']), {'attempts': 0, 'best_rate': 0})
        rate = round(int(r['correct']) / int(r['total']) * 100)
        s['attempts'] += 1
        s['best_rate'] = max(s['best_rate'], rate)
        s.update(last_correct=int(r['correct']), last_total=int(r['total']), last_rate=rate, last_at=str(r['finished_at'])[:10])
    return stats
