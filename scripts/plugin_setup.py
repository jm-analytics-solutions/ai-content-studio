"""One reviewed entry point. Native hosts own their configuration and authentication."""
import argparse
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from acs_media import exclusive
from studio_cli import diagnostics


def agent_exe(agent):
    return (shutil.which(agent+'.cmd') if sys.platform=='win32' else None) or shutil.which(agent)


def run(cmd, *, capture=False, timeout=600):
    if sys.platform=='win32' and str(cmd[0]).lower().endswith(('.cmd','.bat')) and re.search(r'[&|<>^%!]',str(ROOT)):
        raise ValueError('Use a folder without shell metacharacters for native batch registration.')
    return subprocess.run(cmd,cwd=ROOT,check=True,capture_output=capture,text=True,encoding='utf-8',errors='replace',timeout=timeout)


def detect_host(requested):
    if requested != 'auto':
        return requested
    for variable,host in [('CODEX_THREAD_ID','codex'),('CLAUDE_CODE_ENTRYPOINT','claude'),('PI_CODING_AGENT_DIR','pi')]:
        if os.environ.get(variable):
            return host
    available=[agent for agent in ('pi','codex','claude') if agent_exe(agent)]
    return available[0] if len(available)==1 else 'terminal'


def install_host(host):
    exe=agent_exe(host)
    if host=='terminal':
        return 'terminal-only'
    if not exe:
        raise ValueError(f'{host} is not available. Install it through its official channel only if required.')
    if host=='pi':
        run([exe,'install',str(ROOT)])
        listing=run([exe,'list'],capture=True,timeout=30).stdout
        if os.path.normcase(str(ROOT)) not in os.path.normcase(listing):
            raise ValueError('Pi did not report this installation path.')
        return 'native-registration-listed'
    # Let the host manage its own settings. Never overwrite another marketplace with our name.
    listing=run([exe,'plugin','marketplace','list'],capture=True,timeout=30).stdout
    if re.search(r'\bacs-local\b',listing) and os.path.normcase(str(ROOT)) not in os.path.normcase(listing):
        raise ValueError('A marketplace named acs-local already exists. Review its source and remove or update it in the host first.')
    if not re.search(r'\bacs-local\b',listing):
        run([exe,'plugin','marketplace','add',str(ROOT)],timeout=120)
    verb='add' if host=='codex' else 'install'
    run([exe,'plugin',verb,'ai-content-studio@acs-local'],timeout=120)
    return 'native-command-succeeded; confirm discovery in a fresh host session'


def self_test():
    manifest=json.loads((ROOT/'plugin.json').read_text(encoding='utf-8'))
    skills=[p.parent.name for p in (ROOT/'skills').glob('*/SKILL.md')
            if f'name: {p.parent.name}\n' in p.read_text(encoding='utf-8')]
    if manifest['name']!='ai-content-studio' or not skills:
        raise ValueError('Incomplete plugin checkout.')
    from acs import config_for
    from acs_media import physical_hardware, runtime_path
    paths = config_for(ROOT).get('paths', {})
    cores,ram,drive=physical_hardware()
    result={'platform':platform.system(),'cores':cores,'threads':os.cpu_count(),
            'installed_ram_gib':round(ram/1024**3,1) if ram else None,'drive':drive,
            'free_gib':round(shutil.disk_usage(ROOT).free/1024**3,1),'skills':sorted(skills),'media_test':'not-run'}
    if runtime_path(ROOT,paths,'ffmpeg') and runtime_path(ROOT,paths,'ffprobe'):
        with tempfile.TemporaryDirectory(prefix='acs-install-check-') as tmp:
            probe=run([sys.executable,str(ROOT/'tools/acs.py'),'--root',str(ROOT),'demo','--output',str(Path(tmp)/'demo.mp4')],
                      capture=True,timeout=90)
            result['media_test']='local-encode-decode-passed' if json.loads(probe.stdout).get('decoded') else 'unverified'
    else:
        result['media_test']='blocked: FFmpeg/FFprobe not detected; research and memory still available'
    return result


def install_mcp():
    try: installed=importlib.metadata.version('mcp')=='1.30.0'
    except importlib.metadata.PackageNotFoundError: installed=False
    if not installed:
        venv=ROOT/'tools/.venv'
        exe=venv/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        if not exe.is_file(): run([sys.executable,'-m','venv',str(venv)])
        probe=subprocess.run([str(exe),'-c','import importlib.metadata as m; assert m.version("mcp")=="1.30.0"'],capture_output=True,check=False,timeout=20)  # returncode inspected
        if probe.returncode:
            run([str(exe),'-m','pip','--isolated','install','--index-url','https://pypi.org/simple','-r',str(ROOT/'requirements-mcp.txt')])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host',choices=('auto','terminal','pi','codex','claude'),default='auto')
    p.add_argument('--apply',action='store_true',help='Register the reviewed checkout through the selected native host and run a local smoke test')
    p.add_argument('--self-test',action='store_true',help='Run the local smoke test without registering')
    p.add_argument('--register-pi',action='store_true',help='Use native pi install under its current settings scope')
    p.add_argument('--unregister-pi',action='store_true',help='Use native pi remove; keep private state')
    p.add_argument('--install-mcp',action='store_true',help='Install the pinned official SDK into the local venv if missing')
    p.add_argument('--windows-media',choices=('media','images','voice','hyperframes','transcription','all'))
    args=p.parse_args()
    args.host=detect_host(args.host)
    if args.apply and (args.register_pi or args.unregister_pi):
        p.error('Choose --apply or the explicit Pi operation.')
    if args.register_pi and args.unregister_pi:
        p.error('Choose register or unregister.')
    if args.windows_media:
        pw=shutil.which('pwsh') or shutil.which('powershell.exe')
        if sys.platform!='win32' or not pw:
            p.error('Use INSTALL.md for the current OS.')
        run([pw,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'scripts/install.ps1'),'-Modules',args.windows_media])
    if args.install_mcp:
        with exclusive(ROOT/'.local/install.lock'):
            install_mcp()
    if args.register_pi or args.unregister_pi:
        pi=agent_exe('pi')
        if not pi: p.error('Pi is not on PATH. Install it separately using its official instructions.')
        run([pi,'install' if args.register_pi else 'remove',str(ROOT)])
    checks=self_test() if args.apply or args.self_test else None
    registration=install_host(args.host) if args.apply else 'unchanged'
    result=diagnostics()
    result['registration']=registration
    if checks is not None:
        result['setup_checks']=checks
    result['host']=args.host
    result['host_available']=args.host=='terminal' or agent_exe(args.host) is not None
    result['next']='Open a fresh chat in the same host; keep its provider and sign-in. Ask separately for learning and context consent.'
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    try:
        main()
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
        print(f'Setup blocked: {error}',file=sys.stderr)
        raise SystemExit(2) from error
