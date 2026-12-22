// Status bar drawn on top of the page being tested. Args: label, text, background, fontSize, visible
var id = '__crashtest_hud', h = document.getElementById(id);
if (!h) {
  h = document.createElement('div');
  h.id = id;
  (document.body || document.documentElement).appendChild(h);
  var s = h.style;
  s.position = 'fixed'; s.left = '0'; s.right = '0'; s.top = '0'; s.zIndex = '2147483647';
  s.pointerEvents = 'none'; s.display = 'flex'; s.justifyContent = 'space-between';
  s.alignItems = 'center'; s.gap = '1em'; s.color = '#fff'; s.boxSizing = 'border-box';
  s.fontFamily = 'Segoe UI, Arial, sans-serif'; s.fontWeight = '700';
  s.boxShadow = '0 6px 24px rgba(0,0,0,.35)'; s.letterSpacing = '0';
}
h.style.display = arguments[4] === false ? 'none' : 'flex';
h.style.background = arguments[2] || 'rgba(14,59,36,.95)';
h.style.fontSize = (arguments[3] || 24) + 'px';
h.style.lineHeight = '1.2';
h.style.padding = '0.45em 0.8em';
h.textContent = '';
var a = document.createElement('span'); a.textContent = '\u25CF CrashTest \u00B7 ' + arguments[0];
var b = document.createElement('span'); b.textContent = arguments[1];
b.style.whiteSpace = 'nowrap';
h.appendChild(a); h.appendChild(b);
