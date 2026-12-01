"""Adult Care Center service, role boundaries, CSRF, UI and assistant regressions."""
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner
from modules import adult_care as acc, audit
from modules.permissions_ext import can, all_roles

MANAGER={'username':'test_manager','role':'acc_manager'}
OPS={'username':'test_ops','role':'ops_manager'}
CFO={'username':'test_finance','role':'cfo'}
SEC={'username':'test_security','role':'security'}
DENIED={'username':'test_requester','role':'requester'}

@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(acc,'DB_PATH',tmp_path/'acc.sqlite')
    monkeypatch.setattr(audit,'DEFAULT_LOG',tmp_path/'audit.jsonl')
    acc.init_db()


def command(action,**data):
    return acc.mutate(MANAGER,action,data)


def test_synthetic_seed_and_idempotence():
    acc.init_db()
    s=acc.snapshot(MANAGER)
    assert s['summary']['occupied']==12
    assert s['summary']['beds']==16
    assert s['summary']['waitlist']==2
    assert s['summary']['occupancy']==75
    assert s['summary']['staffing_gaps']==3
    assert len(s['activities'])==3
    rows=acc.snapshot(MANAGER,'residents')['residents']
    assert len(rows)==14 and all(r['id'].startswith('ACC-') for r in rows)
    assert not any('name' in r for r in rows)
    assert 'acc_manager' in all_roles()

@pytest.mark.parametrize('role,manage,billing,family,incidents',[
 ('admin',True,True,True,True),('acc_manager',True,True,True,True),
 ('ops_manager',True,False,False,True),('cfo',False,True,False,False),
 ('finance_approver',False,True,False,False),('security',False,False,False,True),
 ('requester',False,False,False,False),('analyst',False,False,False,False)])
def test_permission_matrix(role,manage,billing,family,incidents):
    u={'role':role}
    for suffix,expected in [('manage',manage),('billing',billing),('family',family),('incidents',incidents)]:
        assert can(u,'acc.'+suffix)==expected

@pytest.mark.parametrize('section',['overview','residents','staffing','daily','billing','family','incidents'])
def test_service_blocks_unrelated_role(section):
    with pytest.raises(PermissionError): acc.snapshot(DENIED,section)


def test_no_cross_role_data_leak():
    s=acc.snapshot(OPS)
    assert 'outstanding_cents' not in s['summary']
    assert 'updates' not in s and 'incident_events' not in s
    assert 'fee_cents' not in acc.snapshot(OPS,'residents')['residents'][0]
    with pytest.raises(PermissionError): acc.snapshot(CFO,'family')
    with pytest.raises(PermissionError): acc.snapshot(CFO,'incidents')
    with pytest.raises(PermissionError): acc.snapshot(SEC,'billing')
    with pytest.raises(PermissionError): acc.mutate(CFO,'admit',{})
    with pytest.raises(PermissionError): acc.mutate(OPS,'fee',{'resident_id':'ACC-0001','fee':'2000'})


def test_admit_move_moveout_and_capacity():
    command('admit',resident_id='ACC-0013',room_id='HOME-07',day=acc.today())
    command('admit',resident_id='ACC-0014',room_id='HOME-07',day=acc.today())
    command('resident',resident_id='ACC-0015',fee='1900.25',dietary='vegetarian')
    with pytest.raises(ValueError,match='full'):
        command('admit',resident_id='ACC-0015',room_id='HOME-07',day=acc.today())
    command('move',resident_id='ACC-0013',room_id='HOME-08',day=acc.today())
    command('moveout',resident_id='ACC-0013',day=acc.today())
    with pytest.raises(ValueError): command('moveout',resident_id='ACC-0013',day=acc.today())
    s=acc.snapshot(MANAGER,'residents')
    r=next(r for r in s['residents'] if r['id']=='ACC-0013')
    assert r['status']=='moved_out' and r['room_id'] is None
    assert s['summary']['occupied']==13


def test_concurrent_admissions_do_not_overbook():
    command('room',room_id='HOME-09',beds='1')
    def admit(rid):
        try:
            command('admit',resident_id=rid,room_id='HOME-09',day=acc.today()); return True
        except ValueError: return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(admit,['ACC-0013','ACC-0014']))
    assert sum(results)==1
    assert acc.verify_journal(MANAGER)['ok']

@pytest.mark.parametrize('action,data',[
 ('resident',dict(resident_id='Real Name',fee='2000',dietary='vegetarian')),
 ('caregiver',dict(caregiver_id='Jane Smith',role='care aide')),
 ('resident',dict(resident_id='ACC-9999',fee='NaN',dietary='vegetarian')),
 ('resident',dict(resident_id='ACC-9999',fee='1.001',dietary='vegetarian')),
 ('room',dict(room_id='HOME-99',beds='9')),
 ('shift',dict(caregiver_id='CG-999',day='bad',shift='day')),
 ('activity',dict(day='not-a-date',time='08:00',title='Test',location='Home')),
 ('activity',dict(day='2026-11-09',time='29:00',title='Test',location='Home'))])
