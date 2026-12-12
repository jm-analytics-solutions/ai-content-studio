"""Private SQLite state. Summaries are views, never inputs to learning."""
import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOPES = {'user','brand','collection','project','campaign','creative','procedure','tool','experience','correction','result'}
CREATIVE_VALUES = {
    'quality': {'professional','balanced','draft'},
    'logo-size': {'small','medium','large','small logo','medium logo','large logo'},
    'logo-position': {'corner','center','end-card','off-product'},
    'tone': {'calm','warm','direct','playful','formal','neutral'},
    'caption-style': {'minimal','high-contrast','word-by-word','none'},
    'pace': {'slow','moderate','fast'},
    'transitions': {'soft','cuts','dynamic'},
    'response-format': {'bullets','table','summary','narrative'},
}
CREATIVE = frozenset(CREATIVE_VALUES)
KINDS = {'explicit': 3, 'inferred': 2, 'hypothesis': 1}
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
SECRET = re.compile(r'(?i)sk-[\w-]{12,}|gh[pousr]_[\w]{12,}|github_pat_|AIza[\w-]{20,}|-----BEGIN .*PRIVATE KEY|\bbearer +[\w.\-]{12,}|(?:api[_ -]?key|password|contrase[nñ]a|token|secret)\s*[:=]|[\w.+-]+@[\w.-]+\.[a-z]{2,}')


def clean(value, size=600):
    if not isinstance(value, str) or not value.strip() or len(value) > size or SECRET.search(value) or '\x00' in value:
        raise ValueError('Provide a short, non-sensitive fact; full transcripts, credentials and contact data are not accepted.')
    return ' '.join(value.split())


def slug(value, size=64):
    if len(value) > size or not SLUG.fullmatch(value):
        raise ValueError('Expected a lowercase slug.')
    return value


def scope_id(value):
    kind, sep, path = value.partition(':')
    if not sep or kind not in SCOPES or len(path) > 160:
        raise ValueError('Expected an explicit scope, e.g. brand:demo or campaign:demo/launch.')
    for component in path.split('/'):
        slug(component)
    if kind == 'user' and path != 'self':
        raise ValueError('This local account uses user:self.')
    if kind == 'brand' and '/' in path:
        raise ValueError('A brand scope has one slug.')
    return value


