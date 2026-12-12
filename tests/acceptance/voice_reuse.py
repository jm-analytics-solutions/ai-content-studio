"""Offline benchmark. Run with the existing media Python, a clean baseline and the pinned model directory."""
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import studio_assets as assets
import studio_memory as memory


def measure(baseline, folder):
    pin=json.loads((ROOT/'models/manifest.json').read_text(encoding='utf-8'))['kokoro_onnx']
    files={'model':str(folder/pin['onnx_model']),'voices':str(folder/pin['voice_pack'])}
    for key,expected in [('model','onnx_sha256'),('voices','voice_pack_sha256')]:
        with Path(files[key]).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=pin[expected]:
                raise ValueError('Use the published, pinned model and voice pack.')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        os.environ['ACS_DATA_HOME']=str(base/'state')
        os.environ['AI_CONTENT_STUDIO_ROOT']=str(base)
        (base/'config.json').write_text(json.dumps({'paths':{'kokoro_'+k:v for k,v in files.items()}}),encoding='utf-8')
        memory.set_learning(True)
        profile=dict(engine='kokoro-onnx',engine_version=importlib.metadata.version('kokoro-onnx'),
                     model=pin['onnx_model'],revision=pin['model_release_tag'],voice_id='ef_dora',origin='original',
                     language='es',style='neutral',rights='Local synthetic fixture',parameters={'speed':1.0})
        assets.manage('draft','demo','voice',record=dict(name='Narration',kind='voice',profile=profile,source='Synthetic test',files=files))
        assets.manage('approve','demo','voice',1,confirmed=True)
        lines=['Esta es una prueba.', 'Un círculo azul.', 'Hasta mañana.']
        results={}
        for name,root in [('baseline',baseline),('candidate',ROOT)]:
            calls=0
            started=time.perf_counter()
            timings=[]
            def run(*args,root=root):
                nonlocal calls
                calls+=1
                return json.loads(subprocess.check_output([sys.executable,str(root/'tools/av.py'),*map(str,args)],
                                                          encoding='utf-8',timeout=120,cwd=base))
            durations=[]
            previous=[]
            resources=[]
            for rev,end in enumerate(('Hasta mañana.','Nos vemos pronto.')):
                lines[-1]=end
                if name=='baseline':
                    # Best incremental baseline: caller already knows the first two phrases can be kept.
                    rows=[run('voice','--text',line,'--voice','ef_dora','--output',base/f'test-{rev}-{i}.wav')
                          for i,line in enumerate(lines if not rev else lines[-1:])]
                else:
                    file=base/'lines.json'
                    file.write_text(json.dumps(lines),encoding='utf-8')
                    batch=run('lines','demo','voice',1,file)
                    assert [row['reused'] for row in batch['lines']]==[bool(rev),bool(rev),False]
                    resources.append(batch['resources'])
                    checksums=[hashlib.sha256(Path(row['path']).read_bytes()).hexdigest() for row in batch['lines']]
                    if rev:
                        assert previous[:2]==checksums[:2] and previous[-1]!=checksums[-1]
                    previous=checksums
                    rows=[row for row in batch['lines'] if not row['reused']]
                durations.extend(row['duration_s'] for row in rows)
                timings.append(round(time.perf_counter()-started,3))
            results[name]=dict(calls=calls,elapsed_s=timings,durations=durations,workers=resources or None)
        # Separate inference sessions need not be sample-identical. Report, don't hide, timing drift.
        delta=[round(abs(a-b),4) for a,b in zip(results['baseline']['durations'],results['candidate']['durations'],strict=True)]
        print(json.dumps(results | {'duration_delta_s':delta,'listen':'pending'}),flush=True)
        assert len(delta)==4 and max(delta)<1/30, 'At least one frame drift: realign to the generated track.'


if __name__=='__main__':
    measure(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
