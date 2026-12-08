# src/pages/index.py
"""トップページ（ランディングページ）。資格試験を受ける個人の方に向けた紹介ページ。

デザインの軸は「方眼ノート」と「赤シート」。ヒーローの例文は赤シートで答えが隠れていて、
カーソルを合わせる・タップする・キーボードでフォーカスすると答えが見える。
"""
import html
from nicegui import ui
from components.session import current_user_id

_HEAD = '''
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Klee+One:wght@600&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap" rel="stylesheet">
<style>
    :root {
        --lp-paper: #FCFDFE;
        --lp-grid: #DCE7F3;
        --lp-ink: #1E2742;
        --lp-blue: #3874C8;
        --lp-sheet: #D7263D;
        --lp-red-ink: #E4572E;
        --lp-muted: #5A6378;
    }
    body { background: var(--lp-paper); }
    .nicegui-content { padding: 0 !important; gap: 0 !important; }

    .lp {
        width: 100%;
        color: var(--lp-ink);
        font-family: 'Zen Kaku Gothic New', 'Hiragino Kaku Gothic ProN', 'Yu Gothic', 'Meiryo', sans-serif;
        font-size: 1rem;
        line-height: 1.9;
    }
    .lp-inner { max-width: 68rem; margin: 0 auto; padding: 0 1.5rem; }
    .lp a { color: inherit; }
    .lp a:focus-visible, .lp .lp-sheet:focus-visible {
        outline: 3px solid var(--lp-blue);
        outline-offset: 3px;
        border-radius: 4px;
    }

    /* ヘッダー */
    .lp-header { border-bottom: 1px solid var(--lp-grid); background: var(--lp-paper); }
    .lp-header .lp-inner { display: flex; align-items: center; justify-content: space-between; height: 4rem; }
    .lp-brand { font-weight: 700; font-size: 1.125rem; letter-spacing: 0.04em; text-decoration: none; }
    .lp-nav { display: flex; gap: 1.5rem; align-items: center; font-size: 0.95rem; }
    .lp-nav a { text-decoration: none; }
    .lp-nav a:hover { text-decoration: underline; text-underline-offset: 4px; }

    /* ヒーロー：方眼ノート */
    .lp-hero {
        background-color: var(--lp-paper);
        background-image:
            linear-gradient(var(--lp-grid) 1px, transparent 1px),
            linear-gradient(90deg, var(--lp-grid) 1px, transparent 1px);
        background-size: 24px 24px;
        background-position: -1px -1px;
        border-bottom: 1px solid var(--lp-grid);
        padding: 5.5rem 0 5rem;
    }
    .lp-hero h1 {
        margin: 0;
        font-size: clamp(2.25rem, 6vw, 4.25rem);
        line-height: 1.25;
        font-weight: 700;
        letter-spacing: 0.04em;
    }
    .lp-lead { margin: 1.5rem 0 0; max-width: 34em; font-size: 1.125rem; color: var(--lp-muted); }

    /* 赤シートの例文 */
    .lp-sample {
        margin: 3rem 0 0;
        max-width: 40em;
        padding: 1.25rem 1.5rem;
        background: #FFFFFF;
        border: 1px solid var(--lp-grid);
        border-radius: 6px;
        font-size: clamp(1.125rem, 2.4vw, 1.375rem);
        line-height: 2.2;
    }
    .lp-nowrap { white-space: nowrap; }  /* 赤シートと直後の句読点を同じ行に置く */
    .lp-sheet {
        position: relative;
        display: inline-block;
        margin: 0 0.15em;
        padding: 0 0.2em;
        color: var(--lp-red-ink);
        font-family: 'Klee One', 'Zen Kaku Gothic New', serif;
        font-weight: 600;
        cursor: pointer;
    }
    .lp-sheet::after {
        content: '';
        position: absolute;
        inset: 0.25em -0.15em;
        background: var(--lp-sheet);
        border-radius: 3px;
        transform-origin: right center;
        transition: transform 0.35s cubic-bezier(0.2, 0.7, 0.2, 1);
    }
    .lp-sheet:hover::after, .lp-sheet:focus::after { transform: scaleX(0); }
    .lp-hint {
        margin: 0.75rem 0 0;
        font-family: 'Klee One', 'Zen Kaku Gothic New', serif;
        font-size: 0.9rem;
        color: var(--lp-muted);
    }

    /* ボタン */
    .lp-actions { display: flex; flex-wrap: wrap; gap: 1rem 1.75rem; align-items: center; margin-top: 2.75rem; }
    .lp-btn {
        display: inline-block;
        padding: 0.8rem 1.6rem;
        border-radius: 6px;
        background: var(--lp-blue);
        color: #FFFFFF !important;
        font-weight: 700;
        text-decoration: none;
        letter-spacing: 0.04em;
    }
    .lp-btn:hover { background: #2D62AD; }
    .lp-link { font-weight: 500; text-decoration: underline; text-underline-offset: 5px; }

    /* セクション共通 */
    .lp-section { padding: 5rem 0; }
    .lp-section h2 { margin: 0 0 2rem; font-size: clamp(1.5rem, 3vw, 2rem); font-weight: 700; letter-spacing: 0.04em; }

    /* できること：ノートの罫線のような行 */
    .lp-rows { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--lp-ink); }
    .lp-rows li {
        display: grid;
        grid-template-columns: 13rem 1fr;
        gap: 0.5rem 2rem;
        align-items: baseline;
        padding: 1.25rem 0;
        border-bottom: 1px solid var(--lp-grid);
    }
    .lp-rows h3 { margin: 0; font-size: 1.125rem; font-weight: 700; }
    .lp-rows p { margin: 0; max-width: 36em; color: var(--lp-muted); }

    /* はじめかた：手順 */
    .lp-steps-section { background: #F3F7FC; border-top: 1px solid var(--lp-grid); border-bottom: 1px solid var(--lp-grid); }
    .lp-steps { list-style: none; margin: 0; padding: 0; counter-reset: step; display: grid; gap: 1.75rem; }
    .lp-steps li { counter-increment: step; display: grid; grid-template-columns: 3rem 1fr; align-items: baseline; }
    .lp-steps li::before {
        content: counter(step);
        font-family: 'Klee One', 'Zen Kaku Gothic New', serif;
        font-weight: 600;
        font-size: 2rem;
        line-height: 1;
        color: var(--lp-blue);
    }
    .lp-steps h3 { margin: 0; font-size: 1.125rem; font-weight: 700; }
    .lp-steps p { margin: 0.25rem 0 0; max-width: 36em; color: var(--lp-muted); }
    .lp-steps code {
        font-family: inherit;
        background: #FFFFFF;
        border: 1px solid var(--lp-grid);
        border-radius: 4px;
        padding: 0 0.35em;
        color: var(--lp-ink);
    }

    /* 対応している試験 */
    .lp-catalog { list-style: none; margin: 0; padding: 0; display: grid; gap: 1rem; }
    .lp-catalog li {
        display: grid;
        grid-template-columns: 1fr auto;
        gap: 0.25rem 2rem;
        align-items: baseline;
        padding: 1.25rem 1.5rem;
        background: #FFFFFF;
        border: 1px solid var(--lp-grid);
        border-left: 4px solid var(--lp-blue);
        border-radius: 6px;
    }
    .lp-catalog h3 { margin: 0; font-size: 1.125rem; font-weight: 700; }
    .lp-catalog p { margin: 0; color: var(--lp-muted); font-size: 0.95rem; }
    .lp-catalog .lp-count { white-space: nowrap; }
    .lp-note { margin: 1rem 0 0; color: var(--lp-muted); font-size: 0.9rem; }

    /* 締め */
    .lp-closing { padding: 5rem 0 4rem; }
    .lp-closing p { margin: 0; font-size: clamp(1.25rem, 2.6vw, 1.625rem); font-weight: 700; letter-spacing: 0.03em; }
    .lp-footer { border-top: 1px solid var(--lp-grid); padding: 1.5rem 0; font-size: 0.8125rem; color: var(--lp-muted); }
    .lp-footer p { margin: 0 0 0.25rem; max-width: 60em; }

    @media (max-width: 640px) {
        .lp-hero { padding: 3.5rem 0 3.5rem; }
        .lp-section { padding: 3.5rem 0; }
        .lp-rows li { grid-template-columns: 1fr; }
        .lp-catalog li { grid-template-columns: 1fr; }
        .lp-sample { font-size: 1.0625rem; padding: 1rem 1.125rem; }
        .lp-lead { font-size: 1rem; }
        .lp-nav { gap: 1rem; }
    }
    @media (prefers-reduced-motion: reduce) {
        .lp-sheet::after { transition: none; }
    }
</style>
'''

