// Loading metrics as a visitor experiences them; buffered observers replay the past.
() => new Promise(done => {
  const out = { lcp: null, fcp: null, cls: 0, tbt: 0, load: null, element: null, shifted: null, bytes: 0, requests: 0 };
  const tasks = [];
  const name = (el) => el ? el.localName + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/)[0] : '') : null;
  const watch = (type, fn) => { try { new PerformanceObserver(l => l.getEntries().forEach(fn)).observe({ type, buffered: true }); } catch (e) {} };
  watch('largest-contentful-paint', e => { out.lcp = Math.round(e.startTime); out.element = (name(e.element) || '') + (e.url && !e.url.startsWith('data:') ? ' (' + e.url.split('?')[0].slice(-80) + ')' : ''); });
  watch('paint', e => { if (e.name === 'first-contentful-paint') out.fcp = Math.round(e.startTime); });
  watch('longtask', e => tasks.push(e));
  let start = 0, last = 0, sum = 0, worst = 0;
  watch('layout-shift', e => {
    if (e.hadRecentInput) return;
    if (e.startTime - last > 1000 || e.startTime - start > 5000) { start = e.startTime; sum = 0; }
    last = e.startTime; sum += e.value; out.cls = Math.max(out.cls, sum);
    if (e.value > worst) { worst = e.value; out.shifted = name((e.sources || []).map(s => s.node).find(n => n && n.nodeType === 1)); }
  });
  setTimeout(() => {
    const nav = performance.getEntriesByType('navigation')[0], res = performance.getEntriesByType('resource');
    out.load = nav && nav.loadEventEnd > 0 ? Math.round(nav.loadEventEnd) : null;
    out.ttfb = nav ? Math.round(nav.responseStart) : null;
    out.requests = res.length + 1;
    out.bytes = res.reduce((n, r) => n + (r.transferSize || 0), nav ? nav.transferSize : 0);
    tasks.forEach(t => { if (t.startTime + t.duration > (out.fcp || 0)) out.tbt += Math.max(0, t.duration - 50); });
    out.tbt = Math.round(out.tbt); out.cls = Math.round(out.cls * 1000) / 1000;
    done(out);
  }, 400);
})
