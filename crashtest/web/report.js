// Draws the report. All text from the tested site goes through textContent, never through HTML.
(() => {
  const { result: r, pictures, categories, brief } = JSON.parse(document.getElementById('data').textContent);
  const $ = id => document.getElementById(id);
  const h = (tag, props, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) if (v != null && v !== false) k in e && k !== 'style' ? e[k] = v : e.setAttribute(k, v);
    e.append(...kids.flat(3).filter(k => k != null && k !== false)); return e;
  };
  const tone = v => v >= 90 ? 'good' : v >= 70 ? 'mid' : 'bad';
  const words = { critical: 'Critical', serious: 'Serious', moderate: 'Moderate', minor: 'Minor' };
  const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? '' : 's'}`;
  const secs = ms => ms == null ? 'never' : ms < 100 ? '0 s' : (ms / 1000).toFixed(1) + ' s';
  const size = b => b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : b >= 1000 ? Math.round(b / 1000) + ' KB' : b + ' bytes';
  const day = s => new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  const list = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
  const host = u => { try { return new URL(u).host; } catch (e) { return u; } };
  const file = u => { try { const x = new URL(u); return decodeURIComponent(x.pathname.split('/').filter(Boolean).pop() || x.host); } catch (e) { return u; } };
  const pic = (shot, alt) => {
    if (!pictures[shot]) return null;
    const b = h('button', { type: 'button', className: 'pic', 'aria-label': 'Enlarge: ' + alt }, h('img', { src: pictures[shot], alt }));
    b.onclick = () => { const i = $('big').querySelector('img'); i.src = pictures[shot]; i.alt = alt; $('big').showModal(); };
    return b;
  };
  $('big').onclick = e => { if (e.target === $('big')) $('big').close(); };
  // Reports saved by older versions lack some measurements: fill in what can be known, skip the rest.
  const old = { works: 25, devices: 20, access: 20, speed: 15, resilience: 10, find: 5, trust: 5 }, kept = Object.keys(r.scores).reduce((n, k) => n + old[k], 0);
  r.weights = r.weights || Object.fromEntries(Object.keys(r.scores).map(k => [k, 100 * old[k] / kept]));
  const app = $('app'), nav = $('nav'), graded = r.outcome === 'graded', fs = r.findings, lab = r.speed || [], stress = r.stress || [];
  const section = (id, name, title, intro, ...body) => {
    const s = h('section', { id, tabIndex: -1 }, h('h2', {}, title), intro && h('p', { className: 'soft lead' }, intro), body);
    nav.append(h('a', { href: '#' + id }, name)); app.append(s); return s;
  };
  const table = (head, rows, cls) => h('div', { className: 'scroll' }, h('table', { className: cls || '' }, h('thead', {}, h('tr', {}, head.map(t => h('th', { scope: 'col' }, t)))), h('tbody', {}, rows.map(row => h('tr', {}, row.map(c => c instanceof Node && c.localName === 'td' ? c : h('td', {}, c)))))));

  // ------------------------------------------------ verdict
  const open = fs.filter(f => f.severity !== 'minor'), name = r.url.replace(/^https?:\/\//, '').replace(/\/$/, '');
  const phone = lab.find(s => s.id === 'phone'), laptop = lab.find(s => s.id === 'laptop');
  const lost = graded ? Object.entries(r.scores).map(([k, v]) => ({ k, name: categories[k], score: v, lost: (100 - v) * r.weights[k] / 100 })).sort((a, b) => b.lost - a.lost) : [];
  const best = [...fs].filter(f => f.sure && f.gain > 0).sort((a, b) => b.gain - a.gain);
  const story = [];
  if (graded) {
    const strong = lost.filter(x => x.score >= 95).map(x => x.name.toLowerCase()), weak = lost.filter(x => x.score < 80);
    const broke = stress.filter(t => t.state === 'failed'), tried = stress.filter(t => t.state !== 'skipped');
    story.push(open.length ? `${plural(open.length, 'problem')} worth fixing.` : 'Nothing important broke.');
    if (weak.length) story.push(`The weakest ${weak.length === 1 ? 'area is' : 'areas are'} ${list(weak.slice(0, 3).map(x => `“${x.name}” (${x.score})`))}.`);
    if (best[0]) story.push(`The most valuable single fix is “${best[0].title}”, worth about ${best[0].gain} ${best[0].gain === 1 ? 'point' : 'points'}.`);
    if (tried.length) story.push(broke.length ? `It survived ${tried.length - broke.length} of ${tried.length} crash tests.` : `It survived all ${tried.length} crash tests.`);
    if (phone) story.push(phone.lcp == null ? 'On a mid-range phone the main content never finished loading.' : `On a mid-range phone, the main content takes ${secs(phone.lcp)} to appear.`);
    if (strong.length > 1) story.push(`Strongest: ${list(strong.slice(0, 3))}.`);
  }
  const link = /^https?:/.test(r.url) ? h('a', { href: r.url, rel: 'noreferrer noopener', target: '_blank' }, name) : name;
  const visitors = new Set(r.pages.flatMap(p => p.visits.map(v => v.label)));
  const top = h('section', { className: 'verdict', id: 'overview', tabIndex: -1 },
    r.overall != null && h('div', { className: 'score' }, h('span', { className: 'num' }, String(r.overall)), h('span', { className: 'of' }, 'out of 100'), h('span', { className: 'mark ' + tone(r.overall) }, 'Grade ' + r.grade)),
    h('div', { className: 'story' }, h('h1', {}, link), h('p', {}, graded ? story.join(' ') : r.reason),
      h('p', { className: 'soft small' }, `Tested ${day(r.when)}: ${plural(r.pages.length, 'page')}, ${plural(visitors.size, 'kind')} of visitor, ${Math.round(r.seconds)} seconds.`)));
  nav.append(h('a', { href: '#overview' }, 'Overview')); app.append(top);

  if (graded) {
    // the ruler: what was kept, and what each area took away
    const gone = lost.filter(x => x.lost >= .05), sum = gone.reduce((n, x) => n + x.lost, 0) || 1, missing = 100 - r.overall;
    app.append(h('div', { className: 'ruler', role: 'img', 'aria-label': `${r.overall} of 100 points kept. Lost: ` + gone.map(x => `${x.name} ${x.lost.toFixed(1)}`).join(', ') },
      h('div', { className: 'tape' }, h('i', { className: 'kept', style: `width:${r.overall}%` }), gone.map(x => h('i', { className: 'gone', title: `${x.name}: ${x.lost.toFixed(1)} points lost`, style: `width:${missing * x.lost / sum}%` }))),
      h('div', { className: 'ticks' }, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map(n => h('span', { style: `left:${n}%` }, String(n))))));
    const areas = h('div', { className: 'areas' }, lost.map(x => {
      const n = fs.filter(f => f.category === x.k).length;
      const b = h('button', { type: 'button', className: 'area', title: n ? 'Show these problems' : '' }, h('span', {}, x.name), h('span', { className: 'track' }, h('i', { className: tone(x.score), style: `width:${x.score}%` })), h('b', {}, String(x.score)),
        h('span', { className: 'soft small' }, x.lost < .05 ? 'no points lost' : `${x.lost.toFixed(1)} points lost`), h('span', { className: 'soft small' }, n ? plural(n, 'problem') : 'no problems'));
      b.disabled = !n; b.onclick = () => choose(x.k); return b;
    }));
    app.append(h('h3', { className: 'gap-top' }, 'Where the points went'), areas,
      h('p', { className: 'soft small', hidden: !r.capped }, 'The total is held down because something important is broken. Fix that first and it jumps to the average of the areas.'));
    if (r.trend && r.trend.length > 1) app.append(trend(r.trend));
    const c = r.compare;
    if (c) app.append(h('div', { className: 'panel since' }, h('h3', {}, `Since ${day(c.when)}`), h('p', {}, `Score ${c.overall} then, ${r.overall} now. ${c.new.length} new, ${c.fixed.length} no longer found.`),
      c.fixed.length > 0 && h('ul', {}, c.fixed.map(f => h('li', {}, `No longer found: ${f.title}${f.detail ? ' (' + f.detail.slice(0, 90) + ')' : ''}`)))));
  }

  function trend(points) {
    const W = 640, H = 120, x = i => 16 + i * (W - 70) / (points.length - 1), low = Math.max(0, Math.min(...points.map(p => p.overall)) - 10), y = v => 12 + (100 - v) * (H - 34) / (100 - low);
    const S = (t, a, ...k) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); Object.entries(a).forEach(([n, v]) => e.setAttribute(n, v)); e.append(...k); return e; };
    const last = points[points.length - 1];
    return h('div', { className: 'trend' }, h('h3', {}, `Your last ${points.length} runs`), S('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Scores, oldest first: ' + points.map(p => p.overall).join(', ') },
      ...[100, low].map(v => S('line', { x1: 0, x2: W - 40, y1: y(v), y2: y(v), class: 'grid' })), S('text', { x: W - 34, y: y(100) + 4, class: 'axis' }, '100'), S('text', { x: W - 34, y: y(low) + 4, class: 'axis' }, String(low)),
      S('polyline', { points: points.map((p, i) => `${x(i)},${y(p.overall)}`).join(' '), class: 'line' }),
      ...points.map((p, i) => S('circle', { cx: x(i), cy: y(p.overall), r: 5, class: 'dot' }, S('title', {}, `${day(p.when)}: ${p.overall}`))),
      S('text', { x: x(points.length - 1), y: y(last.overall) + 22, class: 'value' }, String(last.overall)), S('text', { x: x(0), y: y(points[0].overall) + 22, class: 'value' }, String(points[0].overall))));
  }

  // ------------------------------------------------ fix plan
  let choose = () => {};
  if (fs.length) {
    const rows = h('div', {});
    fs.forEach((f, n) => {
      const items = f.items.filter(i => i.selector || pictures[i.shot]);
      const d = h('details', { className: 'finding' }, h('summary', {}, h('span', { className: 'sev ' + f.severity }, words[f.severity]),
        h('h3', {}, f.title, f.new && h('span', { className: 'tag' }, 'New')), h('span', { className: 'soft small' }, categories[f.category]),
        h('span', { className: 'worth small' }, f.gain == null ? h('span', { className: 'soft', title: 'Speed has to be measured again to know' }, 'measure') : f.gain >= .1 ? `+${f.gain}` : 'under 0.1')),
        h('div', { className: 'in' }, f.detail && h('p', {}, f.detail),
          h('dl', {}, [['Who it hurts', f.who], ['How to fix it', f.fix], ['Size of the job', f.quick ? 'Usually a small change' : null], ['Pages', f.pages.slice(0, 8).join(', ')], ['Found', f.count > 1 ? `${f.count} times` : null], ['Seen on', f.where.join(', ')],
            ['Certainty', f.sure ? null : 'Not fully confirmed. Check this one by hand.']].filter(x => x[1]).map(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])),
          items.length > 0 && h('div', { className: 'proof' }, items.map(i => h('figure', {}, pic(i.shot, i.note || f.title), h('figcaption', {}, i.note, i.selector && h('pre', {}, h('code', {}, i.html || i.selector)))))),
          f.link && /^https:/.test(f.link) && h('p', { className: 'small' }, h('a', { href: f.link, rel: 'noreferrer noopener', target: '_blank' }, 'Read about this rule'))));
      d.dataset.cat = f.category; d.dataset.fresh = f.new ? 1 : ''; d.dataset.quick = f.quick ? 1 : ''; d.open = n === 0; rows.append(d);
    });
    const filters = h('div', { className: 'filters' }), fresh = fs.filter(f => f.new).length, quick = fs.filter(f => f.quick).length;
    const choices = [['', 'All ' + fs.length, () => true], ...(r.compare && fresh ? [['new', 'New ' + fresh, d => d.dataset.fresh]] : []), ...(quick ? [['quick', 'Small changes ' + quick, d => d.dataset.quick]] : []),
      ...Object.entries(categories).filter(([k]) => fs.some(f => f.category === k)).map(([k, t]) => [k, `${t} ${fs.filter(f => f.category === k).length}`, d => d.dataset.cat === k])];
    const show = key => { const c = choices.find(x => x[0] === key); [...filters.children].forEach((b, i) => b.setAttribute('aria-pressed', choices[i] === c)); [...rows.children].forEach(d => d.hidden = !c[2](d)); };
    choices.forEach(([k, t], i) => { const b = h('button', { type: 'button' }, t); b.setAttribute('aria-pressed', !i); b.onclick = () => show(k); filters.append(b); });
    choose = k => { show(k); $('fixes').scrollIntoView(); };
    section('fixes', 'What to fix', 'What to fix', 'Worst first. The number on the right is roughly how many points you would gain by fixing only that problem. Speed has to be measured again.', filters, rows);
  }

  // ------------------------------------------------ what held up
  if (graded) {
    const seen = new Set(fs.map(f => f.rule)), ok = [];
    stress.filter(t => t.state === 'passed').forEach(t => ok.push([t.name, t.text]));
    if (r.rules_passed) ok.push(['Accessibility rules', `${r.rules_passed} automatic rules passed on the first page.`]);
    if (r.links && r.links.checked && !seen.has('broken-link')) ok.push(['Links', `${plural(r.links.checked, 'link')} checked, none broken.`]);
    if (!seen.has('js-error')) ok.push(['JavaScript', 'No errors in any browser from the site\'s own code.']);
    if (!seen.has('too-wide')) ok.push(['Phone layout', 'Nothing sticks out sideways.']);
    if (!seen.has('looks-different') && visitors.size > 2) ok.push(['Browsers agree', 'No element moved or vanished from one browser to the next.']);
    if (!seen.has('broken-image')) ok.push(['Images', 'Every picture loaded.']);
    if (ok.length) section('held', 'What held up', 'What held up', null, h('ul', { className: 'held' }, ok.map(([a, b]) => h('li', {}, h('b', {}, a), h('span', {}, b)))));
  }

  // ------------------------------------------------ crash tests
  if (stress.length) {
    const state = { passed: ['Survived', 'good'], failed: ['Broke', 'bad'], skipped: ['Not tested', 'soft'] };
    section('crash', 'Crash tests', 'Crash tests', 'One thing broken on purpose at a time, on the first page. The website itself was not touched.',
      h('div', { className: 'tests' }, [...stress].sort((a, b) => 'fps'.indexOf(a.state[0]) - 'fps'.indexOf(b.state[0])).map(t => h('div', { className: 'test ' + t.state }, pic(t.shot, 'The page during: ' + t.name),
        h('div', {}, h('b', { className: 'mark ' + state[t.state][1] }, state[t.state][0]), h('h3', {}, t.name), h('p', { className: 'small' }, t.text),
          t.left != null && h('div', { className: 'left' }, h('span', { className: 'track' }, h('i', { className: t.left >= 50 ? 'good' : 'bad', style: `width:${t.left}%` })), h('span', { className: 'small' }, `${t.left}% of the text left`)))))));
  }

  // ------------------------------------------------ speed
  if (lab.length) {
    const metrics = [['fcp', 'First content', 'Something appears', secs], ['lcp', 'Main content', 'The biggest thing appears', secs], ['tbt', 'Frozen by scripts', 'Taps are ignored', secs], ['cls', 'Layout shift', 'How much the page jumps', v => (v || 0).toFixed(2)]];
    const late = s => s.film && s.lcp != null && s.film.settled > s.lcp + 1000 ? s.film.settled : null;
    const block = s => {
      const strip = s.film && s.film.strip.length ? s.film.strip : null, end = strip && strip[strip.length - 1].at * 1000;
      const pins = strip ? [['Server answers', s.ttfb], ['First content', s.fcp], ['Main content', s.lcp], ['Looks finished', late(s)]].filter(p => p[1] != null && p[1] <= end) : [];
      return h('div', { className: 'lab' }, h('div', { className: 'labhead' }, h('h3', {}, s.label), h('span', { className: 'mark ' + tone(s.score) }, `Speed ${s.score}`),
        h('span', { className: 'soft small' }, `${plural(s.runs, 'load')} measured${s.finished ? '' : ', still loading after 30 s'}${s.steady ? '' : ', results varied'}`)),
        strip && h('div', { className: 'film ' + s.id, style: `--n:${strip.length}` }, h('div', { className: 'frames' }, strip.map(f => f.shot && pictures[f.shot] ? pic(f.shot, `${s.label} after ${f.at} seconds`) : h('div', { className: 'empty' }, 'Empty'))),
          h('div', { className: 'scale' }, strip.map(f => h('i', {}, h('span', {}, f.at + ' s')))),
          h('div', { className: 'pins' }, pins.map(([t, v], i) => h('span', { style: `--at:${100 * v / end}%;--row:${i}`, className: v / end > .75 ? 'flip' : '' }, h('b', {}, `${t} ${secs(v)}`))))),
        late(s) && h('p', { className: 'late' }, `The picture still changes a lot until ${secs(late(s))}, well after the main content was measured. What appears at ${secs(s.lcp)} may only be a loading screen, so real visitors wait longer than the usual numbers say.`),
        h('div', { className: 'gauges' }, metrics.filter(([k]) => s.parts || k === '').map(([k, t, what, f]) => {
          const p = s.parts[k], v = s[k], max = p.poor * 2, at = v == null ? 100 : Math.min(100, 100 * v / max), word = v == null || v > p.poor ? ['Poor', 'bad'] : v > p.good ? ['Could be better', 'mid'] : ['Good', 'good'];
          return h('div', { className: 'gauge' }, h('div', {}, h('b', {}, t), h('span', { className: 'soft small' }, what)), h('div', { className: 'zones', style: `--g:${100 * p.good / max}%;--p:${100 * p.poor / max}%`, title: `Good up to ${f(p.good)}, poor from ${f(p.poor)}` }, h('i', { style: `left:${at}%` })),
            h('b', { className: 'val' }, f(v)), h('span', { className: 'mark ' + word[1] }, word[0]));
        })), s.element && h('p', { className: 'soft small' }, 'The biggest thing to appear is ', h('code', {}, (/\((http[^)]*)\)/.exec(s.element) || [, s.element])[1].trim()), '.'));
    };
    section('speed', 'Speed', 'Speed', 'What a first-time visitor sees, second by second. The times are the middle of several loads. The pictures come from one more load, so they can differ a little.', lab.map(block));
  }

  // ------------------------------------------------ downloads and other companies
  const film = lab.map(s => s.film && { ...s.film, label: s.label }).filter(Boolean).sort((a, b) => b.total - a.total)[0];
  if (film && film.kinds.length) {
    const order = ['script', 'image', 'style', 'font', 'data', 'media', 'page', 'other'], label = { script: 'Scripts', image: 'Images', style: 'Styles', font: 'Fonts', data: 'Data', media: 'Video and sound', page: 'The page itself', other: 'Other' };
    const all = film.kinds.reduce((n, k) => n + k.bytes, 0) || 1, kinds = [...film.kinds].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)), end = Math.max(...film.timeline.map(t => t.end || t.start), 1);
    section('weight', 'Downloads', 'What the page downloads', `${plural(film.total, 'file')}, ${size(all)} in total, on a first visit (${film.label.toLowerCase()}). Less is faster, and cheaper on mobile data.`,
      h('div', { className: 'parts', role: 'img', 'aria-label': kinds.map(k => `${label[k.kind]} ${size(k.bytes)}`).join(', ') }, kinds.filter(k => k.bytes).map(k => { const p = 100 * k.bytes / all; return h('i', { className: 'k-' + k.kind, style: `flex:${k.bytes}`, title: `${label[k.kind]}: ${size(k.bytes)}` }, p >= 9 ? Math.round(p) + '%' : ''); })),
      h('div', { className: 'legend' }, kinds.map(k => h('span', {}, h('i', { className: 'k-' + k.kind }), `${label[k.kind]} `, h('span', { className: 'soft' }, `${size(k.bytes)} in ${plural(k.count, 'file')}`)))),
      h('h3', { className: 'gap-top' }, 'Biggest files'), table(['File', 'From', 'Kind', 'Size'], film.biggest.filter(b => b.bytes).map(b => [h('td', { title: b.url }, file(b.url).slice(0, 60)), host(b.url), label[b.kind], size(b.bytes)])),
      h('details', { className: 'more' }, h('summary', {}, `Every download in order${film.total > film.timeline.length ? ` (first ${film.timeline.length})` : ''}`), h('div', { className: 'fall' }, film.timeline.map(t => h('div', { title: t.url }, h('span', {}, file(t.url).slice(0, 34)),
        h('span', { className: 'lane' }, h('i', { className: 'k-' + t.kind, style: `left:${100 * t.start / end}%;width:${Math.max(.4, 100 * ((t.end || end) - t.start) / end)}%` })), h('span', { className: 'soft' }, t.end == null ? 'unfinished' : secs(t.end)))))));
    const others = film.others, theirs = film.cookies.filter(c => !c.own), most = Math.max(...others.map(o => o.count), 1);
    section('others', 'Other companies', 'Other companies on this page', others.length ? `Just opening the page contacts ${others.length >= 40 ? 'at least 40' : others.length} other ${others.length === 1 ? 'domain' : 'domains'}. Each one learns the visitor's internet address, and each one can slow the page down.${r.domains > others.length ? ` After scrolling, there were ${r.domains}.` : ''}` : 'Opening the page contacts no other company. That is good for privacy and for speed.',
      others.length > 0 && table(['Domain', 'What for', 'Requests', '', 'Size'], others.slice(0, 12).map(o => [o.site, h('td', { className: o.what ? '' : 'soft' }, o.what || 'Unknown'), String(o.count), h('td', { className: 'wide' }, h('i', { className: 'hbar', style: `width:${100 * o.count / most}%` })), o.bytes ? size(o.bytes) : '–']), 'nums'),
      others.length > 12 && h('p', { className: 'soft small' }, `And ${others.length - 12} more: ${others.slice(12).map(o => o.site).join(', ')}.`),
      h('h3', { className: 'gap-top' }, 'Cookies'), h('p', {}, film.cookies.length ? `${plural(film.cookies.length, 'cookie')} set before the visitor agreed to anything${theirs.length ? `, ${theirs.length} of them by other companies` : ', all by the site itself'}. If they are used for statistics or advertising, many countries require consent first.` : 'No cookies were set before the visitor did anything.'),
      film.cookies.length > 0 && h('details', { className: 'more' }, h('summary', {}, 'Show the cookies'), table(['Name', 'Set by', 'Kept for'], film.cookies.map(c => [c.name, c.site, c.days ? plural(c.days, 'day') : 'until the browser closes']))));
  }

  // ------------------------------------------------ search and sharing
  const first = r.pages[0] && r.pages[0].about, title = r.pages[0] && r.pages[0].title;
  if (first) {
    const notes = [[!!title && title.length <= 60, !title ? 'The page has no title.' : title.length > 60 ? `The title has ${title.length} characters. Search engines usually cut it at about 60.` : 'The title fits in a search result.'],
      [first.description.length >= 50 && first.description.length <= 160, !first.description ? 'There is no description, so the search engine picks its own text.' : first.description.length > 160 ? `The description has ${first.description.length} characters. Usually about 160 are shown.` : first.description.length < 50 ? 'The description is very short. There is room to say more.' : 'The description has a good length.'],
      [first.indexed, first.indexed ? 'Search engines may list this page.' : 'The page asks search engines not to list it.'], [!!first.share.image, first.share.image ? 'Shared links show a picture.' : 'Shared links show no picture.'],
      [first.headings.filter(x => x.level === 1).length === 1, first.headings.filter(x => x.level === 1).length === 1 ? 'There is exactly one main heading.' : `There are ${first.headings.filter(x => x.level === 1).length || 'no'} main headings. One is best.`]];
    section('find', 'Search and sharing', 'How it looks in search and when shared', 'A close imitation. Real services may choose other text.',
      h('div', { className: 'previews' }, h('figure', {}, h('div', { className: 'result' }, h('span', { className: 'small soft' }, name), h('b', {}, (title || 'No title').slice(0, 60) + (title.length > 60 ? '…' : '')), h('p', { className: 'small' }, first.description ? first.description.slice(0, 160) + (first.description.length > 160 ? '…' : '') : 'No description.')), h('figcaption', {}, 'In a search engine')),
        h('figure', {}, h('div', { className: 'card' }, h('div', { className: first.share.image ? 'has' : 'none' }, first.share.image ? 'Your sharing picture: ' + file(first.share.image) : 'No picture'), h('b', {}, first.share.title || title || name), h('p', { className: 'small soft' }, first.share.description || first.description || name)), h('figcaption', {}, 'In a chat or on social media'))),
      h('ul', { className: 'checks' }, notes.map(([good, t]) => h('li', { className: good ? 'yes' : 'no' }, h('b', {}, good ? 'Good' : 'Improve'), h('span', {}, t)))),
      first.headings.length > 0 && h('details', { className: 'more' }, h('summary', {}, 'Outline of the headings'), h('ul', { className: 'outline' }, first.headings.map(x => h('li', { style: `margin-left:${(x.level - 1) * 24}px` }, h('span', { className: 'soft small' }, 'Level ' + x.level), ' ', x.text || '(empty)')))));
  }

  // ------------------------------------------------ safety
  if (r.protection) section('safety', 'Safety', 'Protection for visitors', `${r.protection.filter(p => p.on).length} of ${r.protection.length} in place. Only encryption and the next three count towards the score.`,
    h('ul', { className: 'checks' }, r.protection.map(p => h('li', { className: p.on ? 'yes' : 'no' }, h('b', {}, p.on ? 'On' : 'Off'), h('span', {}, p.name, h('span', { className: 'soft small' }, ' ' + p.why + '.' + (p.header ? ` Header: ${p.header}` : '')))))));

  // ------------------------------------------------ pages
  const cats = Object.entries(categories).filter(([k]) => k !== 'speed' && k !== 'resilience');
  section('pages', 'Pages', 'Page by page', null,
    r.pages.length > 1 && fs.length > 0 && [h('p', { className: 'soft' }, 'How many different problems each page has in each area.'), h('div', { className: 'scroll' }, h('table', { className: 'map' }, h('thead', {}, h('tr', {}, h('th', {}, 'Page'), cats.map(([, t]) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, r.pages.map(p => h('tr', {}, h('th', { scope: 'row' }, p.path), cats.map(([k]) => { const n = fs.filter(f => f.category === k && f.pages.includes(p.path)).length; return h('td', { style: `--heat:${Math.min(n, 5) * 13}%` }, n ? String(n) : '0'); }))))))],
    r.pages.map(p => h('div', { className: 'page' }, h('h3', {}, p.path), h('p', { className: 'soft small' }, [p.title, p.about && `${plural(p.about.words, 'word')}, ${plural(p.about.images, 'image')}, ${plural(p.about.links, 'link')}, ${plural(p.about.elements, 'element')}, ${(p.about.height / 768).toFixed(1)} laptop screens tall`].filter(Boolean).join('. ')),
      h('div', { className: 'strip', tabIndex: 0, role: 'group', 'aria-label': 'Pictures of ' + p.path }, p.visits.map(v => h('figure', {}, pic(v.shot, `${p.path} on ${v.label}`), h('figcaption', {}, v.label.replace(' · ', ', ') + (v.state === 'ok' ? v.errors ? `: ${plural(v.errors, 'script error')}` : '' : v.state === 'blocked' ? ': turned away by the site' : ': could not open. ' + v.reason))))))));

  // ------------------------------------------------ limits
  const gaps = [graded && r.options.speed && lab.length < 2 && 'Speed could not be fully measured, so ' + (lab.length ? 'only one visitor counts towards it.' : 'it is left out of the score.'),
    r.missing.includes('webkit') && 'Safari\'s engine was not available on this computer, so iPhones were not tested.', r.stand_in && `Chrome was not installed, so ${r.stand_in}, which uses the same engine, stood in for it.`,
    r.missing.includes('firefox') && 'Firefox was not available.', r.missing.includes('edge') && 'Edge was not available.',
    r.links && r.links.unverified > 0 && `${plural(r.links.unverified, 'link')} could not be verified and ${r.links.unverified === 1 ? 'is' : 'are'} not counted as broken.`,
    'Points gained per fix are estimates. Fixing one thing can change another, and speed has to be measured again.', 'Phones and tablets are simulated in desktop browsers. Check important pages on a real phone too.',
    'Automatic checks find only part of all accessibility problems. A person should test with a keyboard and a screen reader.', 'Pages behind a login, forms and payments were not tested.'].filter(Boolean);
  section('limits', 'Limits', 'What this report can\'t tell you', null, h('ul', { className: 'soft small' }, gaps.map(g => h('li', {}, g))));

  // ------------------------------------------------ header and navigation
  const copy = $('copy'); copy.hidden = !fs.length;
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(brief); } catch (e) { const t = h('textarea', { value: brief }); document.body.append(t); t.select(); document.execCommand('copy'); t.remove(); }
    copy.textContent = 'Copied'; setTimeout(() => copy.textContent = 'Copy fix list', 1800);
  };
  if (location.protocol === 'http:') copy.before(h('a', { className: 'button', href: '/' }, 'New test'), h('a', { className: 'button', href: location.pathname, download: `CrashTest ${name.replace(/[^\w.-]+/g, ' ').trim()}.html` }, 'Save report'));
  const links = [...nav.children], parts = links.map(a => $(a.hash.slice(1)));
  const mark = () => { let i = 0; parts.forEach((p, n) => { if (p.getBoundingClientRect().top < 140) i = n; }); if (innerHeight + scrollY >= document.documentElement.scrollHeight - 4) i = parts.length - 1; links.forEach((a, n) => n === i ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current')); };
  addEventListener('scroll', mark, { passive: true }); mark();
  addEventListener('beforeprint', () => document.querySelectorAll('details').forEach(d => d.open = true));
})();
