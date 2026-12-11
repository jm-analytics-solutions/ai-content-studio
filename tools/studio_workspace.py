"""Private revision artifacts and current workspace views; originals are read-only."""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from studio_memory import ROOT, home, slug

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
    if relative.is_absolute() or relative.anchor or not relative.parts or '..' in relative.parts:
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
VIEW_SCHEMA = '''CREATE TABLE IF NOT EXISTS workspace_views(path TEXT PRIMARY KEY, digest TEXT NOT NULL, owner TEXT NOT NULL)'''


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
