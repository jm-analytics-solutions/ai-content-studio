import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import studio_campaign as campaign
import studio_workspace as workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='ACS workspace ')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, {'ACS_DATA_HOME':str(self.base/'state')}))
        self.folder = self.base/'delivery'
        self.project = self.base/'editable'
        self.project.mkdir()
        (self.project/'index.html').write_text('<video src="assets/clip.mp4"></video>',encoding='utf-8')
        (self.project/'assets').mkdir()
        (self.project/'assets/clip.mp4').write_bytes(b'synthetic media fixture')

    def test_planning_is_non_destructive_and_reuses_existing_layout(self):
        planned = workspace.plan(self.folder,'en')
        self.assertEqual(planned['folders']['proposals'],'02_Proposals')
        self.assertFalse(self.folder.exists())
        custom = self.folder/'Work Media'
        custom.mkdir(parents=True)
        (self.folder/'Previews').mkdir()
        existing = custom/'image.jpg'; existing.write_bytes(b'original fixture')
        report = workspace.plan(self.folder,'es',{'originals':'Work Media'})
        self.assertEqual(report['folders']['review'],'Previews')
        self.assertEqual(workspace.locations(report,'demo','short')['editable'].relative_to(self.folder).as_posix(),
                         '.studio/editable/brand-demo/item-short')
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),['Previews','Work Media'])
        with self.assertRaises(ValueError):
            workspace.plan(self.folder, layout={'proposals':'Work Media/nested','originals':'Work Media'})
        with self.assertRaises(ValueError):
            workspace.plan(self.folder, layout={'finals':'../elsewhere'})
        self.assertEqual(existing.read_bytes(),b'original fixture')

    def test_managed_revisions_approvals_originals_and_retention(self):
        self.folder.mkdir()
        source = self.folder/'Photos'
        source.mkdir()
        for name in ('photo.jpg','clip.mp4'):
            (source/name).write_bytes(name.encode())
        report = workspace.plan(self.folder,'es',{'originals':'Photos'})
        def action(op,rev=None,**kwargs):
            return campaign.action(op,'studio','short',rev,**kwargs)
        def fake_renderer(args,**kw):
            Path(args[args.index('--output')+1]).write_bytes(f'render {fake_renderer.number}'.encode())
            fake_renderer.number += 1
            return subprocess.CompletedProcess(args,0,stdout=json.dumps({'validation':{'checks':{'decoded_by_ffmpeg':True}}}))
        fake_renderer.number = 1
        before = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()}
        with patch.object(campaign.subprocess,'run',side_effect=fake_renderer):
            draft = action('draft',script='First idea',project=self.project,layout=report)
            proposal = Path(draft['current_files']['proposal'])
            self.assertEqual(proposal.read_text().strip(),'First idea')
            self.assertFalse((self.folder/'04_Finales').exists())
            with self.assertRaisesRegex(ValueError,'approve'):
                action('preview',1)
            action('approve-script',1,confirmed=True)
            r1 = action('preview',1)
            old = Path(r1['preview_path'])
            preview = Path(r1['current_files']['preview'])
            self.assertNotEqual(old,preview)
            self.assertEqual(preview.read_bytes(),old.read_bytes())
            with self.assertRaisesRegex(ValueError,'approved'):
                action('final',1)
            action('approve-preview',1,confirmed=True)
            f1 = action('final',1)
            final = Path(f1['current_files']['final'])
            approved = final.read_bytes()
            r2draft = action('draft',script='Second idea',project=self.project)
            self.assertEqual(proposal.read_text().strip(),'Second idea')
            self.assertFalse(preview.exists())
            self.assertEqual(final.read_bytes(), approved)
            self.assertEqual(r2draft['displayed_final_revision'],1)
            self.assertEqual(Path(action('status',1)['preview_path']),old)
            self.assertEqual(old.read_bytes(),b'render 1')
            action('approve-script',2,confirmed=True)
            preview2 = Path(action('preview',2)['current_files']['preview'])
            self.assertEqual(preview,preview2)
            action('approve-preview',2,confirmed=True)
            self.assertEqual(Path(action('final',2)['current_files']['final']),final)
            self.assertNotEqual(final.read_bytes(),approved)
            self.assertEqual(Path(f1['final_path']).read_bytes(),approved)
            preview.write_bytes(b'user change')
            with self.assertRaisesRegex(ValueError,'changed by the user'):
                action('draft',script='Third idea',project=self.project)
            self.assertEqual(preview.read_bytes(),b'user change')
            self.assertEqual(proposal.read_text().strip(),'Second idea')
        self.assertEqual(before,{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()})
        self.assertTrue((self.project/'assets/clip.mp4').is_file())
        self.assertFalse(list(self.folder.rglob('.acs-view-*')))
        self.assertFalse(list(self.folder.rglob('acs-campaign-*')))
        self.assertEqual(len([p for p in self.folder.rglob('*') if p.is_file() and '.studio' not in p.parts]),5)

    def test_multiple_pieces_do_not_share_views_or_editables(self):
        layout = workspace.plan(self.folder,'en')
        one = campaign.action('draft','school','shorts',script='A lesson in three beats',project=self.project,layout=layout)
        two = campaign.action('draft','school','reels',script='An invitation',project=self.project,layout=layout)
        self.assertNotEqual(one['current_files']['proposal'],two['current_files']['proposal'])
        places = [workspace.locations(layout,'school',slug)['editable'] for slug in ('shorts','reels')]
        self.assertEqual(len(set(places)),2)
        self.assertFalse(any(p.exists() for p in places))
        self.assertEqual(Path(one['current_files']['proposal']).read_text().strip(),'A lesson in three beats')

    def test_old_campaigns_remain_readable_without_managed_layout(self):
        from studio_memory import connect
        with connect(write=True) as db:
            db.execute(campaign.SCHEMA)
            db.execute('INSERT INTO campaigns (brand,name,rev,script,composition,digest) VALUES (?,?,?,?,?,?)',
                       ('demo','legacy',1,'Original brief',str(self.project),campaign.project_digest(self.project)))
        status = campaign.action('status','demo','legacy',1)
        self.assertEqual(status['script'],'Original brief')
        self.assertNotIn('current_files',status)
        self.assertFalse(self.folder.exists())

    def test_plan_rejects_symlinked_destination(self):
        self.folder.mkdir()
        target = self.base/'somewhere'; target.mkdir()
        try:
            (self.folder/'Exports').symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest('Host does not allow creating a test symlink')
        with self.assertRaisesRegex(ValueError,'symbolic link'):
            workspace.plan(self.folder,layout={'finals':'Exports'})
        self.assertEqual(list(target.iterdir()),[])
