"""Private revision artifacts and current workspace views; originals are read-only."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from studio_memory import ROOT, connect, home, slug

ROLES = ('originals', 'proposals', 'review', 'finals')
DEFAULTS = {
    'es': ('01_Originales','02_Propuestas','03_Revision','04_Finales'),
    'en': ('01_Originals','02_Proposals','03_Review','04_Deliverables'),
}
ALIASES = (
    ('originales', 'originals', 'source media', 'footage', 'medios', 'source', 'media'),
    ('propuestas', 'proposals', 'scripts', 'guiones', '02_guion-y-edicion'),
    ('revision', 'revisión', 'review', 'previews', '03_para-revisar'),
    ('finales', 'finals', 'deliverables', 'entregables', '04_listo-para-publicar'),
)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def safe(root, relative):
    """Never traverse aliases out of a workspace or silently write through a link."""
    relative = Path(relative)
    if relative.is_absolute() or relative.anchor or not relative.parts or '..' in relative.parts or any(
            ':' in part or part.rstrip('. ')!=part for part in relative.parts):
        raise ValueError('Workspace locations must be relative to the project folder.')
    p = root
    for part in relative.parts:
        p = p / part
        if p.is_symlink() or p.is_junction():
            raise ValueError('A managed project path cannot pass through a symbolic link or junction.')
    if root not in p.resolve().parents:
        raise ValueError('Managed output must stay inside the project folder.')
    return p


def plan(folder, language='es', layout=None):
    given = Path(folder).expanduser().absolute()
    if given.is_symlink() or given.is_junction():
        raise ValueError('Choose the real workspace folder, not a link.')
    root = given.resolve()
    for private in (ROOT, home()):
        if root == private or private in root.parents or root in private.parents:
            raise ValueError('Use a project folder separate from the plugin and its private database.')
    if root.exists() and not root.is_dir():
        raise ValueError('The workspace must be a folder.')
    if language not in DEFAULTS:
        raise ValueError('Workspace language must be es or en.')
    if layout is not None and (not isinstance(layout, dict) or not layout.keys() <= set(ROLES)):
        raise ValueError('Layout must map known roles to relative folder names.')
    children = {p.name.casefold(): p.name for p in root.iterdir() if p.is_dir()} if root.exists() else {}
    result = {}
    for i, role in enumerate(ROLES):
        if role in (layout or {}):
            value = layout[role]
            if not isinstance(value, str):
                raise ValueError('Layout folder names must be strings.')
        else:
            options = (DEFAULTS['es'][i], DEFAULTS['en'][i], *ALIASES[i])
            existing = [children[n] for n in dict.fromkeys(x.casefold() for x in options) if n in children]
            if len(existing) > 1:
                raise ValueError(f'More than one existing folder fits {role}; select one in the layout.')
            value = existing[0] if existing else DEFAULTS[language][i]
        dest = safe(root, value)
        if dest.exists() and not dest.is_dir():
            raise ValueError(f'The workspace location for {role} is not a folder.')
        result[role] = dest.relative_to(root).as_posix()
    all_roles = [Path(p) for p in (*result.values(), '.studio')]
    for i, p in enumerate(all_roles):
        if any(p == q or p in q.parents or q in p.parents for q in all_roles[i+1:]):
            raise ValueError('Workspace roles must use separate, non-nested folders.')
    return {'root':str(root), 'language':language, 'folders':result, 'internal':'.studio'}


def locations(data, brand, piece, rev=None):
    root = Path(data['root'])
    if root.is_symlink() or root.is_junction() or root != root.resolve():
        raise ValueError('The workspace moved or now resolves through a different folder.')
    folder = Path(f'brand-{slug(brand)}')
    name = f'item-{slug(piece)}'
    result = {key:safe(root, Path(data['folders'][role])/folder/(name+ext))
              for key,role,ext in [('proposal','proposals','.md'),('preview','review','.mp4'),('final','finals','.mp4')]}
    result['editable'] = safe(root,Path('.studio/editable')/folder/name)
    if rev is not None:
        result['history'] = safe(root,Path('.studio/history')/folder/name/f'r{rev:04d}')
    return result


def prepare_internal(root):
    internal = safe(root, '.studio')
    if not internal.exists():
        internal.mkdir(parents=True, exist_ok=True)
        if os.name == 'nt':
            kernel = ctypes.windll.kernel32
            attributes = kernel.GetFileAttributesW(str(internal))
            if attributes != -1:
                kernel.SetFileAttributesW(str(internal), attributes | 2)


# SQLite holds ownership claims. Never delete or replace a file merely because its name matches.
ROOT_SCHEMA = 'CREATE TABLE IF NOT EXISTS workspace_roots(root TEXT PRIMARY KEY)'
VIEW_SCHEMA = '''CREATE TABLE IF NOT EXISTS workspace_views(path TEXT PRIMARY KEY, digest TEXT NOT NULL, owner TEXT NOT NULL)'''


class References(HTMLParser):
    def __init__(self, base, project, originals, found):
        super().__init__()
        self.base, self.project, self.originals, self.found = base, project, originals, found

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ('src','data-composition-src','poster') or not value:
                continue
            url = urlsplit(value)
            if url.scheme == 'data':
                continue
            if url.scheme or url.netloc:
                raise ValueError('Review and localize external media before managed production.')
            path = unquote(url.path)
            dest = (self.project / path.lstrip('/') if path.startswith('/') else self.base / path).resolve()
            if not dest.is_file():
                raise ValueError(f'Missing editable reference: {path}')
            if self.project not in dest.parents:
                if self.originals not in dest.parents:
                    raise ValueError('External media must be inside the mapped originals folder.')
                if str(dest) not in self.found:
                    self.found[str(dest)] = digest(dest)


def references(spec, project):
    found = {}
    originals = safe(Path(spec['root']),spec['folders']['originals'])
    for page in project.rglob('*.html'):
        if not {'.git','.hyperframes','node_modules','__pycache__'}.intersection(page.relative_to(project).parts):
            References(page.parent,project,originals,found).feed(page.read_text(encoding='utf-8'))
    return found


def prepare_editable(folder,brand,piece,revision,language='es',layout=None):
    spec=plan(folder,language,layout)
    path=locations(spec,brand,piece)['editable']
    root=Path(spec['root'])
    if revision is not None:
        if revision<1:
            raise ValueError('Choose a positive revision.')
        path=safe(root,path.relative_to(root)/f'r{revision:04d}')
    with connect(write=True) as db:
        db.execute(ROOT_SCHEMA)
        db.execute('INSERT OR IGNORE INTO workspace_roots VALUES (?)',(str(root),))
        prepare_internal(root)
        path.mkdir(parents=True,exist_ok=True)
    return spec | {'editable_project':str(path)}


def route_output(args):
    """The AV CLI can generate working files, never publish directly into a bound workspace."""
    field = next((k for k in ('output','output_dir') if getattr(args,k,None)),None)
    if args.command=='caption-scene':
        field='project'
    if not field or not (home()/'studio.sqlite3').is_file():
        return
    path = Path(getattr(args,field)).expanduser().absolute()
    with connect() as db:
        roots=set()
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_roots'").fetchone():
            roots.update(Path(row[0]) for row in db.execute('SELECT root FROM workspace_roots'))
        if 'workspace' in {r['name'] for r in db.execute('PRAGMA table_info(campaigns)')}:
            roots.update(Path(json.loads(r[0])['root']) for r in db.execute(
                'SELECT DISTINCT workspace FROM campaigns WHERE workspace IS NOT NULL'))
    for root in sorted(roots,key=lambda r:len(r.parts),reverse=True):
        if not (path.is_relative_to(root) or path.resolve().is_relative_to(root)):
            continue
        relative = path.relative_to(root)
        safe(root,relative)
        if getattr(args,'force',False):
            raise ValueError('Use a new work file, not --force, in managed projects.')
        if relative.parts[0] == '.studio':
            if len(relative.parts)<3 or relative.parts[1] not in ('work','editable','history'):
                raise ValueError('Use a dedicated internal working directory.')
            if relative.parts[1]=='history' and not (args.command=='render' and path.parent.name.startswith('acs-campaign-')):
                raise ValueError('Managed history is reserved for campaign renders.')
            return
        if field=='project':
            raise ValueError('Create caption scenes in the private editable folder.')
        if args.command=='render':
            raise ValueError('Publish managed renders through studio campaign.')
        prepare_internal(root)
        dest = safe(root,Path('.studio/work')/slug(args.command)/path.name)
        setattr(args,field,str(dest) if isinstance(getattr(args,field),str) else dest)
        return


def misplaced_view(db,root,target,row):
    """Only recognize a renamed managed view by file identity AND digest, never by name."""
    previous=db.execute('SELECT identity FROM view_identities WHERE path=?',(str(target),)).fetchone()
    if not previous or not row:
        return None
    # Deliberately don't walk originals, unknown subtrees or other brands.
    for folder in (root,target.parent.parent,target.parent):
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            if path.is_symlink() or path.is_junction() or not path.is_file():
                continue
            stat=path.stat()
            if stat.st_ino and stat.st_nlink==1 and previous[0]==f'{stat.st_dev}:{stat.st_ino}:{stat.st_mtime_ns}' and digest(path)==row['digest']:
                return path
    return None


def track_view(db,target):
    stat=target.stat()
    db.execute('INSERT OR REPLACE INTO view_identities VALUES (?,?)',
               (str(target),f'{stat.st_dev}:{stat.st_ino}:{stat.st_mtime_ns}'))


def guard(db,item,*,repair=False):
    """Restore only missing, previously published views from verified private evidence."""
    spec = json.loads(item['workspace'])
    brand, piece = item['brand'],item['name']
    loc = locations(spec,brand,piece,item['rev'])
    owner = f'{brand}/{piece}'
    final = db.execute('SELECT final_path FROM campaigns WHERE brand=? AND name=? AND workspace IS NOT NULL AND final_path IS NOT NULL ORDER BY rev DESC LIMIT 1',
                       (brand,piece)).fetchone()
    sources = {'proposal':(item['script']+'\n').encode(), 'preview':item['preview_path'], 'final':final[0] if final else None}
    missing = []
    for key,source in sources.items():
        target = loc[key]
        row = prior(db,target,owner)
        if not source:
            continue
        if isinstance(source,str):
            source = Path(source)
            if source.resolve()!=source or not source.is_file() or not row or digest(source)!=row['digest']:
                raise ValueError(f'Cannot verify archived {key}; preserve existing files.')
        if not target.exists():
            if not repair:
                missing.append(key)
            else:
                misplaced=misplaced_view(db,Path(spec['root']),target,row)
                if misplaced and key in ('preview','proposal'):
                    target.parent.mkdir(parents=True,exist_ok=True)
                    # Preserve a recoverable record. Never unlink an unproven or multiply linked file.
                    try:
                        os.link(misplaced,target)
                    except FileExistsError:
                        raise
                    except OSError:
                        # Keep the moved copy where a no-clobber move is unsupported.
                        show(db,target,owner,source)
                        continue
                    if not misplaced.samefile(target) or digest(target)!=row['digest']:
                        raise ValueError('File changed during repair; check both paths.')
                    misplaced.unlink()
                    db.execute('INSERT INTO view_repairs(owner,old_path,new_path,digest) VALUES (?,?,?,?)',
                               (owner,str(misplaced),str(target),row['digest']))
                    track_view(db,target)
                else:
                    show(db,target,owner,source)
    return missing


def prior(db, target, owner):
    row = db.execute('SELECT digest,owner FROM workspace_views WHERE path=?',(str(target),)).fetchone()
    if row and row['owner'] != owner:
        raise ValueError(f'A different piece owns this workspace path: {target}')
    if target.is_symlink() or target.is_junction() or (target.exists() and (
            not target.is_file() or not row or digest(target) != row['digest'])):
        raise ValueError(f'The workspace file was added or changed by the user; nothing overwritten: {target}')
    return row


def show(db, target, owner, data):
    row = prior(db, target, owner)
    checksum = digest(data) if isinstance(data, Path) else hashlib.sha256(data).hexdigest()
    if target.is_file() and row and row['digest'] == checksum:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.acs-view-', dir=target.parent) as tmp:
        stage = Path(tmp)/'view'
        if isinstance(data, Path):
            shutil.copyfile(data, stage)
        else:
            stage.write_bytes(data)
        if digest(stage) != checksum:
            raise ValueError('The source changed while preparing the visible copy.')
        replacing = target.exists()
        prior(db, target, owner)
        if replacing:
            stage.replace(target)
        else:
            # No-clobber publication, including when another file appears during a render.
            try:
                os.link(stage, target)
            except FileExistsError:
                raise
            except OSError:
                # Some filesystems disallow hard links. Only clean up a file we created ourselves.
                with stage.open('rb') as source, target.open('xb') as dest:
                    try:
                        shutil.copyfileobj(source,dest)
                        dest.flush()
                    except OSError:
                        dest.close()
                        target.unlink()
                        raise
    db.execute('INSERT OR REPLACE INTO workspace_views VALUES (?,?,?)',(str(target),checksum,owner))
    db.execute('CREATE TABLE IF NOT EXISTS view_identities(path TEXT PRIMARY KEY,identity TEXT)')
    track_view(db,target)


def retire_preview(db, target, owner, known_revisions, *, check_only=False):
    row = prior(db, target, owner)
    if target.exists():
        # Only retire a visible preview after verifying a private recoverable copy.
        if not any(path.is_file() and path.resolve() == path and digest(path) == row['digest'] for path in known_revisions):
            raise ValueError('The prior preview does not have a recoverable private copy; it was kept.')
        if not check_only:
            target.unlink()
    if not check_only:
        db.execute('DELETE FROM workspace_views WHERE path=?',(str(target),))
        db.execute('DELETE FROM view_identities WHERE path=?',(str(target),))
