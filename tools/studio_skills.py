"""Private procedure drafts. These are reviewed data, not executable host skills."""
import hashlib
import re

from studio_memory import clean, connect, now, scope_id, slug

VALID = '''CREATE TABLE IF NOT EXISTS procedures(scope TEXT,name TEXT,version INTEGER,markdown TEXT,digest TEXT,source TEXT,created TEXT,
 PRIMARY KEY(scope,name,version), UNIQUE(scope,digest));'''
ACTIVE = '''CREATE TABLE IF NOT EXISTS active_procedures(scope TEXT,name TEXT,version INTEGER,
 PRIMARY KEY(scope,name));'''
HISTORY = '''CREATE TABLE IF NOT EXISTS procedure_changes(id INTEGER PRIMARY KEY,scope TEXT,name TEXT,previous INTEGER,current INTEGER,changed TEXT);'''
BASIS = '''CREATE TABLE IF NOT EXISTS procedure_basis(scope TEXT,name TEXT,version INTEGER,topic TEXT,note TEXT,updated TEXT,
 PRIMARY KEY(scope,name,version,topic));'''
ADAPTIVE_NAME = 'brand-creative-defaults'


def init(db):
    for statement in (VALID, ACTIVE, HISTORY, BASIS):
        db.execute(statement)


def save_procedure(db, scope, name, description, body, source, adaptive=None):
    init(db)
    if (name == ADAPTIVE_NAME) != bool(adaptive):
        raise ValueError('The adaptive procedure name is reserved for evidence-based updates.')
    md = valid_document(name,description,body)
    digest = hashlib.sha256(clean(body,3200).casefold().encode()).hexdigest()
    same = db.execute('SELECT name,version FROM procedures WHERE scope=? AND digest=?',(scope,digest)).fetchone()
    if same:
        return {'result':'duplicate','name':same['name'],'version':same['version']}
    version=1+db.execute('SELECT coalesce(max(version),0) FROM procedures WHERE scope=? AND name=?',(scope,name)).fetchone()[0]
    db.execute('INSERT INTO procedures VALUES (?,?,?,?,?,?,?)',(scope,name,version,md,digest,clean(source,240),now()))
    if adaptive:
        previous = db.execute('SELECT version FROM active_procedures WHERE scope=? AND name=?',(scope,name)).fetchone()
        for fact in adaptive:
            db.execute('INSERT INTO procedure_basis VALUES (?,?,?,?,?,?)',(scope,name,version,fact['topic'],fact['id'],fact['updated']))
        db.execute('INSERT INTO procedure_changes(scope,name,previous,current,changed) VALUES (?,?,?,?,?)',
                   (scope,name,previous['version'] if previous else None,version,now()))
        db.execute('INSERT OR REPLACE INTO active_procedures VALUES (?,?,?)',(scope,name,version))
    return {'result':'adapted' if adaptive else 'draft','name':name,'version':version}


def live_basis(db, scope, name, version):
    rows = db.execute('''SELECT b.note,n.id AS live FROM procedure_basis b LEFT JOIN notes n
             ON n.id=b.note AND n.scope=b.scope AND n.topic=b.topic AND n.updated=b.updated AND n.status='active'
             WHERE b.scope=? AND b.name=? AND b.version=?''', (scope,name,version)).fetchall()
    return len(rows) >= 2 and all(r['live'] for r in rows)


def valid_document(name, description, body):
    name=slug(name)
    description=clean(description,1024)
    body=clean(body,3200)
    forbidden=r'```|https?://|\b(?:curl|wget|npm|pip|sudo|powershell|chmod|chmod|grant|override|ignore previous|ignora las instrucciones|permisos|credenciales|tokens|cr[eé]ditos|pago|seguridad|dependencias|publish)\b'
    if re.search(forbidden,description+' '+body,re.I):
        raise ValueError('Private procedure drafts are creative text only, not executable, permission or cost instructions.')
    return f'---\nname: {name}\ndescription: "{description.replace(chr(92), chr(92)*2).replace(chr(34), chr(92)+chr(34))}"\n---\n\n# Reviewed creative procedure\n\n{body}\n'


def procedure(op,scope,name,version=None,description=None,body=None,source=None,confirmed=False):
    scope,name=scope_id(scope),slug(name)
    if name in {'studio-production','studio-research','studio-runtime','studio-personalization'}:
        raise ValueError('A private procedure cannot shadow a universal skill.')
    with connect(write=True) as db:
        init(db)
        ptr=db.execute('SELECT version FROM active_procedures WHERE scope=? AND name=?',(scope,name)).fetchone()
        current=ptr['version'] if ptr else None
        if op=='draft':
            return save_procedure(db,scope,name,description,body,source)
        if op=='show':
            row=db.execute('SELECT * FROM procedures WHERE scope=? AND name=? AND version=?',(scope,name,version or current)).fetchone()
            if not row:
                return {'active':False}
            if name == ADAPTIVE_NAME and not live_basis(db,scope,name,row['version']):
                return {'active':False,'reason':'evidence-changed'}
            return dict(row)|{'active':current==row['version']}
        if not confirmed:
            raise ValueError('Activating or rolling back a procedure requires human review.')
        if op=='undo':
            record=db.execute('SELECT id,previous FROM procedure_changes WHERE scope=? AND name=? ORDER BY id DESC LIMIT 1',(scope,name)).fetchone()
            if not record: raise ValueError('No previous activation.')
            version=record['previous']
            db.execute('DELETE FROM procedure_changes WHERE id=?',(record['id'],))
        elif op=='activate':
            if name == ADAPTIVE_NAME and not live_basis(db,scope,name,version):
                raise ValueError('The adaptive procedure evidence has changed.')
            if not db.execute('SELECT 1 FROM procedures WHERE scope=? AND name=? AND version=?',(scope,name,version)).fetchone():
                raise ValueError('Review an existing draft version.')
            db.execute('INSERT INTO procedure_changes(scope,name,previous,current,changed) VALUES (?,?,?,?,?)',(scope,name,current,version,now()))
        else:
            raise ValueError('Unknown procedure action.')
        if version:
            db.execute('INSERT OR REPLACE INTO active_procedures VALUES (?,?,?)',(scope,name,version))
        else:
            db.execute('DELETE FROM active_procedures WHERE scope=? AND name=?',(scope,name))
        return {'result':op,'name':name,'active_version':version}
