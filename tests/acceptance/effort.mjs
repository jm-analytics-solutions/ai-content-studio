import assert from 'node:assert/strict';
import { effort, phase } from '../../adapters/pi/effort.mjs';

const model={reasoning:true,id:'fixture',provider:'loopback'};
const ctx={model,hasUI:true,ui:{confirm:async()=>true,notify:()=>{}}};
const handlers={}, calls=[];
let level='medium';
const pi={
  registerCommand:(id,c)=>handlers[id]=c.handler,
  on:(id,fn)=>handlers[id]=fn,
  getThinkingLevel:()=>level,
  setThinkingLevel:n=>{ calls.push(n); level=n; handlers.thinking_level_select({level:n}); },
};
const run=effort(pi);
assert.equal(phase('Organiza la carpeta de vídeos'),'mechanical');
assert.equal(phase('Animación compleja para vídeo'),'creative');
run('storyboard',model);
assert.deepEqual(calls,[]);
await handlers['acs-adaptive']('on',ctx);
run('metadata',model);
run('guion con esfuerzo bajo',model);
run('guion',{reasoning:false});
assert.deepEqual(calls,[]);
run('storyboard',model);
run('animation',model);
handlers.agent_end();
assert.deepEqual(calls,['high','medium']);
run('guion',model);
pi.setThinkingLevel('low');
handlers.agent_end();
assert.equal(level,'low');
const unsupported=effort({...pi,setThinkingLevel:undefined});
await handlers['acs-adaptive']('on',ctx);
unsupported('complex animation',model);
assert.equal(level,'low');
// The same synthetic prompt, tool fixture and acceptance check apply at every effort.
// This measures routing only. Never count fixture requests as provider tokens or quality.
const scenarios = [
  ['product','Crea un vídeo sencillo del producto sintético','keep','3 s / visible closing card'],
  ['character','Crea otro vídeo de mi personaje con su voz','creative','same character, voice and geometry'],
  ['animation','Diseña la animación compleja del vídeo','creative','word triggers, no mouth motion over gaps'],
  ['carousel','Plan a campaign carousel','keep','four panels, readable CTA'],
  ['revision','Cambia solo el cierre del vídeo','keep','reused phrase hashes'],
  ['organization','Organiza la carpeta de vídeos','mechanical','original hashes and idempotent views'],
  ['recovery','El vídeo volvió a fallar','creative','verified bounded fallback'],
];
for (const [task,prompt,category,acceptance] of scenarios) {
  for (const requested of ['low','medium','high']) {
    level=requested;
    const start=effort(pi);
    await handlers['acs-adaptive']('on',ctx);
    assert.equal(phase(prompt),category);
    start(prompt,model);
    assert.equal(level,category==='creative'?'high':requested);
    handlers.agent_end();
    assert.equal(level,requested);
    if (process.argv.includes('--matrix')) console.log(JSON.stringify({
      task,prompt,acceptance,provider:null,model:null,version:null,requested,mode:'routing-only',
      input:null,output:null,reasoning:null,cacheRead:null,providerCost:null,tools:null,errors:null,retries:null,
      renders:null,elapsedSeconds:null,technicalQuality:null,creativeQuality:null,humanCorrections:null,
    }));
  }
}
if (!process.argv.includes('--matrix')) console.log('effort: OK (7 scenarios x 3 starting levels)');
