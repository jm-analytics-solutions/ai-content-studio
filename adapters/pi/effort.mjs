// Session opt-in only. No classification request, model switch or persistent policy.
export function phase(prompt) {
  if (/\b(?:personajes?|mascotas?|character|animaci[oó]n|animation|storytelling|storyboard|guion|direcci[oó]n creativa|creative direction|cr[ií]tica|complex|complejo|failed again|volvi[oó] a fallar)\b/i.test(prompt))
    return 'creative';
  if (/\b(?:hash|metadata|metadatos|organiza|organize|duplicates|duplicados|ffprobe|renderiza|render)\b/i.test(prompt))
    return 'mechanical';
  return 'keep';
}

export function effort(pi) {
  let enabled = false, lease, metrics, measuring = false, ownChange = false;
  function reset() { enabled = false; lease = undefined; measuring = false; }
  function apply(level) {
    ownChange = true;
    try { pi.setThinkingLevel(level); } finally { ownChange = false; }
  }
  function finish() {
    measuring = false;
    const current = lease;
    lease = undefined;
    if (current && pi.getThinkingLevel() === current.applied)
      apply(current.previous);
  }
  pi.on('session_start', () => { reset(); metrics = undefined; });
  pi.on('model_select', reset);
  pi.on('thinking_level_select', event => {
    if (!ownChange && enabled && event.level !== lease?.applied) reset();
  });
  pi.on('agent_end', finish);
  pi.on('session_shutdown', finish);
  pi.on('turn_end', ({message,toolResults}) => {
    if (!measuring || !metrics || message.role !== 'assistant') return;
    metrics.tools += toolResults.length;
    metrics.turns++;
    for (const k of ['input','output','reasoning','cacheRead','cacheWrite']) {
      const n = message.usage?.[k];
      metrics[k] = Number.isFinite(n) && metrics[k] !== null ? (metrics[k] ?? 0) + n : null;
    }
  });
  pi.registerCommand('acs-adaptive', {
    description:'on: allow temporary high reasoning on creative Studio requests (may cost more); off: preserve host level; status: last local usage',
    handler: async (arg,ctx) => {
      if (arg.trim() === 'off') { finish(); reset(); }
      if (arg.trim() === 'on' && ctx.hasUI && ctx.model?.reasoning &&
          typeof pi.getThinkingLevel === 'function' && typeof pi.setThinkingLevel === 'function') {
        enabled = await ctx.ui.confirm('Studio adaptive effort',
          'Allow high effort on complex creative work with this model this session? It may consume more tokens. No new model calls.');
      }
      if (ctx.hasUI) ctx.ui.notify(JSON.stringify({adaptive:enabled,last:metrics}), 'info');
    }
  });
  return (prompt,model) => {
    if (!enabled || lease || !model?.reasoning) return;
    const task = phase(prompt);
    measuring = true;
    metrics = {provider:model.provider,model:model.id,task,tools:0,turns:0};
    const previous = pi.getThinkingLevel();
    metrics.level = previous;
    if (task !== 'creative' || !['medium','low'].includes(previous) ||
        /\b(?:thinking|effort|razonamiento|esfuerzo|budget|presupuesto|tokens?)\b/i.test(prompt)) return;
    lease = {previous,applied:'high'};
    try {
      apply('high');
      metrics.level = pi.getThinkingLevel();
      if (metrics.level !== 'high') {
        lease = undefined;
        if (metrics.level !== previous) apply(previous);
        metrics.level = pi.getThinkingLevel();
      }
    } catch { finish(); reset(); }
  };
}
