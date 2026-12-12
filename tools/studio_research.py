"""Validate research handoffs and rank existing local tools; never fetch or spend."""
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from acs import config_for, memory_bytes, root_path
from acs_media import benchmark, runtime_path
from studio_adapt import known_brand
from studio_memory import clean, connect, learn_enabled, now, slug

PROFILES = {'eco':{'references':3,'concepts':1,'preview':'draft'},
            'balanced':{'references':5,'concepts':2,'preview':'draft'},
            'pro':{'references':8,'concepts':3,'preview':'draft'}}
OBSERVABLE={'primary','secondary','qualitative','hypothesis'}
STACK = [('ffmpeg','video','LGPL/GPL build-dependent'), ('pillow','image','HPND'),
         ('opencv','image-analysis','Apache-2.0'), ('kokoro','voice','MIT code / model separately licensed'),
         ('hyperframes','html-render','Apache-2.0'), ('qwen3-tts','voice','Check exact code and checkpoint terms'),
         ('whisper.cpp','transcription','MIT code / model separately licensed')]
MODULES = {'pillow':'PIL','opencv':'cv2','kokoro':'kokoro_onnx','qwen3-tts':'qwen_tts'}
MEDIA_COMMANDS = {'ffmpeg':['inspect --cache','frames --samples','validate'], 'pillow':['collage'],
                  'opencv':['quality','select'], 'sha256':['duplicates'], 'whisper.cpp':['transcribe','subtitles']}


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
    if name not in {x[0] for x in STACK} | MEDIA_COMMANDS.keys() or not math.isfinite(seconds) or not 0<=seconds<=3700:
        raise ValueError('Outcome requires a known local tool and bounded measured time.')
    with connect(write=True) as db:
        db.execute(OUTCOMES)
        db.execute('''INSERT INTO tool_outcomes VALUES (?,?,?,?) ON CONFLICT(tool) DO UPDATE SET
             passed=passed+excluded.passed,failed=failed+excluded.failed,passed_seconds=passed_seconds+excluded.passed_seconds''',
             (name,int(passed),int(not passed),seconds if passed else 0))


def inventory(root, paths, items):
    """Explicit local probe. Record evidence, not an assurance of model quality."""
    names=('ffmpeg','ffprobe','node','hyperframes_cli','whisper_cli','python','kokoro_model','kokoro_voices','qwen_model')
    locations={k:runtime_path(root,paths,k) for k in names}
    report={'checked':now(),'locations':locations,'versions':{},'errors':{},
            'hardware':{'logical_cpu':os.cpu_count(),'available_ram':memory_bytes(available=True),
                        'free_bytes':shutil.disk_usage(root).free},'tools':items}
    def probe(name,argv):
        if not all(argv):
            report['errors'][name]='missing'
            return None
        try:
            env=os.environ | {'HYPERFRAMES_NO_TELEMETRY':'1','HYPERFRAMES_NO_UPDATE_CHECK':'1',
                              'HYPERFRAMES_SKIP_SKILLS':'1','DO_NOT_TRACK':'1'}
            return subprocess.check_output(argv,stderr=subprocess.STDOUT,timeout=12,text=True,errors='replace',env=env).strip()
        except subprocess.CalledProcessError as e:
            report['errors'][name]=f'exit {e.returncode}: {e.output[-300:]}'
        except (OSError,subprocess.TimeoutExpired) as e:
            report['errors'][name]=type(e).__name__
        return None

    for name in ('ffmpeg','ffprobe','node','python','hyperframes_cli'):
        argv=[locations[name],'-version' if name in ('ffprobe','ffmpeg') else '--version']
        if name=='hyperframes_cli':
            argv.insert(0,locations['node'])
        response=probe(name,argv)
        if response:
            report['versions'][name]=response.splitlines()[0][:150]
    if locations['ffmpeg'] and 'ffmpeg' not in report['errors']:
        report['encoder_test']=benchmark(locations['ffmpeg'])
    packages=['kokoro-onnx','onnxruntime','numpy','soundfile','pillow','opencv-python-headless','qwen-tts','torch']
    code=('import importlib.metadata as m,json,sys; '
          'd={p.metadata["Name"].lower().replace("_","-"):p.version for p in m.distributions()}; '
          'print(json.dumps({n:d.get(n) for n in sys.argv[1:]}))')
    response=probe('dependencies',[locations['python'],'-c',code,*packages])
    deps=json.loads(response) if response else {}
    pins=dict(line.split('==',1) for line in (root/'requirements-lock.txt').read_text().splitlines() if '==' in line)
    report['dependencies']={k:{'version':v,'pin':pins.get(k),'matches_pin':v==pins[k] if k in pins else None}
                            for k,v in deps.items()}
    report['alternatives']={'qwen3-tts':'separately approved original voice only','gpu':'tested CPU encoder if available'}
    report['validation']='Only the encoder test runs inference-independent media; voice, transcription and rendering need real smoke tests.'
    with connect(write=True) as db:
        if learn_enabled(db):
            # Persist no paths or raw diagnostic strings, only environment-specific evidence.
            snapshot={'versions':report['versions'],'dependencies':deps,'checked':report['checked'],
                      'failed':sorted(report['errors']),'cpu':report.get('encoder_test',{}).get('cpu_fallback')}
            db.execute("INSERT OR REPLACE INTO settings VALUES ('runtime-check',?)",(json.dumps(snapshot),))
    return report


