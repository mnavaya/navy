"""Morut Research & Innovation: idea board, research watchlist and brief generator.

Synthetic / de-identified demonstration. Everything here is planning material: it never
diagnoses, never recommends treatment and never approves clinical use of anything.
Mutations and the local hash-chained journal commit in one SQLite transaction; access and
writes are also recorded in the shared hash-chained audit log (modules.audit).
"""
from __future__ import annotations
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse
from zoneinfo import ZoneInfo
from . import audit
from .permissions_ext import can

DB_PATH = Path(__file__).resolve().parent / 'data' / 'research.sqlite'

STATUSES = ('Idea', 'Exploring', 'Pilot candidate', 'Adopted', 'Parked')
# Allowed status flow. Adopted is terminal (a new idea is raised for follow-on work).
TRANSITIONS = {
    'Idea': ('Exploring', 'Parked'),
    'Exploring': ('Pilot candidate', 'Parked', 'Idea'),
    'Pilot candidate': ('Adopted', 'Exploring', 'Parked'),
    'Parked': ('Idea', 'Exploring'),
    'Adopted': (),
}
DIVISIONS = ('Hospital operations', 'Finance', 'Adult Care Center', 'Security & safety',
             'Workforce', 'Procurement', 'Cross-division')
CATEGORIES = ('AI/ML', 'operations', 'finance', 'clinical-support', 'security', 'patient/resident experience')
EVIDENCE = ('preclinical', 'peer-reviewed', 'vendor claim', 'news', 'internal note')
EVIDENCE_NOTE = {
    'preclinical': 'Early laboratory-stage findings; not validated for patient care.',
    'peer-reviewed': 'Published after peer review; still check relevance and applicability.',
    'vendor claim': 'Supplier statement; independent verification required.',
    'news': 'Media or social-media report; verify against the primary source.',
    'internal note': 'Morut team note or placeholder topic; no external claim verified.',
}
PERMS = {'view': 'research.view', 'contribute': 'research.contribute', 'manage': 'research.manage'}
ACTION_PERMS = {'idea': 'research.contribute', 'vote': 'research.contribute', 'comment': 'research.contribute',
                'watch': 'research.contribute', 'status': 'research.manage', 'score': 'research.manage'}
SECTIONS = {'board': 'research.view', 'watchlist': 'research.view'}

# Privacy guard for free text: demo data only, never identifiers or contact details.
_PII = [(re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), 'email addresses'),
        (re.compile(r'\+?\d[\d\s().-]{8,}\d'), 'phone-like numbers'),
        (re.compile(r'\b(?:ACC|FAM|CG|MRN)-?\d{2,}\b', re.I), 'resident, family, staff or record identifiers')]


def today():
    return datetime.now(ZoneInfo('America/Chicago')).date().isoformat()


@contextmanager
def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c:
            yield c
    finally:
        c.close()


def _hash(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _event(c, user, action, resource, detail=None):
    last = c.execute('SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
    rec = {'seq': last['seq'] + 1 if last else 1, 'ts': datetime.now(timezone.utc).isoformat(),
           'actor': user['username'], 'action': action, 'resource': resource,
           'detail': json.dumps(detail or {}, sort_keys=True), 'prev_hash': last['hash'] if last else '0' * 64}
    c.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?,?)', (*rec.values(), _hash(rec)))


def _next_id(c, table, prefix):
    n = c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] + 1
    while c.execute(f'SELECT 1 FROM {table} WHERE id=?', (f'{prefix}-{n:04}',)).fetchone():
        n += 1
    return f'{prefix}-{n:04}'


SEED_USER = {'username': 'system_seed', 'role': 'admin'}
BOT_USER = {'username': 'research-bot', 'role': 'ops_manager'}


