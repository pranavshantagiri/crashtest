// Loading metrics as a visitor experiences them. Buffered observers replay what already happened.
var done = arguments[arguments.length - 1];
var out = { lcp: null, fcp: null, cls: 0, blocked: 0, load: null };
function watch(type, fn) {
  try { new PerformanceObserver(function (l) { l.getEntries().forEach(fn); }).observe({ type: type, buffered: true }); } catch (e) {}
}
watch('largest-contentful-paint', function (e) { out.lcp = Math.round(e.startTime); });
watch('paint', function (e) { if (e.name === 'first-contentful-paint') out.fcp = Math.round(e.startTime); });
watch('longtask', function (e) { out.blocked += Math.max(0, Math.round(e.duration - 50)); });
var start = 0, last = 0, sum = 0;  // layout shift: worst burst (max 5 s long, gaps under 1 s)
watch('layout-shift', function (e) {
  if (e.hadRecentInput) return;
  if (e.startTime - last > 1000 || e.startTime - start > 5000) { start = e.startTime; sum = 0; }
  last = e.startTime; sum += e.value;
  out.cls = Math.max(out.cls, sum);
});
setTimeout(function () {
  var nav = performance.getEntriesByType('navigation')[0];
  out.load = nav && nav.loadEventEnd > 0 ? Math.round(nav.loadEventEnd) : null;
  out.cls = Math.round(out.cls * 1000) / 1000;
  done(out);
}, 300);