_FEATURES = (
    ('試験範囲に沿った教材', '試験範囲を章ごとにまとめた教材を読めます。似たサービスの違いは、表や図で見比べられます。'),
    ('確認テスト', '1問ごとに正解と解説が表示されます。間違えた問題は、教材の該当する章をその場で開いて読み直せます。'),
    ('章ごとの理解度', 'テストの結果から、章ごとの正答率が分かります。苦手な章だけを解き直すこともできます。'),
    ('学習時間の記録', 'タイマーで測った時間がそのまま記録され、1日の目標に対してどれだけ進んだかを確認できます。'),
    ('試験日までの計画', '教材ごとに学習期間と予定時間を決めて、予定どおり進んでいるかをグラフで確かめられます。'),
)

_STEPS = (
    ('アカウントを作る', 'ユーザーネームとパスワードを決めるだけで始められます。'),
    ('教材を読む', '学習教材から受験する試験を選び、章ごとに読み進めます。タイマーで学習時間も記録できます。'),
    ('確認テストで苦手を見つける', '章ごとの正答率を見て、苦手な章を読み直し、もう一度解きます。'),
)

_TRADEMARK_NOTE = (
    'Amazon Web Services、AWS および AWS 認定は、米国その他の国における Amazon.com, Inc. またはその関連会社の商標です。'
    '本サービスはアマゾン ウェブ サービスとは関係がなく、認定試験の実際の問題は掲載していません。'
)