# Ordered by the user's goal, not by model size or a global quality score.
GOALS = {
    'audio-mix': ('video', ('ffmpeg',), 'Compare a short mix with quieter music at the same speech level.'),
    'narration': ('voice', ('kokoro',), 'Record one short line and check pronunciation and pacing.'),
    'expressive-voice': ('voice', ('kokoro','qwen3-tts'), 'Compare the same line for diction, emotion and continuity.'),
    'character-voice': ('voice', ('qwen3-tts','kokoro'), 'Design an original voice only if the character needs one.'),
    'subtitles': ('transcription', ('whisper.cpp',), 'Transcribe a short clip and check names and word timing.'),
    'video': ('html-render', ('hyperframes',), 'Render a short synthetic preview and verify picture and audio.'),
    'photos': ('image-analysis', ('opencv',), 'Check exposure and sharpness on a sample; review the creative choice separately.'),
}
SOURCES = {'ffmpeg':'https://ffmpeg.org/',
           'kokoro':'https://github.com/thewh1teagle/kokoro-onnx',
           'qwen3-tts':'https://github.com/QwenLM/Qwen3-TTS',
           'whisper.cpp':'https://github.com/ggml-org/whisper.cpp',
           'hyperframes':'https://github.com/heygen-com/hyperframes',
           'opencv':'https://opencv.org/'}


