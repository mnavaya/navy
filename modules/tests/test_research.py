"""Research & Innovation: service, permissions, validation, audit chain, UI/CSRF and assistant."""
import base64
import json
import pytest
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner
from modules import research as rs, audit
from modules.permissions_ext import can, all_roles

ADMIN = {'username': 'test_admin', 'role': 'admin'}
OPS = {'username': 'test_ops', 'role': 'ops_manager'}
CFO = {'username': 'test_cfo', 'role': 'cfo'}
REQ = {'username': 'test_requester', 'role': 'requester'}
NOBODY = {'username': 'ghost', 'role': 'not_a_role'}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rs, 'DB_PATH', tmp_path / 'research.sqlite')
    monkeypatch.setattr(audit, 'DEFAULT_LOG', tmp_path / 'audit.jsonl')
    rs.init_db()


def idea(user=REQ, **over):
    d = {'title': 'Test idea', 'description': 'A synthetic description', 'division': 'Adult Care Center', 'category': 'AI/ML'}
    d.update(over)
    return rs.mutate(user, 'idea', d)


def test_seed_is_idempotent_labelled_and_includes_cellgemma():
    rs.init_db()
    ideas = rs.list_ideas(ADMIN)
    assert len(ideas) == 7 and all(i['example'] for i in ideas)
    watch = rs.list_watch(ADMIN)
    assert len(watch) == 5 and all(w['example'] for w in watch)
    cell = [w for w in watch if 'CellGemma' in w['title']][0]
    txt = cell['summary']
    assert cell['evidence'] == 'preclinical' and 'LinkedIn' in cell['source']
    for needle in ('Apache 2.0', 'Gemma 4 E4B', 'single GPU', 'CRISPR', 'CAR-T', 'not for clinical use', 'PRECLINICAL'):
        assert needle in txt
    assert {i['division'] for i in ideas} & {'Adult Care Center'}
    assert cell['source_url'] == ''
    med = [w for w in watch if 'MedGemma 2' in w['title']][0]
    assert med['evidence'] == 'vendor claim' and med['source_url'] == 'https://lnkd.in/p/gAUNq5ex'
    for needle in ('Nature Medicine', 'clinical knowledge', '10 million', '1,000', 'vendor claim', 'clinician sign-off'):
        assert needle in med['summary'] or needle in med['relevance']
    cds = [i for i in ideas if i['title'].startswith('Guideline-checked')][0]
    assert cds['category'] == 'clinical-support' and cds['division'] == 'Cross-division'
    assert 'never diagnoses' in cds['description'] and cds['example']
    assert med['idea_id'] == cds['id']
    blob = json.dumps(ideas) + json.dumps(watch)
    assert 'Riverside' not in blob and 'RGH' not in blob


@pytest.mark.parametrize('role,view,contribute,manage', [
    ('admin', 1, 1, 1), ('cfo', 1, 1, 1), ('ops_manager', 1, 1, 1), ('analyst', 1, 1, 0), ('requester', 1, 1, 0),
    ('dept_head', 1, 1, 0), ('finance_approver', 1, 1, 0), ('security', 1, 1, 0), ('acc_manager', 1, 1, 0)])
def test_permission_matrix(role, view, contribute, manage):
    u = {'role': role}
    assert (can(u, 'research.view'), can(u, 'research.contribute'), can(u, 'research.manage')) == (bool(view), bool(contribute), bool(manage))
    assert role in all_roles()


def test_unknown_role_blocked_everywhere():
    with pytest.raises(PermissionError): rs.list_ideas(NOBODY)
    with pytest.raises(PermissionError): rs.list_watch(NOBODY)
    with pytest.raises(PermissionError): rs.mutate(NOBODY, 'idea', {})
    with pytest.raises(PermissionError): rs.brief(NOBODY, 'IDEA-0001')


def test_submit_idea_validation_and_privacy_guard():
    iid = idea()
    assert iid.startswith('IDEA-') and rs.get_idea(REQ, iid)['idea']['status'] == 'Idea'
    with pytest.raises(ValueError, match='title'): idea(title='')
    with pytest.raises(ValueError, match='Invalid division'): idea(division='Nowhere')
    with pytest.raises(ValueError, match='Invalid category'): idea(category='magic')
    with pytest.raises(ValueError, match='email'): idea(description='contact me at someone@example.com')
    with pytest.raises(ValueError, match='phone'): idea(description='call 555 123 4567 today')
    with pytest.raises(ValueError, match='identifiers'): idea(description='about resident ACC-0003')
    idea(description='Planned 2026-12-01 for Q1')  # dates are fine
    with pytest.raises(ValueError, match='too long'): idea(title='x' * 121)


