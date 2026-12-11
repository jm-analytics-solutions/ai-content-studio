"""Local hardware probes and account-free synthetic fixture rendering."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CPU = 'libx264'


def executable(root, paths, name):
    value = os.environ.get(name.upper()) or paths.get(name) or name
    if '/' in value or '\\' in value:
        return str(root / value)
    return shutil.which(value)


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
