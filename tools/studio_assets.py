"""Versioned private references. Nothing in an asset is a command or a grant."""
import json
import re
import shutil
import unicodedata
from pathlib import Path

from av_cuts import fingerprint
from studio_adapt import context_enabled
from studio_memory import clean, connect, home, learn_enabled, now, slug
from studio_workspace import VIEW_SCHEMA, locations, retire_preview, safe, show

KINDS = set('character mascot avatar narrator voice logo font palette photo animation effect background music style template recipe'.split())
CHARACTERS = {'character', 'mascot', 'avatar'}
SCHEMA = """CREATE TABLE IF NOT EXISTS creative_assets(
 brand TEXT, id TEXT, version INTEGER, kind TEXT, status TEXT, body TEXT, changed TEXT,
 PRIMARY KEY(brand,id,version))"""


def validate_data(data):
    if isinstance(data, dict):
        for key, value in data.items():
            clean(key, 80)
            validate_data(value)
    elif isinstance(data, list):
        for value in data:
            validate_data(value)
    elif isinstance(data, str):
        clean(data)
        if re.search(r'data:.*;base64,|[A-Za-z0-9+/]{256}', data):
            raise ValueError('Use file references, not embedded media.')


def describe(record):
    if not isinstance(record, dict) or record.keys() - {'name','aliases','kind','source','restrictions','files','profile'}:
        raise ValueError('Expected an asset description.')
    if len(json.dumps(record, allow_nan=False)) > 24000 or record['kind'] not in KINDS:
        raise ValueError('Unknown kind or oversized asset.')
    validate_data(record)
    clean(record['source'], 200)
    clean(record['name'], 80)
    aliases = record.get('aliases', [])
    if not isinstance(aliases, list) or len(aliases) > 16 or not isinstance(record.get('profile'), dict):
        raise ValueError('Use a profile object and short list of aliases.')
    files = record.get('files', {})
    if not isinstance(files, dict) or len(files) > 32:
        raise ValueError('Use role to local file mappings.')
    refs = {}
    for role, value in files.items():
        path = Path(value).expanduser().resolve(strict=True)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError('Expected a non-empty local file.')
        sha, stat = fingerprint(path)
        refs[slug(role)] = dict(path=str(path), sha256=sha, bytes=stat[2])
    return record | {'files':refs, 'aliases':[clean(a,80) for a in aliases]}


def unpack(row):
    if not row:
        raise ValueError('Asset not found in this brand.')
    return json.loads(row['body']) | {k:row[k] for k in ('brand','id','version','status')}


def read_asset(db, brand, key, version=None):
    if version is not None and (type(version) is not int or version < 1):
        raise ValueError('Use a positive asset version.')
    return unpack(db.execute("""SELECT * FROM creative_assets WHERE brand=? AND id=? AND
        (? IS NULL OR version=?) ORDER BY version DESC LIMIT 1""", (slug(brand),slug(key),version,version)).fetchone())


def check(db, asset, *, approving=False):
    if not approving and asset['status'] != 'approved':
        raise ValueError('Asset approval missing or revoked.')
    for ref in asset['files'].values():
        path = Path(ref['path'])
        if path.resolve() != path or not path.is_file() or fingerprint(path)[0] != ref['sha256']:
            raise ValueError('Asset changed or missing; review a new version.')
    profile = asset['profile']
    kind = asset['kind']
    if kind=='music':
        clean(profile['rights'],200)
    if kind == 'voice':
        for field in ('engine','engine_version','model','revision','voice_id','language','style','rights','origin'):
            clean(profile[field], 200)
        if not isinstance(profile.get('pronunciations',{}),dict) or not all(
                isinstance(v,str) for v in profile.get('pronunciations',{}).values()):
            raise ValueError('Use a pronunciation dictionary.')
        if not isinstance(profile.get('parameters'), dict):
            raise ValueError('Record the generation parameters.')
        if profile['origin'] not in ('original','reference'):
            raise ValueError('Specify original or reference voice.')
        if 'reference' in asset['files'] or profile['origin']=='reference':
            if profile['origin']!='reference' or 'reference' not in asset['files'] or not profile.get('reuse_authorization'):
                raise ValueError('Separate authorization for reference voice reuse is required.')
            clean(profile['reuse_authorization'], 200)
        if profile['engine']=='kokoro-onnx' and not {'model','voices'} <= asset['files'].keys():
            raise ValueError('Pin the Kokoro model and voice pack files.')
    if kind in CHARACTERS and 'voice' in profile:
        pinned(db, asset['brand'], profile['voice'], {'voice'})
    if kind == 'animation':
        character = pinned(db, asset['brand'], profile['character'], CHARACTERS)
        if clean(profile['geometry']) != character['profile'].get('geometry'):
            raise ValueError('Animation geometry mismatch.')
        if profile.get('sync','none') not in ('none','amplitude','phonetic','words'):
            raise ValueError('Unknown synchronization method.')
    return asset


