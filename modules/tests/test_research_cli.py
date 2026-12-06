"""CLI for the Research watchlist: insert, dedupe, validation, list, exists, audit."""
import json
import sqlite3
from datetime import date, timedelta

import pytest

from modules import research as rs, audit

ADMIN = {'username': 'test_admin', 'role': 'admin'}

ADD = [
    'add',
    '--title', 'Synthetic open-model briefing note',
    '--source-url', 'https://example.org/research/note',
    '--summary', 'A synthetic summary of a public post, not independently verified by Morut.',
    '--tags', 'open-model, news',
    '--relevance', 'Useful as a watchlist exercise for guideline-checked decision support.',
    '--evidence', 'news',
    '--seen-via', 'Example digest',
]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rs, 'DB_PATH', tmp_path / 'research.sqlite')
    monkeypatch.setattr(audit, 'DEFAULT_LOG', tmp_path / 'audit.jsonl')
    # Tests that need a missing DB call init themselves; most start from a seeded store.
    rs.init_db()


def _run(argv, capsys):
    code = rs.cli_main(argv)
    out = capsys.readouterr()
    body = json.loads(out.out)
    return code, body, out.err


def test_cli_add_inserts_journal_and_shared_audit(capsys):
    code, body, _ = _run(ADD, capsys)
    assert code == 0 and body['status'] == 'added' and body['id'].startswith('RES-')
    assert body['added_by'] == 'research-bot' and body['evidence'] == 'news'
    item = [w for w in rs.list_watch(ADMIN) if w['id'] == body['id']][0]
    assert item['source'] == 'Example digest' and item['source_url'] == 'https://example.org/research/note'
    with rs._conn() as c:
        ev = c.execute('SELECT * FROM events ORDER BY seq DESC LIMIT 1').fetchone()
    assert ev['actor'] == 'research-bot' and ev['action'] == 'watch' and ev['resource'] == body['id']
    recs = [json.loads(l) for l in audit.DEFAULT_LOG.read_text().splitlines()]
    last = [r for r in recs if r['action'] == 'research:watch'][-1]
    assert last['user'] == 'research-bot' and last['resource'] == body['id'] and last['outcome'] == 'success'
    assert rs.verify_journal(ADMIN)['ok']


def test_cli_dedupes_normalized_url_and_title(capsys):
    code, first, _ = _run(ADD, capsys)
    assert code == 0 and first['status'] == 'added'
    # Trailing slash, uppercase host, tracking query — same URL.
    code, by_url, _ = _run([
        'add', '--title', 'A different title for the same link',
        '--source-url', 'https://EXAMPLE.org/research/note/?utm_source=x',
        '--summary', 'Another synthetic summary.', '--tags', 'news',
        '--relevance', 'Same source.', '--evidence', 'news',
    ], capsys)
    assert code == 0 and by_url['status'] == 'skipped' and by_url['reason'] == 'duplicate'
    assert by_url['match'] == 'url' and by_url['existing_id'] == first['id']
    # Same title, punctuation / EXAMPLE suffix / different URL.
    code, by_title, _ = _run([
        'add', '--title', 'Synthetic open-model briefing note (EXAMPLE entry)',
        '--source-url', 'https://example.org/other',
        '--summary', 'Another synthetic summary.', '--tags', 'news',
        '--relevance', 'Same title.', '--evidence', 'news',
    ], capsys)
    assert code == 0 and by_title['status'] == 'skipped' and by_title['match'] == 'title'
    assert by_title['existing_id'] == first['id']
    # Empty URLs must not collide with each other (CellGemma and placeholders have none).
    empties = [w for w in rs.list_watch(ADMIN) if not w['source_url']]
    assert len(empties) >= 3


def test_cli_validation_errors_are_json(capsys):
    def bad(extra):
        argv = ['add', '--title', 'T', '--summary', 'A short synthetic summary.',
                '--relevance', 'r', '--evidence', 'news'] + extra
        return _run(argv, capsys)

    code, body, _ = bad(['--source-url', 'javascript:alert(1)'])
    assert code == 2 and body['status'] == 'error' and 'source_url' in body['error']
    code, body, _ = bad(['--evidence', 'rumour'])
    assert code == 2 and body['status'] == 'error' and 'evidence' in body['error']
    code, body, _ = _run([
        'add', '--title', '', '--summary', 'x', '--relevance', 'r', '--evidence', 'news',
    ], capsys)
    assert code == 2 and body['status'] == 'error'
    code, body, _ = _run([
        'add', '--title', 'Contact later', '--summary', 'Write to someone@example.com please',
        '--relevance', 'r', '--evidence', 'news',
    ], capsys)
    assert code == 2 and body['status'] == 'error' and 'email' in body['error']
    # Seeded MedGemma 2 is unchanged by failed attempts.
    assert any('MedGemma 2' in w['title'] for w in rs.list_watch(ADMIN))