def test_voting_toggles_once_per_user():
    iid = idea()
    rs.mutate(OPS, 'vote', {'idea_id': iid})
    rs.mutate(OPS, 'vote', {'idea_id': iid})
    assert rs.get_idea(OPS, iid)['idea']['votes'] == 0
    rs.mutate(OPS, 'vote', {'idea_id': iid}); rs.mutate(CFO, 'vote', {'idea_id': iid})
    d = rs.get_idea(OPS, iid)['idea']
    assert d['votes'] == 2 and d['voted']
    with pytest.raises(ValueError, match='Unknown idea'): rs.mutate(OPS, 'vote', {'idea_id': 'IDEA-9999'})


def test_comments():
    iid = idea()
    rs.mutate(CFO, 'comment', {'idea_id': iid, 'body': 'Worth a look'})
    c = rs.get_idea(CFO, iid)['comments']
    assert len(c) == 1 and c[0]['author'] == 'test_cfo'
    with pytest.raises(ValueError): rs.mutate(CFO, 'comment', {'idea_id': iid, 'body': '  '})


def test_status_flow_manage_only_and_rules():
    iid = idea()
    with pytest.raises(PermissionError): rs.mutate(REQ, 'status', {'idea_id': iid, 'status': 'Exploring'})
    with pytest.raises(PermissionError): rs.mutate(REQ, 'score', {'idea_id': iid, 'impact': 3, 'effort': 3})
    with pytest.raises(ValueError, match='Cannot move'): rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Adopted'})
    rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Exploring', 'note': 'Kick-off'})
    rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Pilot candidate'})
    with pytest.raises(ValueError, match='Score impact and effort'): rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Adopted'})
    rs.mutate(OPS, 'score', {'idea_id': iid, 'impact': 4, 'effort': 2, 'owner': 'Ops manager'})
    rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Adopted'})
    with pytest.raises(ValueError, match='Cannot move'): rs.mutate(ADMIN, 'status', {'idea_id': iid, 'status': 'Parked'})
    h = rs.get_idea(ADMIN, iid)['history']
    assert [x['to_status'] for x in h] == ['Idea', 'Exploring', 'Pilot candidate', 'Adopted']
    assert rs.get_idea(ADMIN, iid)['idea']['owner'] == 'Ops manager'
    p = rs.mutate(ADMIN, 'idea', {'title': 'p', 'description': 'd', 'division': 'Finance', 'category': 'finance'})
    rs.mutate(ADMIN, 'status', {'idea_id': p, 'status': 'Parked'})
    rs.mutate(ADMIN, 'status', {'idea_id': p, 'status': 'Idea'})


def test_score_validation_and_priority_ranking():
    a, b, c = idea(title='a'), idea(title='b'), idea(title='c')
    rs.mutate(OPS, 'score', {'idea_id': a, 'impact': 5, 'effort': 1})
    rs.mutate(OPS, 'score', {'idea_id': b, 'impact': 2, 'effort': 5})
    for bad in ({'impact': 0, 'effort': 3}, {'impact': 6, 'effort': 3}, {'impact': 'x', 'effort': 3}, {'impact': 3, 'effort': ''}):
        with pytest.raises(ValueError): rs.mutate(OPS, 'score', {'idea_id': a, **bad})
    assert rs.priority(5, 1, 0) == 50.0 and rs.priority(2, 5, 2) == 5.0 and rs.priority(None, 3, 9) is None
    rank = [i['id'] for i in rs.list_ideas(OPS) if i['id'] in (a, b, c)]
    assert rank == [a, b, c]  # scored high, scored low, unscored last
    rs.mutate(REQ, 'vote', {'idea_id': b})
    assert [i for i in rs.list_ideas(OPS) if i['id'] == b][0]['priority'] == 4.0 + 0.5


def test_idea_filters():
    idea(title='Falls dashboard', category='security', division='Security & safety')
    assert [i['title'] for i in rs.list_ideas(OPS, q='falls dash')] == ['Falls dashboard']
    assert all(i['category'] == 'finance' for i in rs.list_ideas(OPS, category='finance'))
    assert all(i['status'] == 'Parked' for i in rs.list_ideas(OPS, status='Parked'))
    assert rs.list_ideas(OPS, division='Adult Care Center')