def test_validation_rolls_back(action,data):
    before=acc.verify_journal(MANAGER)['records']
    with pytest.raises(ValueError): command(action,**data)
    assert acc.verify_journal(MANAGER)['records']==before


def test_staffing_schedule_and_support_role_exclusion():
    command('caregiver',caregiver_id='CG-006',role='care aide')
    sid=command('shift',caregiver_id='CG-006',day=acc.today(),shift='night')
    s=acc.snapshot(MANAGER,'staffing')
    assert s['ratios'][0]['caregivers']==3 # 2 aides + nurse; excludes cook/activity coordinator
    assert s['ratios'][2]['gap']==1
    with pytest.raises(ValueError): command('shift',caregiver_id='CG-006',day=acc.today(),shift='night')
    command('cancel_shift',shift_id=sid)
    assert acc.snapshot(MANAGER,'staffing')['ratios'][2]['gap']==2


def test_daily_life_and_completion():
    command('activity',day=acc.today(),time='10:30',title='Reading circle',location='Living room')
    command('meal',day=acc.today(),slot='snack',menu='Fruit',preference='vegetarian')
    tid=command('task',resident_id='ACC-0001',day=acc.today(),time='09:00',task='Morning routine')
    command('complete_task',task_id=tid)
    s=acc.snapshot(MANAGER,'daily')
    t=next(t for t in s['tasks'] if t['id']==tid)
    assert t['completed_by']==MANAGER['username'] and t['completed_at']
    assert len(s['activities'])==4 and len(s['meals'])==4
    with pytest.raises(ValueError): command('complete_task',task_id=tid)


def test_billing_precise_money_and_duplicate_invoice():
    command('fee',resident_id='ACC-0001',fee='1999.99')
    iid=command('invoice',resident_id='ACC-0001',month='2027-01',due='2027-01-05')
    with pytest.raises(ValueError): command('invoice',resident_id='ACC-0001',month='2027-01',due='2027-01-05')
    command('payment',invoice_id=iid,amount='999.99',day=acc.today(),reference='SYNTHETIC-1')
    r=next(r for r in acc.snapshot(CFO,'billing')['invoices'] if r['id']==iid)
    assert r['amount_cents']==199999 and r['balance_cents']==100000
    with pytest.raises(ValueError): command('payment',invoice_id=iid,amount='1000.01',day=acc.today(),reference='SYNTHETIC-2')
    command('payment',invoice_id=iid,amount='1000',day=acc.today(),reference='SYNTHETIC-3')
    assert next(r for r in acc.snapshot(CFO,'billing')['invoices'] if r['id']==iid)['balance_cents']==0


def test_family_book_log_and_notes():
    vid=command('visit',resident_id='ACC-0001',family_id='FAM-002',day=acc.today(),time='15:00')
    with pytest.raises(ValueError): command('visit_status',visit_id=vid,status='completed')
    command('visit_status',visit_id=vid,status='arrived')
    command('visit_status',visit_id=vid,status='completed')
    command('update',resident_id='ACC-0001',note='Synthetic: attended reading circle.')
    s=acc.snapshot(MANAGER,'family')
    assert next(v for v in s['visits'] if v['id']==vid)['status']=='completed'
    assert s['updates'][0]['author']==MANAGER['username']


def test_incident_lifecycle_and_audit_integrity():
    iid=command('incident',resident_id='ACC-0001',kind='fall',location='Hall',note='Synthetic review flag')
    with pytest.raises(ValueError): command('incident_status',incident_id=iid,status='resolved',note='Skip')
    for status in acc.STATUSES[1:]:
        acc.mutate(SEC,'incident_status',dict(incident_id=iid,status=status,note='Synthetic staff follow-up'))
    with pytest.raises(ValueError): command('incident_status',incident_id=iid,status='acknowledged',note='Reopen')
    s=acc.snapshot(SEC,'incidents')
    assert len([e for e in s['incident_events'] if e['incident_id']==iid])==4
    assert acc.verify_journal(MANAGER)['ok'] and audit.verify()['ok']
    with acc._conn() as c: c.execute("UPDATE events SET action='tampered' WHERE seq=2")
    assert not acc.verify_journal(MANAGER)['ok']

@pytest.fixture
def web(monkeypatch):
    from ui.app import main
    role={'user':MANAGER}
    monkeypatch.setattr(main.secsec,'resolve_session_user',lambda u: role['user'])
    client=TestClient(main.app,follow_redirects=False)
    session={'user':MANAGER,'csrf_token':'test-csrf-token'}
    cookie=TimestampSigner(main.SECRET).sign(base64.b64encode(json.dumps(session).encode())).decode()
    client.cookies.set('morut_session',cookie)
    return client,role