def test_cli_list_since_and_exists(capsys):
    today = date.today().isoformat()  # not Chicago-safe on a zone edge; use module date
    today = rs.today()
    tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    code, body, _ = _run(['list', '--since', yesterday], capsys)
    assert code == 0 and body['status'] == 'ok' and body['count'] >= 5
    assert any('MedGemma 2' in i['title'] for i in body['items'])
    code, body, _ = _run(['list', '--since', tomorrow], capsys)
    assert code == 0 and body['count'] == 0 and body['items'] == []
    code, body, _ = _run(['list', '--since', '07/12/2026'], capsys)
    assert code == 2 and 'YYYY-MM-DD' in body['error']
    code, body, _ = _run(['exists', '--source-url', 'https://lnkd.in/p/gAUNq5ex'], capsys)
    assert code == 0 and body['exists'] is True and body['match'] == 'url'
    assert 'MedGemma 2' in body['existing_title']
    code, body, _ = _run(['exists', '--title', 'no such watchlist item'], capsys)
    assert code == 0 and body['exists'] is False
    code, body, _ = _run(['exists'], capsys)
    assert code == 2 and 'title' in body['error']


def test_cli_creates_and_seeds_db_if_missing(tmp_path, monkeypatch, capsys):
    fresh = tmp_path / 'fresh-dir' / 'research.sqlite'
    monkeypatch.setattr(rs, 'DB_PATH', fresh)
    monkeypatch.setattr(audit, 'DEFAULT_LOG', tmp_path / 'fresh-dir' / 'audit.jsonl')
    assert not fresh.exists()
    code, body, _ = _run(ADD, capsys)
    assert code == 0 and body['status'] == 'added' and fresh.exists()
    titles = [w['title'] for w in rs.list_watch(ADMIN)]
    assert any('CellGemma' in t for t in titles) and any('MedGemma 2' in t for t in titles)
    assert any(i['title'].startswith('Guideline-checked') for i in rs.list_ideas(ADMIN))


def test_cli_script_entrypoint_equivalent():
    # python -m modules.research is cli_main; scripts/research_add.py only delegates to it.
    from pathlib import Path
    script = Path(__file__).resolve().parents[2] / 'scripts' / 'research_add.py'
    assert script.is_file() and 'cli_main' in script.read_text()


def test_backfill_adds_missing_example_catalog(tmp_path, monkeypatch):
    """An older seeded database (no MedGemma 2 / CDS idea) is upgraded on init_db()."""
    db = tmp_path / 'old.sqlite'
    monkeypatch.setattr(rs, 'DB_PATH', db)
    monkeypatch.setattr(audit, 'DEFAULT_LOG', tmp_path / 'old-audit.jsonl')
    # Build a pre-upgrade schema with the original six ideas / four watch items only.
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as c:
        c.executescript('''
        CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE ideas(id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
          division TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL, owner TEXT,
          impact INTEGER, effort INTEGER, example INTEGER NOT NULL DEFAULT 0,
          created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE votes(idea_id TEXT NOT NULL, username TEXT NOT NULL, ts TEXT NOT NULL,
          PRIMARY KEY(idea_id, username));
        CREATE TABLE comments(id TEXT PRIMARY KEY, idea_id TEXT NOT NULL, author TEXT NOT NULL,
          body TEXT NOT NULL, ts TEXT NOT NULL);
        CREATE TABLE status_history(id INTEGER PRIMARY KEY AUTOINCREMENT, idea_id TEXT NOT NULL,
          from_status TEXT, to_status TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL, ts TEXT NOT NULL);
        CREATE TABLE watch_items(id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL,
          source_url TEXT NOT NULL, summary TEXT NOT NULL, tags TEXT NOT NULL, relevance TEXT NOT NULL,
          evidence TEXT NOT NULL, idea_id TEXT, example INTEGER NOT NULL DEFAULT 0,
          added_by TEXT NOT NULL, added_on TEXT NOT NULL);
        CREATE TABLE events(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, resource TEXT NOT NULL, detail TEXT NOT NULL, prev_hash TEXT NOT NULL,
          hash TEXT NOT NULL);
        INSERT INTO metadata VALUES ('seeded', '2026-11-09');
        INSERT INTO ideas VALUES ('IDEA-0001','Open-model research sandbox on synthetic data','EXAMPLE old',
          'Cross-division','AI/ML','Exploring','Ops manager',4,3,1,'system_seed','t','t');
        INSERT INTO watch_items VALUES ('RES-0001','CellGemma: open model for predicting cell response (EXAMPLE entry)',
          'LinkedIn post seen by Morgan (original link not captured)','','old summary','ai, open-model',
          'sandbox','preclinical','IDEA-0001',1,'system_seed','2026-11-09');
        INSERT INTO events VALUES (1,'t','system_seed','seed','research','{}','0000000000000000000000000000000000000000000000000000000000000000',
          '0000000000000000000000000000000000000000000000000000000000000001');
        ''')
    rs.init_db()
    ideas = rs.list_ideas(ADMIN)
    watch = rs.list_watch(ADMIN)
    assert any(i['title'].startswith('Guideline-checked') for i in ideas)
    med = [w for w in watch if 'MedGemma 2' in w['title']][0]
    cds = [i for i in ideas if i['title'].startswith('Guideline-checked')][0]
    assert med['idea_id'] == cds['id'] and med['example'] and cds['example']
    assert med['source_url'] == 'https://lnkd.in/p/gAUNq5ex'
    # Backfill is idempotent.
    rs.init_db()
    assert len([i for i in rs.list_ideas(ADMIN) if i['title'].startswith('Guideline-checked')]) == 1
    assert len([w for w in rs.list_watch(ADMIN) if 'MedGemma 2' in w['title']]) == 1