def pinned(db, brand, ref, kinds=KINDS):
    if not isinstance(ref, dict) or set(ref) != {'id','version'} or type(ref['version']) is not int:
        raise ValueError('Pin an exact id and version.')
    asset = read_asset(db, brand, ref['id'], ref['version'])
    if asset['kind'] not in kinds:
        raise ValueError('Wrong linked asset kind.')
    return check(db,asset)


def bundle(db, brand, refs):
    if not isinstance(refs,list) or len(refs)>32:
        raise ValueError('Use a bounded list of pinned assets.')
    items = [pinned(db,brand,ref) for ref in refs]
    if len({item['id'] for item in items}) != len(items):
        raise ValueError('Pin only one version per asset.')
    for item in items:
        if item['kind']=='animation' and item['profile']['character'] not in refs:
            raise ValueError('Pin the matching character and version alongside this animation.')
    return items


def present(db, item, piece):
    """Expose just one pending WAV for this decision, never the canonical file."""
    if item['kind']!='voice' or item['status']!='pending' or not learn_enabled(db):
        raise ValueError('Only a pending voice can have a casting view.')
    ref=item['files']['sample']
    source=Path(ref['path'])
    if source.suffix.lower()!='.wav' or fingerprint(source)[0]!=ref['sha256']:
        raise ValueError('Review the exact WAV sample.')
    row=db.execute('SELECT workspace FROM campaigns WHERE brand=? AND name=? ORDER BY rev DESC LIMIT 1',
                   (item['brand'],slug(piece))).fetchone()
    if not row or not row[0]:
        raise ValueError('Choose a managed piece for the sample.')
    spec=json.loads(row[0])
    proposal=locations(spec,item['brand'],piece)['proposal']
    dest=safe(Path(spec['root']),proposal.relative_to(spec['root']).with_name(
        f"{proposal.stem}-voice-{item['id']}-v{item['version']}.wav"))
    show(db,dest,sample_owner(item),source)
    return {'sample':str(dest),'status':'pending'}


def sample_owner(item):
    return f"sample/{item['brand']}/{item['id']}/{item['version']}"


def retain_sample(db,item):
    # A decision must survive archival of the campaign. One content-addressed WAV per brand.
    ref=item['files']['sample']
    if Path(ref['path']).suffix.lower()!='.wav':
        return
    target=safe(home(),Path('samples')/item['brand']/(ref['sha256']+'.wav'))
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with Path(ref['path']).open('rb') as src, target.open('xb') as out:
            shutil.copyfileobj(src,out)
    if fingerprint(target)[0]!=ref['sha256']:
        raise ValueError('Voice sample changed.')
    owner=sample_owner(item)
    for row in db.execute('SELECT path FROM workspace_views WHERE owner=?',(owner,)).fetchall():
        path=Path(row[0])
        if path.resolve()!=path:
            raise ValueError('Sample view location changed.')
        retire_preview(db,path,owner,[target])
    ref['path']=str(target)
    body={k:v for k,v in item.items() if k not in ('status','brand','id','version')}
    db.execute('UPDATE creative_assets SET body=? WHERE brand=? AND id=? AND version=?',
               (json.dumps(body,sort_keys=True),item['brand'],item['id'],item['version']))


