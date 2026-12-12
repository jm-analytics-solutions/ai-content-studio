import type { ExtensionAPI, ExtensionContext } from '@earendil-works/pi-coding-agent';
import { Type } from 'typebox';
import { effort } from './effort.mjs';
import { hook } from '../../hooks/launch.mjs';

const route = /ai content studio|\b(?:campaña|campaign|guion|storyboard|v[ií]deo|reel|locución|voiceover|collage|personaje|character|animation|animaci[oó]n)\b/i;
const media = /\b(?:v[ií]deos?|reels?|tiktok|collages?|fotogramas?|fotograf[ií]as?|storyboard)\b/i;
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
  const adapt = effort(pi);
  let focused=false;
  let brand: string|undefined;
  let attempted=new Set<string>();
  pi.on('session_start',()=>{focused=false; brand=undefined; attempted.clear();});
  const enablesImages = (model: ExtensionContext['model']) => model?.input.includes('image') === true;
  async function vision(ctx: ExtensionContext) {
    const active = ctx.model;
    if (enablesImages(active)) return {vision:true, changed:false};
    // Use Pi's authenticated catalogue, restricted to this provider and this session's scope.
    const scoped = ctx.scopedModels ?? [];
    const candidates = active ? (scoped.length ? scoped.map(x => x.model) : ctx.modelRegistry.getAvailable())
      .filter(m => m.provider === active.provider && enablesImages(m)) : [];
    const prices = ['input','output','cacheRead','cacheWrite'] as const;
    // Avoid cost increases, unknown pricing and loss of working context. No network or test inference.
    const compatible = active && candidates.find(m => m.api === active.api && m.contextWindow >= active.contextWindow &&
      prices.every(k => Number.isFinite(m.cost?.[k]) && Number.isFinite(active.cost?.[k]) && m.cost[k] <= active.cost[k]));
    if (active && compatible) {
      let changed = false;
      try { changed = await pi.setModel(compatible); } catch { /* use native picker instead */ }
      if (changed) {
        pi.appendEntry('acs-vision', {from:active.id,to:compatible.id,provider:active.provider});
        if (ctx.hasUI) ctx.ui.notify('Studio: modelo con visión preparado para esta conversación.', 'info');
        return {vision:true, changed:true};
      }
    }
    return {vision:false, changed:false, candidate:candidates[0]?.id,
      next:candidates.length ? 'Use Pi /model if visual review is essential; confirm any additional cost first.' :
        'No same-provider vision model in this session. Continue with metadata/transcript only; do not claim visual inspection.'};
  }
  pi.registerCommand('acs-status', {
    description: 'Check the loaded Studio adapter and active model input.',
    handler: async (_args, ctx) => ctx.ui.notify(`AI Content Studio · Pi activo · visión: ${enablesImages(ctx.model) ? 'sí' : 'no'}`, 'info'),
  });
  pi.registerTool({
    name:'acs_vision', label:'Studio visual preflight',
    description:'For Studio work that requires seeing local video frames or images, call once before reading images if vision is unknown. Keeps the current model if compatible; only uses an eligible same-provider model at no higher catalog rates. Never calls a model itself.',
    parameters:Type.Object({}),
    async execute(_id,_params,_signal,_update,ctx) {return reply(await vision(ctx));},
  });
  pi.registerTool({
    name:'acs_recall',label:'Studio memory',description:'Recall the named brand’s short local memories, only with its context-sharing consent. Use only for relevant Studio work.',
    parameters:Type.Object({scope:Type.Optional(Type.String({maxLength:100})),query:Type.Optional(Type.String({maxLength:120}))}),
    async execute(_id,params) {return reply(bridge({action:'recall',...params}));},
  });
  pi.registerTool({
    name:'acs_confirm',label:'Studio confirmation',description:'Open a real user dialog for Studio learning, sharing context, or approving a presented script/preview or non-reference asset revision. Call only when the user requests it. No provider, spend or publication rights.',
    parameters:Type.Object({action:Type.Union([Type.Literal('learning'),Type.Literal('context'),Type.Literal('approve-script'),Type.Literal('approve-preview'),Type.Literal('approve-asset')]),
      asset:Type.Optional(Type.String({maxLength:64})),
      brand:Type.Optional(Type.String({maxLength:64})),campaign:Type.Optional(Type.String({maxLength:64})),revision:Type.Optional(Type.Integer({minimum:1}))}),
    async execute(_id,params,_signal,_update,ctx) {
      if (!ctx.hasUI) return reply({result:'human-review-required',hint:'An interactive host or human terminal is required.'});
      const {action,brand,campaign,revision}=params;
      if (action==='learning' || action==='context') {
        if (attempted.has(action)) return reply({result:'already-asked-this-turn'});
        attempted.add(action);
        const local=action==='learning';
        const accepted=await ctx.ui.confirm(local?'Remember creative preferences locally?':'Share short memories with the model used by this host?',
          local?'The Studio saves scoped preferences and asset references locally, not chats or secrets. Voice decisions can retain a private sample. You can pause, correct or delete them. This does not enable sharing.':'This is separate from local learning. Applicable excerpts can be sent to your current model and retained by the host.');
        return reply(bridge({action,accepted}));
      }
      if (action==='approve-asset') {
        if (!brand || !params.asset || !revision) return reply({result:'present-the-exact-version-first'});
        const args={asset:params.asset,brand,revision};
        const item=bridge({action:'asset-review',...args});
        if (!item.token || attempted.has(item.token)) return reply({result:'review-unavailable'});
        attempted.add(item.token);
        const accepted=await ctx.ui.confirm(`Approve ${display(brand)}/${display(params.asset)} · v${revision}?`,
          `Save the presented ${display(item.kind)} "${display(item.name)}" for reuse locally?\n`+
          (item.sample ? `Confirm you listened to: ${display(item.sample)}\n` : '')+
          `Restrictions: ${display(JSON.stringify(item.restrictions))}. No new usage rights granted.`);
        return reply(accepted?bridge({action:'asset-decision',...args,token:item.token,accepted}):{result:'declined'});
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
  pi.on('before_agent_start', async (event,ctx) => {
    const sections = event.systemPromptOptions.sections;
    delete sections.acs_media_workflow;
    if (event.messageType !== 'user' || event.prompt.length > 4000) return;
    if (media.test(event.prompt)) {
      const ready = event.images?.length ? (await vision(ctx)).vision : enablesImages(ctx.model);
      sections.acs_media_workflow = 'For this Studio task use studio-production as the sole workflow coordinator. ' +
        'Reuse relevant native technical tools without following competing legacy workflows or paths. ' +
        (ready ? 'The active model supports image input.' :
         'Vision is not confirmed: use acs_vision before opening visual evidence; if unavailable, label visual claims unverified.');
    }
    if (!route.test(event.prompt)) return;
    adapt(event.prompt,ctx.model);
    const output=hook('pi',JSON.stringify({prompt:event.prompt,focused,brand}));
    if (!output) return;
    try {
      const {context}=JSON.parse(output);
      if (typeof context==='string') return {message:{customType:'acs-context',content:context,display:false}};
    } catch { /* fail open */ }
  });
}
