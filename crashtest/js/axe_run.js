// Run axe-core (WCAG 2 A/AA rules) and outline the offending elements in orange.
var done = arguments[arguments.length - 1];
if (!window.axe) { done({ error: 'axe-core not loaded' }); return; }
axe.run({ exclude: [['#__crashtest_hud']] },
        { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] }, resultTypes: ['violations'] })
  .then(function (r) {
    var out = r.violations.map(function (v) {
      v.nodes.slice(0, 8).forEach(function (n) {
        try {
          var el = document.querySelector(n.target[0]);
          if (el) { (window.__ctMarks = window.__ctMarks || []).push([el, el.getAttribute('style')]); el.style.outline = '5px solid #ff9f0a'; el.style.outlineOffset = '2px'; }
        } catch (e) {}
      });
      return { id: v.id, impact: v.impact || 'minor', help: v.help, nodes: v.nodes.length,
               example: v.nodes[0] ? String(v.nodes[0].target[0]).slice(0, 80) : '' };
    });
    done(out);
  })
  .catch(function (e) { done({ error: String(e) }); });
