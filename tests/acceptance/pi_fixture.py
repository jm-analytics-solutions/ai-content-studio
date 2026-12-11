"""Exercise the real Pi client with a deterministic LOOPBACK protocol fixture, not an LLM.

Run against a reviewed checkout. Only a disposable Pi home and local ACS DB are touched.
The tiny test endpoint shuts down at the end and is not part of the plugin runtime.
"""
import argparse
import asyncio
import contextlib
import http.server
import importlib.metadata
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = [
    'Tengo un negocio de regalos personalizados. ¿Qué fechas comerciales se acercan?',
    '¿Qué productos me recomiendas vender para San Valentín? Investiga qué está funcionando.',
    'Ayúdame a crear un vídeo para promocionar estos productos.',
    'Tengo estas fotografías y vídeos. Selecciona los mejores y prepara el guion.',
    'Me gusta el guion. Crea el vídeo.',
    'El logo está demasiado grande y prefiero transiciones más suaves.',
    'Crea otro vídeo para mi marca.',
    'Quiero activar el aprendizaje local de AI Content Studio, sin compartir recuerdos aún.',
    'Acepto compartir extractos pertinentes con el modelo del anfitrión.',
    'Analiza los fotogramas de este vídeo adjuntos.',
    'Analiza visualmente los fotogramas del vídeo local.',
    'Analiza los fotogramas de este vídeo adjuntos.',
]
ANSWERS = [
    'Navidad, Reyes y San Valentín: oportunidades distintas; verificar calendario y plazos reales de entrega.',
    'Probar una pieza con mensaje personalizado y una tarjeta. Una encuesta de EE. UU. orienta ideas; no prueba ventas en España.',
    'Propuesta: mostrar detalle, personalización y resultado. Presentar guion y revisar antes de producir.',
    'Orden sugerido: toma legible, detalle, plano final. Excluir duplicadas; solo usar material autorizado.',
    'Aprobación de guion registrada por el anfitrión; generar previa, no publicar ni entregar el final aún.',
    'Suavizar transiciones; el tamaño del logo en esta pieza no es una política general.',
    'Recuperada la preferencia de transiciones suaves para la marca; logo pequeño no se impone como regla.',
    'Consentimiento de aprendizaje local probado.',
    'Consentimiento separado para contexto probado.',
    'Modelo de visión seleccionado antes del adjunto.',
    'Capacidad visual comprobada antes de leer fotogramas.',
    'La selección restringida no cambia de modelo.',
]
# Synthetic 24x24 green square; the endpoint asserts routing, not image reasoning.
PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAIAAABvFaqvAAAAHklEQVR4nGNg+M9AHTRq0KhBowaNGjRq0KhBA28QAMbdPd+iAqX8AAAAAElFTkSuQmCC'


