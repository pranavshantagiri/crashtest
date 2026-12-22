// Draws the report. All text from the tested site goes through textContent, never through HTML.
(() => {
  const { result: r, pictures, categories, brief } = JSON.parse(document.getElementById('data').textContent);
  const h = (tag, props, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) if (v != null && v !== false) k in e && k !== 'style' ? e[k] = v : e.setAttribute(k, v);
    e.append(...kids.flat().filter(k => k != null && k !== false)); return e;
  };
  const tone = v => v >= 90 ? 'good' : v >= 70 ? 'mid' : 'bad';
  const words = { critical: 'Critical', serious: 'Serious', moderate: 'Moderate', minor: 'Minor' };
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const secs = ms => ms == null ? 'never' : (ms / 1000).toFixed(1) + ' s';
  const day = s => new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  const pic = (shot, alt) => pictures[shot] ? h('img', { src: pictures[shot], alt }) : null;
  const app = document.getElementById('app');
  const fs = r.findings, open = fs.filter(f => f.severity !== 'minor');
  const address = /^https?:/.test(r.url) ? h('a', { href: r.url, rel: 'noreferrer noopener', target: '_blank' }, r.url.replace(/^https?:\/\//, '').replace(/\/$/, '')) : r.url;

  // ---- verdict
  const devices = new Set(r.pages.flatMap(p => p.visits.map(v => v.label)));
  const top = fs.filter(f => f.sure)[0];
  const line = r.outcome !== 'graded' ? r.reason
    : !open.length ? 'Nothing important broke. ' : `${plural(open.length, 'problem')} worth fixing.` + (top ? ` Start with: ${top.title.toLowerCase()}.` : '');
  app.append(h('section', { className: 'verdict' },
    r.overall != null && h('div', { className: 'num score ' + tone(r.overall) }, String(r.overall), h('small', {}, `out of 100, grade ${r.grade}`)),
    h('div', {}, h('h1', {}, address), h('p', { style: 'font-size:20px' }, line),
      h('p', { className: 'soft small' }, `${day(r.when)}. ${plural(r.pages.length, 'page')}, ${plural(devices.size, 'kind')} of visitor, ${Math.round(r.seconds)} seconds.`))));
  if (r.outcome === 'graded') app.append(h('div', { className: 'cats' }, Object.entries(r.scores).map(([k, v]) =>
    h('div', { className: 'cat' }, h('span', {}, categories[k], h('b', { className: tone(v) }, String(v))), h('div', { className: 'track' }, h('i', { className: tone(v), style: `width:${v}%` }))))));

  // ---- since last time
  const c = r.compare;
  if (c) app.append(h('section', { className: 'panel since' }, h('h3', {}, `Since ${day(c.when)}`),
    h('p', {}, `Score ${c.overall} then, ${r.overall} now. ${c.new.length} new, ${c.fixed.length} no longer found.`),
    c.fixed.length > 0 && h('ul', {}, c.fixed.map(f => h('li', {}, `No longer found: ${f.title}${f.detail ? ' (' + f.detail.slice(0, 90) + ')' : ''}`)))));

  // ---- findings
  if (fs.length) {
    const list = h('div', {});
    const draw = f => {
      const d = h('details', { className: 'panel finding' });
      d.dataset.cat = f.category; d.dataset.isNew = f.new ? 1 : '';
      const items = f.items.filter(i => i.selector || pictures[i.shot]);
      d.append(h('summary', {}, h('span', { className: 'sev ' + (f.severity === 'minor' ? 'soft' : f.severity === 'moderate' ? 'mid' : 'bad') }, words[f.severity]),
        h('h3', {}, f.title, f.new && h('span', { className: 'tag' }, 'New')), h('span', { className: 'soft small' }, categories[f.category])),
        h('div', { className: 'in' }, f.detail && h('p', {}, f.detail),
          h('dl', {}, ...[['Who it hurts', f.who], ['How to fix it', f.fix], ['Pages', f.pages.slice(0, 8).join(', ')], ['Seen on', f.where.join(', ')],
            ['Certainty', f.sure ? null : 'Not fully confirmed. Check this one by hand.']].filter(x => x[1]).flatMap(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])),
          h('div', { className: 'proof' }, items.map(i => h('figure', {}, pic(i.shot, i.note || f.title),
            h('figcaption', {}, i.note, i.selector && h('pre', {}, h('code', {}, i.html || i.selector)))))),
          f.link && /^https:/.test(f.link) && h('p', { className: 'small' }, h('a', { href: f.link, rel: 'noreferrer noopener', target: '_blank' }, 'Read about this rule'))));
      return d;
    };
    list.append(...fs.map(draw));
    const filters = h('div', { className: 'filters' });
    const choices = [['All ' + fs.length, () => true], ...(c && c.new.length ? [[`New ${c.new.length}`, d => d.dataset.isNew]] : []),
      ...Object.entries(categories).map(([k, n]) => [n + ' ' + fs.filter(f => f.category === k).length, d => d.dataset.cat === k, fs.some(f => f.category === k)]).filter(x => x[2])];
    choices.forEach(([name, test], n) => {
      const b = h('button', { type: 'button' }, name); b.setAttribute('aria-pressed', n === 0);
      b.onclick = () => { filters.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b)); [...list.children].forEach(d => d.hidden = !test(d)); };
      filters.append(b);
    });
    app.append(h('h2', {}, 'What to fix'), h('p', { className: 'soft' }, 'Worst first. Open one to see the proof and the fix.'), filters, list);
    if (list.firstChild) list.firstChild.open = true;
  } else if (r.outcome === 'graded') app.append(h('h2', {}, 'What to fix'), h('p', {}, 'Nothing was found on the pages that were tested.'));

  // ---- crash tests
  if (r.stress.length) {
    const state = { passed: ['Survived', 'good'], failed: ['Broke', 'bad'], skipped: ['Not tested', 'soft'] };
    app.append(h('h2', {}, 'Crash tests'), h('p', { className: 'soft' }, 'One thing broken on purpose at a time, on the first page. The website itself was not touched.'),
      h('div', { className: 'tests' }, [...r.stress].sort((a, b) => 'fps'.indexOf(a.state[0]) - 'fps'.indexOf(b.state[0])).map(t =>
        h('div', { className: 'panel test ' + t.state }, h('b', { className: 'sev ' + state[t.state][1] }, state[t.state][0]), h('h3', {}, t.name), h('p', { className: 'small' }, t.text), pic(t.shot, 'The page during this test')))));
  }

  // ---- speed
  if (r.speed.length) app.append(h('h2', {}, 'Speed'), h('p', { className: 'soft' }, 'The middle result of several first visits, one at a time, on a simulated connection.'),
    h('div', { className: 'scroll' }, h('table', {}, h('tr', {}, ['Visitor', 'Score', 'First content', 'Main content', 'Frozen by scripts', 'Layout shift', 'Downloaded'].map(t => h('th', {}, t))),
      r.speed.map(s => h('tr', {}, h('td', {}, s.label + (!s.finished ? ' (still loading after 30 s)' : s.runs < 2 ? ' (one load only)' : s.steady ? '' : ' (results varied)')), h('td', { className: tone(s.score) }, h('b', {}, String(s.score))), h('td', {}, secs(s.fcp)), h('td', {}, secs(s.lcp)),
        h('td', {}, secs(s.tbt || 0)), h('td', {}, (s.cls || 0).toFixed(2)), h('td', {}, ((s.bytes || 0) / 1e6).toFixed(1) + ' MB'))))));

  // ---- visitors
  app.append(h('h2', {}, 'What each visitor saw'));
  r.pages.forEach(p => app.append(h('h3', { style: 'margin-top:20px' }, p.path + (p.title ? ' · ' + p.title : '')),
    h('div', { className: 'strip', tabIndex: 0, role: 'group', 'aria-label': 'Pictures of ' + p.path }, p.visits.map(v => h('figure', {}, pic(v.shot, `${p.path} on ${v.label}`),
      h('figcaption', {}, v.label + (v.state === 'ok' ? '' : v.state === 'blocked' ? ': turned away by the site' : ': could not open. ' + v.reason)))))));

  // ---- limits
  const gaps = [r.outcome === 'graded' && r.options.speed && r.speed.length < 2 && 'Speed could not be fully measured, so ' + (r.speed.length ? 'only one visitor counts towards it.' : 'it is left out of the score.'),
    r.missing.includes('webkit') && 'Safari\'s engine was not available on this computer, so iPhones were not tested.', r.stand_in && `Chrome was not installed, so ${r.stand_in}, which uses the same engine, stood in for it.`,
    r.missing.includes('firefox') && 'Firefox was not available.', r.missing.includes('edge') && 'Edge was not available.',
    r.links && r.links.unverified > 0 && `${plural(r.links.unverified, 'link')} could not be verified and ${r.links.unverified === 1 ? 'is' : 'are'} not counted as broken.`,
    'Phones and tablets are simulated in desktop browsers. Check important pages on a real phone too.', 'Automatic checks find only part of all accessibility problems. A person should test with a keyboard and a screen reader.',
    'Pages behind a login, forms and payments were not tested.'].filter(Boolean);
  app.append(h('footer', {}, h('h3', {}, 'What this report can\'t tell you'), h('ul', { className: 'soft small' }, gaps.map(g => h('li', {}, g)))));

  const copy = document.getElementById('copy');
  copy.hidden = !fs.length;
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(brief); } catch (e) {
      const t = h('textarea', { value: brief }); document.body.append(t); t.select(); document.execCommand('copy'); t.remove();
    }
    copy.textContent = 'Copied'; setTimeout(() => copy.textContent = 'Copy fix list', 1800);
  };
})();
