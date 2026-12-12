import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'scripts'))
import acs_media
import av
import av_cuts
import setup_modules
import studio_assets as library
import studio_campaign as campaign
import studio_context
import studio_host
import studio_memory as memory
import studio_research
import studio_workspace as workspace


def pin(key,version=1):
    return {'id':key,'version':version}


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ,{'ACS_DATA_HOME':str(self.base/'state')}))
        memory.set_learning(True)
        studio_context.set_context(True)
        memory.save('brand:demo','name','Demo','explicit','fixture','Test setup','one')
        self.image=self.base/'illustration.svg'
        self.image.write_text('<svg/>')
        self.project=self.base/'edit'
        self.project.mkdir()
        (self.project/'index.html').write_text('<html></html>')
        self.layout=workspace.plan(self.base/'work')
        self.profile=dict(engine='fixture',engine_version='1',model='test',revision='1',voice_id='sound',
                          language='es',style='neutral',parameters={},rights='test only',origin='original')

    def add(self,key,kind,profile,brand='demo',**extra):
        data=dict(kind=kind,profile=profile,source='synthetic',name=key) | extra
        item=library.manage('draft',brand,key,record=data)
        return library.manage('approve',brand,key,item['version'],confirmed=True)

    def character(self):
        self.add('speaker','voice',self.profile)
        return self.add('blue','mascot',{'geometry':'vector-v1','voice':pin('speaker'),'traits':['round']},
                        aliases=['Azulina'],files={'portrait':str(self.image)})

    def test_native_decision_bound_to_brand_and_exact_asset(self):
        for key in ('one','two'):
            library.manage('draft','demo',key,record=dict(name=key,kind='character',source='fixture',profile={}))
        args=dict(brand='demo',asset='one',revision=1)
        review=studio_host.native_request(args | {'action':'asset-review'})
        approve=args | dict(action='asset-decision',token=review['token'],accepted=True)
        with self.assertRaises(ValueError):
            studio_host.native_request(approve | {'asset':'two'})
        with self.assertRaises(ValueError):
            studio_host.native_request(approve | {'accepted':False})
        self.assertEqual(studio_host.native_request(approve)['status'],'approved')
        self.assertEqual(library.manage('show','demo','two')['status'],'pending')

    def test_scoped_recall_after_reopen_and_ambiguous_names(self):
        self.character()
        text=studio_context.event('crea otro vídeo de mi personaje','codex')
        self.assertIn('speaker',text)
        self.assertNotIn(str(self.base),text)
        self.add('other','character',{},'second',aliases=['Azulina'])
        self.add('narration','voice',self.profile | {'voice_id':'narrator'})
        self.add('red','avatar',{'voice':pin('narration')},aliases=['Rosita'])
        with memory.connect() as db:
            self.assertEqual(library.recall(db,'demo','Azulino')['id'],'blue')
            self.assertEqual(library.recall(db,'second','Azulina')['id'],'other')
            self.assertEqual(library.recall(db,'demo','mi personaje',prompt=True)['result'],'ambiguous')
            self.assertEqual(library.recall(db,'demo','Rosita')['voice'],pin('narration'))
        studio_context.set_context(False)
        self.assertIsNone(studio_context.event('crea otro vídeo de mi personaje','pi'))
        with memory.connect() as db:
            self.assertEqual(library.recall(db,'demo','Azulina')['result'],'context-not-shared')

    def test_no_learning_and_no_proxy_approval_or_cloning(self):
        memory.set_learning(False)
        with self.assertRaisesRegex(ValueError,'consent'):
            self.character()
        memory.set_learning(True)
        data=dict(name='Trial',kind='voice',source='fixture',profile=self.profile | {'origin':'reference'},
                  files={'reference':str(self.image)})
        library.manage('draft','demo','trial',record=data)
        with self.assertRaisesRegex(ValueError,'Human'):
            library.manage('approve','demo','trial',1)
        with self.assertRaisesRegex(ValueError,'authorization'):
            library.manage('approve','demo','trial',1,confirmed=True)
        self.assertEqual(library.manage('show','demo','trial')['status'],'pending')
        self.assertNotIn(str(self.image),json.dumps(memory.transfer()))
        with self.assertRaises(ValueError):
            library.manage('draft','demo','trial',record=data | {'source':'token=private'})

    def test_geometry_pins_revocation_and_immutable_draft_inputs(self):
        self.character()
        blink={'character':pin('blue'),'geometry':'vector-v1','sync':'amplitude','anchors':[[10,12]]}
        with self.assertRaisesRegex(ValueError,'geometry'):
            self.add('bad','animation',blink | {'geometry':'another'})
        self.add('blink','animation',blink)
        refs=[pin('blue'),pin('blink')]
        with memory.connect() as db:
            self.assertIn('blink',library.recall(db,'demo','blue')['animations'])
            with self.assertRaisesRegex(ValueError,'matching'):
                library.bundle(db,'demo',[pin('blink')])
        def draft(text,**kw):
            return campaign.action('draft','demo','short',script=text,project=self.project,**kw)
        draft('First ending',assets=refs,layout=self.layout)
        new=draft('Change ending only')
        self.assertEqual(new['assets'],refs)
        self.assertEqual(new['rev'],2)
        self.assertEqual(draft('Change ending only')['rev'],2)
        self.assertEqual(campaign.action('status','demo','short',1)['script'],'First ending')
        library.manage('revoke','demo','speaker',1,confirmed=True)
        with self.assertRaisesRegex(ValueError,'revoked'):
            campaign.action('approve-script','demo','short',2,confirmed=True)

    def test_pending_revision_does_not_replace_approved_or_accept_mutated_file(self):
        self.character()
        library.manage('draft','demo','blue',record=dict(name='Blue',source='fixture',kind='mascot',profile={'geometry':'new'}))
        with memory.connect() as db:
            self.assertEqual(library.recall(db,'demo','Azulina')['version'],1)
            self.image.write_text('changed')
            self.assertEqual(library.recall(db,'demo','Azulina')['result'],'recheck-required')

    def test_sample_lifecycle_and_no_fallback_to_revoked_voice(self):
        campaign.action('draft','demo','short',script='First',project=self.project,layout=self.layout)
        sample=self.base/'test.wav'
        sample.write_bytes(b'fixture')
        for n,decision in enumerate(('reject','approve'),1):
            data=dict(kind='voice',name='Test',profile=self.profile,files={'sample':str(sample)},source='fixture')
            library.manage('draft','demo','trial',record=data)
            path=Path(library.manage('present','demo','trial',n,piece='short')['sample'])
            self.assertTrue(path.is_file())
            decided=library.manage(decision,'demo','trial',n,confirmed=True)
            self.assertFalse(path.exists())
            self.assertEqual(Path(decided['files']['sample']['path']).read_bytes(),sample.read_bytes())
        sample.unlink()
        with memory.connect() as db:
            self.assertEqual(library.recall(db,'demo','trial')['version'],2)
        library.manage('revoke','demo','trial',2,confirmed=True)
        with memory.connect() as db:
            self.assertFalse(library.recall(db,'demo','trial'))

    def test_batch_load_once_reuse_verified_audio_and_fail_closed_on_drift(self):
        pack=self.base/'voices.bin';pack.write_bytes(b'pack')
        files={'model':str(self.image),'voices':str(pack)}
        self.add('voice','voice',self.profile | {'engine':'kokoro-onnx'},files=files)
        lines=self.base/'new.json'
        args=argparse.Namespace(file=lines,brand='demo',voice='voice',version=1)
        def synth(line,voice,target,*args,**kwargs):
            target.write_bytes(line.encode())
            return {'duration_s':1,'peak_dbfs':-6}
        version=self.enterContext(patch('importlib.metadata.version',return_value='1'))
        self.enterContext(patch.object(av,'configured',side_effect=lambda name:files[name[7:]]))
        load=self.enterContext(patch.object(av,'load_kokoro'))
        say=self.enterContext(patch.object(av,'synthesize_one',side_effect=synth))
        self.enterContext(patch.object(av,'audio_stats',return_value={}))
        emit=self.enterContext(patch.object(av,'emit'))
        for ending in ('A','B','B'):
            lines.write_text(json.dumps(['hello',ending]))
            av.cmd_lines(args)
        self.assertEqual(say.call_count,3)
        self.assertEqual(load.call_count,2)
        result=emit.call_args.args[0]
        self.assertTrue(all(x['reused'] for x in result['lines']))
        Path(result['lines'][0]['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Cached audio'):
            av.cmd_lines(args)
        version.return_value='2'
        with self.assertRaisesRegex(ValueError,'Incompatible'):
            av.cmd_lines(args)
        pack.unlink()
        with self.assertRaisesRegex(ValueError,'missing'):
            av.cmd_lines(args)

    def test_repair_renamed_managed_file_leaves_identical_unknown_copy(self):
        draft=campaign.action('draft','demo','short',script='First',project=self.project,layout=self.layout)
        root=Path(self.layout['root'])
        path=Path(draft['current_files']['proposal'])
        moved=root/'moved.md'
        unrelated=root/'other.md'
        unrelated.write_bytes(path.read_bytes())
        path.rename(moved)
        self.assertEqual(campaign.action('guard','demo','short',1)['missing_views'],['proposal'])
        self.assertTrue(moved.exists())
        for _ in range(2):
            campaign.action('repair','demo','short',1)
        self.assertFalse(moved.exists())
        self.assertEqual(path.read_bytes(),unrelated.read_bytes())
        with memory.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM view_repairs').fetchone()[0],1)

    def test_missing_preview_views_and_originals(self):
        root=Path(self.layout['root'])
        originals=root/'01_Originales'
        originals.mkdir(parents=True)
        image=originals/'shot.jpg';image.write_bytes(b'original')
        project=root/'.studio/editable';project.mkdir(parents=True)
        (project/'index.html').write_text('<img src="../../01_Originales/shot.jpg">')
        draft=campaign.action('draft','demo','short',script='First',project=project,layout=self.layout)
        visible=Path(draft['current_files']['proposal'])
        visible.unlink()
        self.assertEqual(campaign.action('guard','demo','short',1)['missing_views'],['proposal'])
        self.assertFalse(visible.exists())
        for _ in range(2):
            campaign.action('repair','demo','short',1)
            self.assertEqual(visible.read_text().strip(),'First')
        unknown=root/'notes.txt';unknown.write_text('untouched')
        args=argparse.Namespace(output=image,command='collage')
        workspace.route_output(args)
        self.assertTrue(args.output.is_relative_to(root/'.studio/work'))
        self.assertEqual(image.read_bytes(),b'original')
        self.assertEqual(unknown.read_text(),'untouched')
        image.write_bytes(b'edited')
        with self.assertRaisesRegex(ValueError,'Original'):
            campaign.action('approve-script','demo','short',1,confirmed=True)
        image.unlink()
        with self.assertRaisesRegex(ValueError,'Missing editable'):
            campaign.action('repair','demo','short',1)

    def test_cues_reject_stale_alignment_and_leave_silence(self):
        words=[dict(start=.1,end=.3,text='Uno'),dict(start=.7,end=.9,text='dos.')]
        plan=av_cuts.word_events(words,{'uno dos':'card','dos':'icon'},1,30)
        self.assertEqual(plan['speech_frames'],[[3,9],[21,27]])
        self.assertEqual(plan['events'][1]['frame'],21)
        with self.assertRaises(ValueError):
            av_cuts.word_events(words,{'missing':'icon'},1,30)
        with self.assertRaises(ValueError):
            av_cuts.word_events(words,{},.5,30)
        (self.base/'alignment.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'Realign'):
            av.cmd_cues(argparse.Namespace(audio=self.image,transcript=self.image))

    def test_tool_advice_matches_goal_and_checks_exact_voice_model(self):
        folder=self.base/'model'
        folder.mkdir()
        (folder/'config.json').write_text(json.dumps({'model_type':'qwen3_tts','tts_model_type':'voice_design','tts_model_size':'1b7'}))
        def locate(root,paths,name):
            return str(folder) if name=='qwen_model' else None
        detected=[{'name':name,'discovered':True,'license':'fixture'} for name in ('kokoro','qwen3-tts')]
        self.enterContext(patch.object(studio_research,'tools',return_value=detected))
        self.enterContext(patch.object(studio_research,'runtime_path',side_effect=locate))
        self.enterContext(patch.object(studio_research,'benchmark',side_effect=AssertionError('unexpected benchmark')))
        result=studio_research.recommend('character-voice')
        self.assertNotIn(str(folder),json.dumps(result))
        self.assertFalse(result['quality_verified'])
        self.assertEqual(result['options'][0]['next'],'test-existing')
        self.assertEqual(result['options'][0]['integration'],'external evaluation only')
        expressive=studio_research.recommend('expressive-voice')['options']
        self.assertEqual(expressive[0]['tool'],'kokoro')
        self.assertIn('kokoro_voices',expressive[0]['not_confirmed'])
        self.assertIn('CustomVoice',expressive[1]['model'])
        self.assertEqual(expressive[1]['next'],'check-existing-first')
        self.assertEqual(len(studio_research.recommend('narration')['options']),1)

    def test_goals_work_without_installed_media_or_provider(self):
        with patch.object(studio_research,'runtime_path',return_value=None):
            for goal in studio_research.GOALS:
                with self.subTest(goal=goal):
                    advice=studio_research.recommend(goal)
                    self.assertTrue(advice['installed_nothing'])
                    self.assertTrue(all(option['not_confirmed'] for option in advice['options']))
                    if goal in ('audio-mix','subtitles','video','photos'):
                        self.assertNotIn('qwen',json.dumps(advice))

    def test_lightweight_discovery_never_runs_expensive_inventory(self):
        with patch.object(studio_research,'runtime_path',return_value='another-python'), \
                patch('subprocess.check_output',return_value=b'{}'), \
                patch.object(studio_research,'inventory') as probe:
            self.assertIsInstance(studio_research.tools('voice'),list)
            probe.assert_not_called()
            studio_research.tools('voice',probe=True)
            probe.assert_called_once()

    def test_prepared_workspace_guard_before_first_draft(self):
        root=Path(self.layout['root'])
        workspace.prepare_editable(root,'demo','short',1)
        args=argparse.Namespace(output=str(root/'frames'),command='frames')
        workspace.route_output(args)
        self.assertEqual(Path(args.output),root/'.studio/work/frames/frames')
        args.force=True
        with self.assertRaises(ValueError):
            workspace.route_output(args)

    def test_failures_no_silent_success(self):
        with self.assertRaisesRegex(RuntimeError,'falló'):
            av.run([sys.executable,'-c','raise SystemExit(4)'])
        with self.assertRaisesRegex(RuntimeError,'agotado'):
            av.run([sys.executable,'-c','import time; time.sleep(4)'],timeout=.1)
        with self.assertRaisesRegex(RuntimeError,'ejecutable'):
            av.run([str(self.base/'absent')])
        with self.assertRaises(FileNotFoundError):
            av.cmd_transcribe(argparse.Namespace(input=self.base/'absent'))
        with self.assertRaisesRegex(ValueError,'timeout'):
            av.run([sys.executable],timeout=0)

    def test_install_lock_and_resume_with_integrity(self):
        lock=self.base/'install.lock'
        with acs_media.exclusive(lock),self.assertRaises(RuntimeError),acs_media.exclusive(lock):
            self.fail('Should be locked')
        with acs_media.exclusive(lock):
            pass
        path=self.base/'pack.bin'
        url='https://example.invalid/fixture'
        sha=hashlib.sha256(b'123456').hexdigest()
        class Response(io.BytesIO):
            def geturl(self):
                return url
        def chunk(data,status):
            response=Response(data)
            response.status=status
            response.headers={'Content-Length':str(6 if status==200 else 3),'Content-Range':'bytes 3-5/6'}
            return response
        with patch('urllib.request.urlopen',side_effect=[chunk(b'123',200),chunk(b'456',206)]) as request:
            with self.assertRaisesRegex(OSError,'interrupted'):
                setup_modules.download(url,path,sha)
            self.assertFalse(path.exists())
            setup_modules.download(url,path,sha)
            self.assertEqual(request.call_args.args[0].get_header('Range'),'bytes=3-')
            setup_modules.download(url,path,sha)
            self.assertEqual(request.call_count,2)
        self.assertEqual(path.read_bytes(),b'123456')

    def test_recovery_is_scoped_opt_in_and_expires(self):
        av.gpu_recovery('same-environment',record=True)
        self.assertTrue(av.gpu_recovery('same-environment'))
        self.assertFalse(av.gpu_recovery('another-environment'))
        with patch.object(av.time,'time',return_value=10**12):
            self.assertFalse(av.gpu_recovery('same-environment'))
        memory.set_learning(False)
        self.assertFalse(av.gpu_recovery('same-environment'))

    def test_gpu_fallback_only_for_gpu_errors(self):
        args=argparse.Namespace(output=self.base/'output.mp4',project=self.project,force=False,workers=1,
                                browser_gpu=False,gpu_encode=True,resolution='native',fps=30,quality='draft',timeout=10)
        self.enterContext(patch.object(av,'configured',return_value='fake'))
        self.enterContext(patch.object(av,'emit'))
        self.enterContext(patch.object(av,'validate_media',return_value={}))
        def execute(cmd,**kwargs):
            if '--gpu' in cmd:
                raise RuntimeError('NVENC unavailable')
            Path(cmd[cmd.index('--output')+1]).write_bytes(b'fixture')
        with patch.object(av,'run',side_effect=execute) as run:
            av.cmd_render(args)
            self.assertEqual(run.call_count,2)
        args.output.unlink()
        with patch.object(av,'run',side_effect=RuntimeError('invalid project')) as run,self.assertRaises(RuntimeError):
            av.cmd_render(args)
        self.assertEqual(run.call_count,1)
        self.assertFalse(args.output.exists())
