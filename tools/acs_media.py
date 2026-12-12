"""Local hardware probes and account-free synthetic fixture rendering."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CPU = 'libx264'


def runtime_path(root, paths, name):
    """Resolve existing local runtimes. An explicit but invalid override is not replaced silently."""
    env = {'python': ('HYPERFRAMES_PYTHON',), 'whisper_cli': ('HYPERFRAMES_WHISPER_PATH',),
           'hyperframes_cli': ('HYPERFRAMES_CLI_ENTRY',), 'hyperframes_cache': ('HYPERFRAMES_CACHE_DIR',),
           'ffmpeg': ('FFMPEG', 'HYPERFRAMES_FFMPEG_PATH'), 'ffprobe': ('FFPROBE', 'HYPERFRAMES_FFPROBE_PATH')}
    value = next((os.environ[k] for k in env.get(name, ()) if os.environ.get(k)), None) or paths.get(name)
    bin_names = {'ffmpeg', 'ffprobe', 'python', 'node', 'whisper_cli'}
    if value:
        p = Path(value).expanduser()
        if name in bin_names and not p.is_absolute() and p.name == str(value):
            return shutil.which(str(value))
        p = (root / p).resolve()
        if name == 'qwen_model':
            return str(p) if p.is_dir() and (p/'config.json').is_file() and any(p.glob('*.safetensors')) else None
        if name == 'hyperframes_cache':
            return str(p)
        return str(p) if p.is_file() and (name not in bin_names or os.access(p,os.X_OK)) else None
    if name in {'ffmpeg', 'ffprobe', 'node'}:
        return shutil.which(name)
    if name == 'hyperframes_cache':
        return str(Path.home() / '.cache' / 'hyperframes')
    candidates = {
        'python': [root / 'tools/.venv/Scripts/python.exe', root / 'tools/.venv/bin/python', Path(sys.executable)],
        'whisper_cli': [root / 'bin/whisper/Release/whisper-cli.exe', root / 'bin/whisper/whisper-cli'],
        'hyperframes_cli': [root / 'node_modules/hyperframes/bin/hyperframes.mjs',
                            root / '.runtime/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs'],
        'kokoro_model': [root / 'models/kokoro/kokoro-v1.0.int8.onnx'],
        'kokoro_voices': [root / 'models/kokoro/voices-v1.0.bin'],
    }
    return next((str(p) for p in candidates.get(name, ()) if p.is_file() and (name not in bin_names or os.access(p,os.X_OK))), None)


def executable(root, paths, name):
    return runtime_path(root, paths, name)


@contextlib.contextmanager
def exclusive(path):
    """Kernel-owned lock: an interrupted process cannot strand the next run."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError('Another Studio job holds this resource; wait for it to finish.') from error
        yield


def usage(start, cpu):
    """Self only: never label system load or a child process as this worker's RSS."""
    peak=None
    with contextlib.suppress(ImportError,AttributeError,OSError):
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[('size',wintypes.DWORD),('faults',wintypes.DWORD),('peak',ctypes.c_size_t),
                          ('rest',ctypes.c_size_t*7)]
            counters=Counters()
            if ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1),ctypes.byref(counters),ctypes.sizeof(counters)):
                peak=counters.peak
        else:
            import resource
            peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)
    return {'elapsed_s':round(time.perf_counter()-start,3),'worker_cpu_s':round(time.process_time()-cpu,3),
            'worker_peak_rss_bytes':peak,'vram_allocated_peak':None,'vram_reserved_peak':None}


def physical_hardware():
    cores, installed_ram, drive = None, None, 'unknown'
    try:
        if sys.platform == 'win32':
            cmd = ['powershell.exe','-NoProfile','-NonInteractive','-Command',
                   '$cpu=Get-CimInstance Win32_Processor; '
                   '$ram=Get-CimInstance Win32_PhysicalMemory; '
                   '$drive=Get-Partition -DriveLetter ((Get-Location).Drive.Name) | Get-Disk -ErrorAction SilentlyContinue; '
                   '$disks=@(Get-PhysicalDisk -ErrorAction SilentlyContinue | Where-Object { $_.UniqueId -and $_.UniqueId -eq $drive.UniqueId }); '
                   '@{cores=($cpu|Measure-Object NumberOfCores -Sum).Sum; ram=($ram|Measure-Object Capacity -Sum).Sum; media=[string]($disks | Select-Object -First 1 -ExpandProperty MediaType)} | ConvertTo-Json -Compress']
            data = json.loads(subprocess.check_output(cmd, timeout=12, text=True, stderr=subprocess.DEVNULL))
            cores, installed_ram, drive = data['cores'], data['ram'], data['media'] or 'unknown'
        elif sys.platform == 'darwin':
            cores = int(subprocess.check_output(['sysctl','-n','hw.physicalcpu'], timeout=3))
            installed_ram = int(subprocess.check_output(['sysctl','-n','hw.memsize'], timeout=3))
        elif sys.platform.startswith('linux'):
            pairs = set()
            for block in Path('/proc/cpuinfo').read_text().split('\n\n'):
                fields = dict(tuple(part.strip() for part in line.split(':',1)) for line in block.splitlines() if ':' in line)
                if 'physical id' in fields and 'core id' in fields:
                    pairs.add((fields['physical id'], fields['core id']))
            cores = len(pairs) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return cores, installed_ram, drive


