# db/planner_repo.py
from collections import defaultdict
from datetime import date, timedelta
from typing import Any
from db.connection import get_connection
from db.schema import init_db


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def get_planner_metrics(user_id: int, daily_goal_hours: float = 2.0) -> dict[str, Any]:
    """todo_items と study_logs から計画表向けの進捗・学習実績・バーンダウン系列を算出する。"""
    init_db()
    conn = get_connection()
    try:
        todo_rows = conn.execute(
            '''
            SELECT id, due, material, task, done
            FROM todo_items
            WHERE user_id = ?
            ORDER BY due ASC, id ASC
            ''',
            (int(user_id),),
        ).fetchall()

        log_rows = conn.execute(
            '''
            SELECT id, date, material, minutes, memo
            FROM study_logs
            WHERE user_id = ?
            ORDER BY date ASC, id ASC
            ''',
            (int(user_id),),
        ).fetchall()
    finally:
        conn.close()

    todos = [
        {
            'id': int(r['id']),
            'due': str(r['due'] or ''),
            'material': str(r['material'] or '一般'),
            'task': str(r['task'] or ''),
            'done': str(r['done'] or '未完了'),
        }
        for r in todo_rows
    ]

    total_tasks = len(todos)
    done_tasks = sum(1 for t in todos if t['done'] == '完了')
    remaining_tasks = total_tasks - done_tasks
    completion_rate = round((done_tasks / total_tasks) * 100) if total_tasks > 0 else 0

    total_study_minutes = sum(max(0, int(r['minutes'] or 0)) for r in log_rows)
    total_study_hours = round(total_study_minutes / 60, 2)

    # バーンダウン用の日付範囲を決定（todo_items の期限があればその範囲、なければ今日から7日間）
    today = date.today()
    valid_dates = [d for d in (_parse_iso_date(t['due']) for t in todos) if d is not None]
    if valid_dates:
        start_date = min(today, min(valid_dates))
        end_date = max(today + timedelta(days=3), max(valid_dates))
    else:
        start_date = today
        end_date = today + timedelta(days=6)

    if end_date < start_date:
        end_date = start_date

    day_count = (end_date - start_date).days + 1
    date_labels: list[str] = []
    ideal_remaining: list[float] = []
    actual_remaining: list[int] = []
    daily_study_hours_series: list[float] = []

    # 日付ごとの実績学習分数
    minutes_by_date: dict[str, int] = defaultdict(int)
    for r in log_rows:
        d_str = str(r['date'] or '')[:10]
        if d_str:
            minutes_by_date[d_str] += max(0, int(r['minutes'] or 0))

    # 期限日ごとの完了予定数・未完了数
    # 実績残数ライン: 期限が当該日以降（または未定）の「未完了」タスク数 + 当該日以降に期限があるタスクの残存イメージ
    undone_items = [t for t in todos if t['done'] != '完了']

    for idx in range(day_count):
        cur_date = start_date + timedelta(days=idx)
        cur_iso = cur_date.isoformat()
        date_labels.append(cur_iso)

        # 理想残タスク数: 開始日に total_tasks、終了日に 0 へ線形減少
        if day_count <= 1:
            ideal_val = 0.0
        else:
            ideal_val = round(total_tasks * (1.0 - (idx / (day_count - 1))), 1)
        ideal_remaining.append(ideal_val)

        # 実績残タスク数: 現在の未完了タスクのうち、期限が cur_iso 以降または期限未定の件数
        # （過去期限の未完了分も残タスクとしてカウント）
        rem_for_day = 0
        for t in undone_items:
            due_str = t['due']
            if not due_str or due_str >= cur_iso:
                rem_for_day += 1
        # すでに過ぎている日付の残タスクは現在の未完了総数ベースで表示
        if cur_date <= today:
            rem_for_day = remaining_tasks
        actual_remaining.append(rem_for_day)

        daily_study_hours_series.append(round(minutes_by_date[cur_iso] / 60, 2))

    # 教材別のタスク進捗と学習時間
    materials = sorted(
        {t['material'] for t in todos if t['material']}
        | {str(r['material'] or '一般') for r in log_rows if r['material']}
    )
    material_breakdown: list[dict[str, Any]] = []
    for mat in materials:
        mat_todos = [t for t in todos if t['material'] == mat]
        m_total = len(mat_todos)
        m_done = sum(1 for t in mat_todos if t['done'] == '完了')
        m_rate = round((m_done / m_total) * 100) if m_total > 0 else 0
        m_mins = sum(max(0, int(r['minutes'] or 0)) for r in log_rows if str(r['material'] or '一般') == mat)
        material_breakdown.append(
            {
                'material': mat,
                'done_tasks': m_done,
                'total_tasks': m_total,
                'task_rate': m_rate,
                'study_minutes': m_mins,
                'study_hours': round(m_mins / 60, 2),
            }
        )

    goal_hours = max(0.5, float(daily_goal_hours or 2.0))
    expected_hours_by_today = round(goal_hours * max(1, (today - start_date).days + 1), 2)
    study_pace_rate = (
        min(150, round((total_study_hours / expected_hours_by_today) * 100))
        if expected_hours_by_today > 0
        else 0
    )

    return {
        'total_tasks': total_tasks,
        'done_tasks': done_tasks,
        'remaining_tasks': remaining_tasks,
        'completion_rate': completion_rate,
        'total_study_minutes': total_study_minutes,
        'total_study_hours': total_study_hours,
        'daily_goal_hours': goal_hours,
        'study_pace_rate': study_pace_rate,
        'burndown': {
            'dates': date_labels,
            'ideal_remaining': ideal_remaining,
            'actual_remaining': actual_remaining,
            'daily_study_hours': daily_study_hours_series,
        },
        'material_breakdown': material_breakdown,
        'todos': todos,
    }