"""Workflow commands shared with the host bridge and SDK-backed MCP server."""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import studio_assets as assets
import studio_campaign as campaigns
import studio_context as context
import studio_memory as memory
import studio_workspace as workspace
from acs_preferences import preferences
from studio_adapt import creative_commit, creative_packet, onboarding
from studio_research import GOALS, PROFILES, note_outcome, recommend, research_cache, tools, verify_report
from studio_skills import procedure


def diagnostics():
    with memory.connect() as db:
        return {'python':'.'.join(map(str,sys.version_info[:3])), 'platform':sys.platform,
                'sqlite':sqlite3.sqlite_version,'fts5':memory.fts(db), 'learning':memory.learn_enabled(db),
                'executables':{c:bool(shutil.which(c)) for c in ('ffmpeg','ffprobe','node','pi','codex','claude')}}


def gate(label):
    if not sys.stdin.isatty() or input(f'Type {label} to confirm this human approval: ').strip()!=label:
        raise ValueError('Confirmation required at a human terminal.')
    return True


def main(argv=None):
    parser=argparse.ArgumentParser(prog='acs studio')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('diagnostics'); sub.add_parser('onboarding')
    t=sub.add_parser('tools').add_mutually_exclusive_group()
    t.add_argument('--goal',choices=sorted(GOALS),help='Suggest tools for this goal without installing anything')
    t.add_argument('--capability')
    t.add_argument('--probe',action='store_true',help='Private, local runtime inventory')
    a=sub.add_parser('asset')
    a.add_argument('operation',choices=('draft','approve','reject','revoke','show','find','present'))
    a.add_argument('brand'); a.add_argument('key')
    a.add_argument('--piece'); a.add_argument('--version',type=int); a.add_argument('--file',type=Path); a.add_argument('--kind',choices=sorted(assets.KINDS))
    score=sub.add_parser('tool-outcome'); score.add_argument('name'); score.add_argument('seconds',type=float); score.add_argument('--failed',action='store_true')
    adapt=sub.add_parser('adapt'); adapt.add_argument('brand'); adapt.add_argument('--basis'); adapt.add_argument('--topics',nargs='*',default=[])
    dreaming=sub.add_parser('dream'); option=dreaming.add_mutually_exclusive_group(); option.add_argument('--apply',action='store_true'); option.add_argument('--restore-archive',action='store_true')
    budget=sub.add_parser('budget'); budget.add_argument('--render-seconds',type=int); budget.add_argument('--credit-cap',type=int)
    research=sub.add_parser('research'); research.add_argument('file',type=Path,nargs='?'); research.add_argument('--brand'); research.add_argument('--topic'); research.add_argument('--market')
    prof=sub.add_parser('creative-profile'); prof.add_argument('value',nargs='?',choices=PROFILES)
    for key in ('learning','context'):
        sub.add_parser(key).add_argument('value',choices=('on','off'))
    s=sub.add_parser('search'); s.add_argument('scope'); s.add_argument('query',nargs='?',default=''); s.add_argument('--limit',type=int,default=5)
    sub.add_parser('snapshot').add_argument('scope')
    brand=sub.add_parser('brand'); brand.add_argument('action',choices=('set','show')); brand.add_argument('slug'); brand.add_argument('--name'); brand.add_argument('--market')
    s=sub.add_parser('remember'); s.add_argument('scope'); s.add_argument('topic'); s.add_argument('content'); s.add_argument('--kind',default='explicit',choices=memory.KINDS); s.add_argument('--source',required=True); s.add_argument('--evidence',required=True); s.add_argument('--decision',required=True); s.add_argument('--automatic',action='store_true')
    for key in ('undo','delete','obsolete'):
        sub.add_parser(key).add_argument('id')
    for key in ('export','import'):
        sub.add_parser(key).add_argument('file',type=Path)
    s=sub.add_parser('campaign'); s.add_argument('operation',choices=('draft','status','approve-script','preview','approve-preview','final','guard','repair')); s.add_argument('brand'); s.add_argument('name'); s.add_argument('--revision',type=int); s.add_argument('--script-file',type=Path); s.add_argument('--project',type=Path); s.add_argument('--output',type=Path)
    s.add_argument('--assets',type=Path,help='JSON array of pinned asset references for a draft')
    s.add_argument('--workspace', type=Path, help='Bind a project folder on draft; managed preview and final need no --output')
    s.add_argument('--language', choices=('es','en')); s.add_argument('--layout', type=Path)
    w=sub.add_parser('workspace', help='Plan localized folders; never moves existing media')
    w.add_argument('folder', type=Path); w.add_argument('--language', choices=('es','en')); w.add_argument('--layout', type=Path)
    w.add_argument('--brand'); w.add_argument('--piece'); w.add_argument('--prepare-editable', action='store_true')
    w.add_argument('--revision', type=int, help='Use a separate editable folder for this revision')
    s=sub.add_parser('skill'); s.add_argument('operation',choices=('draft','show','activate','undo')); s.add_argument('scope'); s.add_argument('name'); s.add_argument('--version',type=int); s.add_argument('--description'); s.add_argument('--body-file',type=Path); s.add_argument('--evidence')
    args=parser.parse_args(argv); cmd=args.command
    try:
        if cmd=='diagnostics': result=diagnostics()
        elif cmd=='dream': result=memory.dream(args.apply,args.restore_archive)
        elif cmd=='budget':
            caps={'render-seconds':(args.render_seconds,20,3600,1200),'credit-cap':(args.credit_cap,0,100000,0)}
            if any(value is not None and not low<=value<=high for value,low,high,_ in caps.values()):
                raise ValueError('Render budget: 20–3600 seconds. External credit cap: 0–100000; every paid operation still needs approval.')
            result={}
            with memory.connect(write=any(v[0] is not None for v in caps.values())) as db:
                for key,(value,_low,_high,default) in caps.items():
                    if value is not None:
                        db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,str(value)))
                    row=db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
                    result[key]=int(row[0]) if row else default
            result['external_calls']='not executed by this CLI; configured credit cap does not grant authorization'
        elif cmd=='onboarding': result=onboarding()
        elif cmd=='tools': result=recommend(args.goal) if args.goal else tools(args.capability,probe=args.probe)
        elif cmd=='asset':
            if args.operation=='find':
                with memory.connect() as db:
                    result=assets.recall(db,args.brand,args.key,kind=args.kind)
            else:
                record=None
                if args.operation=='draft':
                    if not args.file or args.file.stat().st_size>64000:
                        raise ValueError('Provide a small private asset JSON file.')
                    record=json.loads(args.file.read_text(encoding='utf-8'))
                confirm=args.operation in ('approve','reject','revoke')
                if args.operation=='present' and not (args.piece and args.version):
                    raise ValueError('Specify --piece and --version for a pending sample.')
                if confirm and not args.version:
                    raise ValueError('Specify an exact version.')
                if confirm:
                    item=assets.manage('show',args.brand,args.key,args.version)
                    print(json.dumps(item,indent=2),file=sys.stderr)
                result=assets.manage(args.operation,args.brand,args.key,args.version,record,
                    confirm and gate(f'{args.operation}-asset:{args.brand}/{args.key}@{args.version}'),piece=args.piece)
        elif cmd=='tool-outcome':
            note_outcome(args.name,args.seconds,not args.failed); result={'recorded':True}
        elif cmd=='adapt': result=creative_commit(args.brand,args.basis,args.topics) if args.basis else creative_packet(args.brand)
        elif cmd=='research':
            report=json.loads(args.file.read_text(encoding='utf-8')) if args.file else None
            if args.brand and args.topic: result=research_cache(args.brand,args.topic,report,market=args.market)
            elif report is not None: result=verify_report(report)
            else: raise ValueError('Provide a report file or a configured brand and research topic.')
        elif cmd=='creative-profile':
            with memory.connect(write=bool(args.value)) as db:
                if args.value:
                    db.execute("INSERT OR REPLACE INTO settings VALUES ('creative-profile',?)",(args.value,))
                row=db.execute("SELECT value FROM settings WHERE key='creative-profile'").fetchone()
                name=row[0] if row else 'balanced'
                result={'name':name,'profile':PROFILES[name]}
        elif cmd=='learning': result=memory.set_learning(args.value=='on')
        elif cmd=='context': result=context.set_context(args.value=='on')
        elif cmd=='search': result=memory.search(args.scope,args.query,args.limit)
        elif cmd=='snapshot': print(context.snapshot(args.scope)); return 0
        elif cmd=='brand':
            scope='brand:'+memory.slug(args.slug)
            if args.action=='set':
                values=[('name',memory.clean(args.name,80)),('market',memory.clean(args.market,80))]
                with memory.connect(write=True) as db:
                    for topic,value in values:
                        memory._save(db,scope,topic,value,'explicit','local-configuration','User entered this brand profile.','brand-configuration',False)
            result=memory.search(scope,limit=15)
        elif cmd=='remember': result=memory.save(args.scope,args.topic,args.content,args.kind,args.source,args.evidence,args.decision,args.automatic)
        elif cmd in ('undo','delete','obsolete'): result=memory.change(args.id,cmd)
        elif cmd=='export':
            dest=args.file.expanduser().resolve()
            if dest==memory.ROOT or memory.ROOT in dest.parents:
                raise ValueError('Export private memory outside the plugin checkout.')
            with dest.open('x',encoding='utf-8',opener=lambda p,f: os.open(p,f,0o600)) as out:
                json.dump(memory.transfer(),out,ensure_ascii=False,indent=2)
            result={'exported':True,'sensitive':True}
        elif cmd=='import':
            if args.file.stat().st_size>8_000_000: raise ValueError('Export exceeds import limit.')
            result=memory.transfer(json.loads(args.file.read_text(encoding='utf-8')))
        elif cmd in ('campaign','workspace'):
            folder = args.folder if cmd=='workspace' else args.workspace
            if folder is None and (args.language or args.layout):
                raise ValueError('Set the workspace folder when choosing its layout or language.')
            layout = workspace.plan(folder, args.language or preferences(memory.ROOT)['language'],
                                    json.loads(args.layout.read_text(encoding='utf-8')) if args.layout else None) if folder else None
            if cmd=='workspace':
                result = layout
                if bool(args.brand) != bool(args.piece) or ((args.prepare_editable or args.revision is not None) and not args.brand):
                    raise ValueError('Specify both the brand and piece for an editable composition location.')
                if args.brand:
                    editable = workspace.locations(layout,args.brand,args.piece)['editable']
                    if args.revision is not None:
                        if args.revision < 1:
                            raise ValueError('The revision must be positive.')
                        editable = workspace.safe(Path(layout['root']),editable.relative_to(layout['root'])/f'r{args.revision:04d}')
                    result['editable_project'] = str(editable)
                if args.prepare_editable:
                    result=workspace.prepare_editable(folder,args.brand,args.piece,args.revision,
                                                      layout['language'],layout['folders'])
            else:
                if folder and args.operation != 'draft':
                    raise ValueError('Bind the workspace on draft, not on approval or export.')
                label=f'{args.operation}:{args.brand}/{args.name}@{args.revision}'
                confirmed=gate(label) if args.operation.startswith('approve-') else False
                result=campaigns.action(args.operation,args.brand,args.name,args.revision,
                        args.script_file.read_text(encoding='utf-8') if args.script_file else None,args.project,confirmed,args.output,
                        layout=layout,assets=json.loads(args.assets.read_text(encoding='utf-8')) if args.assets else None)
        elif cmd=='skill':
            confirmed=gate(f'{args.operation}:{args.scope}/{args.name}@{args.version}') if args.operation in ('activate','undo') else False
            result=procedure(args.operation,args.scope,args.name,args.version,args.description,
                    args.body_file.read_text(encoding='utf-8') if args.body_file else None,args.evidence,confirmed)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (ValueError,TypeError,KeyError,RuntimeError,OSError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(f'Error: {e}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