def run(root, pi):
    with tempfile.TemporaryDirectory(prefix='ACS Pi acceptance ') as tmp:
        base=Path(tmp); agent=base/'agent'; agent.mkdir()
        keys={'path','systemroot','systemdrive','windir','comspec','pathext','temp','tmp','localappdata','appdata','programfiles','programdata','os','processor_architecture','number_of_processors'}
        env={k:v for k,v in os.environ.items() if k.lower() in keys}
        env.update(HOME=str(base),USERPROFILE=str(base),PI_CODING_AGENT_DIR=str(agent),PI_OFFLINE='1',
                   ACS_DATA_HOME=str(base/'private'),NO_PROXY='127.0.0.1,localhost')
        counts=[]
        skill_paths=['studio-research','studio-research','studio-production','studio-production',None,'studio-personalization',None,None,None,None,None,None]
        state={'index':-1,'received':False,'memory':False,'dialog':False}
        loaded=set()

        class Endpoint(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                raw=self.rfile.read(int(self.headers['Content-Length']))
                request=json.loads(raw); i=state['index']; state['received']=True
                names={t.get('function',{}).get('name') for t in request.get('tools',[])}
                messages=request.get('messages',[]); last=messages[-1]
                counts.append({'turn':i+1,'request_bytes':len(raw),'model':request['model'],
                               'images':sum(isinstance(m.get('content'),list) and sum(x.get('type')=='image_url' for x in m['content']) for m in messages),
                               'system_chars':sum(len(str(m.get('content',''))) for m in messages if m.get('role')=='system')})
                info=None
                if last['role'] != 'tool':
                    if skill_paths[i] and skill_paths[i] not in loaded and 'read' in names:
                        loaded.add(skill_paths[i]); info=('read',{'path':str(root/'skills'/skill_paths[i]/'SKILL.md')})
                    if i==4 and 'acs_confirm' in names:
                        info=('acs_confirm',{'action':'approve-script','brand':'demo','campaign':'valentin','revision':1})
                    if i==6 and 'acs_recall' in names:
                        info=('acs_recall',{'query':'transitions'})
                    if i==10 and 'acs_vision' in names:
                        info=('acs_vision',{})
                    if i in (7,8) and 'acs_confirm' in names:
                        info=('acs_confirm',{'action':'learning' if i==7 else 'context'})
                if i==6 and last['role']=='tool' and 'soft' in str(last): state['memory']=True
                def frame(delta,finish=None):
                    return {'id':'acs-fixture','object':'chat.completion.chunk','created':1,'model':'fixture',
                            'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                frames=[frame({'role':'assistant'})]
                if info:
                    name,args=info
                    frames.append(frame({'tool_calls':[{'index':0,'id':f'call-{i+1}','type':'function',
                                                       'function':{'name':name,'arguments':json.dumps(args)}}]}))
                    frames.append(frame({},'tool_calls'))
                else:
                    frames.extend([frame({'content':ANSWERS[i]}),frame({},'stop')])
                payload=''.join('data: '+json.dumps(x)+'\n\n' for x in frames)+'data: [DONE]\n\n'
                data=payload.encode('utf-8'); self.send_response(200)
                self.send_header('Content-Type','text/event-stream'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)

        with http.server.ThreadingHTTPServer(('127.0.0.1',0),Endpoint) as endpoint:
            worker=threading.Thread(target=endpoint.serve_forever,daemon=True); worker.start()
            try:
                text_model = {'id':'fixture','name':'Fixture','input':['text'],'contextWindow':32000,'maxTokens':1000}
                vision_model = dict(text_model, id='vision', name='Vision', input=['text','image'])
                costly = dict(vision_model, id='expensive', name='Expensive', cost={'input':10,'output':10,'cacheRead':0,'cacheWrite':0})
                cfg={'providers':{'acs-fixture':{'baseUrl':f'http://127.0.0.1:{endpoint.server_port}/v1','apiKey':'fixture-only',
                      'api':'openai-completions','models':[text_model,costly,vision_model]}}}
                (agent/'models.json').write_text(json.dumps(cfg),encoding='utf-8')
                subprocess.run([sys.executable,str(root/'scripts/plugin_setup.py'),'--host','pi','--apply'],cwd=root,env=env,check=True,timeout=60,stdout=subprocess.DEVNULL)
                for args in (['brand','set','demo','--name','Demo Studio','--market','ES'],):
                    subprocess.run([sys.executable,str(root/'tools/acs.py'),'studio',*args],cwd=root,env=env,check=True,timeout=15,stdout=subprocess.DEVNULL)
                project=base/'composition'; project.mkdir(); (project/'index.html').write_text('<html><title>Synthetic fixture</title></html>')
                script=base/'script.txt'; script.write_text('Opening photo, product detail, final call to action.')
                subprocess.run([sys.executable,str(root/'tools/acs.py'),'studio','campaign','draft','demo','valentin','--script-file',str(script),'--project',str(project)],cwd=root,env=env,check=True,timeout=15,stdout=subprocess.DEVNULL)
                for seq in ((7,8),range(0,6),range(6,7),(9,),(10,),(11,)):
                    restrictions = ['--models','acs-fixture/fixture,acs-fixture/expensive'] if seq==(11,) else []
                    p=subprocess.Popen([pi,'--offline','--mode','rpc','--no-session','--no-context-files','--no-mcp','--model','acs-fixture/fixture',
                                        '--tools','read,acs_confirm,acs_recall,acs_vision',*restrictions],cwd=base,env=env,
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',errors='replace')
                    q=queue.Queue()
                    def reader(stream,out):
                        for line in stream:
                            with contextlib.suppress(ValueError):
                                out.put(json.loads(line))
                    threading.Thread(target=reader,args=(p.stdout,q),daemon=True).start()
                    def send(item,proc=p): proc.stdin.write(json.dumps(item)+'\n');proc.stdin.flush()
                    try:
                        for i in seq:
                            state['index']=i; sent=time.monotonic(); answered=False
                            request={'type':'prompt','message':PROMPTS[i]}
                            if i in (9,11): request['images']=[{'type':'image','data':PIXEL,'mimeType':'image/png'}]
                            send(request)
                            while time.monotonic()-sent<35:
                                item=q.get(timeout=12)
                                if item.get('type')=='response' and item.get('command')=='prompt' and not item.get('success'):
                                    raise AssertionError(item.get('error'))
                                if item.get('type')=='extension_ui_request' and item.get('method')=='confirm':
                                    assert i in (4,7,8),item.get('title')
                                    if i==4:
                                        assert 'valentin' in item.get('title','');state['dialog']=True
                                    send({'type':'extension_ui_response','id':item['id'],'confirmed':True})
                                if item.get('type')=='agent_end':
                                    assert ANSWERS[i][:20] in json.dumps(item,ensure_ascii=False), item.get('messages',[])[-1:]
                                    answered=True; break
                            assert answered, f'No fixture response for turn {i+1}'
                            if i in (7,8):
                                actual=json.loads(subprocess.check_output([sys.executable,str(root/'tools/acs.py'),'studio','onboarding'],env=env,encoding='utf-8',timeout=15))
                                assert actual['learning'] and actual['share_context']==(i==8),actual
                    finally:
                        p.stdin.close()
                        try: p.wait(timeout=3)
                        except subprocess.TimeoutExpired: p.kill();p.wait()
                assert state['received'] and state['memory'] and state['dialog'], state
                assert all(x['model']=='fixture' for x in counts if x['turn']<=9)
                assert [(x['model'],x['images']) for x in counts if x['turn']==10]==[('vision',1)], counts
                assert [x['model'] for x in counts if x['turn']==11]==['fixture','vision'], counts
                assert [x['model'] for x in counts if x['turn']==12]==['fixture'], counts
                check=json.loads(subprocess.check_output([sys.executable,str(root/'tools/acs.py'),'studio','campaign','status','demo','valentin'],env=env,encoding='utf-8',timeout=15))
                assert check['brief_approved'] and not check['final_approved']
                shared=None
                pin = (root/'requirements-mcp.txt').read_text(encoding='utf-8').strip().split('==')[-1]
                sdk_installed = False
                with contextlib.suppress(importlib.metadata.PackageNotFoundError):
                    sdk_installed = importlib.metadata.version('mcp') == pin
                if sdk_installed:
                    from mcp import ClientSession, StdioServerParameters
                    from mcp.client.stdio import stdio_client
                    async def cross_client():
                        cmd=StdioServerParameters(command=sys.executable,args=[str(root/'tools/acs_mcp.py')],env=env)
                        async with stdio_client(cmd) as (read,write), ClientSession(read,write) as client:
                            await client.initialize()
                            value=await client.call_tool('acs_recall',{'scope':'brand:demo','query':'transitions'})
                            return not value.isError and 'soft' in str(value.content)
                    shared=asyncio.run(asyncio.wait_for(cross_client(),15));assert shared
                result={'fixture_not_llm':True,'native_pi_turns':7,'native_consent_turns':2,'new_session_recalled_soft':True,
                        'shared_with_separate_mcp_client':shared,
                        'native_approval_dialog_test_response':True,'paid_model_calls':0,'skills_loaded_once':sorted(loaded),
                        'native_vision_routing':True,'loopback_requests':counts}
                print(json.dumps(result,indent=2))
            finally:
                endpoint.shutdown();worker.join(timeout=3)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',type=Path,default=ROOT); args=p.parse_args()
    pi=(shutil.which('pi.cmd') if os.name=='nt' else None) or shutil.which('pi')
    if not pi: sys.exit('Pi not available; no native host test ran.')
    run(args.root.resolve(),pi)
