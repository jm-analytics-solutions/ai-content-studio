"""Local preferences and thin agent launchers; no credentials or provider calls here."""
import json
import re
import shutil
import subprocess
import sys

MODULES = ('media', 'images', 'voice', 'hyperframes', 'transcription')
AGENTS = ('terminal', 'pi', 'codex')
DEFAULTS = {'agent':'terminal', 'model_provider':'host', 'model':'', 'language':'es', 'brand':'', 'modules':['media','images']}
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,119}\Z')
BRAND = re.compile(r'[a-z0-9][a-z0-9-]{0,62}\Z')


def preferences(root):
    p = root / '.local/preferences.json'
    values = json.loads(p.read_text(encoding='utf-8')) if p.is_file() else {}
    return DEFAULTS | values


def configure(root, args):
    values = preferences(root)
    hints = {'agent':'Agent (terminal/pi/codex)', 'model_provider':'Model provider (host or Pi provider ID)',
             'model':'Model ID (- clears, Pi custom provider requires model)', 'language':'Idioma/language (es/en)',
             'brand':'Local brand slug (- clears)', 'modules':'Modules (comma separated)'}
    for key in DEFAULTS:
        value = getattr(args, key, None)
        if value is None and not args.non_interactive:
            old = values[key]
            shown = ','.join(old) if isinstance(old,list) else old
            value = input(f'{hints[key]} [{shown}]: ').strip() or None
        if value is not None:
            if key == 'modules':
                value = ['media', *(m.strip() for m in value.split(',') if m.strip() and m.strip() != 'media')]
                value = sorted(set(value))
            values[key] = '' if value == '-' and key in ('model','brand') else value
    validate(values)
    dest = root / '.local/preferences.json'
    dest.parent.mkdir(exist_ok=True)
    tmp = dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(values, indent=2) + '\n', encoding='utf-8')
    tmp.replace(dest)
    return values


def validate(values):
    if values['agent'] not in AGENTS or values['language'] not in ('es','en'):
        raise ValueError('Choose terminal/pi/codex and es/en.')
    if not isinstance(values['modules'], list) or set(values['modules']) - set(MODULES):
        raise ValueError(f'Valid modules: {", ".join(MODULES)}')
    if not ID.fullmatch(values['model_provider']) or (values['model'] and not ID.fullmatch(values['model'])):
        raise ValueError('Use native provider/model identifiers, never paste credentials.')
    if values['agent'] == 'pi' and values['model_provider'] != 'host' and not values['model']:
        raise ValueError('Set a model ID to select a Pi provider explicitly.')
    if values['agent'] != 'pi' and values['model_provider'] != 'host':
        raise ValueError('Manage the provider in the native agent; this launcher sets explicit providers only for Pi.')
    if values['brand'] and (not BRAND.fullmatch(values['brand']) or values['brand'] == 'template'):
        raise ValueError('Use a lowercase local brand slug, e.g. demo-studio.')


def agent_command(root, values, dry):
    validate(values)
    agent = values['agent']
    brand = values['brand']
    if brand and not (root / 'brands' / brand / 'brand.json').is_file():
        raise ValueError('Selected brand not found: copy brands/template/brand.example.json to brands/<slug>/brand.json and edit locally.')
    if agent == 'terminal':
        return {'agent':'terminal','commands':['Diagnosticar.cmd','Diagnosticar.cmd demo --output demo.mp4','Diagnosticar.cmd av --help']}
    executable = shutil.which(agent + '.cmd') if sys.platform == 'win32' else None
    executable = executable or shutil.which(agent)
    if not executable:
        raise ValueError(f'{agent} was not found on PATH; select terminal or install your own agent separately.')
    language = 'Spanish' if values['language']=='es' else 'English'
    prompt = f'Reply in {language}. Use only local tools unless separately authorized.'
    if brand:
        prompt += f' Local brand profile: brands/{brand}/brand.json. Do not copy it into Git or send it elsewhere.'
    cmd = [executable]
    if agent == 'pi':
        cmd += ['--no-mcp', '--skill', 'skills', '--append-system-prompt', 'adapters/pi/README.md', '--append-system-prompt', prompt]
        if values['model']:
            cmd += (['--provider',values['model_provider']] if values['model_provider'] != 'host' else []) + ['--model',values['model']]
    else:
        if values['model']:
            cmd += ['--model',values['model']]
        # Experimental: Codex reads its own configuration; no MCP guarantees here.
        cmd += ['--', prompt + ' Read adapters/codex/AGENTS.md and the applicable Studio skill.']
    if dry:
        return {'agent':agent, 'arguments':cmd[1:], 'requires_native_login_for_model_calls':True}
    return subprocess.call(cmd,cwd=root)