def _catalog() -> list[dict]:
    """対応している試験（教材）の一覧。教材の章数と確認テストの問題数を数える。"""
    from components.exam_files import exams_for_material, material_sections
    from components.note_files import scan_note_materials

    items = []
    try:
        entries, _ = scan_note_materials()
    except OSError:
        return items
    for entry in entries:
        chapters = [
            s for s in material_sections(entry['note_file'])
            if s['level'] == 2 and s['title'] not in ('目次', '試験範囲')
        ]
        exams, _ = exams_for_material(entry['code'], entry['note_file'])
        items.append(
            {
                'title': entry['title'],
                'chapters': len(chapters),
                'questions': sum(len(e.questions) for e in exams),
            }
        )
    return items


def _actions_html(logged_in: bool) -> str:
    if logged_in:
        return '<a class="lp-btn" href="/dashboard">ダッシュボードを開く</a>'
    return '<a class="lp-btn" href="/register">アカウントを作って始める</a><a class="lp-link" href="/login">ログイン</a>'


def _catalog_html(items: list[dict]) -> str:
    if not items:
        return '<p class="lp-note">対応している試験は準備中です。</p>'
    rows = []
    for item in items:
        counts = [f'全 {item["chapters"]} 章'] if item['chapters'] else []
        if item['questions']:
            counts.append(f'確認テスト {item["questions"]} 問')
        rows.append(
            f'<li><h3>{html.escape(item["title"])}</h3>'
            f'<p class="lp-count">{html.escape("、".join(counts))}</p></li>'
        )
    return f'<ul class="lp-catalog">{"".join(rows)}</ul>'


def _build_html(logged_in: bool, catalog: list[dict]) -> str:
    nav = (
        '<a href="/dashboard">ダッシュボード</a>'
        if logged_in
        else '<a href="/login">ログイン</a><a href="/register">新規登録</a>'
    )
    features = ''.join(f'<li><h3>{title}</h3><p>{body}</p></li>' for title, body in _FEATURES)
    steps = ''.join(f'<li><div><h3>{title}</h3><p>{body}</p></div></li>' for title, body in _STEPS)
    return f'''
<div class="lp">
    <header class="lp-header">
        <div class="lp-inner">
            <a class="lp-brand" href="/">学習アプリ</a>
            <nav class="lp-nav" aria-label="アカウント">{nav}</nav>
        </div>
    </header>

    <main>
        <section class="lp-hero">
            <div class="lp-inner">
                <h1>読んで、隠して、<br>思い出す。</h1>
                <p class="lp-lead">資格試験の教材と確認テストで、苦手な章を見つけて読み直す。間違えた問題から、教材のその章へすぐに戻れます。</p>
                <p class="lp-sample">セキュリティグループは<span class="lp-nowrap"><span class="lp-sheet" tabindex="0" role="button" aria-label="答え：ステートフル">ステートフル</span>、</span>ネットワーク ACL は<span class="lp-nowrap"><span class="lp-sheet" tabindex="0" role="button" aria-label="答え：ステートレス">ステートレス</span>で</span>動作する。</p>
                <p class="lp-hint">赤シートにカーソルを合わせるか、タップすると答えが見えます</p>
                <div class="lp-actions">{_actions_html(logged_in)}</div>
            </div>
        </section>

        <section class="lp-section" aria-labelledby="lp-catalog">
            <div class="lp-inner">
                <h2 id="lp-catalog">対応している試験</h2>
                {_catalog_html(catalog)}
            </div>
        </section>

        <section class="lp-section" aria-labelledby="lp-features">
            <div class="lp-inner">
                <h2 id="lp-features">できること</h2>
                <ul class="lp-rows">{features}</ul>
            </div>
        </section>

        <section class="lp-section lp-steps-section" aria-labelledby="lp-steps">
            <div class="lp-inner">
                <h2 id="lp-steps">はじめかた</h2>
                <ol class="lp-steps">{steps}</ol>
            </div>
        </section>

        <section class="lp-closing">
            <div class="lp-inner">
                <p>今日の 25 分から始めましょう。</p>
                <div class="lp-actions">{_actions_html(logged_in)}</div>
            </div>
        </section>
    </main>

    <footer class="lp-footer">
        <div class="lp-inner">
            <p>学習アプリ</p>
            <p>{html.escape(_TRADEMARK_NOTE)}</p>
        </div>
    </footer>
</div>
'''


@ui.page('/')
def index_page() -> None:
    ui.page_title('学習アプリ')
    ui.add_head_html(_HEAD)
    logged_in = current_user_id() is not None
    # 自分で書いた固定の HTML（教材名はエスケープ済み）なので、サニタイズは不要
    ui.html(_build_html(logged_in, _catalog()), sanitize=False).classes('w-full')
