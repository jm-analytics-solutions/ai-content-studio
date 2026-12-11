"""Versioned creative gates. Only approved input snapshots can reach the renderer."""
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from studio_memory import ROOT, clean, connect, home, now, slug

SCHEMA = '''CREATE TABLE IF NOT EXISTS campaigns(
 brand TEXT, name TEXT, rev INTEGER, script TEXT, composition TEXT, digest TEXT,
 brief_approved TEXT, preview_path TEXT, preview_hash TEXT, final_approved TEXT, final_path TEXT,
 PRIMARY KEY(brand,name,rev));'''


def hash_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def project_digest(path):
    if not (path/'index.html').is_file():
        raise ValueError('The composition needs index.html.')
    ignored = {'.git','.hyperframes','node_modules','__pycache__'}
    h=hashlib.sha256()
    count=0
    for p in sorted(path.rglob('*')):
        rel=p.relative_to(path)
        if ignored.intersection(rel.parts):
            continue
        if p.is_symlink():
            raise ValueError('Symlinks are not allowed in an approved composition.')
        if p.is_file():
            count+=1
            if count>3000:
                raise ValueError('Select a dedicated small project folder.')
            h.update(json.dumps([rel.as_posix(),hash_file(p)]).encode())
    return h.hexdigest()


def _get(db, brand, name, rev=None):
    row=db.execute('SELECT * FROM campaigns WHERE brand=? AND name=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1',
                   (slug(brand),slug(name),rev,rev)).fetchone()
    if not row:
        raise ValueError('Campaign version not found.')
    return dict(row)


def review(op, brand, name, rev):
    if op not in ('approve-script','approve-preview') or not isinstance(rev,int) or rev<1:
        raise ValueError('Choose an explicit review stage and revision.')
    with connect(write=True) as db:
        db.execute(SCHEMA)
        item = _get(db, brand, name, rev)
        if _get(db,brand,name)['rev'] != rev:
            raise ValueError('Review the current revision.')
        if op == 'approve-preview' and (not item['brief_approved'] or not item['preview_hash']):
            raise ValueError('Generate and watch a matching preview first.')
        return {'token': confirmation_token(op,item), 'script': item['script'], 'preview': item['preview_path'],
                'already_approved': bool(item['brief_approved'] if op=='approve-script' else item['final_approved'])}


def confirmation_token(op,item):
    return hashlib.sha256(json.dumps([op,item['brand'],item['name'],item['rev'],item['script'],item['digest'],item['preview_hash']]).encode()).hexdigest()