def benchmark(ffmpeg, gpu=False):
    results = {}
    for encoder in (CPU, 'h264_nvenc', 'h264_qsv', 'h264_amf', 'h264_videotoolbox') if gpu else (CPU,):
        start = time.perf_counter()
        try:
            p = subprocess.run([ffmpeg,'-nostdin','-v','error','-f','lavfi','-i','testsrc2=s=1280x720:r=30',
                                '-frames:v','30','-an','-pix_fmt','yuv420p','-c:v',encoder,'-threads','2','-f','null','-'],
                               capture_output=True, text=True, timeout=12, check=False)  # probe: returncode decides the backend
            results[encoder] = {'ok':p.returncode == 0, 'seconds':round(time.perf_counter()-start,3),
                                'error': None if p.returncode == 0 else p.stderr.strip().splitlines()[-4:]}
        except (OSError, subprocess.SubprocessError) as exc:
            results[encoder] = {'ok':False,'error':str(exc)}
    # Software is the portable default; explicit GPU testing only picks working backends.
    candidates = [x for x in results if x != CPU and results[x]['ok']]
    chosen = min(candidates, key=lambda x: results[x]['seconds']) if candidates else (CPU if results[CPU]['ok'] else None)
    return {'encoder':chosen, 'cpu_fallback': results[CPU]['ok'], 'results':results}


def demo(root, paths, output):
    ff = executable(root, paths, 'ffmpeg')
    fp = executable(root, paths, 'ffprobe')
    if not ff or not fp:
        raise ValueError('Install FFmpeg and FFprobe before running the demo.')
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != '.mp4' or target.exists():
        raise ValueError('Use a new .mp4 output path; existing files are not overwritten.')
    target.parent.mkdir(parents=True, exist_ok=True)
    # All imagery and sound originate in these lavfi expressions; no fonts or external media.
    filters = (
        '[0:v]drawbox=x=24:y=34:w=312:h=572:color=0x20304e:t=fill,'
        'drawbox=x=48:y=68:w=108:h=9:color=0x78edc0:t=fill,'
        "drawbox=x=48:y=515:w=82:h=12:color=0x78edc0:t=fill:enable='gte(t,0)',"
        "drawbox=x=138:y=515:w=82:h=12:color=0x78edc0:t=fill:enable='gte(t,1)',"
        "drawbox=x=228:y=515:w=82:h=12:color=0x78edc0:t=fill:enable='gte(t,2)'[bg];"
        "[bg][1:v]overlay=x=60:y=158,format=yuv420p[v];"
        '[2:a][3:a]amix=inputs=2,volume=0.36,afade=t=in:d=0.15,afade=t=out:st=2.65:d=0.35[a]'
    )
    subprocess.run([ff,'-nostdin','-v','error','-n','-f','lavfi','-i','color=c=0x101a2b:s=360x640:r=30:d=3',
                    '-f','lavfi','-i','testsrc2=s=240x310:r=30:d=3',
                    '-f','lavfi','-i','sine=frequency=330:sample_rate=48000:duration=3',
                    '-f','lavfi','-i','sine=frequency=495:sample_rate=48000:duration=3',
                    '-filter_complex',filters,'-map','[v]','-map','[a]','-c:v',CPU,'-threads','2',
                    '-c:a','aac','-movflags','+faststart',str(target)], check=True, timeout=60)
    data = json.loads(subprocess.check_output([fp,'-v','error','-show_format','-show_streams','-of','json',str(target)],timeout=15))
    v = next(x for x in data['streams'] if x['codec_type']=='video')
    a = next(x for x in data['streams'] if x['codec_type']=='audio')
    duration = float(data['format']['duration'])
    if (v['codec_name'], a['codec_name'], v['width'], v['height'], v['avg_frame_rate'], int(v['nb_frames'])) != ('h264','aac',360,640,'30/1',90) or abs(duration-3) > 0.1:
        raise RuntimeError('Unexpected demo format.')
    subprocess.run([ff,'-nostdin','-v','error','-xerror','-i',str(target),'-f','null','-'],check=True,timeout=30)
    audio = subprocess.run([ff,'-nostdin','-hide_banner','-i',str(target),'-vn','-af','volumedetect','-f','null','-'],capture_output=True,text=True,check=True,timeout=30)
    peak = next(float(line.split('max_volume:')[1].split()[0]) for line in audio.stderr.splitlines() if 'max_volume:' in line)
    if not -45 < peak < 0:
        raise RuntimeError(f'Demo audio peak is out of range: {peak} dBFS')
    return {'output':str(target),'duration_s':duration,'resolution':[360,640],'frames':90,'fps':30,'video':'h264','audio':'aac',
            'audio_peak_dbfs':peak,'decoded':True,'synthetic':True}
