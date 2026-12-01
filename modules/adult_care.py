"""Morut Adult Care Center: synthetic residential operations, never clinical advice.

All public data access is permission checked. Mutations and the local hash-chained
journal commit in one SQLite transaction; shared audit records gate access too.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
import sqlite3
import uuid
from datetime import date, datetime, timezone
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo
from . import audit
from .permissions_ext import can

DB_PATH = Path(__file__).resolve().parent / 'data' / 'adult_care.sqlite'
ROLES = ('care aide', 'nurse', 'activities coordinator', 'cook')
SHIFTS = ('day', 'evening', 'night')
STATUSES = ('raised', 'acknowledged', 'responding', 'resolved')
# EXAMPLE operational target, not a licensed/clinical staffing standard.
RESIDENTS_PER_CAREGIVER = 6
SECTIONS = {'overview': 'acc.view', 'residents': 'acc.view', 'staffing': 'acc.view',
            'daily': 'acc.view', 'billing': 'acc.billing', 'family': 'acc.family',
            'incidents': 'acc.incidents'}
ACTION_PERMS = {**dict.fromkeys(('room', 'resident', 'admit', 'move', 'moveout',
    'caregiver', 'shift', 'cancel_shift', 'activity', 'meal', 'task', 'complete_task'), 'acc.manage'),
    'fee': 'acc.billing', 'invoice': 'acc.billing', 'payment': 'acc.billing', 'visit': 'acc.family',
    'visit_status': 'acc.family', 'update': 'acc.family',
    'incident': 'acc.incidents', 'incident_status': 'acc.incidents'}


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


def _id(prefix):
    return prefix + '-' + uuid.uuid4().hex[:10].upper()


def _hash(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _event(c, user, action, resource, detail=None):
    last = c.execute('SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
    rec = {'seq': last['seq'] + 1 if last else 1,
           'ts': datetime.now(timezone.utc).isoformat(), 'actor': user['username'],
           'action': action, 'resource': resource, 'detail': json.dumps(detail or {}, sort_keys=True), 'prev_hash': last['hash'] if last else '0' * 64}
    c.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?,?)',
              (*rec.values(), _hash(rec)))


def init_db():
    with _conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS rooms(id TEXT PRIMARY KEY, beds INTEGER NOT NULL CHECK(beds BETWEEN 1 AND 8));
        CREATE TABLE IF NOT EXISTS residents(id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK(status IN ('waitlist','active','moved_out')),
          room_id TEXT REFERENCES rooms(id), admitted TEXT, moved_out TEXT, fee_cents INTEGER NOT NULL CHECK(fee_cents>=0), dietary TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS caregivers(id TEXT PRIMARY KEY, role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shifts(id TEXT PRIMARY KEY, caregiver_id TEXT NOT NULL REFERENCES caregivers(id), day TEXT NOT NULL,
          shift TEXT NOT NULL, UNIQUE(caregiver_id,day,shift));
        CREATE TABLE IF NOT EXISTS activities(id TEXT PRIMARY KEY, day TEXT NOT NULL, time TEXT NOT NULL, title TEXT NOT NULL, location TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS meals(id TEXT PRIMARY KEY, day TEXT NOT NULL, slot TEXT NOT NULL, menu TEXT NOT NULL, preference TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, resident_id TEXT NOT NULL REFERENCES residents(id), day TEXT NOT NULL,
          time TEXT NOT NULL, task TEXT NOT NULL, completed_by TEXT, completed_at TEXT);
        CREATE TABLE IF NOT EXISTS invoices(id TEXT PRIMARY KEY, resident_id TEXT NOT NULL REFERENCES residents(id), month TEXT NOT NULL,
          due TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(amount_cents>0), UNIQUE(resident_id,month));
        CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoices(id),
          amount_cents INTEGER NOT NULL CHECK(amount_cents>0), day TEXT NOT NULL, reference TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS visits(id TEXT PRIMARY KEY, resident_id TEXT NOT NULL REFERENCES residents(id), family_id TEXT NOT NULL,
          day TEXT NOT NULL, time TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS updates(id TEXT PRIMARY KEY, resident_id TEXT NOT NULL REFERENCES residents(id),
          note TEXT NOT NULL, author TEXT NOT NULL, day TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS incidents(id TEXT PRIMARY KEY, resident_id TEXT REFERENCES residents(id), kind TEXT NOT NULL,
          location TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL, raised_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS incident_events(id TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(id),
          status TEXT NOT NULL, note TEXT NOT NULL, actor TEXT NOT NULL, ts TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, resource TEXT NOT NULL, detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
        ''')
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
            d = today()
            for n in range(1, 9):
                c.execute('INSERT INTO rooms VALUES (?,2)', (f'HOME-{n:02}',))
            for n in range(1, 15):
                c.execute('INSERT INTO residents VALUES (?,?,?,?,?,?,?)',
                          (f'ACC-{n:04}', 'active' if n <= 12 else 'waitlist',
                           f'HOME-{(n+1)//2:02}' if n <= 12 else None,
                           d if n <= 12 else None, None, 180000 + (n % 3) * 15000,
                           ('vegetarian', 'no preference', 'no pork')[n % 3]))
            for n, role in enumerate(('care aide', 'care aide', 'nurse', 'activities coordinator', 'cook'), 1):
                cid = f'CG-{n:03}'
                c.execute('INSERT INTO caregivers VALUES (?,?)', (cid, role))
                c.execute('INSERT INTO shifts VALUES (?,?,?,?)', (_id('SH'), cid, d, 'day'))
            c.execute('INSERT INTO shifts VALUES (?,?,?,?)', (_id('SH'), 'CG-001', d, 'evening'))
            for time, title, loc in [('09:00','Garden conversation','Courtyard'),('11:00','Music and memories','Living room'),('15:00','Arts and crafts','Activity room')]:
                c.execute('INSERT INTO activities VALUES (?,?,?,?,?)', (_id('ACT'),d,time,title,loc))
            for slot, menu, pref in [('breakfast','Porridge, fruit and tea','vegetarian'),('lunch','Vegetable stew and rice','no pork'),('dinner','Soup and bread','vegetarian')]:
                c.execute('INSERT INTO meals VALUES (?,?,?,?,?)', (_id('MEAL'),d,slot,menu,pref))
            for n in range(1, 7):
                c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)', (_id('TASK'),f'ACC-{n:04}',d,'08:00','Personal-care check-in',None,None))
            due = str(date.fromisoformat(d).replace(day=5))
            for n in range(1, 13):
                iid = f'INV-DEMO-{n:02}'
                c.execute('INSERT INTO invoices VALUES (?,?,?,?,?)', (iid,f'ACC-{n:04}',d[:7],due,180000 + (n % 3)*15000))
                if n < 10:
                    c.execute('INSERT INTO payments VALUES (?,?,?,?,?)', (_id('PAY'),iid,180000,d,'SYNTHETIC-RECEIPT'))
            c.execute('INSERT INTO visits VALUES (?,?,?,?,?,?)', ('VIS-DEMO','ACC-0001','FAM-001',d,'14:00','booked'))
            c.execute('INSERT INTO updates VALUES (?,?,?,?,?)', (_id('UP'),'ACC-0001','Synthetic update: joined the garden activity.','synthetic_seed',d))
            seed_ts = datetime.fromisoformat(d+'T08:30:00').replace(tzinfo=ZoneInfo('America/Chicago')).isoformat()
            iid = 'INC-DEMO'
            c.execute('INSERT INTO incidents VALUES (?,?,?,?,?,?,?)', (iid,'ACC-0003','fall','Courtyard','Synthetic staff note: review requested from qualified staff.','raised',seed_ts))
            c.execute('INSERT INTO incident_events VALUES (?,?,?,?,?,?)', (_id('IE'),iid,'raised','Synthetic example only','synthetic_seed',seed_ts))
            c.execute("INSERT INTO metadata VALUES ('seeded',?)", (d,))
            _event(c, {'username':'synthetic_seed'}, 'seed', 'acc')
    DB_PATH.chmod(0o600)


def _text(data, key, maxlen=200):
    value = str(data.get(key, '')).strip()
    if not value or len(value) > maxlen:
        raise ValueError(f'{key} is required (maximum {maxlen} characters)')
    return value


def _code(data, key, prefix):
    value = _text(data, key, 24).upper()
    if not re.fullmatch(prefix + r'-[0-9]{3,8}', value):
        raise ValueError(f'{key} must be a de-identified {prefix}-numeric ID')
    return value


def _day(data, key='day'):
    return date.fromisoformat(_text(data,key,10)).isoformat()


def _time(data):
    value = _text(data,'time',5)
    datetime.strptime(value, '%H:%M')
    return value


def _choice(data, key, values):
    value = _text(data,key)
    if value not in values:
        raise ValueError(f'Invalid {key}')
    return value


def _cents(data, key='amount'):
    try:
        amount = Decimal(_text(data,key,16))
        if not amount.is_finite() or amount <= 0 or amount > 1000000 or amount != amount.quantize(Decimal('0.01')):
            raise ValueError('Amount must be positive, at most 1,000,000 and have at most two decimals')
        return int(amount * 100)
    except InvalidOperation as e:
        raise ValueError('Invalid money amount') from e


def _resident(c, rid, active=False):
    r = c.execute('SELECT * FROM residents WHERE id=?', (rid,)).fetchone()
    if not r or (active and r['status'] != 'active'):
        raise ValueError('Resident not found or not active')
    return r


def _room(c, room):
    r = c.execute('SELECT * FROM rooms WHERE id=?', (room,)).fetchone()
    used = c.execute("SELECT count(*) FROM residents WHERE room_id=? AND status='active'", (room,)).fetchone()[0]
    if not r or used >= r['beds']:
        raise ValueError('Room unavailable or full')


def mutate(user, action, data):
    """Validated commands. No caller-supplied SQL, fields or permission names."""
    if action not in ACTION_PERMS:
        raise ValueError('Unknown action')
    audit.guarded(user, ACTION_PERMS[action], 'acc:'+action)
    init_db()
    resource = _id(action.upper())
    now = datetime.now(timezone.utc).isoformat()
    try:
        with _conn() as c:
            c.execute('BEGIN IMMEDIATE')
            if action == 'room':
                room = _text(data,'room_id',24).upper()
                if not re.fullmatch(r'HOME-\d{2,4}',room):
                    raise ValueError('Use a HOME-numeric room ID')
                beds = int(_text(data,'beds',1))
                if not 1 <= beds <= 8: raise ValueError('Beds must be 1–8')
                c.execute('INSERT INTO rooms VALUES (?,?)',(room,beds)); resource = room
            elif action == 'resident':
                rid = _code(data,'resident_id','ACC')
                c.execute("INSERT INTO residents VALUES (?,'waitlist',NULL,NULL,NULL,?,?)", (rid,_cents(data,'fee'),_choice(data,'dietary',('no preference','vegetarian','no pork','staff review flag')))); resource=rid
            elif action in ('admit','move','moveout','fee'):
                rid = _text(data,'resident_id'); r = _resident(c,rid)
                resource=rid
                if action == 'fee':
                    c.execute('UPDATE residents SET fee_cents=? WHERE id=?', (_cents(data,'fee'),rid))
                elif action == 'moveout':
                    if r['status'] != 'active': raise ValueError('Only active residents can move out')
                    d = _day(data)
                    if d > today() or (r['admitted'] and d < r['admitted']):
                        raise ValueError('Move-out must be between admission and today')
                    c.execute("UPDATE residents SET status='moved_out', room_id=NULL, moved_out=? WHERE id=?",(d,rid))
                else:
                    if (action == 'admit' and r['status'] != 'waitlist') or (action == 'move' and r['status'] != 'active'):
                        raise ValueError('Invalid resident status for this operation')
                    room = _text(data,'room_id'); _room(c,room)
                    d = _day(data)
                    if d > today() or (r['admitted'] and d < r['admitted']):
                        raise ValueError('Resident changes take effect now; dates cannot be future or before admission')
                    c.execute("UPDATE residents SET status='active', room_id=?, admitted=coalesce(admitted,?) WHERE id=?",(room,d,rid))
            elif action == 'caregiver':
                cid = _code(data,'caregiver_id','CG')
                c.execute('INSERT INTO caregivers VALUES (?,?)',(cid,_choice(data,'role',ROLES))); resource=cid
            elif action == 'shift':
                cid = _text(data,'caregiver_id')
                if not c.execute('SELECT 1 FROM caregivers WHERE id=?',(cid,)).fetchone(): raise ValueError('Unknown caregiver')
                c.execute('INSERT INTO shifts VALUES (?,?,?,?)',(resource,cid,_day(data),_choice(data,'shift',SHIFTS)))
            elif action == 'cancel_shift':
                resource = _text(data,'shift_id')
                if c.execute('DELETE FROM shifts WHERE id=?',(resource,)).rowcount != 1: raise ValueError('Unknown shift')
            elif action == 'activity':
                c.execute('INSERT INTO activities VALUES (?,?,?,?,?)',(resource,_day(data),_time(data),_text(data,'title'),_text(data,'location')))
            elif action == 'meal':
                c.execute('INSERT INTO meals VALUES (?,?,?,?,?)',(resource,_day(data),_choice(data,'slot',('breakfast','lunch','dinner','snack')),_text(data,'menu'),_choice(data,'preference',('no preference','vegetarian','no pork','staff review flag'))))
            elif action == 'task':
                rid = _text(data,'resident_id'); _resident(c,rid,True)
                c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',(resource,rid,_day(data),_time(data),_text(data,'task'),None,None))
            elif action == 'complete_task':
                resource = _text(data,'task_id')
                if c.execute('UPDATE tasks SET completed_by=?,completed_at=? WHERE id=? AND completed_at IS NULL',(user['username'],now,resource)).rowcount != 1: raise ValueError('Task missing or already complete')
            elif action == 'invoice':
                rid = _text(data,'resident_id'); r = _resident(c,rid,True)
                month = _text(data,'month',7)
                date.fromisoformat(month+'-01')
                if not re.fullmatch(r'\d{4}-\d{2}',month): raise ValueError('Use YYYY-MM')
                c.execute('INSERT INTO invoices VALUES (?,?,?,?,?)',(resource,rid,month,_day(data,'due'),r['fee_cents']))
            elif action == 'payment':
                iid = _text(data,'invoice_id'); amount = _cents(data)
                invoice = c.execute('SELECT amount_cents - coalesce((SELECT sum(amount_cents) FROM payments WHERE invoice_id=invoices.id),0) AS balance FROM invoices WHERE id=?',(iid,)).fetchone()
                if not invoice or amount > invoice['balance']: raise ValueError('Payment exceeds balance or invoice is missing')
                c.execute('INSERT INTO payments VALUES (?,?,?,?,?)',(resource,iid,amount,_day(data),_text(data,'reference',60)))
            elif action == 'visit':
                rid = _text(data,'resident_id'); _resident(c,rid,True)
                family = _code(data,'family_id','FAM'); d = _day(data); t = _time(data)
                if c.execute("SELECT 1 FROM visits WHERE resident_id=? AND day=? AND time=? AND status IN ('booked','arrived')",(rid,d,t)).fetchone():
                    raise ValueError('Resident already has a visit at that time')
                c.execute("INSERT INTO visits VALUES (?,?,?,?,?,'booked')",(resource,rid,family,d,t))
            elif action == 'visit_status':
                resource = _text(data,'visit_id'); status = _choice(data,'status',('arrived','completed','cancelled'))
                v = c.execute('SELECT status FROM visits WHERE id=?',(resource,)).fetchone()
                allowed = {'booked':('arrived','cancelled'),'arrived':('completed',)}
                if not v or status not in allowed.get(v['status'],()): raise ValueError('Invalid visit transition')
                c.execute('UPDATE visits SET status=? WHERE id=?',(status,resource))
            elif action == 'update':
                rid = _text(data,'resident_id'); _resident(c,rid)
                c.execute('INSERT INTO updates VALUES (?,?,?,?,?)',(resource,rid,_text(data,'note',1000),user['username'],today()))
            elif action == 'incident':
                rid = str(data.get('resident_id','')).strip() or None
                if rid: _resident(c,rid)
                note = _text(data,'note',1000)
                c.execute("INSERT INTO incidents VALUES (?,?,?,?,?,'raised',?)",(resource,rid,_choice(data,'kind',('fall','near miss','environment','other')),_text(data,'location'),note,now))
                c.execute('INSERT INTO incident_events VALUES (?,?,?,?,?,?)',(_id('IE'),resource,'raised',note,user['username'],now))
            elif action == 'incident_status':
                resource = _text(data,'incident_id'); status = _choice(data,'status',STATUSES)
                inc = c.execute('SELECT status FROM incidents WHERE id=?',(resource,)).fetchone()
                if not inc or inc['status']=='resolved' or STATUSES.index(status) != STATUSES.index(inc['status'])+1: raise ValueError('Follow raised → acknowledged → responding → resolved')
                note = _text(data,'note',1000)
                c.execute('UPDATE incidents SET status=? WHERE id=?',(status,resource))
                c.execute('INSERT INTO incident_events VALUES (?,?,?,?,?,?)',(_id('IE'),resource,status,note,user['username'],now))
            # Hash the staff-entered payload without copying restricted notes into a
            # general audit view. Room/status references remain traceable.
            payload = {k:str(v) for k,v in data.items() if k != 'csrf_token'}
            detail = {'payload_sha256':_hash(payload)}
            for key in ('resident_id','room_id','status','day','invoice_id','task_id'):
                if key in payload: detail[key]=payload[key]
            _event(c,user,action,resource,detail)
    except sqlite3.IntegrityError as e:
        raise ValueError('Duplicate record or invalid reference; nothing was changed') from e
    return resource


def _rows(c, query, args=()):
    return [dict(r) for r in c.execute(query,args)]


def _staffing(c, day, occupied):
    rows = _rows(c, 'SELECT s.*,g.role FROM shifts s JOIN caregivers g ON s.caregiver_id=g.id WHERE s.day=? ORDER BY s.shift,g.role',(day,))
    ratios=[]
    required=math.ceil(occupied/RESIDENTS_PER_CAREGIVER)
    for shift in SHIFTS:
        count=len({r['caregiver_id'] for r in rows if r['shift']==shift and r['role'] in ('care aide','nurse')})
        ratios.append({'shift':shift,'caregivers':count,'residents':occupied,'target':required,
                       'gap':max(0,required-count),'ratio':round(occupied/count,1) if count else None})
    return rows,ratios


def _invoices(c):
    return _rows(c, '''SELECT i.*,coalesce(sum(p.amount_cents),0) AS paid_cents,
        i.amount_cents-coalesce(sum(p.amount_cents),0) AS balance_cents
        FROM invoices i LEFT JOIN payments p ON p.invoice_id=i.id GROUP BY i.id ORDER BY i.due,i.id''')


def snapshot(user, section='overview', day=None):
    if section not in SECTIONS: raise ValueError('Unknown section')
    audit.guarded(user, SECTIONS[section], 'acc:'+section)
    init_db(); day = date.fromisoformat(day or today()).isoformat()
    with _conn() as c:
        occupied = c.execute("SELECT count(*) FROM residents WHERE status='active'").fetchone()[0]
        beds = c.execute('SELECT coalesce(sum(beds),0) FROM rooms').fetchone()[0]
        shifts, ratios = _staffing(c,day,occupied)
        summary={'occupied':occupied,'beds':beds,'occupancy':round(100*occupied/beds,1) if beds else 0,
                 'waitlist':c.execute("SELECT count(*) FROM residents WHERE status='waitlist'").fetchone()[0],
                 'staffing_gaps':sum(r['gap'] for r in ratios),
                 'open_incidents':c.execute("SELECT count(*) FROM incidents WHERE status!='resolved'").fetchone()[0]}
        if can(user,'acc.billing'):
            inv = _invoices(c)
            summary.update(outstanding_cents=sum(i['balance_cents'] for i in inv),
                           arrears_cents=sum(i['balance_cents'] for i in inv if i['due'] < day))
        result={'summary':summary,'day':day,'section':section,'seed_date':c.execute("SELECT value FROM metadata WHERE key='seeded'").fetchone()[0]}
        if section == 'overview':
            result.update(activities=_rows(c,'SELECT * FROM activities WHERE day=? ORDER BY time',(day,)),ratios=ratios)
        if section == 'residents':
            columns='id,status,room_id,admitted,moved_out,dietary' + (',fee_cents' if can(user,'acc.billing') else '')
            result.update(residents=_rows(c,f'SELECT {columns} FROM residents ORDER BY id'),
                          rooms=_rows(c,"SELECT r.*,count(a.id) AS occupied FROM rooms r LEFT JOIN residents a ON a.room_id=r.id AND a.status='active' GROUP BY r.id ORDER BY r.id"))
        if section == 'staffing': result.update(caregivers=_rows(c,'SELECT * FROM caregivers ORDER BY id'),shifts=shifts,ratios=ratios)
        if section == 'daily':
            for table in ('activities','meals','tasks'):
                result[table]=_rows(c,f'SELECT * FROM {table} WHERE day=? ORDER BY rowid',(day,))
        if section == 'billing': result.update(invoices=inv,payments=_rows(c,'SELECT * FROM payments ORDER BY day DESC'))
        if section == 'family': result.update(visits=_rows(c,'SELECT * FROM visits ORDER BY day DESC,time'),updates=_rows(c,'SELECT * FROM updates ORDER BY rowid DESC'))
        if section == 'incidents': result.update(incidents=_rows(c,'SELECT * FROM incidents ORDER BY raised_at DESC'),incident_events=_rows(c,'SELECT * FROM incident_events ORDER BY rowid DESC'))
        return result


def verify_journal(user):
    audit.guarded(user,'acc.manage','acc:verify')
    init_db(); prev='0'*64
    with _conn() as c:
        records=_rows(c,'SELECT * FROM events ORDER BY seq')
    for seq,r in enumerate(records,1):
        digest=r.pop('hash')
        if r['seq']!=seq or r['prev_hash']!=prev or _hash(r)!=digest:
            return {'ok':False,'records':seq-1,'first_bad_seq':seq}
        prev=digest
    return {'ok':True,'records':len(records),'head_hash':prev}
