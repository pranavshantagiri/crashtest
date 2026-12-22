// Inspects the page without changing it. Rectangles are in page coordinates.
(opts) => {
  const root = document.documentElement, body = document.body;
  if (!body) return null;
  const sel = window.__ctSel = (el) => {
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && parts.length < 6; e = e.parentElement) {
      if (e === body) { parts.unshift('body'); break; }
      if (e.id && /^[A-Za-z][\w-]*$/.test(e.id) && !/\d{3,}/.test(e.id)) { parts.unshift('#' + e.id); break; }
      let s = e.localName;
      const same = e.parentElement ? [...e.parentElement.children].filter(c => c.localName === e.localName) : [];
      if (same.length > 1) s += `:nth-of-type(${same.indexOf(e) + 1})`;
      parts.unshift(s);
    }
    return parts.join(' > ');
  };
  const rect = window.__ctRect = (el) => {
    const r = el.getBoundingClientRect();
    return [Math.round(r.left + scrollX), Math.round(r.top + scrollY), Math.round(r.width), Math.round(r.height)];
  };
  const html = window.__ctHtml = (el) => { const s = el.cloneNode(false).outerHTML || ''; return s.length > 240 ? s.slice(0, 240) + '…' : s; };
  const seen = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.right + scrollX <= 0 || r.bottom + scrollY <= 0) return false;
    if (el.checkVisibility) return el.checkVisibility({ opacityProperty: true, visibilityProperty: true, checkOpacity: true, checkVisibilityCSS: true });
    const c = getComputedStyle(el); return c.visibility !== 'hidden' && c.opacity !== '0';
  };
  const item = (el, note) => ({ selector: sel(el), html: html(el), rect: rect(el), note });
  const q = (s) => document.querySelector(s);
  const content = (s) => (q(s)?.getAttribute('content') || '').trim();
  const all = [...body.getElementsByTagName('*')].slice(0, 6000);

  // ---- broken images
  const broken = [...document.images].filter(i => {
    const src = i.currentSrc || i.src;
    return src && /^http/.test(src) && i.complete && i.naturalWidth === 0 && i.getAttribute('width') !== '1';
  }).slice(0, 20).map(i => ({ ...item(i), src: i.currentSrc || i.src }));

  // ---- sideways scrolling, and what causes it
  const vw = opts.width;
  const hides = [root, body].some(e => /hidden|clip/.test(getComputedStyle(e).overflowX));
  const sw = Math.max(root.scrollWidth, body.scrollWidth);
  const overflow = { on: !!q('meta[name=viewport]') && !hides && sw > vw + 3, width: sw, items: [] };
  if (overflow.on || opts.force) {
    const clipped = (el) => { for (let p = el.parentElement; p && p !== body; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return true; return false; };
    const wide = all.filter(el => el.getBoundingClientRect().right + scrollX > vw + 3 && seen(el) && !clipped(el));
    overflow.items = wide.filter(el => !wide.includes(el.parentElement) || el.parentElement.getBoundingClientRect().right + scrollX < el.getBoundingClientRect().right + scrollX - 3)
      .sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right).slice(0, 4)
      .map(el => item(el, `reaches ${Math.round(el.getBoundingClientRect().right + scrollX)}px on a ${vw}px screen`));
  }

  // ---- text size, and text that is cut off
  let chars = 0, tinyChars = 0; const tiny = [], cut = [];
  for (const el of all) {
    let own = 0;
    for (const n of el.childNodes) if (n.nodeType === 3) own += n.textContent.trim().length;
    if (own < 3 || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(el.tagName) || !seen(el)) continue;
    const c = getComputedStyle(el);
    chars += own;
    if (parseFloat(c.fontSize) < 11.5) { tinyChars += own; if (tiny.length < 4) tiny.push(item(el, `${parseFloat(c.fontSize).toFixed(1)}px text`)); }
    if (/hidden|clip/.test(c.overflowX + c.overflowY) && c.textOverflow !== 'ellipsis' && c.webkitLineClamp === 'none' && el.clientWidth > 20 && el.clientHeight > 12 &&
        (el.scrollWidth > el.clientWidth + 6 || el.scrollHeight > el.clientHeight + 8) && cut.length < 40) cut.push(item(el));
  }

  // ---- the elements every browser should agree on
  const anchors = {};
  if (opts.anchors) [...document.querySelectorAll('h1,h2,h3,button,[role=button],input,select,textarea,img,nav,main,form')].slice(0, 300).forEach(el => {
    if (el.type === 'hidden' || el.closest('iframe')) return;
    anchors[sel(el)] = { r: rect(el), v: seen(el), t: el.localName, x: (el.innerText || el.alt || el.placeholder || '').trim().replace(/\s+/g, ' ').slice(0, 40), h: html(el) };
  });

  // ---- links
  const links = [], had = new Set();
  document.querySelectorAll('a[href]').forEach(a => {
    if (!/^https?:/.test(a.href)) return;
    const url = a.href.split('#')[0];
    if (had.has(url) || links.length > 400) return;
    had.add(url);
    links.push({ url, text: (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0, 60), sameOrigin: a.origin === location.origin, ...item(a) });
  });

  const text = body.innerText || '';
  const wall = /just a moment|attention required|access denied|verify(ing)? (that )?you are (a )?human|are you a robot|complete the captcha|unusual traffic|request blocked|you have been blocked|performing security verification/i;
  return {
    url: location.href, title: document.title.trim(), description: content('meta[name=description]'),
    robots: content('meta[name=robots]'), lang: root.lang || '', canonical: q('link[rel=canonical]')?.href || '',
    viewport: content('meta[name=viewport]'), og: !!q('meta[property="og:title"]') && !!q('meta[property="og:image"]'),
    h1: document.querySelectorAll('h1').length,
    share: { title: content('meta[property="og:title"]').slice(0, 200), description: content('meta[property="og:description"]').slice(0, 300), image: content('meta[property="og:image"]').slice(0, 300) },
    headings: [...document.querySelectorAll('h1,h2,h3')].filter(seen).slice(0, 24).map(e => ({ level: +e.localName[1], text: (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 90) })),
    words: (text.match(/[\p{L}\p{N}]+/gu) || []).length, images: document.images.length, elements: document.getElementsByTagName('*').length,
    chars: text.replace(/\s+/g, '').length, height: root.scrollHeight,
    controls: [...document.querySelectorAll('a[href],button,input,select')].filter(seen).length,
    wall: text.length < 1500 && wall.test(document.title + ' ' + text),
    background: getComputedStyle(body).backgroundColor + getComputedStyle(root).backgroundColor + getComputedStyle(body).color,
    broken, overflow, tiny: { share: chars ? tinyChars / chars : 0, items: tiny }, cut, anchors, links,
  };
}
