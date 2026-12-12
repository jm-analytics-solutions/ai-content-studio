"""Synthetic end-to-end media exercise. Uses existing Pillow/FFmpeg/HyperFrames and supplied local GSAP.

Usage: <media-python> tests/acceptance/media_rehearsal.py <reviewed-gsap.min.js>
Optional HyperFrames runtime variables come from the already installed environment.
Only disposable outputs are created; approval clicks are simulated by the harness.
"""
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import studio_workspace as workspace
from studio_campaign import action, review
from studio_context import event, set_context
from studio_memory import save, search, set_learning
from studio_research import research_cache, tools


def physical_used():
    if os.name!='nt': return None
    class Memory(ctypes.Structure):
        _fields_=[('size',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ('total','free','a','b','c','d','e')]
    m=Memory();m.size=ctypes.sizeof(m)
    return m.total-m.free if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else None


def main(gsap):
    scratch=Path(tempfile.mkdtemp(prefix='ACS gift rehearsal '))
    os.environ['ACS_DATA_HOME']=str(scratch/'private')
    os.environ['AI_CONTENT_STUDIO_ROOT']=str(ROOT)
    os.environ['HYPERFRAMES_NO_TELEMETRY']='1';os.environ['DO_NOT_TRACK']='1'
    media=scratch/'photos';media.mkdir()
    for i,name in enumerate(('gift-front','gift-close','card')):
        image=Image.new('RGB',(360,640),('#242138','#1e3940','#27223e')[i]);d=ImageDraw.Draw(image)
        d.rounded_rectangle((36,156,325,468),radius=18,fill='#efadb8')
        if i!=2:
            d.rounded_rectangle((204,245,273,337),radius=30,outline='#fff4e8',width=14)
            d.rounded_rectangle((77,220,223,364),radius=23,fill='#fff4e8')
            d.ellipse((77,206,222,239),fill='#e8b1a6',outline='#fff4e8',width=3)
            if i==1:d.text((102,274),'TU MENSAJE',fill='#421b32')
        else:
            d.rounded_rectangle((85,201,275,382),radius=10,fill='#fff4e8');d.text((105,278),'PARA TI',fill='#421b32')
        image.save(media/(name+'.png'))
    ff=shutil.which('ffmpeg'); assert ff
    subprocess.run([ff,'-v','error','-loop','1','-i',str(media/'gift-close.png'),'-t','3','-r','24','-an',
                    '-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(media/'detail.mp4')],check=True,cwd=scratch)
    def av(*args):
        result=subprocess.check_output([sys.executable,str(ROOT/'tools/av.py'),*map(str,args)],cwd=scratch,encoding='utf-8',timeout=90)
        return json.loads(result)
    first=av('inspect',media,'--cache');second=av('inspect',media,'--cache')
    selected=av('select',media,'--output',scratch/'selection.json')
    av('collage',media,'--columns','3','--output',scratch/'selection.jpg')
    assert first['cache_hits']==0 and second['cache_hits']==selected['ranked']==4
    save('brand:demo','name','Demo Studio','explicit','fixture','Fictional brand','setup')
    report=json.loads((ROOT/'examples/commercial-synthetic/research.json').read_text(encoding='utf-8'))
    today = datetime.now(UTC).date()
    if not timedelta(0)<=today-date.fromisoformat(report['as_of'])<=timedelta(days=7):
        report={'question':'Cache plumbing only','market':'ES','as_of':today.isoformat(),
                'findings':[{'kind':'hypothesis','claim':'A rehearsal can reuse a synthetic handoff','limitation':'No market evidence'}]}
    assert not research_cache('demo','valentin',market='ES')['hit']
    research_cache('demo','valentin',report)
    assert research_cache('demo','valentin',market='ES')['hit']
    layout=workspace.plan(scratch/'Delivery','en')
    project=workspace.locations(layout,'demo','valentin')['editable']
    workspace.prepare_internal(Path(layout['root']))
    assets=project/'assets';assets.mkdir(parents=True)
    shutil.copy2(gsap,assets/'gsap.min.js')
    ranked=[Path(row['path']) for row in selected['top']]
    shutil.copy2(media/'gift-front.png',assets/'photo0.png')
    shutil.copy2(next(p for p in ranked if p.suffix=='.mp4'),assets/'clip.mp4')
    shutil.copy2(media/'card.png',assets/'end-card.png')
    subprocess.run([ff,'-v','error','-f','lavfi','-i','sine=frequency=392:duration=3','-af','afade=d=0.25,afade=t=out:st=2.6:d=0.4,volume=0.4',str(assets/'tone.wav')],check=True,cwd=scratch)
    def index(width,ease):
        (project/'index.html').write_text(f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><script src="assets/gsap.min.js"></script>
<style>body{{margin:0}} #root{{position:relative;width:360px;height:640px;overflow:hidden;background:#27223e;color:#fff4e8;font:bold 20px Arial}} .photo{{position:absolute;inset:0;width:360px;height:640px}} #logo{{position:absolute;left:40px;top:66px}} #copy,#closing{{position:absolute;left:45px;bottom:108px;max-width:270px}} </style></head>
<body><div id="root" data-composition-id="gifts" data-width="360" data-height="640" data-duration="3">
<img id="gift-a" class="clip photo" data-start="0" data-duration="3" data-track-index="0" src="assets/photo0.png" alt="">
<video id="image-b" class="clip photo" data-start="0.85" data-duration="1.35" data-track-index="1" muted src="assets/clip.mp4"></video>
<img id="card" class="clip photo" data-start="2.2" data-duration="0.8" data-track-index="1" src="assets/end-card.png" alt="">
<div id="logo" class="clip" data-start="0" data-duration="3" data-track-index="2" style="font-size:{width}px">DEMO STUDIO</div>
<div id="copy" class="clip" data-start="0" data-duration="2.2" data-track-index="3">Un detalle con vuestra historia</div>
<div id="closing" class="clip" data-start="2.2" data-duration="0.8" data-track-index="3">Elige tu mensaje</div>
<audio id="tone" class="clip" data-start="0" data-duration="3" data-track-index="4" src="assets/tone.wav"></audio></div>
<script>const tl=gsap.timeline({{paused:true}});tl.fromTo('#image-b',{{opacity:0}},{{opacity:1,duration:{ease},ease:'sine.inOut'}},1.3);window.__timelines={{gifts:tl}};</script></body></html>''',encoding='utf-8')
    def campaign(op,rev=None,**kwargs): return action(op,'demo','valentin',rev,**kwargs)
    def render(op,rev):
        baseline=physical_used(); peak=[baseline]
        stop=threading.Event()
        def measure():
            while not stop.wait(.15):
                sample=physical_used()
                if sample is not None: peak[0]=max(sample,peak[0] or 0)
        thread=threading.Thread(target=measure);thread.start()
        try: result=campaign(op,rev)
        finally: stop.set();thread.join()
        return {'seconds':result['render_seconds'],'system_used_peak_delta_mib':round((peak[0]-baseline)/1024**2) if baseline else None,
                'visible':result['current_files'][op], 'archive':result[f'{op}_path']}
    board = scratch/'board-cells'; board.mkdir()
    for i, (src, note) in enumerate(((assets/'photo0.png', '01  OPEN WITH THE PRODUCT'),
                                    (media/'gift-close.png', '02  REVEAL THE DETAIL'),
                                    (media/'gift-close.png', '03  KEEP THE TEXT CLEAR'),
                                    (media/'card.png', '04  END WITH ONE MESSAGE')), 1):
        with Image.open(src) as source:
            cell = source.convert('RGB')
            pen = ImageDraw.Draw(cell)
            pen.rectangle((24, 510, 336, 570), fill='#242138')
            pen.text((35, 535), note, fill='#fff4e8')
            cell.save(board/f'{i:02}.png')
    av('collage',board,'--columns','4','--cell-width','180','--cell-height','320','--output',project/'storyboard.jpg')
    index(44,.16)
    script='Show the shape, then the gift detail; finish with one line.'
    campaign('draft',script=script,project=project,layout=layout)
    assert Path(review('approve-script','demo','valentin',1)['storyboard']) == project/'storyboard.jpg'
    try: campaign('preview',1)
    except ValueError as exc: assert 'approve' in str(exc)
    else: raise AssertionError('The unapproved preview was not blocked.')
    campaign('approve-script',1,confirmed=True);r1=render('preview',1)
    set_learning(True);set_context(True)
    event('El logo está demasiado grande y prefiero transiciones más suaves.','terminal','r1',focused=True)
    assert search('brand:demo','transitions')[0]['content']=='soft' and not search('brand:demo','logo')
    originals={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in media.iterdir()}
    index(23,.65);assert campaign('draft',script=script,project=project)['rev']==2
    assert not Path(r1['visible']).exists() and Path(r1['archive']).is_file()
    campaign('approve-script',2,confirmed=True);r2=render('preview',2)
    campaign('approve-preview',2,confirmed=True);final=render('final',2)
    assert campaign('final',2)['reused'] is True
    assert campaign('guard',2)['missing_views']==[]
    checked=av('validate',final['visible'],'--strict')
    assert originals=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in media.iterdir()}
    evidence = av('frames',final['visible'],'--output',scratch/'qc','--samples','4','--width','240')
    av('collage',scratch/'qc','--columns','4','--cell-width','240','--cell-height','426','--output',scratch/'render-review.jpg')
    assert evidence['frames']==4 and checked['perceptual_review']=='pending'
    with Image.open(scratch/'qc/frame_0001.jpg') as opening, Image.open(scratch/'qc/frame_0004.jpg') as closing:
        # This region is backdrop beside the opening mug but light paper on the closing card.
        start_color = opening.getpixel((172, 225))
        end_color = closing.getpixel((172, 225))
        assert sum(abs(a-b) for a,b in zip(start_color,end_color,strict=True)) > 65, 'Closing card is missing.'
    print(json.dumps({'artifacts':str(scratch),'media_selected':2,'cache_hits':4,'research_hits':1,'render_count':3,
                      'storyboard_panels':4,'review_times':[row['seek_s'] for row in evidence['samples']],
                      'timing':{'preview1':r1,'preview2':r2,'final':final},'media':checked,'tools':tools('html-render')},ensure_ascii=True,indent=2))


if __name__=='__main__': main(Path(sys.argv[1]).resolve())
