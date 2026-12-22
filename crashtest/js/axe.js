// Runs axe-core. Arg: list of rule ids to run, or null for WCAG 2.0 to 2.2, levels A and AA.
async (only) => {
  const run = only ? { type: 'rule', values: only } : { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] };
  const r = await axe.run(document, { runOnly: run, resultTypes: ['violations'], iframes: false,
    rules: only ? {} : { 'target-size': { enabled: true } } });
  window.__ctPassed = r.passes.length;
  return r.violations.map(v => ({
    id: v.id, impact: v.impact || 'minor', help: v.help, about: v.description, url: v.helpUrl, count: v.nodes.length,
    items: v.nodes.slice(0, 6).map(n => {
      let el = null; try { el = document.querySelector(n.target[0]); } catch (e) {}
      return { selector: String(n.target[0]).slice(0, 200), html: n.html.slice(0, 240), rect: el ? __ctRect(el) : null,
               note: (n.failureSummary || '').split('\n').slice(1).map(s => s.trim()).filter(Boolean).slice(0, 2).join(' ').slice(0, 300) };
    }) }));
}
