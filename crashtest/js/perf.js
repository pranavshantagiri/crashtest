// Page speed numbers from the browser's own Navigation Timing API.
var nav = performance.getEntriesByType ? performance.getEntriesByType('navigation')[0] : null;
var res = performance.getEntriesByType ? performance.getEntriesByType('resource') : [];
var bytes = nav ? (nav.transferSize || 0) : 0;
res.forEach(function (r) { bytes += r.transferSize || 0; });
return {
  load: Math.round(nav && nav.loadEventEnd > 0 ? nav.loadEventEnd : performance.now()),
  dcl: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
  ttfb: nav ? Math.round(nav.responseStart) : null,
  requests: res.length + 1,
  bytes: bytes,
  domNodes: document.getElementsByTagName('*').length
};