def recommend(goal):
    """Offer a small, path-free plan. No downloads, model loads or render benchmarks."""
    capability, choices, trial = GOALS[goal]
    detected = {item['name']:item for item in tools(capability)}
    root = root_path(None)
    paths = config_for(root).get('paths', {})
    def locate(name):
        return runtime_path(root,paths,name)

    options = []
    for name in choices:
        tool = detected[name]
        missing = []
        if not tool['discovered']:
            missing.append(MODULES.get(name,name)+' (check the selected environment)')
        model = None
        if name == 'kokoro':
            missing.extend(key for key in ('kokoro_model','kokoro_voices') if not locate(key))
            benefit = 'Lightweight local CPU narration; try an approved voice before adding another engine.'
        elif name == 'qwen3-tts':
            design = goal=='character-voice'
            variant = 'voice_design' if design else 'custom_voice'
            model = 'Qwen3-TTS-12Hz-1.7B-'+('VoiceDesign' if design else 'CustomVoice')
            benefit = ('Describe an original character voice without a reference recording.' if design else
                       'Test delivery instructions with preset voices if current narration sounds flat.')
            folder = locate('qwen_model')
            config = {}
            if folder:
                try:
                    config = json.loads((Path(folder)/'config.json').read_text(encoding='utf-8'))
                except (ValueError,OSError):
                    pass
            if not isinstance(config,dict) or (config.get('model_type'),config.get('tts_model_type'),config.get('tts_model_size')) != ('qwen3_tts',variant,'1b7'):
                missing.append(model+' (matching local weights not confirmed)')
        elif name=='whisper.cpp':
            cache=locate('hyperframes_cache')
            if not cache or not (Path(cache)/'whisper/models/ggml-small.bin').is_file():
                missing.append('small multilingual model in the configured cache')
            benefit='Generate local timed captions from speech, not a new voice.'
        elif name=='ffmpeg':
            benefit='Balance music and speech without recasting or regenerating the voice.'
        elif name=='hyperframes':
            missing.extend(key for key in ('ffmpeg','ffprobe') if not locate(key))
            benefit='Animate an editable composition and export a video.'
        else:
            benefit='Screen photographs for blur and exposure before choosing the final images.'
        options.append({'tool':name,'model':model,'benefit':benefit,'not_confirmed':missing,
                        'next':'check-existing-first' if missing else 'test-existing',
                        'integration':'external evaluation only' if name=='qwen3-tts' else 'built in',
                        'source':SOURCES[name],'license':tool['license']})
    return {'goal':goal,'options':options,'trial':trial,'available_ram_bytes':memory_bytes(available=True),
            'free_bytes_at_studio':shutil.disk_usage(root).free,
            'before_install':'Check existing environments, compatibility, GPU, download size and rights. Ask permission first.',
            'installed_nothing':True,'quality_verified':False}


def tools(capability=None, *, probe=False):
    root = root_path(None)
    paths = config_for(root).get('paths', {})
    selected = STACK if not capability else [row for row in STACK if row[1] == capability]
    if capability == 'media-review':
        selected = [(name,capability,license_name) for name,_,license_name in STACK if name in MEDIA_COMMANDS]
        selected += [('sha256',capability,'Python stdlib')]
    wanted = {name: MODULES[name] for name,_,_ in selected if name in MODULES}
    modules = {}
    python = runtime_path(root, paths, 'python')
    if wanted and python == sys.executable:
        modules = {name: importlib.util.find_spec(module) is not None for name, module in wanted.items()}
    elif wanted and python:
        try:
            code = 'import importlib.util,json,sys; print(json.dumps({k:bool(importlib.util.find_spec(v)) for k,v in json.loads(sys.argv[1]).items()}))'
            modules = json.loads(subprocess.check_output([python, '-c', code, json.dumps(wanted)], timeout=5))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    def found(*names):
        return all(runtime_path(root, paths, name) for name in names)
    availability = {'ffmpeg': lambda: found('ffmpeg','ffprobe'), 'hyperframes': lambda: found('node','hyperframes_cli'),
                    'whisper.cpp': lambda: found('ffmpeg','node','hyperframes_cli','whisper_cli'), 'sha256': lambda: True}
    with connect(write=True) as db:
        db.execute(OUTCOMES)
        scores={r['tool']:dict(r) for r in db.execute('SELECT * FROM tool_outcomes')}
    result=[]
    for name,task,license_name in selected:
        discovered = availability[name]() if name in availability else modules.get(name, False)
        result.append({'name':name,'capability':task,'license':license_name,'discovered':discovered,
                       'requires_remote':False,'credit_cost':0,'observed_performance':scores.get(name)})
        if capability == 'media-review':
            result[-1]['av_commands'] = MEDIA_COMMANDS[name]
            result[-1]['availability'] = 'Detected only; optional assets and semantic quality not verified.'
    result.sort(key=lambda t:(not t['discovered'], -(t['observed_performance'] or {}).get('passed',0),
                              (t['observed_performance'] or {}).get('failed',0)))
    if probe:
        return inventory(root,paths,result)
    if not capability:
        result.append({'name':'vidiq','requires_remote':True,'credit_cost':'check live schema; explicit consent','default':False})
    return result