def home():
    custom = os.getenv('ACS_DATA_HOME')
    if custom and not Path(custom).is_absolute():
        raise ValueError('ACS_DATA_HOME must be absolute.')
    if custom:
        path = Path(custom)
    elif os.name == 'nt':
        path = Path(os.getenv('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'AIContentStudio'
    elif sys.platform == 'darwin':
        path = Path.home() / 'Library/Application Support/AIContentStudio'
    else:
        path = Path(os.getenv('XDG_DATA_HOME') or Path.home() / '.local/share') / 'ai-content-studio'
    path = path.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError('Private data must live outside the plugin checkout.')
    return path


def now():
    return dt.datetime.now(dt.UTC).isoformat(timespec='microseconds')


def fingerprint(text):
    return hashlib.sha256(text.casefold().encode()).hexdigest()


SCHEMA = '''
CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, scope TEXT NOT NULL, topic TEXT NOT NULL,
 content TEXT NOT NULL, kind TEXT NOT NULL, provenance TEXT NOT NULL, evidence TEXT NOT NULL,
 decision TEXT NOT NULL, status TEXT NOT NULL, confidence REAL NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
 UNIQUE(scope,topic));
CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY, note TEXT NOT NULL, previous TEXT NOT NULL, changed TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tombstones(scope TEXT, topic TEXT, digest TEXT, PRIMARY KEY(scope,topic,digest));
CREATE TABLE IF NOT EXISTS observations(scope TEXT, topic TEXT, digest TEXT, decision TEXT, observed TEXT,
 PRIMARY KEY(scope,topic,digest,decision));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
'''


@contextlib.contextmanager
def connect(*, write=False):
    path = home()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    db_path = path/'studio.sqlite3'
    if db_path.is_symlink():
        raise ValueError('Private database cannot be a symbolic link.')
    db = sqlite3.connect(db_path, timeout=1.5)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA secure_delete=ON')
        if os.name != 'nt':
            db_path.chmod(0o600)
        db.executescript(SCHEMA)
        try:
            if os.environ.get('ACS_NO_FTS') != '1' and not fts(db):
                db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(id UNINDEXED, content, topic)')
                db.execute("INSERT INTO notes_fts SELECT id,content,topic FROM notes WHERE status='active'")
                db.commit()
        except sqlite3.OperationalError as e:
            if 'no such module' not in str(e):
                raise
        if write:
            db.execute('BEGIN IMMEDIATE')
        with db:
            yield db
    finally:
        db.close()


def fts(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name='notes_fts'").fetchone() is not None


def learn_enabled(db):
    return bool(db.execute("SELECT 1 FROM settings WHERE key='learning' AND value='on'").fetchone())


def set_learning(enabled):
    with connect(write=True) as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES ('learning',?)", ('on' if enabled else 'off',))
    return {'learning': enabled}


def reindex(db, entry):
    if fts(db):
        db.execute('DELETE FROM notes_fts WHERE id=?',(entry['id'],))
        if entry['status']=='active':
            db.execute('INSERT INTO notes_fts VALUES (?,?,?)',(entry['id'],entry['content'],entry['topic']))


def _save(db, scope, topic, content, kind, provenance, evidence, decision, automatic, imported=None):
    scope, topic = scope_id(scope), slug(topic)
    content, provenance, evidence, decision = clean(content), clean(provenance,80), clean(evidence,240), clean(decision,160)
    if kind not in KINDS:
        raise ValueError('Unknown memory confidence class.')
    if automatic and (not learn_enabled(db) or topic not in CREATIVE or not scope.startswith(('brand:', 'creative:')) or kind=='hypothesis'):
        return {'result':'skipped-policy'}
    digest = fingerprint(content)
    if db.execute('SELECT 1 FROM tombstones WHERE scope=? AND topic=? AND (? OR digest=?)',(scope,topic,automatic,digest)).fetchone():
        return {'result':'deleted-blocked'}
    if automatic and content.casefold() not in CREATIVE_VALUES[topic]:
        return {'result':'skipped-policy','accepted_values':sorted(CREATIVE_VALUES[topic])}
    old = db.execute('SELECT * FROM notes WHERE scope=? AND topic=?',(scope,topic)).fetchone()
    if old and ((old['status'] == 'obsolete' and automatic) or KINDS[kind]<KINDS[old['kind']]):
        return {'result':'kept-existing','id':old['id']}
    if old and old['status']=='active' and fingerprint(old['content'])==digest and old['kind']==kind:
        return {'result':'unchanged','id':old['id']}
    if automatic and kind=='inferred':
        db.execute('INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)',(scope,topic,digest,fingerprint(decision),now()))
        amount = db.execute('SELECT count(*) FROM observations WHERE scope=? AND topic=? AND digest=?',(scope,topic,digest)).fetchone()[0]
        if amount<2 or (old and old['content'] != content):
            return {'result':'candidate','observations':amount}
    timestamp = imported['updated'] if imported else now()
    key = old['id'] if old else (imported['id'] if imported else uuid.uuid4().hex)
    if imported and not old and db.execute('SELECT 1 FROM notes WHERE id=?',(key,)).fetchone():
        raise ValueError('Imported memory identifier already belongs to a different topic.')
    if old:
        db.execute('INSERT INTO history(note,previous,changed) VALUES (?,?,?)',(key,json.dumps(dict(old)),timestamp))
    item = {'id':key,'scope':scope,'topic':topic,'content':content,'kind':kind,'provenance':provenance,'evidence':evidence,
            'decision':decision,'status':'active','confidence':{'explicit':1,'inferred':0.65,'hypothesis':0.3}[kind],
            'created':old['created'] if old else (imported['created'] if imported else timestamp),'updated':timestamp}
    db.execute('INSERT OR REPLACE INTO notes VALUES (:id,:scope,:topic,:content,:kind,:provenance,:evidence,:decision,:status,:confidence,:created,:updated)',item)
    reindex(db,item)
    return {'result':'saved','id':key}


def save(scope, topic, content, kind, provenance, evidence, decision, automatic=False):
    with connect(write=True) as db:
        return _save(db,scope,topic,content,kind,provenance,evidence,decision,automatic)


def search(scope, query='', limit=5):
    scope = scope_id(scope)
    limit = min(20,max(1,int(limit)))
    words = re.findall(r'[^\W_]+', query[:160].casefold())[:8]
    with connect() as db:
        if words and fts(db) and os.environ.get('ACS_NO_FTS')!='1' and db.execute('SELECT EXISTS(SELECT 1 FROM notes_fts)').fetchone()[0]:
            rows = db.execute('''SELECT n.* FROM notes_fts JOIN notes n ON n.id=notes_fts.id
                 WHERE notes_fts MATCH ? AND n.scope=? AND n.status='active' ORDER BY bm25(notes_fts),updated DESC LIMIT ?''',
                 (' AND '.join('"'+w+'"*' for w in words),scope,limit))
        else:
            clause = ''.join(' AND (content LIKE ? OR topic LIKE ?)' for _ in words)
            # clause only repeats a fixed literal; every value stays a bound parameter.
            rows = db.execute("SELECT * FROM notes WHERE scope=? AND status='active'"+clause+" ORDER BY updated DESC LIMIT ?",  # nosec B608
               (scope,*[bound for word in words for bound in (f'%{word}%',f'%{word}%')],limit))
        return [dict(row) for row in rows]


def purge_derived(db, note):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='procedure_basis'").fetchone():
        return
    affected=db.execute('SELECT scope,name,version FROM procedure_basis WHERE note=?',(note,)).fetchall()
    for scope,name,version in affected:
        params=(scope,name,version)
        for statement in ('DELETE FROM procedure_basis WHERE scope=? AND name=? AND version=?',
                          'DELETE FROM procedures WHERE scope=? AND name=? AND version=?',
                          'DELETE FROM active_procedures WHERE scope=? AND name=? AND version=?'):
            db.execute(statement, params)
        db.execute('DELETE FROM procedure_changes WHERE scope=? AND name=? AND (?=previous OR ?=current)',(scope,name,version,version))


def change(key, action):
    with connect(write=True) as db:
        row = db.execute('SELECT * FROM notes WHERE id=?',(key,)).fetchone()
        if row is None:
            raise ValueError('Unknown memory.')
        history = db.execute('SELECT * FROM history WHERE note=? ORDER BY seq DESC',(key,)).fetchall()
        if action=='delete':
            for version in [dict(row),*(json.loads(h['previous']) for h in history)]:
                db.execute('INSERT OR IGNORE INTO tombstones VALUES (?,?,?)',(row['scope'],row['topic'],fingerprint(version['content'])))
            db.execute('DELETE FROM observations WHERE scope=? AND topic=?',(row['scope'],row['topic']))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='expired_observations'").fetchone():
                db.execute('DELETE FROM expired_observations WHERE scope=? AND topic=?',(row['scope'],row['topic']))
            purge_derived(db,key)
            db.execute('DELETE FROM history WHERE note=?',(key,))
            db.execute('DELETE FROM notes WHERE id=?',(key,))
            reindex(db,dict(row)|{'status':'deleted'})
        elif action=='obsolete':
            db.execute('INSERT INTO history(note,previous,changed) VALUES (?,?,?)',(key,json.dumps(dict(row)),now()))
            db.execute("UPDATE notes SET status='obsolete',updated=? WHERE id=?",(now(),key))
            reindex(db,dict(row)|{'status':'obsolete'})
        elif action=='undo' and history:
            prior=json.loads(history[0]['previous'])
            db.execute('UPDATE notes SET content=:content,kind=:kind,provenance=:provenance,evidence=:evidence,decision=:decision,confidence=:confidence,status=:status,updated=:updated WHERE id=:id',prior|{'updated':now()})
            db.execute('DELETE FROM history WHERE seq=?',(history[0]['seq'],))
            reindex(db,prior)
        else:
            raise ValueError('No previous revision.')
    return {'result':action,'id':key}


def transfer(payload=None):
    if payload is None:
        with connect() as db:
            return {'schema':1,'notes':[dict(x) for x in db.execute("SELECT * FROM notes WHERE status='active'")],
                    'tombstones':[list(x) for x in db.execute('SELECT scope,topic,digest FROM tombstones')]}
    if payload.get('schema')!=1 or len(payload['notes'])+len(payload['tombstones'])>10000:
        raise ValueError('Invalid export format or size.')
    results=[]
    with connect(write=True) as db:
        for scope, topic, digest in payload['tombstones']:
            if re.fullmatch('[a-f0-9]{64}',digest) is None:
                raise ValueError('Invalid deletion marker.')
            db.execute('INSERT OR IGNORE INTO tombstones VALUES (?,?,?)',(scope_id(scope),slug(topic),digest))
            row=db.execute('SELECT * FROM notes WHERE scope=? AND topic=?',(scope,topic)).fetchone()
            if row:
                for h in db.execute('SELECT seq,previous FROM history WHERE note=?',(row['id'],)).fetchall():
                    if fingerprint(json.loads(h['previous'])['content'])==digest:
                        db.execute('DELETE FROM history WHERE seq=?',(h['seq'],))
                if fingerprint(row['content'])==digest:
                    purge_derived(db,row['id'])
                    db.execute('DELETE FROM history WHERE note=?',(row['id'],))
                    db.execute('DELETE FROM observations WHERE scope=? AND topic=?',(scope,topic))
                    db.execute('DELETE FROM notes WHERE id=?',(row['id'],))
                    reindex(db,dict(row)|{'status':'deleted'})
        for entry in payload['notes']:
            if not re.fullmatch('[a-f0-9]{32}',entry['id']): raise ValueError('Invalid memory identifier.')
            for k in ('created','updated'):
                entry[k]=dt.datetime.fromisoformat(entry[k]).astimezone(dt.UTC).isoformat(timespec='microseconds')
            existing=db.execute('SELECT * FROM notes WHERE scope=? AND topic=?',(entry['scope'],entry['topic'])).fetchone()
            if existing and existing['updated']>=entry['updated']:
                continue
            results.append(_save(db, *(entry[k] for k in ('scope','topic','content','kind','provenance','evidence','decision')),False,entry))
    return {'processed':len(results)}


def dream(apply=False, restore=False):
    cutoff=(dt.datetime.now(dt.UTC)-dt.timedelta(days=90)).isoformat(timespec='microseconds')
    with connect(write=apply or restore) as db:
        if restore:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='expired_observations'").fetchone():
                return {'restored':0}
            count=db.execute('''INSERT OR IGNORE INTO observations SELECT * FROM expired_observations AS o
                WHERE NOT EXISTS (SELECT 1 FROM tombstones AS t WHERE t.scope=o.scope AND t.topic=o.topic)''').rowcount
            db.execute('DELETE FROM expired_observations')
            return {'restored':count}
        rows = [dict(x) for x in db.execute("SELECT scope,topic,count(DISTINCT digest) AS alternatives,count(*) AS evidence_count FROM observations GROUP BY scope,topic HAVING count(*)>=2 ORDER BY count(*) DESC LIMIT 20")]
        stale=[dict(x) for x in db.execute("SELECT id,scope,topic,updated FROM notes WHERE updated < ? AND status='active' ORDER BY updated LIMIT 20",(cutoff,))]
        candidates=db.execute('SELECT count(*) FROM observations WHERE observed < ?',(cutoff,)).fetchone()[0]
        pruned=0
        if apply and candidates:
            # Keep a reversible record of hashes only, not transcript excerpts.
            db.execute('CREATE TABLE IF NOT EXISTS expired_observations AS SELECT * FROM observations WHERE 0')
            db.execute('INSERT INTO expired_observations SELECT * FROM observations WHERE observed < ?',(cutoff,))
            pruned=db.execute('DELETE FROM observations WHERE observed < ?',(cutoff,)).rowcount
        return {'review_only':not apply,'candidates':rows,'stale_for_review':stale,'expired_observations':candidates,'archived_observations':pruned,
                'active':db.execute("SELECT count(*) FROM notes WHERE status='active'").fetchone()[0],
                'check':'Duplicates are suppressed on entry; no model calls or automatic promotion.'}
