import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';
import { Type } from 'typebox';
import { hook } from '../../hooks/launch.mjs';

const route = /ai content studio|\b(?:campaña|campaign|guion|storyboard|v[ií]deo|reel|locución|voiceover|collage)\b/i;
const standing = /^(para la marca|for brand)\s+.+,\s*(siempre prefiero|i always prefer) /i;
const correction = /prefiero transiciones|i prefer (?:softer|smoother) transitions|logo (?:está|es) demasiado grande|logo is too (?:big|large)/i;
const named = /(?:\b(?:para la marca|for brand|marca:)\s+|@brand:)([a-z0-9]+(?:-[a-z0-9]+)*)/i;

function bridge(request: object) {
  try { return JSON.parse(hook('pi', JSON.stringify({ request })) || '{"error":"Local bridge unavailable."}'); }
  catch { return {error:'Local bridge unavailable.'}; }
}
function reply(details: object) {
  return {content:[{type:'text' as const,text:JSON.stringify(details)}],details};
}
function display(text: unknown) {
  return String(text??'').replace(/[\x00-\x09\x0b-\x1f\x7f]/g,'').slice(0,1000);
}

export default function (pi: ExtensionAPI) {
  let focused=false;
  let brand: string|undefined;
  let attempted=new Set<string>();
  pi.on('session_start',()=>{focused=false; brand=undefined; attempted.clear();});
  pi.registerCommand('acs-status', {
    description: 'Check the local AI Content Studio plugin.',
    handler: async (_args, ctx) => ctx.ui.notify('AI Content Studio is ready. Say what you want to make or research.', 'info'),
  });
  pi.registerTool({
    name:'acs_recall',label:'Studio memory',description:'Recall the named brand’s short local memories, only with its context-sharing consent. Use only for relevant Studio work.',
    parameters:Type.Object({scope:Type.Optional(Type.String({maxLength:100})),query:Type.Optional(Type.String({maxLength:120}))}),
    async execute(_id,params) {return reply(bridge({action:'recall',...params}));},
  });
  pi.registerTool({
    name:'acs_confirm',label:'Studio confirmation',description:'Open a real user dialog for Studio learning, sharing context, or approving a presented script/preview revision. Call only when the user requests it. No provider, spend or publication rights.',
    parameters:Type.Object({action:Type.Union([Type.Literal('learning'),Type.Literal('context'),Type.Literal('approve-script'),Type.Literal('approve-preview')]),
      brand:Type.Optional(Type.String({maxLength:64})),campaign:Type.Optional(Type.String({maxLength:64})),revision:Type.Optional(Type.Integer({minimum:1}))}),
    async execute(_id,params,_signal,_update,ctx) {
      if (!ctx.hasUI) return reply({result:'human-review-required',hint:'An interactive host or human terminal is required.'});
      const {action,brand,campaign,revision}=params;
      if (action==='learning' || action==='context') {
        if (attempted.has(action)) return reply({result:'already-asked-this-turn'});
        attempted.add(action);
        const local=action==='learning';
        const accepted=await ctx.ui.confirm(local?'Remember creative preferences locally?':'Share short memories with the model used by this host?',
          local?'The Studio saves small, scoped preferences, not complete chats or secrets. You can pause, correct or delete them. This does not enable sharing.':'This is separate from local learning. Applicable excerpts can be sent to your current model and retained by the host.');
        return reply(bridge({action,accepted}));
      }
      if (!brand || !campaign || !revision) return reply({result:'present-the-exact-revision-first'});
      const args={stage:action,brand,campaign,revision};
      const state=bridge({action:'review',...args});
      if (state.error || !state.token || state.already_approved) return reply(state.already_approved?{result:'already-approved',revision}:{result:'review-unavailable'});
      if (attempted.has(state.token)) return reply({result:'already-asked-this-turn'});
      attempted.add(state.token);
      const accepted=await ctx.ui.confirm(`Approve ${display(campaign)} · r${revision}?`,action==='approve-script' ?
        `Confirm the script already shown in chat for a local preview only.\n\n${display(state.script)}` :
        `Confirm that you watched and approved this preview for final local export:\n${display(state.preview)}`);
      return reply(accepted?bridge({action:'approve',...args,token:state.token,accepted}):{result:'declined'});
    },
  });
  pi.on('input', (event,ctx) => {
    if (event.source === 'extension' || event.text.length > 4000) return;
    attempted.clear();
    const hit = named.exec(event.text);
    if (hit && (route.test(event.text) || correction.test(event.text))) brand=hit[1];
    if (standing.test(event.text) || (correction.test(event.text) && (focused || hit))) {
      hook('pi',JSON.stringify({prompt:event.text,ref:ctx.sessionManager.getSessionId(),retrieve:false,learn:true,focused,brand}));
    }
    focused=route.test(event.text) || (focused && correction.test(event.text));
    if (!focused) brand=undefined;
  });
  pi.on('before_agent_start', (event) => {
    if (event.messageType !== 'user' || event.prompt.length > 4000 || !route.test(event.prompt)) return;
    const output=hook('pi',JSON.stringify({prompt:event.prompt,focused,brand}));
    if (!output) return;
    try {
      const {context}=JSON.parse(output);
      if (typeof context==='string') return {message:{customType:'acs-context',content:context,display:false}};
    } catch { /* fail open */ }
  });
}
