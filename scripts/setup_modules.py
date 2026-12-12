"""Install pinned Python modules and checksum-verified public assets locally."""
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(url, path, sha):
    if path.is_file() and digest(path) == sha:
        print(f'Reusing {path.name}', flush=True)
        return
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('Downloads must be credential-free HTTPS URLs from the pinned manifest.')
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + '.part')
    if partial.is_symlink() or path.is_symlink():
        raise ValueError('Refusing linked download targets.')
    offset = partial.stat().st_size if partial.exists() else 0
    if offset and digest(partial)==sha:
        partial.replace(path)
        return
    print(f'Downloading {path.name}', flush=True)
    request=urllib.request.Request(url,headers={'Range':f'bytes={offset}-'} if offset else {})
    with urllib.request.urlopen(request,timeout=60) as source:  # nosec B310 - manifest HTTPS
        if urlsplit(source.geturl()).scheme!='https':
            raise ValueError('Unsafe download redirect.')
        append=source.status==206
        if append and not source.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
            raise RuntimeError('Invalid resume offset.')
        length=int(source.headers.get('Content-Length',0))
        if length>shutil.disk_usage(path.parent).free:
            raise OSError('Insufficient download space.')
        with partial.open('ab' if append else 'wb') as out:
            shutil.copyfileobj(source,out)
        if length and partial.stat().st_size < length + (offset if append else 0):
            raise OSError('Transfer interrupted; rerun to resume.')
    if digest(partial)!=sha:
        partial.unlink()
        raise RuntimeError(f'SHA-256 mismatch: {path.name}')
    partial.replace(path)


def main(modules):
    lock = ROOT / 'requirements-lock.txt'
    versions = dict(line.split('==', 1) for line in lock.read_text().splitlines() if '==' in line)
    packages = set()
    if 'images' in modules:
        packages.update(('pillow', 'numpy', 'opencv-python-headless'))
    if 'voice' in modules:
        packages.update(('numpy', 'soundfile', 'kokoro-onnx', 'onnxruntime'))
    if packages:
        if sys.version_info[:2]!=(3,13) or sys.prefix==sys.base_prefix or Path(sys.prefix).resolve()!=(ROOT/'tools/.venv').resolve():
            raise RuntimeError('Use the isolated Studio runtime, never the system or campaign environment.')
        pins = [f'{name}=={versions[name]}' for name in sorted(packages)]
        installed = {d.metadata['Name'].lower().replace('_', '-'): d.version for d in importlib.metadata.distributions()}
        if any(installed.get(name) != versions[name] for name in packages):
            subprocess.run([sys.executable, '-m', 'pip', '--isolated', '--disable-pip-version-check', '--cache-dir', str(ROOT/'.runtime/pip-cache'), 'install', '--index-url', 'https://pypi.org/simple', '-c', str(lock), *pins], check=True,timeout=1800)
        else:
            print('Reusing installed Python package versions.')
        subprocess.run([sys.executable, '-m', 'pip', 'check'], check=True,timeout=90)
        imports = ([] if 'images' not in modules else ['PIL','numpy','cv2']) + ([] if 'voice' not in modules else ['soundfile','kokoro_onnx','onnxruntime'])
        subprocess.run([sys.executable, '-c', '; '.join('import ' + name for name in imports)], check=True,timeout=90)

    manifest = json.loads((ROOT / 'models/manifest.json').read_text(encoding='utf-8'))
    if 'images' in modules:
        subprocess.run([sys.executable,'-c','import cv2,numpy as np; from PIL import Image; '
                        'a=np.asarray(Image.new("RGB",(4,4))); ok,b=cv2.imencode(".png",a); '
                        'assert ok and cv2.imdecode(b,1).shape==a.shape'],check=True,timeout=60)
    if 'voice' in modules:
        k = manifest['kokoro_onnx']
        base = f"{k['repository']}/releases/download/{k['model_release_tag']}"
        for file_key, hash_key in [('onnx_model','onnx_sha256'), ('voice_pack','voice_pack_sha256')]:
            name = k[file_key]
            download(f'{base}/{name}', ROOT / 'models/kokoro' / name, k[hash_key])
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable,str(ROOT/'tools/av.py'),'voice','--text','Prueba de audio.',
                            '--voice','ef_dora','--output',str(Path(tmp)/'test.wav')],check=True,timeout=120,
                           env=os.environ | {'AI_CONTENT_STUDIO_ROOT':str(ROOT)})
    if 'transcription' in modules:
        import platform
        if sys.platform != 'win32' or platform.machine().lower() not in ('amd64','x86_64'):
            raise RuntimeError('Automatic whisper.cpp installation is available for Windows x64 only.')
        w = manifest['whisper_cpp']
        name = w['release_asset']
        archive = ROOT / 'bin/whisper' / name
        exe = ROOT / w['executable_relative_path']
        download(f"{w['repository']}/releases/download/{w['release_asset_tag']}/{name}", archive, w['release_asset_sha256'])
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                path = Path(entry.filename)
                if path.parent.name == 'Release' and path.suffix.lower() in ('.exe','.dll'):
                    dest = exe.parent / path.name
                    if not dest.is_file() or dest.stat().st_size != entry.file_size:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with source.open(entry) as src, dest.open('wb') as out:
                            shutil.copyfileobj(src, out)
        subprocess.run([str(exe), '--help'], check=True, timeout=30,stdout=subprocess.DEVNULL)
        model_root = ROOT / '.runtime/hyperframes-cache/whisper/models'
        download(w['model_source'], model_root / 'ggml-small.bin', w['model_sha256'])
        import wave
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp)/'test.wav'
            with wave.open(str(sample),'wb') as wav:
                wav.setparams((1,2,16000,0,'NONE',''))
                wav.writeframes(bytes(32000))
            subprocess.run([str(exe),'-m',str(model_root/'ggml-small.bin'),'-f',str(sample),'-ng'],
                           check=True,timeout=120,stdout=subprocess.DEVNULL)
    local = ROOT / '.local/config.json'
    config = json.loads(local.read_text(encoding='utf-8')) if local.exists() else {}
    config['installed_modules'] = sorted(set(config.get('installed_modules', [])) | set(modules))
    for key in ('ffmpeg', 'ffprobe'):
        if detected := os.environ.get('ACS_DETECTED_' + key.upper()):
            config.setdefault('paths', {})[key] = detected
    if 'hyperframes' in modules:
        paths = config.setdefault('paths', {})
        detected = os.environ.get('ACS_DETECTED_HYPERFRAMES_CLI')
        if not detected or 'transcription' in modules:
            paths.setdefault('hyperframes_cache', '.runtime/hyperframes-cache')
        paths.setdefault('hyperframes_cli', detected or '.runtime/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs')
    if 'transcription' in modules:
        config.setdefault('paths', {}).setdefault('whisper_cli', w['executable_relative_path'])
    local.parent.mkdir(exist_ok=True)
    temp = local.with_suffix('.tmp')
    temp.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    temp.replace(local)


if __name__ == '__main__':
    sys.path.insert(0,str(ROOT/'tools'))
    from acs_media import exclusive
    with exclusive(ROOT/'.local/install.lock'):
        main(sys.argv[1:])
