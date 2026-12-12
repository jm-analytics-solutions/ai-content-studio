import asyncio
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import studio_campaign as campaign
import studio_context as context
import studio_memory as memory
from studio_adapt import creative_commit, creative_packet
from studio_research import research_cache, verify_report
from studio_skills import procedure


def pinned_mcp_available():
    try:
        return f'mcp=={importlib.metadata.version("mcp")}' == (ROOT/'requirements-mcp.txt').read_text(encoding='utf-8').strip()
    except importlib.metadata.PackageNotFoundError:
        return False


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='acs studio ')
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()  # Compare against canonical paths returned by the campaign CLI.
        self.enterContext(patch.dict(os.environ,{'ACS_DATA_HOME':str(self.base/'private')}))

    def note(self, scope='brand:sun', content='small logo', kind='explicit', key='decision', automatic=False):
        return memory.save(scope,'logo-size',content,kind,'test','Short evidence',key,automatic)

    def test_scopes_priority_and_undo(self):
        key=self.note()['id']
        self.note('brand:moon','large logo')
        self.assertEqual(self.note(content='neutral',kind='inferred')['result'],'kept-existing')
        self.assertEqual(self.note(content='medium logo')['id'],key)
        self.assertEqual(memory.search('brand:sun','medium')[0]['content'],'medium logo')
        self.assertEqual(memory.search('brand:moon','medium'),[])
        memory.change(key,'undo')
        self.assertEqual(memory.search('brand:sun')[0]['content'],'small logo')
        with patch.dict(os.environ,{'ACS_NO_FTS':'1'}):
            self.assertEqual(memory.search('brand:sun','small')[0]['id'],key)

    def test_opt_in_and_two_independent_observations(self):
        self.assertEqual(self.note(kind='inferred',automatic=True)['result'],'skipped-policy')
        memory.set_learning(True)
        self.assertEqual(self.note(kind='inferred',automatic=True)['result'],'candidate')
        self.assertEqual(self.note(kind='inferred',automatic=True)['observations'],1)
        self.assertEqual(self.note(kind='inferred',key='independent',automatic=True)['result'],'saved')
        self.assertTrue(memory.dream()['candidates'])
        with self.assertRaises(ValueError):
            self.note(content='token: keep this')

    def test_deletion_and_export_do_not_resurrect(self):
        self.note(content='small logo')
        deleted=self.note(content='medium logo')['id']
        backup=memory.transfer()
        memory.change(deleted,'delete')
        for content in ('small logo','medium logo'):
            self.assertEqual(self.note(content=content)['result'],'deleted-blocked')
        memory.set_learning(True)
        self.assertEqual(self.note(content='small mark',automatic=True)['result'],'deleted-blocked')
        memory.transfer(backup)
        self.assertEqual(memory.search('brand:sun'),[])
        self.assertTrue(memory.transfer()['tombstones'])
        with self.assertRaises(ValueError):
            memory.change(deleted,'undo')
        other=self.note('brand:moon')['id']; portable=memory.transfer()
        with patch.dict(os.environ,{'ACS_DATA_HOME':str(self.base/'peer')}):
            memory.transfer(portable)
            self.assertEqual(memory.search('brand:moon')[0]['id'],other)
            self.assertEqual(memory.search('brand:sun'),[])

    @unittest.skipUnless(shutil.which('node'),'Node is required for native hook launcher')
    def test_host_hooks_share_only_relevant_scopes(self):
        memory.set_learning(True); context.set_context(True)
        def hook(host,prompt):
            payload={'hook_event_name':'UserPromptSubmit','prompt':prompt,'session_id':'synthetic'}
            return subprocess.check_output(['node',str(ROOT/'hooks/launch.mjs'),host],input=json.dumps(payload),text=True,timeout=6)
        self.assertEqual(hook('claude','Para la marca sun, siempre prefiero un logo pequeño.'),'')
        result=json.loads(hook('codex','Vídeo de presentación para la marca sun'))
        self.assertIn('logo-size | explicit: small',result['hookSpecificOutput']['additionalContext'])
        self.assertEqual(hook('codex','Vídeo para la marca moon'),'')
        self.assertEqual(hook('claude','What is 4+4?'),'')

    def test_private_skill_draft_review_and_undo(self):
        def draft(text): return procedure('draft','brand:sun','product-closeups',description='Repeatable close-up style',body=text,source='Two reviewed examples')
        self.assertEqual(draft('Show the silhouette first, then the detail.')['version'],1)
        self.assertEqual(draft('Show the silhouette first, then the detail.')['result'],'duplicate')
        self.assertFalse(procedure('show','brand:sun','product-closeups')['active'])
        with self.assertRaises(ValueError): procedure('activate','brand:sun','product-closeups',1)
        procedure('activate','brand:sun','product-closeups',1,confirmed=True)
        draft('Lead with a mid shot, then show the silhouette.')
        procedure('activate','brand:sun','product-closeups',2,confirmed=True)
        procedure('undo','brand:sun','product-closeups',confirmed=True)
        self.assertEqual(procedure('show','brand:sun','product-closeups')['version'],1)
        self.assertFalse(procedure('show','brand:moon','product-closeups')['active'])

    def test_research_structure_never_confuses_hypothesis_with_evidence(self):
        path=ROOT/'examples/commercial-synthetic/research.json'
        self.assertEqual(verify_report(json.loads(path.read_text(encoding='utf-8')))['findings'],3)
        with self.assertRaises(ValueError): verify_report({'question':'x','market':'x','as_of':'2026-01-01','findings':[{'kind':'primary','claim':'x','limitation':'x'}]})

    def test_campaign_engine_version_gate_and_incremental_revision(self):
        project=self.base/'project'; project.mkdir(); page=project/'index.html'; page.write_text('<html>draft</html>')
        def call(op,rev=1,**kwargs): return campaign.action(op,'sun','launch',rev,**kwargs)
        v1=call('draft',script='Scene 1\nScene 2',project=project)
        self.assertEqual(v1['script'],'Scene 1\nScene 2')
        with self.assertRaisesRegex(ValueError,'approve'): call('preview')
        with self.assertRaisesRegex(ValueError,'Human'): call('approve-script')
        snapshot=campaign.review('approve-script','sun','launch',1)
        with self.assertRaisesRegex(ValueError,'changed during confirmation'):
            call('approve-script',confirmed=True,expected='different-revision')
        call('approve-script',confirmed=True,expected=snapshot['token'])
        with self.assertRaisesRegex(ValueError,'preview'): call('final')
        self.assertTrue(call('status')['brief_approved'])
        def simulate_render(args,**kw):
            Path(args[args.index('--output')+1]).write_bytes(b'test output')
            return campaign.subprocess.CompletedProcess(args, 0, stdout=json.dumps({'validation': {'checks': {'decoded_by_ffmpeg': True}}}))
        draft=self.base/'preview.mp4'; final=self.base/'final.mp4'
        with patch.object(campaign.subprocess,'run',return_value=campaign.subprocess.CompletedProcess([], 0, stdout='{}')):
            with self.assertRaisesRegex(ValueError, 'technical review'):
                call('preview',output=draft)
        self.assertFalse(draft.exists())
        with patch.object(campaign.subprocess,'run',side_effect=simulate_render):
            self.assertTrue(call('preview',output=draft)['technical_review']['checks']['decoded_by_ffmpeg'])
            call('approve-preview',confirmed=True)
            call('final',output=final)
        self.assertTrue(final.exists())
        page.write_text('<html>revised scene</html>')
        with self.assertRaisesRegex(ValueError,'changed'): call('final')
        self.assertEqual(call('draft',script=v1['script'],project=project)['rev'],2)
        with self.assertRaisesRegex(ValueError,'current revision'): call('preview')
        with self.assertRaisesRegex(ValueError,'approve'): call('preview',2)

    def test_storyboard_is_optional_and_tied_to_the_draft(self):
        project = self.base/'composition'; project.mkdir()
        (project/'index.html').write_text('<html>draft</html>', encoding='utf-8')
        def draft():
            return campaign.action('draft','sun','board',script='First frame and close',project=project)
        self.assertEqual(draft()['rev'], 1)
        self.assertIsNone(campaign.review('approve-script','sun','board',1)['storyboard'])
        board = project/'storyboard.jpg'; board.write_bytes(b'First synthetic evidence')
        self.assertEqual(draft()['rev'], 2)
        snapshot = campaign.review('approve-script','sun','board',2)
        self.assertEqual(Path(snapshot['storyboard']), board)
        board.write_bytes(b'Different synthetic evidence')
        with self.assertRaisesRegex(ValueError, 'changed'):
            campaign.action('approve-script','sun','board',2,confirmed=True,expected=snapshot['token'])
        self.assertEqual(draft()['rev'], 3)

    def test_deterministic_dream_archive_is_reversible(self):
        memory.set_learning(True)
        self.note(kind='inferred',automatic=True)
        with memory.connect(write=True) as db:
            db.execute("UPDATE observations SET observed='2000-01-01T00:00:00+00:00'")
        self.assertEqual(memory.dream()['expired_observations'],1)
        self.assertEqual(memory.dream(apply=True)['archived_observations'],1)
        self.assertEqual(memory.dream(restore=True)['restored'],1)
        self.assertEqual(memory.dream()['expired_observations'],1)

    def test_manifest_skill_layout_and_optional_mcp(self):
        pkg=json.loads((ROOT/'package.json').read_text(encoding='utf-8'))
        manifest=json.loads((ROOT/'plugin.json').read_text(encoding='utf-8'))
        mcp=json.loads((ROOT/'mcp.json').read_text(encoding='utf-8'))
        self.assertEqual(pkg['version'],manifest['version'])
        self.assertTrue((ROOT/manifest['extensions']['com.openai']['hooks']).is_file())
        self.assertEqual(mcp['mcpServers']['acs-local']['type'],'stdio')
        for path in (ROOT/'skills').glob('*/SKILL.md'):
            self.assertIn(f'name: {path.parent.name}\n',path.read_text(encoding='utf-8'))

    def brand(self):
        memory.save('brand:sun','name','Sun Studio','explicit','fixture','User supplied name','setup')

    def test_scoped_correction_and_safe_semantic_procedure(self):
        self.brand()
        memory.set_learning(True)
        phrase='El logo está demasiado grande y prefiero transiciones más suaves.'
        context.event(phrase,'pi','campaign-a',retrieve=False,focused=True)
        self.assertEqual(memory.search('brand:sun','transitions')[0]['content'],'soft')
        self.assertEqual(memory.search('brand:sun','logo'),[])
        context.event('Solo para este vídeo, prefiero transiciones suaves.','pi','exception',retrieve=False,focused=True)
        self.assertFalse(creative_packet('sun')['ready'])  # sharing is independent of writing
        context.set_context(True)
        self.assertFalse(creative_packet('sun')['ready'])  # still one independent creative decision
        mood=memory.save('brand:sun','tone','warm','explicit','fixture','Editorial choice on a different project','campaign-b',automatic=True)
        packet=creative_packet('sun'); self.assertTrue(packet['ready'])
        with self.assertRaises(ValueError):
            creative_commit('sun',packet['basis'],['transitions','publish'])
        result=creative_commit('sun',packet['basis'],['transitions','tone']); self.assertEqual(result['result'],'adapted')
        self.assertFalse(creative_packet('sun')['ready'])
        self.assertTrue(procedure('show','brand:sun','brand-creative-defaults')['active'])
        memory.save('brand:sun','pace','slow','explicit','fixture','Pacing on a third brief','campaign-c',automatic=True)
        fresh=creative_packet('sun')
        self.assertEqual(creative_commit('sun',fresh['basis'],['pace','tone'])['version'],2)
        self.assertEqual(procedure('undo','brand:sun','brand-creative-defaults',confirmed=True)['active_version'],1)
        memory.change(mood['id'],'delete')
        self.assertEqual(procedure('show','brand:sun','brand-creative-defaults',1),{'active':False})

    def test_research_cache_scope_market_freshness(self):
        from datetime import UTC, datetime
        self.brand()
        report=json.loads((ROOT/'examples/commercial-synthetic/research.json').read_text(encoding='utf-8'))
        report['as_of']=datetime.now(UTC).date().isoformat()
        report['findings']=[{'kind':'hypothesis','claim':'Try a close-up','limitation':'Not measured'}]
        self.assertFalse(research_cache('sun','valentine',market='ES')['hit'])
        research_cache('sun','valentine',report)
        self.assertFalse(research_cache('sun','valentine',market='US')['hit'])
        self.assertTrue(research_cache('sun','valentine',market='ES')['hit'])
        with memory.connect(write=True) as db:
            db.execute("UPDATE research_cache SET expires='2000-01-01'")
        self.assertFalse(research_cache('sun','valentine',market='ES')['hit'])

    def test_framework_independent_of_external_platforms(self):
        user_facing=[*(ROOT/'skills').glob('*/SKILL.md'), ROOT/'INSTALL.md', ROOT/'AGENTS.md']
        for path in user_facing:
            text=path.read_text(encoding='utf-8')
            self.assertNotRegex(text,r'(?i)\bnotion\b|google drive|\bvidiq\b',
                                f'{path.name} must not require external platforms')
        audit=list((ROOT/'docs').glob('*.md'))+list((ROOT/'providers').glob('*/*.json'))+ \
              [ROOT/'plugin.json',ROOT/'mcp.json',ROOT/'package.json',ROOT/'brands/README.md',
               *(ROOT/'examples').glob('**/*')]
        for path in audit:
            if not path.is_file(): continue
            text=path.read_text(encoding='utf-8',errors='ignore')
            self.assertNotRegex(text,r'https?://[^"\s]*notion\.[a-z]+|drive\.google\.com|\b[0-9a-f]{32}\b',path.name)
            for line in text.splitlines():
                if re.search(r'(?i)create (?:an? )?(?:account|workspace|database)|crea (?:una? )?(?:cuenta|espacio|base de datos)',line) and 'never' not in line.casefold():
                    self.fail(f'{path.name} instructs creating external services: {line.strip()[:90]}')
        config=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
        for name,entry in config['providers'].items():
            self.assertFalse(entry.get('enabled',True),f'{name} must default to disabled')

    @unittest.skipUnless(pinned_mcp_available(), 'Optional pinned MCP SDK not installed')
    def test_real_mcp_stdio_roundtrip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.note()
        async def run():
            transport = stdio_client(StdioServerParameters(command=sys.executable,args=[str(ROOT/'tools/acs_mcp.py')],env={'ACS_DATA_HOME':os.environ['ACS_DATA_HOME']}))
            async with transport as (read,write), ClientSession(read,write) as session:
                    await session.initialize()
                    tools=await session.list_tools()
                    self.assertIn('acs_learn',[x.name for x in tools.tools])
                    self.assertNotIn('approve',[x.name for x in tools.tools])
                    result=await session.call_tool('acs_recall',{'scope':'brand:sun'})
                    self.assertFalse(result.isError)
                    self.assertIn('context-not-shared',str(result.content))
                    context.set_context(True)
                    result=await session.call_tool('acs_recall',{'scope':'brand:sun'})
                    self.assertIn('small logo',str(result.content))
        asyncio.run(asyncio.wait_for(run(),20))


if __name__=='__main__': unittest.main()
