"""Validate research handoffs and rank existing local tools; never fetch or spend."""
import importlib.util
import json
import math
import os
import shutil
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

from studio_adapt import known_brand
from studio_memory import clean, connect, now, slug

PROFILES = {'eco':{'references':3,'concepts':1,'preview':'draft'},
            'balanced':{'references':5,'concepts':2,'preview':'draft'},
            'pro':{'references':8,'concepts':3,'preview':'draft'}}
OBSERVABLE={'primary','secondary','qualitative','hypothesis'}
STACK=[('ffmpeg','video','LGPL/GPL build-dependent',lambda:bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))),
       ('pillow','image','HPND',lambda:importlib.util.find_spec('PIL') is not None),
       ('opencv','image-analysis','Apache-2.0',lambda:importlib.util.find_spec('cv2') is not None),
       ('kokoro','voice','MIT code / model separately licensed',lambda:importlib.util.find_spec('kokoro_onnx') is not None)]


def verify_report(report):
    if report.get('profile','balanced') not in PROFILES:
        raise ValueError('Choose a creative profile: eco, balanced, pro.')
    if not all(report.get(k) for k in ('question','market','as_of','findings')):
        raise ValueError('Research needs a question, market, date and findings.')
    cutoff=date.fromisoformat(report['as_of'])
    if len(report['findings'])>25:
        raise ValueError('Use a bounded set of findings.')
    for i, item in enumerate(report['findings'],1):
        kind=item.get('kind')
        if kind not in OBSERVABLE or not item.get('claim') or not item.get('limitation'):
            raise ValueError(f'Finding {i}: claim, evidence class and limitation required.')
        if kind=='hypothesis':
            continue
        source=urlsplit(item.get('source',''))
        if source.scheme!='https' or not source.hostname or source.username or source.password:
            raise ValueError(f'Finding {i}: a credential-free HTTPS source is required.')
        if date.fromisoformat(item['observed'])>cutoff:
            raise ValueError(f'Finding {i}: observation after cutoff.')
        if 'price' in item and not (item.get('currency') and item.get('unit') and item.get('price_basis')):
            raise ValueError(f'Finding {i}: price comparisons need currency, unit and basis.')
    return {'findings':len(report['findings']),'profile':PROFILES[report.get('profile','balanced')],
            'validated':'structure-only; facts and source freshness require human or host verification'}


CACHE = '''CREATE TABLE IF NOT EXISTS research_cache(scope TEXT, name TEXT, report TEXT, expires TEXT,
 PRIMARY KEY(scope,name));'''


def research_cache(brand, topic, report=None, days=7, market=None):
    scope=known_brand(brand)
    if not scope:
        raise ValueError('Configure the brand before caching research.')
    topic=slug(topic)
    market=clean(market,40) if market else None
    if not 1<=days<=30:
        raise ValueError('Research expires after 1–30 days.')
    with connect(write=True) as db:
        db.execute(CACHE)
        if report is None:
            row=db.execute('SELECT report,expires FROM research_cache WHERE scope=? AND name=? AND expires>?',(scope,topic,now())).fetchone()
            if not row:
                return {'hit':False}
            value=json.loads(row['report'])
            if not market or value['market'].casefold()!=market.casefold():
                return {'hit':False}
            return {'hit':True,'report':value,'expires':row['expires'],'validation':'recorded observations, not live verification'}
        verify_report(report)
        if datetime.now(UTC).date()-date.fromisoformat(report['as_of'])>timedelta(days=days) or date.fromisoformat(report['as_of'])>datetime.now(UTC).date():
            raise ValueError('The supplied report is already stale or is dated in the future.')
        value={k:clean(report[k],400) for k in ('question','market','as_of')}
        value['profile']=report.get('profile','balanced')
        value['findings']=[]
        for item in report['findings']:
            fields=('kind','claim','limitation') if item['kind']=='hypothesis' else ('kind','claim','limitation','source','observed')
            finding={k:clean(item[k],600) for k in fields}
            if any(k.lower() not in ('id','v','lang','locale') for k,_ in parse_qsl(urlsplit(finding.get('source','')).query)):
                raise ValueError('Cache only canonical source URLs, without tracking or access parameters.')
            if 'price' in item:
                finding.update({k:clean(str(item[k]),40) for k in ('price','currency','unit','price_basis')})
            value['findings'].append(finding)
        expires=(datetime.fromisoformat(value['as_of']).replace(tzinfo=UTC)+timedelta(days=days+1)).isoformat()
        db.execute('INSERT OR REPLACE INTO research_cache VALUES (?,?,?,?)',(scope,topic,json.dumps(value),expires))
        db.execute('DELETE FROM research_cache WHERE expires<=?',(now(),))
        return {'stored':True,'expires':expires}


OUTCOMES = '''CREATE TABLE IF NOT EXISTS tool_outcomes(tool TEXT PRIMARY KEY, passed INTEGER,
 failed INTEGER, passed_seconds REAL);'''


def note_outcome(name, seconds, passed):
    if name not in {x[0] for x in STACK} | {'hyperframes'} or not math.isfinite(seconds) or not 0<=seconds<=3700:
        raise ValueError('Outcome requires a known local tool and bounded measured time.')
    with connect(write=True) as db:
        db.execute(OUTCOMES)
        db.execute('''INSERT INTO tool_outcomes VALUES (?,?,?,?) ON CONFLICT(tool) DO UPDATE SET
             passed=passed+excluded.passed,failed=failed+excluded.failed,passed_seconds=passed_seconds+excluded.passed_seconds''',
             (name,int(passed),int(not passed),seconds if passed else 0))


def tools(capability=None):
    from pathlib import Path

    from studio_memory import ROOT
    hf = os.environ.get('HYPERFRAMES_CLI_ENTRY')
    stack=[*STACK, ('hyperframes','html-render','Apache-2.0',lambda:bool(shutil.which('node') and
                (Path(hf).is_file() if hf else (ROOT/'.runtime/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs').is_file())))]
    with connect(write=True) as db:
        db.execute(OUTCOMES)
        scores={r['tool']:dict(r) for r in db.execute('SELECT * FROM tool_outcomes')}
    result=[]
    for name,task,license_name,probe in stack:
        if capability and task!=capability:
            continue
        obs=scores.get(name)
        result.append({'name':name,'capability':task,'license':license_name,'discovered':probe(),
                       'requires_remote':False,'credit_cost':0,'observed_performance':obs})
    result.sort(key=lambda t:(not t['discovered'], -(t['observed_performance'] or {}).get('passed',0),
                              (t['observed_performance'] or {}).get('failed',0)))
    if not capability:
        result.append({'name':'vidiq','requires_remote':True,'credit_cost':'check live schema; explicit consent','default':False})
    return result