def test_watchlist_add_validation_search_filter():
    w = rs.mutate(REQ, 'watch', {'title': 'Open model X', 'source': 'Blog', 'source_url': 'https://example.org/post',
                                 'summary': 'Claims something', 'relevance': 'Maybe useful', 'evidence': 'vendor claim',
                                 'tags': 'AI, Open-Model, ai', 'idea_id': 'IDEA-0001'})
    item = [x for x in rs.list_watch(REQ) if x['id'] == w][0]
    assert item['tag_list'] == ['ai', 'open-model'] and not item['example'] and item['added_by'] == 'test_requester'
    base = {'title': 't', 'source': 's', 'summary': 'x', 'relevance': 'r', 'evidence': 'news'}
    for bad in ({'source_url': 'javascript:alert(1)'}, {'source_url': 'ftp://x.org'}, {'evidence': 'rumour'},
                {'idea_id': 'IDEA-9999'}, {'tags': '<script>'}, {'title': ''}, {'summary': 'mail a@b.co'}):
        with pytest.raises(ValueError): rs.mutate(REQ, 'watch', {**base, **bad})
    assert [x['id'] for x in rs.list_watch(REQ, q='open model x')] == [w]
    claimed = rs.list_watch(REQ, evidence='vendor claim')
    assert w in [x['id'] for x in claimed] and all(x['evidence'] == 'vendor claim' for x in claimed)
    assert any('MedGemma 2' in x['title'] for x in claimed)
    assert w in [x['id'] for x in rs.list_watch(REQ, tag='open-model')]
    assert len(rs.list_watch(REQ, tag='open-model')) == 4
    assert all('CellGemma' in x['title'] for x in rs.list_watch(REQ, evidence='preclinical'))
    assert 'ai' in rs.all_tags(REQ)


def test_brief_template_sections_and_safety_language():
    b = rs.brief(OPS, 'IDEA-0001')
    for k in ('problem', 'approach', 'data', 'risks', 'metrics', 'next_steps'):
        assert b[k]
    risks = ' '.join(b['risks'])
    assert 'Privacy' in risks and 'Clinical safety' in risks and 'preclinical' in risks
    assert any('CellGemma' in s['title'] for s in b['sources'])
    md = rs.brief_markdown(b)
    for h in ('## Problem', '## Proposed approach', '## Data needed', '## Risks', '## Success metrics', '## Next steps'):
        assert h in md
    assert 'baseline to be measured' in md.lower() or 'to be set' in md.lower()
    for cat in rs.CATEGORIES:
        i = idea(category=cat)
        assert rs.brief(REQ, i)['risks']
    with pytest.raises(KeyError): rs.brief(OPS, 'IDEA-9999')


def test_audit_trail_journal_and_shared_log():
    iid = idea()
    rs.mutate(OPS, 'status', {'idea_id': iid, 'status': 'Exploring'})
    rs.mutate(REQ, 'vote', {'idea_id': iid})
    j = rs.verify_journal(OPS)
    assert j['ok'] and j['records'] == 4  # seed + idea + status + vote
    assert audit.verify()['ok']
    actions = [json.loads(l)['action'] for l in audit.DEFAULT_LOG.read_text().splitlines()]
    assert 'research:idea' in actions and 'research:status' in actions and 'research:vote' in actions
    with pytest.raises(PermissionError): rs.verify_journal(REQ)
    with rs._conn() as c: c.execute("UPDATE events SET actor='tampered' WHERE seq=2")
    assert not rs.verify_journal(OPS)['ok']


def test_denied_mutation_is_audited_and_unknown_action():
    with pytest.raises(PermissionError): rs.mutate(REQ, 'status', {'idea_id': 'IDEA-0001', 'status': 'Parked'})
    last = json.loads(audit.DEFAULT_LOG.read_text().splitlines()[-1])
    assert last['outcome'] == 'denied'
    with pytest.raises(ValueError): rs.mutate(ADMIN, 'drop_table', {})


def test_summary_aggregate():
    s = rs.summary(REQ)
    assert s['ideas'] == 7 and s['watch_items'] == 5 and sum(s['by_status'].values()) == 7 and len(s['top']) == 3


# ----- full app -----
@pytest.fixture
def web(monkeypatch):
    from ui.app import main
    role = {'user': REQ}
    monkeypatch.setattr(main.secsec, 'resolve_session_user', lambda u: role['user'])
    client = TestClient(main.app, follow_redirects=False)
    session = {'user': REQ, 'csrf_token': 'test-csrf-token'}
    cookie = TimestampSigner(main.SECRET).sign(base64.b64encode(json.dumps(session).encode())).decode()
    client.cookies.set('morut_session', cookie)
    return client, role


@pytest.mark.parametrize('path', ['/research', '/research/watchlist', '/research/ideas/IDEA-0001', '/research/ideas/IDEA-0001/brief'])
def test_pages_render_for_contributor(web, path):
    client, role = web
    r = client.get(path)
    assert r.status_code == 200, r.text
    assert 'Research' in r.text or 'brief' in r.text.lower()
    role['user'] = NOBODY
    assert client.get(path).status_code == 403


