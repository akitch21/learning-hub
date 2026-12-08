# src/pages/member/exam.py
"""確認テストの受験ページ。1問ずつ回答し、その場で正誤と解説を表示する。

URL: /learning_materials/{教材ID}/exam?file=テストファイル名&mode=all|wrong|section&section=見出しアンカー
"""
import random
import time
from urllib.parse import quote
from nicegui import ui
from components.exam_files import (
    Question,
    exams_for_material,
    material_sections,
    section_question_keys,
    sections_with_descendants,
)
from components.layout.member_layout import member_layout
from components.markdown_view import markdown_view
from components.note_text_dialog import NoteTextDialog
from components.session import require_user_id
from db.exam_repo import finish_attempt, latest_results, record_answer, start_attempt
from db.learning_materials_repo import get_learning_material_by_id
from db.study_log_repo import add_study_log

MODES = ('all', 'wrong', 'section')


def exam_url(material_id: int, *, file: str = '', mode: str = 'all', section: str = '') -> str:
    params = [f'mode={mode}']
    if file:
        params.append(f'file={quote(file)}')
    if section:
        params.append(f'section={quote(section)}')
    return f'/learning_materials/{material_id}/exam?' + '&'.join(params)


class ExamPage:
    def __init__(self, user_id: int, material_id: int, file: str, mode: str, section: str) -> None:
        self.user_id = user_id
        self.material_id = int(material_id)
        self.file = file
        self.mode = mode if mode in MODES else 'all'
        self.section = section
        self.material = get_learning_material_by_id(user_id, self.material_id)
        self.title = '確認テスト'
        self.questions: list[Question] = []
        self.order: list[list[int]] = []       # 問題ごとの選択肢の表示順（元の番号）
        self.results: list[bool | None] = []
        self.index = 0
        self.attempt_id: int | None = None
        self.started = time.time()
        self.finished = False
        if self.material:
            self._prepare()

    # --- 出題する問題を決める ---
    def _prepare(self) -> None:
        code, note_file = self.material['code'], self.material['noteFile']
        exams, _ = exams_for_material(code, note_file)
        shuffle = True
        if self.mode == 'section':
            sections = material_sections(note_file)
            section_title = next((s['title'] for s in sections if s['anchor'] == self.section), self.section)
            anchors = set(sections_with_descendants(sections).get(self.section, [self.section]))
            keys = {k for a, ks in section_question_keys(exams, note_file).items() if a in anchors for k in ks}
            seen: set[str] = set()
            for exam in exams:
                for q in exam.questions:
                    if q.key in keys and q.key not in seen:
                        seen.add(q.key)
                        self.questions.append(q)
            self.title = f'セクション「{section_title}」の確認テスト'
        else:
            exam = next((e for e in exams if e.file == self.file), None)
            if exam is None:
                return
            shuffle = exam.shuffle
            questions = list(exam.questions)
            if self.mode == 'wrong':
                latest = latest_results(self.user_id, [q.key for q in questions])
                questions = [q for q in questions if latest.get(q.key) is False]
                self.title = f'{exam.title}（間違えた問題）'
            else:
                self.title = exam.title
            self.questions = questions

        if shuffle:
            random.shuffle(self.questions)
        self.order = [
            random.sample(range(len(q.choices)), len(q.choices)) if shuffle else list(range(len(q.choices)))
            for q in self.questions
        ]
        self.results = [None] * len(self.questions)

    # --- 記録 ---
    def _record(self, question: Question, selected: list[int], correct: bool) -> None:
        if self.attempt_id is None:
            self.attempt_id = start_attempt(
                self.user_id,
                self.material['code'],
                self.file if self.mode != 'section' else '',
                self.title,
                self.mode,
                len(self.questions),
            )
        record_answer(self.user_id, self.attempt_id, question.key, selected, correct)

    def _finish(self) -> None:
        if self.finished or self.attempt_id is None:
            return
        self.finished = True
        result = finish_attempt(self.user_id, self.attempt_id)
        if not result:
            return
        minutes = max(1, round((time.time() - self.started) / 60))
        hours, mins = divmod(min(minutes, 24 * 60), 60)
        ok, message, _ = add_study_log(
            self.user_id,
            material=self.material['code'],
            section='確認テスト',
            hours=hours,
            minutes=mins,
            memo=f"{self.title}：{result['correct']}/{result['total']}問正解",
        )
        if ok:
            ui.notify(f'学習記録に {hours}時間{mins}分 を追加しました' if hours else f'学習記録に {mins}分 を追加しました', type='positive')
        else:
            ui.notify(message, type='warning')

    # --- 画面 ---
    def render(self) -> None:
        with member_layout('学習アプリ - 確認テスト', info_text='1問ずつ回答すると、その場で正誤と解説が表示されます。') as ctx:
            if ctx is None:
                return
            back_url = f'/learning_materials/{self.material_id}'
            ui.button('教材に戻る', icon='arrow_back', on_click=lambda: ui.navigate.to(back_url)).props('outline').classes('mb-4')

            if not self.material:
                ui.label('教材が見つかりません').classes('text-2xl font-bold')
                return
            if not self.questions:
                with ui.card().classes('w-full max-w-3xl p-6 gap-2'):
                    ui.label('出題できる問題がありません').classes('text-xl font-bold')
                    message = {
                        'wrong': '間違えた問題はありません。',
                        'section': 'このセクションに紐づく問題がありません。',
                    }.get(self.mode, 'テストファイルが見つからないか、問題がありません。')
                    ui.label(message).classes('text-gray-600')
                return

            self.text_dialog = NoteTextDialog()
            with ui.column().classes('w-full max-w-3xl gap-3'):
                ui.label(f"{self.material['code']} - {self.material['title']}").classes('text-sm text-gray-500')
                ui.label(self.title).classes('text-3xl font-bold')
                self.body()

    @ui.refreshable_method
    def body(self) -> None:
        if self.index >= len(self.questions):
            self._render_summary()
        else:
            self._render_question()

    def _reference_buttons(self, question: Question) -> None:
        if not question.references:
            return
        with ui.row().classes('items-center gap-2 flex-wrap'):
            ui.label('テキストで確認:').classes('text-sm text-gray-600')
            for ref in question.references:
                ui.button(
                    ref.label,
                    icon='menu_book',
                    on_click=lambda _, r=ref: self.text_dialog.open(r.note_file, r.anchor),
                ).props('outline dense no-caps')

    def _render_question(self) -> None:
        q = self.questions[self.index]
        order = self.order[self.index]
        total = len(self.questions)
        state: dict = {'selected': set(), 'answered': False}

        with ui.row().classes('items-center gap-3 w-full'):
            ui.label(f'問題 {self.index + 1} / {total}').classes('text-sm font-bold text-gray-600')
            ui.linear_progress(value=self.index / total, show_value=False).props('rounded').classes('flex-1')

        with ui.card().classes('w-full p-5 gap-3'):
            ui.label(q.title).classes('text-xl font-bold')
            if q.prompt:
                markdown_view(q.prompt).classes('w-full')
            if q.multiple:
                ui.label(f'正しいものをすべて選んでください（{len(q.correct)}つ）').classes('text-sm text-primary font-bold')

            choice_area = ui.column().classes('w-full gap-1')

            def render_choices() -> None:
                choice_area.clear()
                with choice_area:
                    if not state['answered']:
                        if q.multiple:
                            for original in order:
                                ui.checkbox(
                                    q.choices[original],
                                    on_change=lambda e, o=original: (
                                        state['selected'].add(o) if e.value else state['selected'].discard(o),
                                        update_answer_button(),
                                    ),
                                )
                        else:
                            ui.radio(
                                {original: q.choices[original] for original in order},
                                on_change=lambda e: (state.update(selected={e.value}), update_answer_button()),
                            ).props('dense').classes('gap-1')
                        return
                    for original in order:
                        is_correct = original in q.correct
                        chosen = original in state['selected']
                        if is_correct:
                            icon, color, bg = 'check_circle', 'text-green-700', 'bg-green-50 border-green-300'
                        elif chosen:
                            icon, color, bg = 'cancel', 'text-red-700', 'bg-red-50 border-red-300'
                        else:
                            icon, color, bg = 'radio_button_unchecked', 'text-gray-400', 'bg-white border-gray-200'
                        with ui.row().classes(f'items-center gap-2 w-full p-2 border rounded no-wrap {bg}'):
                            ui.icon(icon).classes(color)
                            ui.label(q.choices[original]).classes('flex-1')
                            if chosen:
                                ui.badge('あなたの回答').props('outline')

            result_area = ui.column().classes('w-full gap-3')

            def update_answer_button() -> None:
                answer_btn.set_enabled(bool(state['selected']))

            def answer() -> None:
                if not state['selected'] or state['answered']:
                    return
                state['answered'] = True
                correct = state['selected'] == set(q.correct)
                self.results[self.index] = correct
                self._record(q, sorted(state['selected']), correct)
                answer_btn.set_visibility(False)
                render_choices()
                with result_area:
                    if correct:
                        with ui.row().classes('items-center gap-2 text-green-700'):
                            ui.icon('check_circle', size='md')
                            ui.label('正解').classes('text-xl font-bold')
                    else:
                        with ui.row().classes('items-center gap-2 text-red-700'):
                            ui.icon('cancel', size='md')
                            ui.label('不正解').classes('text-xl font-bold')
                    if q.explanation:
                        with ui.column().classes('w-full gap-1 p-3 rounded bg-gray-50 border border-gray-200'):
                            ui.label('解説').classes('text-sm font-bold text-gray-600')
                            markdown_view(q.explanation).classes('w-full')
                    self._reference_buttons(q)
                    last = self.index + 1 >= total
                    ui.button(
                        '結果を見る' if last else '次の問題へ',
                        icon='flag' if last else 'arrow_forward',
                        on_click=self._next,
                    ).classes('self-end')

            render_choices()
            answer_btn = ui.button('回答する', icon='check', on_click=answer).classes('self-end')
            answer_btn.set_enabled(False)

    def _next(self) -> None:
        self.index += 1
        if self.index >= len(self.questions):
            self._finish()
        self.body.refresh()

    def _render_summary(self) -> None:
        answered = [r for r in self.results if r is not None]
        correct = sum(1 for r in answered if r)
        total = len(self.questions)
        rate = round(correct / total * 100) if total else 0

        with ui.card().classes('w-full p-5 gap-2'):
            ui.label('結果').classes('text-sm font-bold text-gray-600')
            ui.label(f'{correct} / {total} 問正解（{rate}%）').classes('text-3xl font-bold')
            ui.linear_progress(value=rate / 100, show_value=False).props('rounded size=10px')

        with ui.card().classes('w-full p-5 gap-2'):
            ui.label('問題ごとの結果').classes('text-lg font-bold')
            for q, result in zip(self.questions, self.results):
                with ui.row().classes('items-center gap-2 w-full py-1 border-b border-gray-200 no-wrap'):
                    ui.icon('check_circle' if result else 'cancel').classes('text-green-700' if result else 'text-red-700')
                    ui.label(q.title).classes('flex-1')
                    for ref in q.references:
                        ui.button(
                            icon='menu_book',
                            on_click=lambda _, r=ref: self.text_dialog.open(r.note_file, r.anchor),
                        ).props('flat round dense').tooltip(f'テキストで確認：{ref.label}')

        wrong = total - correct
        with ui.row().classes('gap-2 flex-wrap'):
            if wrong and self.mode != 'section':
                ui.button(
                    '間違えた問題を解き直す',
                    icon='replay',
                    on_click=lambda: ui.navigate.to(exam_url(self.material_id, file=self.file, mode='wrong')),
                )
            ui.button(
                'もう一度解く',
                icon='restart_alt',
                on_click=lambda: ui.navigate.to(
                    exam_url(self.material_id, file=self.file, mode=self.mode, section=self.section)
                    if self.mode != 'wrong'
                    else exam_url(self.material_id, file=self.file)
                ),
            ).props('outline')
            ui.button(
                '教材に戻る',
                icon='arrow_back',
                on_click=lambda: ui.navigate.to(f'/learning_materials/{self.material_id}'),
            ).props('outline')


@ui.page('/learning_materials/{material_id}/exam')
def exam_page(material_id: int, file: str = '', mode: str = 'all', section: str = '') -> None:
    user_id = require_user_id()
    if user_id is None:
        return
    ExamPage(user_id, material_id, file, mode, section).render()