@pytest.mark.parametrize('section',['','/residents','/staffing','/daily','/billing','/family','/incidents'])
def test_full_app_pages_authorized_and_unauthorized(web,section):
    client,role=web
    r=client.get('/acc'+section)
    assert r.status_code==200,r.text
    assert 'Adult Care Center' in r.text
    role['user']=DENIED
    assert client.get('/acc'+section).status_code==403


def test_ui_finance_family_separation_and_nav(web):
    client,role=web
    role['user']=OPS
    text=client.get('/acc').text
    assert 'Outstanding balances' not in text
    assert 'href="/acc/family"' not in text
    assert client.get('/acc/family').status_code==403
    assert client.get('/acc/billing').status_code==403
    assert client.get('/assistant').status_code==200
    role['user']=CFO
    assert client.get('/acc/billing').status_code==200
    assert client.get('/acc/incidents').status_code==403
    assert 'Staff actions' not in client.get('/acc/residents').text


def test_csrf_and_write_permissions(web):
    client,role=web
    url='/acc/residents/action/room'
    assert client.post(url,data={'room_id':'HOME-99','beds':'1'}).status_code==403
    # GET refreshes a signed session with our token, like the live application.
    client.get('/acc')
    valid={'room_id':'HOME-99','beds':'1','csrf_token':'test-csrf-token'}
    assert client.post(url,data=valid).status_code==303
    assert client.post(url,data=valid).status_code==400 # duplicate rendered safely
    role['user']=CFO
    assert client.post(url,data={'room_id':'HOME-98','beds':'1','csrf_token':'test-csrf-token'}).status_code==403


def test_login_redirect_unknown_section_and_anonymous(web):
    from ui.app import main
    client,role=web
    assert main._post_login_redirect(MANAGER).headers['location']=='/acc'
    assert client.get('/').headers['location']=='/acc'
    assert client.get('/acc/unknown').status_code==404
    assert client.get('/acc?day=invalid').status_code==400
    client.cookies.clear()
    assert client.get('/acc').headers['location']=='/login'


def test_assistant_role_filtered_aggregate_only():
    from assistant.ask import answer
    a=answer('Adult care center summary',MANAGER)
    assert a.intent=='adult_care' and a.numbers['occupied']==12
    assert 'modules/data/adult_care.sqlite' in a.sources
    assert 'Outstanding' in a.text
    assert 'Outstanding' not in answer('adult care summary',OPS).text
    for question in ['adult care family updates','adult care billing balances']:
        assert 'Access denied' in answer(question,OPS).text
    assert 'Access denied' in answer('adult care overview',DENIED).text
    assert 'aggregate' in answer('adult care ACC-0001 details',MANAGER).text
    assert answer('adult care diagnosis',MANAGER).perm=='refused_clinical'


def test_future_admission_and_moveout_before_admission_are_rejected():
    future=(date.fromisoformat(acc.today())+timedelta(days=1)).isoformat()
    with pytest.raises(ValueError): command('admit',resident_id='ACC-0013',room_id='HOME-07',day=future)
    past=(date.fromisoformat(acc.today())-timedelta(days=1)).isoformat()
    with pytest.raises(ValueError): command('moveout',resident_id='ACC-0001',day=past)
    assert acc.snapshot(MANAGER)['summary']['occupied']==12


def test_duplicate_visit_booking_is_rejected():
    with pytest.raises(ValueError):
        command('visit',resident_id='ACC-0001',family_id='FAM-005',day=acc.today(),time='14:00')


def test_staff_notes_are_html_escaped_and_not_in_shared_audit(web):
    client,role=web
    note='<script>alert("synthetic")</script>'
    command('update',resident_id='ACC-0001',note=note)
    page=client.get('/acc/family')
    assert '<script>alert(' not in page.text
    assert '&lt;script&gt;' in page.text
    assert note not in audit.DEFAULT_LOG.read_text()
    with acc._conn() as c:
        detail=c.execute('SELECT detail FROM events ORDER BY seq DESC LIMIT 1').fetchone()[0]
    assert note not in detail and 'payload_sha256' in detail


def test_journal_failure_rolls_back_business_write(monkeypatch):
    def fail(*args,**kwargs): raise RuntimeError('journal unavailable')
    monkeypatch.setattr(acc,'_event',fail)
    with pytest.raises(RuntimeError): command('room',room_id='HOME-99',beds='1')
    assert not any(r['id']=='HOME-99' for r in acc.snapshot(MANAGER,'residents')['rooms'])


def test_concurrent_payment_cannot_overpay():
    iid=command('invoice',resident_id='ACC-0001',month='2027-02',due='2027-02-05')
    def pay(_):
        try:
            command('payment',invoice_id=iid,amount='1500',day=acc.today(),reference='SYNTHETIC-CONCURRENT'); return True
        except ValueError: return False
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(pay,[1,2]))
    assert sum(results)==1
    assert acc.verify_journal(MANAGER)['ok']