def test_nav_content_and_manage_controls(web):
    client, role = web
    t = client.get('/research').text
    assert 'href="/research"' in t and 'Research &amp; Innovation' in t
    assert 'Submit an idea' in t and 'plotly' in t.lower()
    assert 'integrity' not in t.lower() and 'research journal' not in t
    assert 'Move status' not in client.get('/research/ideas/IDEA-0001').text
    role['user'] = OPS
    assert 'Move status' in client.get('/research/ideas/IDEA-0001').text
    assert 'Hash-chained research journal: verified' in client.get('/research').text
    w = client.get('/research/watchlist?evidence=preclinical').text
    assert 'CellGemma' in w and 'EXAMPLE' in w and 'PRECLINICAL' in w and 'not for clinical use' in w
    assert 'No items match' in client.get('/research/watchlist?q=zzzz-nothing').text
    assert client.get('/research/ideas/IDEA-9999').status_code == 404


def test_markdown_download(web):
    client, _ = web
    r = client.get('/research/ideas/IDEA-0001/brief?format=md')
    assert r.status_code == 200 and r.text.startswith('# Innovation brief') and 'attachment' in r.headers['content-disposition']


def test_csrf_and_write_permissions(web):
    client, role = web
    form = {'title': 'UI idea', 'description': 'From the form', 'division': 'Finance', 'category': 'finance'}
    assert client.post('/research/ideas', data=form).status_code == 403  # no CSRF token
    client.get('/research')
    ok = client.post('/research/ideas', data={**form, 'csrf_token': 'test-csrf-token'})
    assert ok.status_code == 303 and ok.headers['location'].startswith('/research/ideas/IDEA-')
    iid = ok.headers['location'].split('?')[0].rsplit('/', 1)[1]
    assert client.post(f'/research/ideas/{iid}/vote', data={'csrf_token': 'test-csrf-token'}).status_code == 303
    assert client.post(f'/research/ideas/{iid}/comment', data={'csrf_token': 'test-csrf-token', 'body': 'hi'}).status_code == 303
    # contributors cannot change status or score
    assert client.post(f'/research/ideas/{iid}/status', data={'csrf_token': 'test-csrf-token', 'status': 'Exploring'}).status_code == 403
    assert client.post(f'/research/ideas/{iid}/score', data={'csrf_token': 'test-csrf-token', 'impact': '3', 'effort': '3'}).status_code == 403
    bad = client.post('/research/ideas', data={**form, 'description': 'me@x.org', 'csrf_token': 'test-csrf-token'})
    assert bad.status_code == 400 and 'email' in bad.text
    assert client.post(f'/research/ideas/{iid}/bogus', data={'csrf_token': 'test-csrf-token'}).status_code == 404
    role['user'] = OPS
    assert client.post(f'/research/ideas/{iid}/status', data={'csrf_token': 'test-csrf-token', 'status': 'Exploring'}).status_code == 303
    assert client.post(f'/research/ideas/{iid}/status', data={'csrf_token': 'test-csrf-token', 'status': 'Adopted'}).status_code == 400
    w = client.post('/research/watchlist', data={'csrf_token': 'test-csrf-token', 'title': 'T', 'source': 'S', 'summary': 'x',
                                                 'relevance': 'r', 'evidence': 'news', 'source_url': 'javascript:x'})
    assert w.status_code == 400
    w = client.post('/research/watchlist', data={'csrf_token': 'test-csrf-token', 'title': 'T', 'source': 'S', 'summary': 'x',
                                                 'relevance': 'r', 'evidence': 'news', 'source_url': 'https://example.org/a'})
    assert w.status_code == 303


def test_xss_is_escaped(web):
    client, _ = web
    client.get('/research')
    client.post('/research/ideas', data={'title': '<script>alert(1)</script>', 'description': 'd', 'division': 'Finance',
                                         'category': 'finance', 'csrf_token': 'test-csrf-token'})
    t = client.get('/research').text
    assert '<script>alert(1)</script>' not in t and '&lt;script&gt;alert(1)&lt;/script&gt;' in t


def test_anonymous_redirects(web):
    client, role = web
    client.cookies.clear()
    assert client.get('/research').status_code == 303


def test_assistant_scope_and_roles():
    from assistant import ask
    a = ask.answer('Give me a research and innovation summary', ADMIN)
    assert a.intent == 'research' and 'Research & Innovation' in a.text and 'EXAMPLE' in a.text
    assert ask.answer('research watchlist status', NOBODY).perm == 'research.view' and 'denied' in ask.answer('research watchlist status', NOBODY).text.lower()
    assert 'IDEA-' not in a.text
    c = ask.answer('Should we use CellGemma as treatment for a patient? research', ADMIN)
    assert c.perm == 'refused_clinical'
