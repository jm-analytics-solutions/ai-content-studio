"""Versioned creative gates. Only approved input snapshots can reach the renderer."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

import studio_assets
import studio_workspace as workspace
from acs import config_for
from acs_media import runtime_path
from studio_memory import ROOT, clean, connect, home, now, slug

SCHEMA = '''CREATE TABLE IF NOT EXISTS campaigns(
 brand TEXT, name TEXT, rev INTEGER, script TEXT, composition TEXT, digest TEXT,
 brief_approved TEXT, preview_path TEXT, preview_hash TEXT, final_approved TEXT, final_path TEXT,
 PRIMARY KEY(brand,name,rev));'''


hash_file = workspace.digest


def schema(db):
    db.execute(SCHEMA)
    columns={row['name'] for row in db.execute('PRAGMA table_info(campaigns)')}
    if 'workspace' not in columns:
        db.execute('ALTER TABLE campaigns ADD COLUMN workspace TEXT')
    if 'assets' not in columns:
        db.execute('ALTER TABLE campaigns ADD COLUMN assets TEXT')
    if 'originals' not in columns:
        db.execute('ALTER TABLE campaigns ADD COLUMN originals TEXT')
    db.execute(workspace.VIEW_SCHEMA)
    db.execute('CREATE TABLE IF NOT EXISTS view_identities(path TEXT PRIMARY KEY,identity TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS view_repairs(seq INTEGER PRIMARY KEY,owner TEXT,old_path TEXT,new_path TEXT,digest TEXT)')
    db.execute(studio_assets.SCHEMA)


def validate_inputs(db,item):
    studio_assets.bundle(db,item['brand'],json.loads(item['assets'] or '[]'))
    if item['workspace'] and item['originals'] is not None:
        refs=workspace.references(json.loads(item['workspace']),Path(item['composition']))
        if refs!=json.loads(item['originals']):
            raise ValueError('Original references changed. Review before continuing.')


def visible(db, item):
    result = {k:v for k,v in item.items() if k not in ('workspace','originals')}
    result['assets']=json.loads(item['assets'] or '[]')
    if item['workspace']:
        owner = f"{item['brand']}/{item['name']}"
        loc = workspace.locations(json.loads(item['workspace']), item['brand'], item['name'], item['rev'])
        result.update(editable_project=item['composition'], revision_folder=str(loc['history']), current_files={})
        if _get(db,item['brand'],item['name'])['rev'] == item['rev']:
            for key in ('proposal','preview','final'):
                try:
                    if loc[key].is_file() and workspace.prior(db,loc[key],owner):
                        result['current_files'][key] = str(loc[key])
                except ValueError:
                    result.setdefault('workspace_conflicts',[]).append(str(loc[key]))
            if 'final' in result['current_files']:
                result['displayed_final_revision'] = db.execute(
                    'SELECT MAX(rev) FROM campaigns WHERE brand=? AND name=? AND final_path IS NOT NULL AND final_approved IS NOT NULL',
                    (item['brand'],item['name'])).fetchone()[0]
    return result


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
        if p.is_symlink() or p.is_junction():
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
        schema(db)
        item = _get(db, brand, name, rev)
        if _get(db,brand,name)['rev'] != rev:
            raise ValueError('Review the current revision.')
        if op == 'approve-preview' and (not item['brief_approved'] or not item['preview_hash']):
            raise ValueError('Generate and watch a matching preview first.')
        composition = Path(item['composition'])
        if project_digest(composition) != item['digest']:
            raise ValueError('The composition changed. Record a new draft before review.')
        validate_inputs(db,item)
        board = composition / 'storyboard.jpg'
        return {'token': confirmation_token(op,item), 'script': item['script'], 'preview': item['preview_path'],
                'storyboard': str(board) if board.is_file() else None,
                'already_approved': bool(item['brief_approved'] if op=='approve-script' else item['final_approved'])}


def confirmation_token(op,item):
    return hashlib.sha256(json.dumps([op,item['brand'],item['name'],item['rev'],item['script'],item['digest'],item['preview_hash'],item['assets'],item['originals']]).encode()).hexdigest()


def action(op, brand, name, rev=None, script=None, project=None, confirmed=False, output=None, expected=None, layout=None, assets=None):
    brand,name=slug(brand),slug(name)
    if op!='draft' and assets is not None:
        raise ValueError('Only a new draft can change asset pins.')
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
            schema(db)
            try:
                latest = _get(db,brand,name)
            except ValueError:
                latest = None
            old_layout = latest['workspace'] if latest else None
            bound = json.dumps(layout, sort_keys=True) if layout else old_layout
            if old_layout and old_layout != bound:
                raise ValueError('This piece is bound to an existing workspace. Keep its layout or create a separate piece.')
            pins = (latest['assets'] or '[]') if latest else '[]'
            if assets is not None:
                pins = json.dumps(assets,sort_keys=True)
            studio_assets.bundle(db,brand,json.loads(pins))
            originals=json.dumps(workspace.references(json.loads(bound),project),sort_keys=True) if bound else None
            unchanged = latest and pins==(latest['assets'] or '[]') and originals==latest['originals'] and (latest['script'],latest['digest'],latest['composition'],old_layout)==(script,digest,str(project),bound)
            rev = (latest['rev'] if latest else 0) + (0 if unchanged else 1)
            if bound:
                spec=json.loads(bound)
                loc=workspace.locations(spec,brand,name,rev)
                if any(project == loc[key] or project in loc[key].parents for key in ('proposal','preview','final','history')):
                    raise ValueError('Keep workspace outputs outside the editable composition folder.')
                previews=[Path(r['preview_path']) for r in db.execute(
                    'SELECT preview_path FROM campaigns WHERE brand=? AND name=? AND preview_path IS NOT NULL ORDER BY rev DESC', (brand,name))]
                owner=f'{brand}/{name}'
                workspace.prior(db,loc['proposal'],owner)
                if old_layout:
                    workspace.guard(db,latest,repair=True)
                if not unchanged:
                    workspace.retire_preview(db,loc['preview'],owner,previews,check_only=True)
                workspace.prepare_internal(Path(spec['root']))
                workspace.show(db,loc['proposal'],owner,(script+'\n').encode('utf-8'))
                if not unchanged:
                    workspace.retire_preview(db,loc['preview'],owner,previews)
            if not unchanged:
                db.execute('INSERT INTO campaigns (brand,name,rev,script,composition,digest,workspace,assets,originals) VALUES (?,?,?,?,?,?,?,?,?)',
                           (brand,name,rev,script,str(project),digest,bound,pins,originals))
            return visible(db,_get(db,brand,name,rev))
    if layout:
        raise ValueError('Choose the workspace when drafting the piece, not when approving or rendering.')
    with connect(write=True) as db:
        schema(db)
        item=_get(db,brand,name,rev)
        if op=='status':
            return visible(db,item)
        if rev is None or _get(db,brand,name)['rev'] != rev:
            raise ValueError('Use the exact current revision. Older versions are read-only.')
        if op in ('repair','guard'):
            if not item['workspace']:
                raise ValueError('No managed workspace for this revision.')
            if project_digest(Path(item['composition']))!=item['digest']:
                raise ValueError('Editable composition changed.')
        validate_inputs(db,item)
        if item['workspace']:
            missing=workspace.guard(db,item,repair=op!='guard')
            if op in ('repair','guard'):
                return visible(db,item) | {'missing_views':missing}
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
        view = None
        if item['workspace']:
            if output:
                raise ValueError('This piece has managed outputs; do not supply a separate output path.')
            if item[op+'_path']:
                return visible(db,item) | {'reused':True,'perceptual_review':'pending'}
            spec = json.loads(item['workspace'])
            loc = workspace.locations(spec,brand,name,rev)
            view = loc[op]
            workspace.prior(db,view,f'{brand}/{name}')
            workspace.prepare_internal(Path(spec['root']))
            output = workspace.safe(Path(spec['root']), loc['history'].relative_to(spec['root'])/f'{op}.mp4')
    if not output:
        raise ValueError('An explicit MP4 output is required.')
    target=Path(output).resolve()
    if target.suffix.lower()!='.mp4' or target.exists() or composition in target.parents:
        raise ValueError('Choose a new MP4 outside the composition folder.')
    target.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(target.parent).free < 64*1024**2:
        raise ValueError('Insufficient render staging space.')
    with tempfile.TemporaryDirectory(prefix='acs-campaign-',dir=target.parent) as tmp:
        path=Path(tmp)/'render.mp4'
        started=time.perf_counter()
        python = runtime_path(ROOT, config_for(ROOT).get('paths', {}), 'python')
        if not python:
            raise ValueError('The configured Python runtime could not be found.')
        proc = subprocess.run([python,str(ROOT/'tools/av.py'),'render',str(composition),'--output',str(path),
                               '--workers','1','--resolution','native','--timeout',str(timeout),
                               *(['--quality','draft','--fps','24'] if op=='preview' else [])],
                              env=os.environ | {'AI_CONTENT_STUDIO_ROOT':str(ROOT)}, check=True, timeout=2*timeout+20,
                              stdout=subprocess.PIPE, encoding='utf-8')
        validation = json.loads(proc.stdout).get('validation') or {}
        if not validation.get('checks', {}).get('decoded_by_ffmpeg'):
            raise ValueError('The renderer did not return a successful technical review; output discarded.')
        seconds=round(time.perf_counter()-started,3)
        with connect(write=True) as db:
            current=_get(db,brand,name)
            validate_inputs(db,item)
            if current!=item or project_digest(composition)!=item['digest'] or target.exists():
                raise ValueError('Revision or composition changed during rendering; output discarded.')
            if view:
                workspace.guard(db,item,repair=True)
            if op=='preview':
                db.execute('UPDATE campaigns SET preview_path=?,preview_hash=?,final_approved=NULL WHERE brand=? AND name=? AND rev=?',
                           (str(target),hash_file(path),brand,name,rev))
            else:
                preview=Path(item['preview_path'])
                if hash_file(preview)!=item['preview_hash']:
                    raise ValueError('Preview changed during rendering.')
                db.execute('UPDATE campaigns SET final_path=? WHERE brand=? AND name=? AND rev=?',(str(target),brand,name,rev))
            if view:
                spec = json.loads(item['workspace'])
                fresh = workspace.locations(spec,brand,name,rev)
                archived = workspace.safe(Path(spec['root']),fresh['history'].relative_to(spec['root'])/f'{op}.mp4')
                if fresh[op] != view or archived != target:
                    raise ValueError('Workspace paths changed during rendering; output discarded.')
            # Publish the canonical artifact without an overwrite race.
            try:
                os.link(path,target)
            except FileExistsError:
                raise
            except OSError:
                with path.open('rb') as src, target.open('xb') as dest:
                    shutil.copyfileobj(src,dest)
            if view:
                workspace.show(db,view,f'{brand}/{name}',target)
            result=visible(db,_get(db,brand,name,rev))|{'render_seconds':seconds,'technical_review':validation}
        from studio_adapt import creative_packet
        from studio_research import note_outcome
        try:
            note_outcome('hyperframes',seconds,True)
            if op=='final':
                result['creative_review_available']=bool(creative_packet(brand)['ready'])
        except (sqlite3.Error,OSError,ValueError):
            pass  # The validated delivery does not depend on diagnostic counters.
        return result