def init_db():
    with _conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS ideas(id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
          division TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL, owner TEXT,
          impact INTEGER CHECK(impact BETWEEN 1 AND 5), effort INTEGER CHECK(effort BETWEEN 1 AND 5),
          example INTEGER NOT NULL DEFAULT 0, created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS votes(idea_id TEXT NOT NULL REFERENCES ideas(id), username TEXT NOT NULL, ts TEXT NOT NULL,
          PRIMARY KEY(idea_id, username));
        CREATE TABLE IF NOT EXISTS comments(id TEXT PRIMARY KEY, idea_id TEXT NOT NULL REFERENCES ideas(id),
          author TEXT NOT NULL, body TEXT NOT NULL, ts TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS status_history(id INTEGER PRIMARY KEY AUTOINCREMENT, idea_id TEXT NOT NULL REFERENCES ideas(id),
          from_status TEXT, to_status TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL, ts TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS watch_items(id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, source_url TEXT NOT NULL,
          summary TEXT NOT NULL, tags TEXT NOT NULL, relevance TEXT NOT NULL, evidence TEXT NOT NULL,
          idea_id TEXT REFERENCES ideas(id), example INTEGER NOT NULL DEFAULT 0, added_by TEXT NOT NULL, added_on TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, resource TEXT NOT NULL, detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
        ''')
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
            _seed(c)
            c.execute("INSERT INTO metadata VALUES ('seeded',?)", (today(),))
        else:
            _backfill_examples(c)


def _seed_idea_specs():
    """EXAMPLE planning ideas. Nothing here is a verified claim or a decision."""
    return [
        ('Open-model research sandbox on synthetic data',
         'EXAMPLE. Stand up an isolated sandbox where the team can try openly licensed AI models on synthetic or de-identified data only, inspired by open scientific models such as CellGemma. Research use only; no clinical use.',
         'Cross-division', 'AI/ML', 'Exploring', 'Ops manager', 4, 3, ['example_voter_1', 'example_voter_2', 'example_voter_3']),
        ('Role-specific morning reports emailed to department heads',
         'EXAMPLE. Each department head receives a short report tailored to their role, replacing the paused shared morning brief. Staff review wording before anything is sent.',
         'Hospital operations', 'operations', 'Pilot candidate', 'Ops manager', 5, 2, ['example_voter_1', 'example_voter_2']),
        ('Staff-reviewed weekly family update digest',
         'EXAMPLE. Draft a weekly digest of home life (activities, menus, visits) for staff to review and edit before sharing with families. No automatic sending.',
         'Adult Care Center', 'patient/resident experience', 'Idea', None, 3, 2, ['example_voter_3']),
        ('Early-warning view for claim denial patterns',
         'EXAMPLE. Surface rising denial categories in the finance view so the revenue team can investigate sooner.',
         'Finance', 'finance', 'Idea', 'CFO', 4, 3, ['example_voter_1']),
        ('Badge access anomaly review queue',
         'EXAMPLE. Flag unusual badge-entry patterns into a queue for the security team to review; humans decide what follows.',
         'Security & safety', 'security', 'Exploring', 'Security lead', 3, 2, ['example_voter_2']),
        ('Voice-to-text shift handover notes',
         'EXAMPLE. Parked until privacy and consent questions are answered: dictate handover notes for staff to confirm.',
         'Workforce', 'clinical-support', 'Parked', None, 2, 4, []),
        ('Guideline-checked clinical decision support with staff sign-off',
         'EXAMPLE. An open model (for example MedGemma 2) evaluated offline to surface relevant protocol or guideline excerpts and score calculations for staff review. It never diagnoses. Every suggestion is logged with the model version, the sources used and the approving clinician. Pilot only after local validation and clinician sign-off.',
         'Cross-division', 'clinical-support', 'Idea', None, 4, 3, []),
    ]


def _seed_watch_specs():
    """EXAMPLE watchlist rows. idea_title links to a seeded idea, or None."""
    return [
        ('CellGemma: open model for predicting cell response (EXAMPLE entry)',
         'LinkedIn post seen by Morgan (original link not captured)', '',
         'Reported in a LinkedIn post as an open model from Google (Apache 2.0 license), built on Gemma 4 E4B and able to run on a single GPU. '
         'It is described as predicting how cells respond to perturbations such as drugs, cytokines and CRISPR edits, helping researchers prioritize which drugs or CRISPR targets to test. '
         'The post mentions a finding in lab-grown cells that a CAR-T sensitization effect could be predicted. '
         'EARLY PRECLINICAL findings only: not a clinical treatment, not for clinical use. Details not independently verified by Morut.',
         'ai, open-model, preclinical, drug-discovery, crispr, gemma, apache-2.0',
         'Shows how small open models can run on modest hardware and support research prioritization. Idea source for a Morut research sandbox on synthetic data only; no clinical application.',
         'preclinical', 'Open-model research sandbox on synthetic data'),
        ('EXAMPLE topic: AI-drafted reports for department heads',
         'Internal placeholder', '',
         'Placeholder topic to research: tools and patterns for generating role-specific operational reports with human review before sending. No claims verified.',
         'ai, reporting, operations',
         'Supports the role-specific report email design for department heads.', 'internal note',
         'Role-specific morning reports emailed to department heads'),
        ('EXAMPLE topic: privacy-preserving use of open models',
         'Internal placeholder', '',
         'Placeholder topic to research: running open models locally so no resident or patient data leaves Morut systems; evaluation, licensing and governance checklists. No claims verified.',
         'privacy, open-model, governance, security',
         'Needed before any AI pilot touches de-identified operational data.', 'internal note',
         'Open-model research sandbox on synthetic data'),
        ('EXAMPLE topic: non-camera fall-detection approaches for residential homes',
         'Internal placeholder', '',
         'Placeholder topic to research: sensing approaches that respect residents\' dignity and privacy, and what evidence exists. No claims verified; any clinical safety claim needs qualified review.',
         'adult-care, safety, sensors, privacy',
         'Possible Adult Care Center safety innovation; staff and family consultation required.', 'internal note', None),
        ('MedGemma 2: open model trained on clinical knowledge (EXAMPLE entry)',
         'LinkedIn post by James Manyika',
         'https://lnkd.in/p/gAUNq5ex',
         'Reported in a LinkedIn post by James Manyika as Google\'s open model trained on clinical knowledge, released in the same week as CellGemma. '
         'Foundational research is published in Nature Medicine under the title "An open vision-language model for diverse medical applications". '
         'The post describes developers using it to build tools that help clinicians access the right patient information or history at the right time, verify responses by searching medical literature or a health system\'s own guidelines, and evaluate clinical scores with established guidelines. '
         'The post states that MedGemma (since 2025) has been downloaded more than 10 million times and that more than 1,000 specialized models have been built on it; those usage figures are company claims and are not independently verified by Morut. '
         'Filed as vendor claim: the foundational paper is peer-reviewed, but the usage statistics are a vendor claim. '
         'Not for clinical use without local validation and clinician sign-off. Details not independently verified by Morut.',
         'open-model, clinical-knowledge, decision-support, google',
         'Relevant to guideline-checked decision support and to audit and governance (logging model version, sources and the approving clinician). Clinical use requires local validation and clinician sign-off; this entry is not approval for any clinical use.',
         'vendor claim', 'Guideline-checked clinical decision support with staff sign-off'),
    ]


def _insert_seed_idea(c, spec, now):
    title, desc, division, cat, status, owner, impact, effort, voters = spec
    iid = _next_id(c, 'ideas', 'IDEA')
    c.execute('INSERT INTO ideas VALUES (?,?,?,?,?,?,?,?,?,1,?,?,?)',
              (iid, title, desc, division, cat, status, owner, impact, effort, 'system_seed', now, now))
    c.execute('INSERT INTO status_history(idea_id,from_status,to_status,actor,note,ts) VALUES (?,?,?,?,?,?)',
              (iid, None, 'Idea', 'system_seed', 'Seeded EXAMPLE idea', now))
    if status != 'Idea':
        c.execute('INSERT INTO status_history(idea_id,from_status,to_status,actor,note,ts) VALUES (?,?,?,?,?,?)',
                  (iid, 'Idea', status, 'system_seed', 'Seeded EXAMPLE status', now))
    for v in voters:
        c.execute('INSERT INTO votes VALUES (?,?,?)', (iid, v, now))
    return iid


def _insert_seed_watch(c, spec, idea_ids, d):
    title, source, url, summary, tags, rel, ev, idea_title = spec
    idea_id = idea_ids.get(idea_title) if idea_title else None
    wid = _next_id(c, 'watch_items', 'RES')
    c.execute('INSERT INTO watch_items VALUES (?,?,?,?,?,?,?,?,?,1,?,?)',
              (wid, title, source, url, summary, tags, rel, ev, idea_id, 'system_seed', d))
    return wid


def _seed(c):
    """EXAMPLE planning content only. Nothing here is a verified claim or a decision."""
    now = datetime.now(timezone.utc).isoformat()
    d = today()
    idea_ids = {}
    for spec in _seed_idea_specs():
        idea_ids[spec[0]] = _insert_seed_idea(c, spec, now)
    c.execute('INSERT INTO comments VALUES (?,?,?,?,?)',
              ('CMT-0001', idea_ids['Open-model research sandbox on synthetic data'], 'system_seed',
               'EXAMPLE comment: first question to settle is which synthetic datasets are safe to use.', now))
    for spec in _seed_watch_specs():
        _insert_seed_watch(c, spec, idea_ids, d)
    _event(c, SEED_USER, 'seed', 'research', {'ideas': len(idea_ids), 'watch_items': len(_seed_watch_specs())})


def _backfill_examples(c):
    """Add catalog EXAMPLE rows that are missing from a database seeded before they existed."""
    now = datetime.now(timezone.utc).isoformat()
    d = today()
    idea_ids = {r['title']: r['id'] for r in c.execute('SELECT id, title FROM ideas')}
    added_ideas, added_watch = [], []
    for spec in _seed_idea_specs():
        if any(normalize_title(t) == normalize_title(spec[0]) for t in idea_ids):
            continue
        iid = _insert_seed_idea(c, spec, now)
        idea_ids[spec[0]] = iid
        added_ideas.append(iid)
    # Refresh map with normalized titles too so watch links resolve if titles match after normalize.
    by_norm = {normalize_title(t): i for t, i in idea_ids.items()}
    resolved = {t: idea_ids.get(t) or by_norm.get(normalize_title(t)) for t in idea_ids}
    resolved.update({spec[0]: (idea_ids.get(spec[0]) or by_norm.get(normalize_title(spec[0]))) for spec in _seed_idea_specs()})
    existing = list(c.execute('SELECT id, title, source_url FROM watch_items'))
    for spec in _seed_watch_specs():
        if _match_watch(existing, spec[0], spec[2]):
            continue
        wid = _insert_seed_watch(c, spec, resolved, d)
        existing.append({'id': wid, 'title': spec[0], 'source_url': spec[2]})
        added_watch.append(wid)
    if added_ideas or added_watch:
        _event(c, SEED_USER, 'seed-backfill', 'research',
               {'ideas': added_ideas, 'watch_items': added_watch})
        audit.log_event(SEED_USER, 'research:seed-backfill', 'research', 'success',
                        detail={'ideas': added_ideas, 'watch_items': added_watch})



# ---------- validation ----------
def _text(data, key, maxlen=200, required=True):
    value = re.sub(r'[ \t]+', ' ', str(data.get(key, '') or '').strip())
    if not value:
        if required:
            raise ValueError(f'{key} is required')
        return ''
    if len(value) > maxlen:
        raise ValueError(f'{key} is too long (maximum {maxlen} characters)')
    for rx, what in _PII:
        if any(what != 'phone-like numbers' or len(re.sub(r'\D', '', m.group())) >= 10
               for m in rx.finditer(value)):
            raise ValueError(f'{key} appears to contain {what}; use synthetic or de-identified text only')
    return value


def _choice(data, key, values):
    value = str(data.get(key, '')).strip()
    if value not in values:
        raise ValueError(f'Invalid {key}')
    return value


def _score(data, key):
    try:
        v = int(str(data.get(key, '')).strip())
    except ValueError:
        raise ValueError(f'{key} must be a whole number 1–5') from None
    if not 1 <= v <= 5:
        raise ValueError(f'{key} must be 1–5')
    return v


def _url(data):
    v = str(data.get('source_url', '') or '').strip()
    if not v:
        return ''
    p = urlparse(v)
    if p.scheme not in ('http', 'https') or not p.netloc or len(v) > 500 or re.search(r'\s', v):
        raise ValueError('source_url must be a valid http(s) link')
    return v


def _tags(data):
    raw = str(data.get('tags', '') or '')
    tags = []
    for t in re.split(r'[,;]', raw):
        t = t.strip().lower()
        if t and t not in tags:
            if not re.fullmatch(r'[a-z0-9][a-z0-9 .+/-]{0,29}', t):
                raise ValueError('Tags may use letters, numbers, spaces, . + / - (30 characters each)')
            tags.append(t)
    if len(tags) > 8:
        raise ValueError('At most 8 tags')
    return ', '.join(tags)


def priority(impact, effort, votes):
    """Simple ranking: impact/effort ratio (x10) plus half a point per vote. Unscored ideas have no priority."""
    if not impact or not effort:
        return None
    return round(impact / effort * 10 + 0.5 * votes, 1)


# ---------- reads ----------
def _idea_row(r, votes, voted=False):
    d = dict(r)
    d['votes'] = votes
    d['voted'] = voted
    d['priority'] = priority(d['impact'], d['effort'], votes)
    d['allowed_next'] = TRANSITIONS[d['status']]
    return d


def list_ideas(user, status=None, division=None, category=None, q=None):
    audit.guarded(user, PERMS['view'], 'research:ideas')
    init_db()
    with _conn() as c:
        counts = dict(c.execute('SELECT idea_id, COUNT(*) FROM votes GROUP BY idea_id').fetchall())
        mine = {r[0] for r in c.execute('SELECT idea_id FROM votes WHERE username=?', (user['username'],))}
        rows = c.execute('SELECT * FROM ideas').fetchall()
    out = []
    ql = (q or '').strip().lower()
    for r in rows:
        if status and r['status'] != status or division and r['division'] != division or category and r['category'] != category:
            continue
        if ql and ql not in (r['title'] + ' ' + r['description'] + ' ' + (r['owner'] or '')).lower():
            continue
        out.append(_idea_row(r, counts.get(r['id'], 0), r['id'] in mine))
    # Rank: scored ideas by priority (desc), then unscored by votes; closed (Adopted/Parked) ideas last.
    out.sort(key=lambda i: (i['status'] in ('Adopted', 'Parked'), i['priority'] is None, -(i['priority'] or 0), -i['votes'], i['id']))
    return out


def get_idea(user, idea_id):
    audit.guarded(user, PERMS['view'], 'research:idea')
    init_db()
    with _conn() as c:
        r = c.execute('SELECT * FROM ideas WHERE id=?', (idea_id,)).fetchone()
        if not r:
            raise KeyError(idea_id)
        votes = c.execute('SELECT COUNT(*) FROM votes WHERE idea_id=?', (idea_id,)).fetchone()[0]
        voted = bool(c.execute('SELECT 1 FROM votes WHERE idea_id=? AND username=?', (idea_id, user['username'])).fetchone())
        comments = [dict(x) for x in c.execute('SELECT * FROM comments WHERE idea_id=? ORDER BY ts, id', (idea_id,))]
        history = [dict(x) for x in c.execute('SELECT * FROM status_history WHERE idea_id=? ORDER BY id', (idea_id,))]
        watch = [dict(x) for x in c.execute('SELECT * FROM watch_items WHERE idea_id=? ORDER BY added_on DESC, id', (idea_id,))]
    return {'idea': _idea_row(r, votes, voted), 'comments': comments, 'history': history, 'watch': watch}


def list_watch(user, q=None, evidence=None, tag=None):
    audit.guarded(user, PERMS['view'], 'research:watchlist')
    init_db()
    with _conn() as c:
        rows = [dict(r) for r in c.execute('SELECT * FROM watch_items ORDER BY added_on DESC, id DESC')]
    ql = (q or '').strip().lower()
    out = []
    for r in rows:
        r['tag_list'] = [t for t in r['tags'].split(', ') if t]
        if evidence and r['evidence'] != evidence or tag and tag.lower() not in r['tag_list']:
            continue
        if ql and ql not in ' '.join((r['title'], r['summary'], r['relevance'], r['tags'], r['source'])).lower():
            continue
        r['evidence_note'] = EVIDENCE_NOTE[r['evidence']]
        out.append(r)
    return out


def all_tags(user):
    audit.guarded(user, PERMS['view'], 'research:tags')
    init_db()
    with _conn() as c:
        tags = {t for (s,) in c.execute('SELECT tags FROM watch_items') for t in s.split(', ') if t}
    return sorted(tags)


def summary(user):
    """Aggregate numbers only (used by the page KPIs and the assistant)."""
    audit.guarded(user, PERMS['view'], 'research:summary')
    ideas = list_ideas(user)
    by_status = {s: sum(1 for i in ideas if i['status'] == s) for s in STATUSES}
    ranked = [i for i in ideas if i['priority'] is not None and i['status'] not in ('Adopted', 'Parked')]
    with _conn() as c:
        watch_n = c.execute('SELECT COUNT(*) FROM watch_items').fetchone()[0]
        seeded = c.execute("SELECT value FROM metadata WHERE key='seeded'").fetchone()
    return {'ideas': len(ideas), 'by_status': by_status, 'watch_items': watch_n,
            'top': [(i['id'], i['title'], i['priority']) for i in ranked[:3]], 'seed_date': seeded['value'] if seeded else ''}


def verify_journal(user):
    audit.guarded(user, PERMS['manage'], 'research:journal')
    init_db()
    prev, n = '0' * 64, 0
    with _conn() as c:
        for r in c.execute('SELECT * FROM events ORDER BY seq'):
            rec = {k: r[k] for k in ('seq', 'ts', 'actor', 'action', 'resource', 'detail', 'prev_hash')}
            n += 1
            if rec['seq'] != n or rec['prev_hash'] != prev or _hash(rec) != r['hash']:
                return {'ok': False, 'records': n - 1, 'first_bad_seq': r['seq']}
            prev = r['hash']
    return {'ok': True, 'records': n, 'first_bad_seq': None}


# ---------- watchlist CLI helpers (dedupe, add, list, exists) ----------
def normalize_url(url):
    """Canonical form for dedupe. Empty URLs do not match each other."""
    v = str(url or '').strip()
    if not v:
        return ''
    p = urlparse(v)
    scheme = (p.scheme or '').lower()
    netloc = (p.netloc or '').lower()
    if netloc.startswith('www.'):
        netloc = netloc[4:]
    host, _, port = netloc.rpartition(':')
    if host and ((scheme == 'http' and port == '80') or (scheme == 'https' and port == '443')):
        netloc = host
    path = (p.path or '').rstrip('/')
    q = []
    if p.query:
        drop = {'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'utm_id', 'fbclid', 'gclid'}
        kept = [(k, val) for k, val in parse_qsl(p.query, keep_blank_values=True) if k.lower() not in drop]
        if kept:
            q = [urlencode(kept)]
    out = f'{scheme}://{netloc}{path}'
    if q:
        out += '?' + q[0]
    return out


def normalize_title(title):
    t = str(title or '').strip().lower()
    t = re.sub(r'\s*\(example entry\)\s*$', '', t)
    t = re.sub(r'[^a-z0-9]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _match_watch(rows, title=None, source_url=None):
    """Return the first matching row (URL first, then title). Empty URLs are ignored."""
    nu, nt = normalize_url(source_url or ''), normalize_title(title or '')
    if nu:
        for r in rows:
            if normalize_url(r['source_url'] if not isinstance(r, dict) else r.get('source_url', '')) == nu:
                return dict(r) if not isinstance(r, dict) else r, 'url'
    if nt:
        for r in rows:
            existing = r['title'] if not isinstance(r, dict) else r.get('title', '')
            if normalize_title(existing) == nt:
                return dict(r) if not isinstance(r, dict) else r, 'title'
    return None


def find_watch_duplicate(title=None, source_url=None):
    """Return {'item', 'match'} if a watchlist row already has this URL or title."""
    init_db()
    with _conn() as c:
        rows = c.execute('SELECT * FROM watch_items').fetchall()
    hit = _match_watch(rows, title, source_url)
    if not hit:
        return None
    item, match = hit
    return {'item': dict(item), 'match': match}


def watch_exists(title=None, source_url=None):
    """JSON-ready existence check used by the CLI."""
    init_db()
    found = find_watch_duplicate(title, source_url)
    if not found:
        return {'status': 'ok', 'exists': False}
    item = found['item']
    return {'status': 'ok', 'exists': True, 'match': found['match'],
            'existing_id': item['id'], 'existing_title': item['title'],
            'existing_url': item['source_url'], 'added_on': item['added_on']}


def list_watch_since(since, user=None):
    """Watch items with added_on on or after YYYY-MM-DD (America/Chicago calendar date)."""
    user = user or BOT_USER
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(since or '')):
        raise ValueError('since must be a date in YYYY-MM-DD format')
    items = list_watch(user)
    return [w for w in items if w['added_on'] >= since]


def add_watchlist_item(data, user=None, example=False):
    """Validate and insert a watchlist item, or skip if the URL or title already exists.

    Uses the same field rules as mutate(..., 'watch', ...). Actor defaults to research-bot.
    Writes the local hash-chained journal and the shared audit log. Returns a JSON-ready dict.
    """
    user = user or BOT_USER
    audit.guarded(user, ACTION_PERMS['watch'], 'research:watch')
    init_db()
    title = _text(data, 'title', 140)
    source = _text(data, 'source', 140) if str(data.get('source', '') or '').strip() else (
        urlparse(str(data.get('source_url', '') or '')).netloc or 'Unspecified source')
    source = _text({'source': source}, 'source', 140)
    url = _url(data)
    summary = _text(data, 'summary', 1500)
    tags = _tags(data)
    relevance = _text(data, 'relevance', 600)
    evidence = _choice(data, 'evidence', EVIDENCE)
    idea_id = str(data.get('idea_id', '') or '').strip() or None
    found = find_watch_duplicate(title, url)
    if found:
        item = found['item']
        return {'status': 'skipped', 'reason': 'duplicate', 'match': found['match'],
                'existing_id': item['id'], 'existing_title': item['title'],
                'existing_url': item['source_url']}
    now_day = today()
    with _conn() as c:
        c.execute('BEGIN IMMEDIATE')
        # Re-check inside the lock in case of a race with another writer.
        rows = c.execute('SELECT * FROM watch_items').fetchall()
        hit = _match_watch(rows, title, url)
        if hit:
            item, match = hit
            return {'status': 'skipped', 'reason': 'duplicate', 'match': match,
                    'existing_id': item['id'], 'existing_title': item['title'],
                    'existing_url': item['source_url']}
        if idea_id and not c.execute('SELECT 1 FROM ideas WHERE id=?', (idea_id,)).fetchone():
            raise ValueError('Unknown idea to link')
        wid = _next_id(c, 'watch_items', 'RES')
        c.execute('INSERT INTO watch_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                  (wid, title, source, url, summary, tags, relevance, evidence,
                   idea_id, 1 if example else 0, user['username'], now_day))
        detail = {'evidence': evidence, 'linked_idea': idea_id, 'example': bool(example)}
        _event(c, user, 'watch', wid, detail)
    audit.log_event(user, 'research:watch', wid, 'success', detail=detail)
    return {'status': 'added', 'id': wid, 'title': title, 'source_url': url,
            'evidence': evidence, 'example': bool(example), 'added_by': user['username'],
            'added_on': now_day, 'idea_id': idea_id}


def cli_main(argv=None):
    """python -m modules.research add|list|exists ...  (JSON on stdout)."""
    import argparse

    class _JsonParser(argparse.ArgumentParser):
        def error(self, message):
            print(json.dumps({'status': 'error', 'error': message}))
            raise SystemExit(2)

    parser = _JsonParser(
        prog='modules.research',
        description='Add or query Morut Research watchlist items. Prints JSON. Never diagnoses.')
    sub = parser.add_subparsers(dest='cmd', required=True, parser_class=_JsonParser)

    add_p = sub.add_parser('add', help='Insert a watchlist item (skips duplicates)')
    add_p.add_argument('--title', required=True)
    add_p.add_argument('--source-url', default='', dest='source_url')
    add_p.add_argument('--summary', required=True)
    add_p.add_argument('--tags', default='')
    add_p.add_argument('--relevance', required=True)
    add_p.add_argument('--evidence', required=True,
                       help='One of: ' + ', '.join(EVIDENCE))
    add_p.add_argument('--seen-via', default='', dest='seen_via',
                       help='Source label (for example a publication or "LinkedIn post"). Optional.')
    add_p.add_argument('--idea-id', default='', dest='idea_id')
    add_p.add_argument('--example', action='store_true', help='Label the row EXAMPLE')

    list_p = sub.add_parser('list', help='List watchlist items added on or after a date')
    list_p.add_argument('--since', required=True, help='Inclusive date YYYY-MM-DD (America/Chicago)')

    ex_p = sub.add_parser('exists', help='Check whether a title or URL is already on the watchlist')
    ex_p.add_argument('--title', default='')
    ex_p.add_argument('--source-url', default='', dest='source_url')

    args = parser.parse_args(argv)

    def _out(obj, code=0):
        print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
        return code

    try:
        if args.cmd == 'add':
            data = {'title': args.title, 'source_url': args.source_url, 'summary': args.summary,
                    'tags': args.tags, 'relevance': args.relevance, 'evidence': args.evidence,
                    'source': args.seen_via, 'idea_id': args.idea_id}
            return _out(add_watchlist_item(data, user=BOT_USER, example=args.example))
        if args.cmd == 'list':
            items = list_watch_since(args.since, user=BOT_USER)
            slim = [{'id': w['id'], 'title': w['title'], 'source': w['source'], 'source_url': w['source_url'],
                     'evidence': w['evidence'], 'tags': w['tags'], 'added_on': w['added_on'],
                     'added_by': w['added_by'], 'idea_id': w['idea_id'], 'example': bool(w['example'])}
                    for w in items]
            return _out({'status': 'ok', 'since': args.since, 'count': len(slim), 'items': slim})
        if args.cmd == 'exists':
            if not (args.title or args.source_url):
                raise ValueError('exists requires --title and/or --source-url')
            return _out(watch_exists(args.title, args.source_url))
    except (ValueError, PermissionError, KeyError) as e:
        return _out({'status': 'error', 'error': str(e)}, 2)
    return _out({'status': 'error', 'error': 'unknown command'}, 2)


# ---------- innovation brief (template fill, no external AI) ----------
_CAT = {
    'AI/ML': {
        'approach': 'Run a time-boxed research spike on synthetic or de-identified data in an isolated environment. Compare candidate models (check license and provenance) against a simple non-AI baseline, and keep a human reviewer in the loop for any output that informs a decision.',
        'data': ['Synthetic or de-identified datasets already in Morut (no raw identifiers)', 'A written baseline method to compare against', 'Model card, license and training-data provenance for each candidate model'],
        'risks': ['Model errors, bias or drift can mislead decisions; outputs are suggestions for staff review only.', 'Licensing and provenance of third-party or open models must be confirmed before use.', 'Compute and security review needed for any new hosting environment.'],
        'metrics': ['Accuracy or usefulness versus the baseline on a held-out synthetic set (target to be set by the owner)', 'Reviewer time saved per task (baseline to be measured)', 'Zero identifiers leaving the environment (audit check)'],
    },
    'operations': {
        'approach': 'Map the current workflow with the people who do it, prototype the smallest change in the Morut console with synthetic data, and run a short walkthrough with the affected department before any wider rollout.',
        'data': ['Existing operational tables (beds, staffing, wait times) as aggregates', 'Workflow notes from the owning department head', 'Current manual effort (to be measured)'],
        'risks': ['Process change may shift workload between teams; consult department heads.', 'Aggregates can hide local problems; keep drill-down with permission checks.', 'Do not automate approvals that need human sign-off (for example high-risk bed allocations).'],
        'metrics': ['Time spent on the task before and after (baseline to be measured)', 'Number of manual hand-offs removed', 'Department head satisfaction in a short review'],
    },
    'finance': {
        'approach': 'Prototype the view or alert on synthetic finance data, validate definitions with the CFO team, and keep all dollar figures labelled as examples until reconciled with real ledgers.',
        'data': ['Synthetic revenue, expense, denial and cash tables', 'Agreed metric definitions from finance leadership', 'Role map for who may see which figures'],
        'risks': ['Mis-defined metrics can cause wrong decisions; finance sign-off required.', 'Financial data is restricted by role; apply the existing permission checks.', 'Example planning rates must never be presented as actuals.'],
        'metrics': ['Reconciliation difference against source (target set by finance)', 'Days to detect a trend before and after', 'Reports reviewed on time'],
    },
    'clinical-support': {
        'approach': 'Limit scope to operational and administrative support. Any step that could influence care goes to qualified clinical leadership first; Morut tools stay decision support only.',
        'data': ['De-identified operational data only', 'Clinical leadership review notes', 'Applicable policy and consent requirements'],
        'risks': ['Clinical safety: this must not diagnose, recommend treatment or replace clinical judgment.', 'Privacy and consent obligations for any note, audio or record content.', 'Regulatory classification may apply to software that influences care; seek qualified review.'],
        'metrics': ['Clinical leadership sign-off recorded before any pilot', 'Staff time on administrative steps (baseline to be measured)', 'Zero clinical decisions made by the tool (review check)'],
    },
    'security': {
        'approach': 'Prototype detection or review queues on synthetic logs, keep humans deciding on every follow-up, and review the design with the security lead and administrator.',
        'data': ['Synthetic badge, access and incident logs', 'Existing audit-log samples (no real identifiers)', 'Security policy and escalation steps'],
        'risks': ['False positives may burden staff and false negatives give false comfort.', 'Monitoring staff or residents raises privacy and trust concerns; consult stakeholders.', 'Alerts must not trigger automatic disciplinary or emergency actions.'],
        'metrics': ['Share of flagged items judged useful by reviewers (target set by security lead)', 'Time to review a flag (baseline to be measured)', 'Audit trail complete for every reviewed item'],
    },
    'patient/resident experience': {
        'approach': 'Co-design with frontline staff and, where appropriate, families and residents. Prototype as a staff-reviewed draft and keep every outward message a human decision.',
        'data': ['Synthetic or de-identified activity, menu and visit schedules', 'Staff feedback on current routines', 'Consent and communication preferences recorded without identifying text'],
        'risks': ['Dignity, consent and privacy of residents and families come first.', 'Automated messages could be wrong or poorly timed; staff must review before sharing.', 'Wellbeing observations are not clinical assessments.'],
        'metrics': ['Staff-rated usefulness (short survey)', 'Time to prepare updates before and after (baseline to be measured)', 'Feedback from families gathered with consent'],
    },
}
_NEXT = {
    'Idea': ['Assign an owner and score impact and effort.', 'Collect two or three sources on the watchlist with evidence levels.', 'Discuss in the next research review and decide: explore or park.'],
    'Exploring': ['Write a short research plan with a time limit.', 'Confirm data availability and privacy approach.', 'Agree success metrics and baselines, then decide whether it becomes a pilot candidate.'],
    'Pilot candidate': ['Draft a small pilot scope, owners and a stop condition.', 'Complete privacy and (where relevant) clinical-safety review.', 'Get department head and administrator approval before starting.'],
    'Adopted': ['Document the operating procedure and owner.', 'Schedule a post-adoption review.', 'Raise follow-on ideas as new entries.'],
    'Parked': ['Record what must change for this to be revisited.', 'Re-check in the next quarterly review.'],
}


def brief(user, idea_id):
    """One-page structured brief from an idea: a plain template fill; no external services."""
    data = get_idea(user, idea_id)
    idea = data['idea']
    t = _CAT[idea['category']]
    risks = ['Privacy: synthetic or de-identified data only; no resident, patient or staff identifiers in prompts, notes or exports.',
             'Clinical safety: decision support only. This brief is not clinical advice and does not approve any clinical use.'] + t['risks']
    ev = [w for w in data['watch'] if w['evidence'] in ('preclinical', 'vendor claim', 'news')]
    if any(w['evidence'] == 'preclinical' for w in ev):
        risks.append('Evidence is preclinical for at least one linked source: findings are early and must not be treated as clinical guidance.')
    if any(w['evidence'] in ('vendor claim', 'news') for w in ev):
        risks.append('Some linked sources are vendor claims or news reports and need independent verification.')
    score = (f"Impact {idea['impact']}/5, effort {idea['effort']}/5, {idea['votes']} vote(s), priority {idea['priority']}"
             if idea['priority'] is not None else f"Not yet scored; {idea['votes']} vote(s)")
    sources = [{'id': w['id'], 'title': w['title'], 'evidence': w['evidence'], 'url': w['source_url'], 'source': w['source']} for w in data['watch']]
    out = {
        'id': idea['id'], 'title': idea['title'], 'division': idea['division'], 'category': idea['category'], 'status': idea['status'],
        'owner': idea['owner'] or 'Unassigned', 'score': score, 'example': bool(idea['example']),
        'problem': idea['description'],
        'approach': t['approach'], 'data': t['data'], 'risks': risks, 'metrics': t['metrics'],
        'next_steps': _NEXT[idea['status']], 'sources': sources,
        'generated': today(),
        'disclaimer': 'Template-generated planning brief from synthetic demo data. Not clinical advice; no external AI used. Example planning figures only.',
    }
    audit.log_event(user, 'research:brief', idea_id, 'success')
    return out


def brief_markdown(b):
    lines = [f"# Innovation brief: {b['title']}", '',
             f"{b['id']} · {b['division']} · {b['category']} · Status: {b['status']} · Owner: {b['owner']}",
             f"{b['score']}", f"Generated {b['generated']} (America/Chicago)", '']
    if b['example']:
        lines += ['> EXAMPLE idea seeded for demonstration.', '']
    lines += ['## Problem', b['problem'], '', '## Proposed approach', b['approach'], '', '## Data needed']
    lines += [f'- {x}' for x in b['data']] + ['', '## Risks (privacy and clinical safety first)'] + [f'- {x}' for x in b['risks']]
    lines += ['', '## Success metrics'] + [f'- {x}' for x in b['metrics']] + ['', '## Next steps'] + [f'- {x}' for x in b['next_steps']]
    lines += ['', '## Linked research'] + ([f"- {s['id']} {s['title']} ({s['evidence']})" for s in b['sources']] or ['- None yet'])
    lines += ['', f"_{b['disclaimer']}_", '']
    return '\n'.join(lines)


# ---------- writes ----------
def mutate(user, action, data):
    """Validated commands. No caller-supplied SQL, fields or permission names."""
    if action not in ACTION_PERMS:
        raise ValueError('Unknown action')
    audit.guarded(user, ACTION_PERMS[action], 'research:' + action)
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if action == 'idea':
            iid = _next_id(c, 'ideas', 'IDEA')
            title = _text(data, 'title', 120)
            desc = _text(data, 'description', 1500)
            division = _choice(data, 'division', DIVISIONS)
            category = _choice(data, 'category', CATEGORIES)
            c.execute('INSERT INTO ideas VALUES (?,?,?,?,?,?,NULL,NULL,NULL,0,?,?,?)',
                      (iid, title, desc, division, category, 'Idea', user['username'], now, now))
            c.execute('INSERT INTO status_history(idea_id,from_status,to_status,actor,note,ts) VALUES (?,?,?,?,?,?)',
                      (iid, None, 'Idea', user['username'], 'Submitted', now))
            resource, detail = iid, {'division': division, 'category': category}
        elif action in ('vote', 'comment', 'status', 'score'):
            iid = _text(data, 'idea_id', 20)
            row = c.execute('SELECT * FROM ideas WHERE id=?', (iid,)).fetchone()
            if not row:
                raise ValueError('Unknown idea')
            resource = iid
            if action == 'vote':
                if c.execute('SELECT 1 FROM votes WHERE idea_id=? AND username=?', (iid, user['username'])).fetchone():
                    c.execute('DELETE FROM votes WHERE idea_id=? AND username=?', (iid, user['username']))
                    detail = {'vote': 'removed'}
                else:
                    c.execute('INSERT INTO votes VALUES (?,?,?)', (iid, user['username'], now))
                    detail = {'vote': 'added'}
            elif action == 'comment':
                body = _text(data, 'body', 1000)
                cid = _next_id(c, 'comments', 'CMT')
                c.execute('INSERT INTO comments VALUES (?,?,?,?,?)', (cid, iid, user['username'], body, now))
                detail = {'comment': cid, 'length': len(body)}
            elif action == 'status':
                to = _choice(data, 'status', STATUSES)
                note = _text(data, 'note', 400, required=False)
                if to not in TRANSITIONS[row['status']]:
                    raise ValueError(f"Cannot move from {row['status']} to {to}")
                if to == 'Adopted' and (row['impact'] is None or row['effort'] is None):
                    raise ValueError('Score impact and effort before adopting')
                c.execute('UPDATE ideas SET status=?, updated_at=? WHERE id=?', (to, now, iid))
                c.execute('INSERT INTO status_history(idea_id,from_status,to_status,actor,note,ts) VALUES (?,?,?,?,?,?)',
                          (iid, row['status'], to, user['username'], note, now))
                detail = {'from': row['status'], 'to': to}
            else:
                impact, effort = _score(data, 'impact'), _score(data, 'effort')
                owner = _text(data, 'owner', 60, required=False) or None
                c.execute('UPDATE ideas SET impact=?, effort=?, owner=?, updated_at=? WHERE id=?', (impact, effort, owner, now, iid))
                detail = {'impact': impact, 'effort': effort, 'owner_set': bool(owner)}
            if action in ('vote', 'comment'):
                c.execute('UPDATE ideas SET updated_at=? WHERE id=?', (now, iid))
        else:  # watch
            wid = _next_id(c, 'watch_items', 'RES')
            idea_id = str(data.get('idea_id', '') or '').strip() or None
            if idea_id and not c.execute('SELECT 1 FROM ideas WHERE id=?', (idea_id,)).fetchone():
                raise ValueError('Unknown idea to link')
            title = _text(data, 'title', 140)
            c.execute('INSERT INTO watch_items VALUES (?,?,?,?,?,?,?,?,?,0,?,?)',
                      (wid, title, _text(data, 'source', 140), _url(data), _text(data, 'summary', 1500),
                       _tags(data), _text(data, 'relevance', 600), _choice(data, 'evidence', EVIDENCE), idea_id, user['username'], today()))
            resource, detail = wid, {'evidence': data.get('evidence'), 'linked_idea': idea_id}
        _event(c, user, action, resource, detail)
    audit.log_event(user, 'research:' + action, resource, 'success', detail=detail)
    return resource


if __name__ == "__main__":
    raise SystemExit(cli_main())
