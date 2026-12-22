// Responsive-layout checks. Arg 0: true on phones/tablets.
var handheld = !!arguments[0];
var root = document.documentElement;
var vw = root.clientWidth;
var sw = Math.max(root.scrollWidth, document.body ? document.body.scrollWidth : 0);
var hud = document.getElementById('__crashtest_hud');
function skip(el) { return hud && (el === hud || hud.contains(el)); }
function visible(el, r) {
  if (r.width < 1 || r.height < 1) return false;
  var cs = getComputedStyle(el);
  return cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity) > 0.05;
}
function describe(el) {
  var d = el.tagName.toLowerCase();
  if (el.id) d += '#' + el.id;
  else if (typeof el.className === 'string' && el.className.trim()) d += '.' + el.className.trim().split(/\s+/)[0];
  return d;
}
var all = Array.prototype.slice.call(document.body ? document.body.getElementsByTagName('*') : [], 0, 4000);
var out = { viewportWidth: vw, scrollWidth: sw, overflow: sw > vw + 2, offenders: [],
            tinyText: 0, textBlocks: 0, smallTargets: 0, targets: 0 };
all.forEach(function (el) {
  if (skip(el)) return;
  var r = el.getBoundingClientRect();
  if (!visible(el, r)) return;
  if (out.overflow && r.right > vw + 2 && out.offenders.length < 6) {
    var parent = el.parentElement;
    var pr = parent ? parent.getBoundingClientRect() : null;
    if (!pr || pr.right <= vw + 2 || parent === document.body) {
      out.offenders.push({ el: describe(el), width: Math.round(r.width) });
      (window.__ctMarks = window.__ctMarks || []).push([el, el.getAttribute('style')]); 
      el.style.outline = '6px dashed #ff3b30';
      el.style.outlineOffset = '-3px';
    }
  }
  if (!handheld) return;
  var hasText = false;
  for (var i = 0; i < el.childNodes.length; i++) {
    var n = el.childNodes[i];
    if (n.nodeType === 3 && n.textContent.trim().length > 2) { hasText = true; break; }
  }
  if (hasText) {
    out.textBlocks++;
    if (parseFloat(getComputedStyle(el).fontSize) < 12) out.tinyText++;
  }
  if (el.matches('a[href], button, input:not([type=hidden]), select, textarea, [role=button]')) {
    out.targets++;
    if (r.width < 24 || r.height < 24) out.smallTargets++;
  }
});
return out;