def action(op, brand, name, rev=None, script=None, project=None, confirmed=False, output=None, expected=None):
    brand,name=slug(brand),slug(name)
    if op=='draft':
        clean(script,12000)  # validate content without flattening the script's layout
        script=script.replace('\r\n','\n').strip()
        if project is None:
            raise ValueError('Provide a project path.')
        project=Path(project).resolve(strict=True)
        if project==ROOT or project==home() or project in ROOT.parents or project in home().parents:
            raise ValueError('Choose a dedicated composition folder.')
        digest=project_digest(project)
        with connect(write=True) as db:
            db.execute(SCHEMA)
            latest=db.execute('SELECT rev,script,digest,composition FROM campaigns WHERE brand=? AND name=? ORDER BY rev DESC LIMIT 1',(brand,name)).fetchone()
            if latest and (latest['script'],latest['digest'],latest['composition'])==(script,digest,str(project)):
                return _get(db,brand,name,latest['rev'])
            rev=(latest['rev'] if latest else 0)+1
            db.execute('INSERT INTO campaigns (brand,name,rev,script,composition,digest) VALUES (?,?,?,?,?,?)',(brand,name,rev,script,str(project),digest))
            return _get(db,brand,name,rev)
    with connect(write=True) as db:
        db.execute(SCHEMA)
        item=_get(db,brand,name,rev)
        if op=='status':
            return item
        if rev is None or _get(db,brand,name)['rev'] != rev:
            raise ValueError('Use the exact current revision. Older versions are read-only.')
        if expected is not None and confirmation_token(op,item) != expected:
            raise ValueError('The revision or preview changed during confirmation.')
        if op=='approve-script':
            if item['brief_approved']:
                return item
            if not confirmed:
                raise ValueError('Human confirmation required for this exact revision.')
            if project_digest(Path(item['composition'])) != item['digest']:
                raise ValueError('Review the changed composition as a new draft.')
            db.execute('UPDATE campaigns SET brief_approved=? WHERE brand=? AND name=? AND rev=?',(now(),brand,name,rev))
            return _get(db,brand,name,rev)
        if not item['brief_approved']:
            raise ValueError('Production blocked: approve the script revision first.')
        composition=Path(item['composition'])
        if project_digest(composition)!=item['digest']:
            raise ValueError('Approved composition changed. Record a new draft and review it.')
        if op in ('approve-preview','final'):
            preview=Path(item['preview_path']) if item['preview_path'] else None
            if preview is None or not preview.is_file() or hash_file(preview)!=item['preview_hash']:
                raise ValueError('The approved revision needs a valid matching preview.')
        if op=='approve-preview':
            if item['final_approved']:
                return item
            if not confirmed:
                raise ValueError('Human preview review required for this exact revision.')
            db.execute('UPDATE campaigns SET final_approved=? WHERE brand=? AND name=? AND rev=?',(now(),brand,name,rev))
            return _get(db,brand,name,rev)
        if op=='final' and not item['final_approved']:
            raise ValueError('Final render blocked: the preview has not been approved.')
        if op not in ('preview','final'):
            raise ValueError('Unknown campaign action.')
        cap=db.execute("SELECT value FROM settings WHERE key='render-seconds'").fetchone()
        timeout=int(cap['value']) if cap else 1200
    if not output:
        raise ValueError('An explicit MP4 output is required.')
    target=Path(output).resolve()
    if target.suffix.lower()!='.mp4' or target.exists() or composition in target.parents:
        raise ValueError('Choose a new MP4 outside the composition folder.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='acs-campaign-',dir=target.parent) as tmp:
        path=Path(tmp)/'render.mp4'
        started=time.perf_counter()
        subprocess.run([sys.executable,str(ROOT/'tools/av.py'),'render',str(composition),'--output',str(path),
                        '--workers','1','--resolution','native','--timeout',str(timeout),*(['--quality','draft','--fps','24'] if op=='preview' else [])],
                       check=True,timeout=timeout+20,stdout=subprocess.DEVNULL)
        seconds=round(time.perf_counter()-started,3)
        with connect(write=True) as db:
            current=_get(db,brand,name)
            if current!=item or project_digest(composition)!=item['digest'] or target.exists():
                raise ValueError('Revision or composition changed during rendering; output discarded.')
            if op=='preview':
                db.execute('UPDATE campaigns SET preview_path=?,preview_hash=?,final_approved=NULL WHERE brand=? AND name=? AND rev=?',
                           (str(target),hash_file(path),brand,name,rev))
            else:
                preview=Path(item['preview_path'])
                if hash_file(preview)!=item['preview_hash']:
                    raise ValueError('Preview changed during rendering.')
                db.execute('UPDATE campaigns SET final_path=? WHERE brand=? AND name=? AND rev=?',(str(target),brand,name,rev))
            path.replace(target)
            result=_get(db,brand,name,rev)|{'render_seconds':seconds}
        from studio_adapt import creative_packet
        from studio_research import note_outcome
        try:
            note_outcome('hyperframes',seconds,True)
            if op=='final':
                result['creative_review_available']=bool(creative_packet(brand)['ready'])
        except (sqlite3.Error,OSError,ValueError):
            pass  # The validated delivery does not depend on diagnostic counters.
        return result
