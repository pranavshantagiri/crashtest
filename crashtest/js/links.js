// All http(s) links on the page, de-duplicated, without #fragments.
var seen = {}, out = [];
Array.prototype.forEach.call(document.querySelectorAll('a[href]'), function (a) {
  var href = a.href || '';
  if (!/^https?:/i.test(href)) return;
  href = href.split('#')[0];
  if (seen[href]) return;
  seen[href] = 1;
  out.push({ url: href, text: (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0, 60),
             sameOrigin: a.origin === location.origin });
});
return out.slice(0, 300);