def manage(op, brand, key, version=None, record=None, confirmed=False, piece=None):
    brand, key = slug(brand), slug(key)
    with connect(write=True) as db:
        db.execute(SCHEMA)
        db.execute(VIEW_SCHEMA)
        if op == 'draft':
            if not learn_enabled(db):
                raise ValueError('Local learning consent required.')
            data = describe(record)
            last = db.execute('SELECT * FROM creative_assets WHERE brand=? AND id=? ORDER BY version DESC LIMIT 1',
                              (brand,key)).fetchone()
            body = json.dumps(data, sort_keys=True,allow_nan=False)
            if last:
                if last['kind'] != data['kind']:
                    raise ValueError('Use a different stable id for another asset kind.')
                prior=json.loads(last['body'])
                if data['kind']=='voice' and 'sample' in prior['files'] and 'sample' in data['files']:
                    prior['files']['sample']['path']=data['files']['sample']['path']
                if prior==data and last['status'] in ('approved','pending'):
                    return unpack(last)
            version = last['version']+1 if last else 1
            db.execute('INSERT INTO creative_assets VALUES (?,?,?,?,?,?,?)',
                       (brand,key,version,data['kind'],'pending',body,now()))
        item = read_asset(db,brand,key,version)
        if op=='present' and piece and version:
            return present(db,item,piece)
        if op in ('draft','show'):
            return item
        if not confirmed or version is None:
            raise ValueError('Human decision required for this exact asset version.')
        target = {'approve':'approved','reject':'rejected','revoke':'revoked'}[op]
        if item['status'] != ('approved' if op=='revoke' else 'pending'):
            raise ValueError('Review the current asset state.')
        if op=='approve':
            if not learn_enabled(db):
                raise ValueError('Local learning consent required.')
            check(db,item,approving=True)
        if item['kind']=='voice' and 'sample' in item['files'] and op!='revoke' and learn_enabled(db):
            retain_sample(db,item)
        db.execute('UPDATE creative_assets SET status=?,changed=? WHERE brand=? AND id=? AND version=?',
                   (target,now(),brand,key,version))
        return item | {'status':target}


def normalized(value):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',value.casefold())))


def near(a,b):
    if len(a)>len(b):
        a,b=b,a
    if len(a)<4 or len(b)-len(a)>1:
        return False
    if len(a)==len(b):
        return sum(x!=y for x,y in zip(a,b,strict=True))==1
    return any(b[:i]+b[i+1:]==a for i in range(len(b)))


def recall(db, brand, query, *, prompt=False, kind=None):
    """Match only inside an explicit brand; never guess between near neighbours."""
    if not context_enabled(db):
        return {'result':'context-not-shared'}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='creative_assets'").fetchone():
        return {}
    rows = db.execute("""SELECT * FROM creative_assets WHERE brand=? AND status IN ('approved','revoked')
        ORDER BY version DESC""",(slug(brand),))
    choices = {}
    for row in rows:
        if row['id'] not in choices:
            choices[row['id']] = unpack(row)
    q = normalized(query)
    matches = {1:[],2:[],3:[]}
    for item in choices.values():
        if item['status']!='approved' or (kind and item['kind']!=kind) or (prompt and item['kind'] not in CHARACTERS):
            continue
        names = {normalized(n) for n in (item['id'],item['name'],*item['aliases'])} - {''}
        if any(f' {n} ' in f' {q} ' for n in names):
            matches[3].append(item)
        elif any(near(n,w) for n in names for w in q.split()):
            matches[2].append(item)
        elif (prompt or kind in CHARACTERS) and re.search(r'\b(?:mi personaje|mi mascota|my character|my mascot)\b',q):
            matches[1].append(item)
    hits = matches[3] or matches[2] or matches[1]
    if not hits:
        return {}
    if len(hits)!=1:
        return {'result':'ambiguous','ids':[h['id'] for h in hits[:6]]}
    item = hits[0]
    try:
        if not prompt:
            check(db,item)
        elif item['profile'].get('voice'):
            ref=item['profile']['voice']
            if read_asset(db,brand,ref['id'],ref['version'])['status']!='approved':
                raise ValueError('Linked voice revoked.')
    except (ValueError,OSError):
        return {'result':'recheck-required','id':item['id']}
    result = {k:item[k] for k in ('id','version','name','kind')}
    if item['kind'] in CHARACTERS:
        result['voice'] = item['profile'].get('voice')
        result['animations'] = [a['id'] for a in choices.values() if a['kind']=='animation' and a['status']=='approved'
                                and a['profile']['character']=={'id':item['id'],'version':item['version']}][:8]
    return result | {'result':'candidate' if prompt or not matches[3] else 'verified-files'}
