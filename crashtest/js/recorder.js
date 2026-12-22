// Watches one person do one task. Reports each step; changes nothing on the page.
(() => {
  if (window.__ctRecorder) return;
  window.__ctRecorder = true;
  const TEXT = 'input:not([type=button]):not([type=submit]):not([type=reset]):not([type=checkbox]):not([type=radio]):not([type=file]):not([type=image]):not([type=color]):not([type=range]),textarea,[contenteditable=""],[contenteditable=true]';
  const PRESS = 'button,a,summary,select,option,input,[role=button],[role=link],[role=tab],[role=option],[role=menuitem],[role=checkbox],[role=radio],[role=switch]';
  const words = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  const only = s => { try { return document.querySelectorAll(s).length === 1; } catch (e) { return false; } };
  const attr = (e, a) => `${e.localName}[${a}=${JSON.stringify(e.getAttribute(a))}]`;

  function selectors(e) {
    const out = [];
    for (const a of ['data-testid', 'data-test', 'data-cy', 'name', 'aria-label', 'placeholder']) if (e.getAttribute(a) && only(attr(e, a))) out.push(attr(e, a));
    if (e.id && !/\d{3,}|^:|^radix|^react/.test(e.id) && only('#' + CSS.escape(e.id))) out.unshift('#' + CSS.escape(e.id));
    const t = words(e);
    if (t && t.length < 80 && !e.matches(TEXT) && [...document.querySelectorAll(e.localName)].filter(x => words(x) === t).length === 1) out.push(`${e.localName}:text-is(${JSON.stringify(t)})`);
    const path = [];
    for (let n = e; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      const same = n.parentElement ? [...n.parentElement.children].filter(c => c.localName === n.localName) : [n];
      path.unshift(n.localName + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : ''));
    }
    return [...out, path.join(' > ')];
  }
  const label = e => (e.labels && e.labels[0] && words(e.labels[0])) || e.getAttribute('aria-label') || e.getAttribute('placeholder') || (!e.matches(TEXT) && (words(e) || (e.matches('input') && e.value))) || e.getAttribute('title') || e.name || e.id || e.localName;
  const send = (kind, e, value) => window.__ctStep({ kind, value, selectors: selectors(e), label: String(label(e)).slice(0, 60), secret: e.type === 'password' || /cc-|one-time/.test(e.autocomplete || ''),
    frame: window !== window.top, lines: (document.body ? document.body.innerText : '').split('\n').map(s => s.trim()).filter(Boolean).slice(0, 800) });
  let enter = 0;

  addEventListener('input', ev => {
    const e = ev.composedPath()[0];
    if (!ev.isTrusted || !e.matches) return;
    if (e.matches('select')) send('select', e, e.value);
    else if (e.type === 'file') send('file', e, '');
    else if (e.matches('input[type=range],input[type=color]') || e.matches(TEXT)) send('fill', e, 'value' in e ? e.value : e.innerText);
  }, true);
  addEventListener('keydown', ev => {
    const e = ev.composedPath()[0];
    if (ev.isTrusted && ev.key === 'Enter' && !ev.isComposing && e.matches && e.matches(TEXT) && !e.isContentEditable && (e.localName !== 'textarea' || ev.ctrlKey || ev.metaKey)) { enter = Date.now(); send('enter', e, ev.ctrlKey || ev.metaKey ? 'ControlOrMeta+Enter' : 'Enter'); }
  }, true);
  addEventListener('click', ev => {
    const from = ev.composedPath()[0];
    if (!ev.isTrusted || !from.closest || (ev.detail === 0 && Date.now() - enter < 80)) return;  // Enter also "clicks" the form's button
    const e = from.closest(PRESS) || from.closest('label') || from;
    if (e.matches(TEXT + ',select,option,html,body,input[type=file],input[type=range]')) return;
    const own = from.closest('label');
    if (own && own.control && own.control !== e && !e.matches('a,button')) return;  // the browser clicks the field itself next
    send('click', e, '');
  }, true);
})();
