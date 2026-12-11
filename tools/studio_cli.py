"""Workflow commands shared with the host bridge and SDK-backed MCP server."""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import studio_campaign as campaigns
import studio_context as context
import studio_memory as memory
from studio_adapt import creative_commit, creative_packet, onboarding
from studio_research import PROFILES, note_outcome, research_cache, tools, verify_report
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
    sub.add_parser('tools').add_argument('--capability')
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
    s=sub.add_parser('campaign'); s.add_argument('operation',choices=('draft','status','approve-script','preview','approve-preview','final')); s.add_argument('brand'); s.add_argument('name'); s.add_argument('--revision',type=int); s.add_argument('--script-file',type=Path); s.add_argument('--project',type=Path); s.add_argument('--output',type=Path)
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
        elif cmd=='tools': result=tools(args.capability)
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
        elif cmd=='campaign':
            label=f'{args.operation}:{args.brand}/{args.name}@{args.revision}'
            confirmed=gate(label) if args.operation.startswith('approve-') else False
            result=campaigns.action(args.operation,args.brand,args.name,args.revision,
                    args.script_file.read_text(encoding='utf-8') if args.script_file else None,args.project,confirmed,args.output)
        elif cmd=='skill':
            confirmed=gate(f'{args.operation}:{args.scope}/{args.name}@{args.version}') if args.operation in ('activate','undo') else False
            result=procedure(args.operation,args.scope,args.name,args.version,args.description,
                    args.body_file.read_text(encoding='utf-8') if args.body_file else None,args.evidence,confirmed)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(f'Error: {e}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
