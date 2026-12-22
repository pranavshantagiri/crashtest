const $ = id => document.getElementById(id);
const h = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter(k => k != null)); return e; };
const post = async (path, body) => {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json(); if (!r.ok) throw new Error(d.error); return d;
};
let watching = null, stopped = false;

async function start(url) {
  $('problem').textContent = '';
  try {
    watching = (await post('/api/run', { url, pages: +$('pages').value, stress: $('stress').checked, speed: $('speed').checked })).id;
    $('screens').replaceChildren(); tick();
  } catch (e) { $('problem').textContent = e.message; }
}
$('form').onsubmit = e => { e.preventDefault(); start($('url').value); };
$('demo').onclick = () => start(location.origin + '/demo/?bug=1');

async function truth(url, demo) {
  $('problem').textContent = '';
  try {
    watching = (await post('/api/truth', { url, demo, mine: demo || $('mine').checked, reader: $('reader').value })).id;
    $('screens').replaceChildren(); tick();
  } catch (e) { $('problem').textContent = e.message; }
}
$('teach').onclick = () => { if (!$('url').value.trim()) { $('problem').textContent = 'Type your website\'s address in the box above first.'; return $('url').focus(); } truth($('url').value, false); };
$('truthdemo').onclick = () => truth(location.origin + '/demo/?bug=1', true);
$('finished').onclick = () => { $('finished').hidden = true; post('/api/finished', {}); };
$('reader').onchange = () => $('sends').hidden = !$('reader').value;
$('truth').ontoggle = async () => {
  if (!$('truth').open || $('reader').length > 1) return;
  const list = await (await fetch('/api/readers')).json();
  $('reader').append(...list.map(a => h('option', { value: a.id }, 'ask ' + a.name)));
};

function screen(s) {
  let f = $('s-' + s.id);
  if (!f) {
    f = h('figure', { className: 'screen', id: 's-' + s.id }, h('div', { className: 'view' }, 'Opening'), h('figcaption', {}));
    f.firstChild.style.width = Math.round(Math.max(110, Math.min(410, 230 * s.w / s.h))) + 'px'; $('screens').append(f);
  }
  if (s.n && f.dataset.n != s.n) {
    f.dataset.n = s.n; const i = new Image(); i.alt = 'Live picture from ' + s.label;
    i.onload = () => f.firstChild.replaceChildren(i); i.src = `/api/frame/${s.id}?${s.n}`;
  }
  f.lastChild.textContent = `${s.label}: ${{ loading: 'opening', testing: 'testing', ok: 'done', blocked: 'turned away', failed: 'could not open' }[s.state]}`;
}

// The stages of a crash test, by the words the phase starts with. A truth test has none.
const STAGES = [['Visiting', 'Visit'], ['Exploring', 'Explore'], ['Checking', 'Confirm'], ['Crash tests', 'Crash tests'], ['Speed lab', 'Speed lab']];
function stages(s) {
  const now = STAGES.findIndex(x => s.phase.startsWith(x[0])); $('stages').hidden = now < 0;
  $('stages').replaceChildren(...STAGES.map(([, t], i) => { const li = h('li', { className: i < now ? 'past' : i === now ? 'now' : '' }, t); if (i === now) li.setAttribute('aria-current', 'step'); return li; }));
}

async function tick() {
  if (stopped) return;
  let s; try { s = await (await fetch('/api/live')).json(); } catch (e) { $('problem').textContent = 'CrashTest has stopped. Start it again from the terminal.'; $('start').hidden = false; $('live').hidden = true; return; }
  const on = s.state === 'running';
  if (on) {
    watching = s.id; $('start').hidden = $('past').hidden = true; $('live').hidden = false;
    if ($('phase').textContent !== s.phase) $('phase').textContent = s.phase;
    $('where').textContent = s.recording ? 'Stop when you see the confirmation. Then close that window, or press the button here.' : `${s.url}, ${Math.round(s.elapsed)} seconds so far`;
    $('finished').hidden = !s.recording; stages(s);
    s.screens.forEach(screen); $('log').replaceChildren(...s.log.slice(-6).reverse().map(t => h('div', {}, t)));
    return setTimeout(tick, 600);
  }
  if (watching && s.id === watching) {
    if (s.state === 'done') return location.href = `/runs/${s.id}/report.html`;
    $('problem').textContent = s.error || 'The run stopped unexpectedly.';
  }
  watching = null; $('live').hidden = true; $('start').hidden = $('past').hidden = false; past();
}

async function about() {
  let a; try { a = await (await fetch('/api/about')).json(); } catch (e) { return; }
  const b = a.browsers, names = [b.chrome ? 'Chrome' : b.edge && 'Edge in place of Chrome', b.edge && b.chrome && 'Edge', b.firefox && 'Firefox', b.webkit && 'iPhone'].filter(Boolean);
  const line = [names.length ? `Tests with ${names.join(', ')}. ` : 'No browser was found. Install Google Chrome, then reload this page. '];
  if (!b.webkit) {
    if (a.iphone.state === 'working') { line.push('Adding the iPhone visitor. This can take a few minutes.'); setTimeout(about, 1500); }
    else {
      const add = h('button', { type: 'button' }, 'Add an iPhone visitor');
      add.onclick = async () => { await post('/api/add-iphone', {}); about(); };
      line.push(add, h('span', {}, ' ' + (a.iphone.error ? 'That didn\'t work: ' + a.iphone.error : 'Downloads Safari\'s engine from Playwright, once.')));
    }
  }
  $('setup').replaceChildren(...line);
}
$('quit').onclick = async () => {
  const busy = watching && !confirm('A test is running. Quit anyway?'); if (busy) return;
  try { await post('/api/quit', {}); } catch (e) {}
  document.querySelector('main').replaceChildren(h('h1', { style: 'margin-top:56px' }, 'CrashTest is closed.'), h('p', { className: 'soft' }, 'You can close this tab.')); $('quit').remove(); watching = null; stopped = true;
};

async function past() {
  const list = await (await fetch('/api/history')).json();
  $('past').hidden = !list.length;
  $('runs').replaceChildren(...list.map(r => {
    const del = h('button', { type: 'button' }, 'Delete');
    del.setAttribute('aria-label', `Delete the run of ${r.url}`);
    del.onclick = async () => { if (confirm(`Delete the report for ${r.url}? This can't be undone.`)) { await post('/api/delete', { id: r.id }); past(); } };
    const good = r.overall >= 90 ? 'good' : r.overall >= 70 ? 'mid' : 'bad';
    return h('li', {}, h('span', { className: 'num ' + (r.kind === 'truth' ? r.honest === r.tests ? 'good' : 'bad' : r.overall == null ? 'soft' : good) }, r.kind === 'truth' ? `${r.honest}/${r.tests}` : r.overall == null ? '–' : String(r.overall)),
      h('div', {}, h('a', { href: `/runs/${r.id}/report.html` }, r.url.replace(/^https?:\/\//, '')), h('div', { className: 'soft small' }, `${new Date(r.when).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}, ` + (r.kind === 'truth' ? 'truth test' : r.outcome === 'graded' ? `${r.findings} finding${r.findings === 1 ? '' : 's'} on ${r.pages} page${r.pages === 1 ? '' : 's'}` : r.outcome === 'blocked' ? 'turned away by the site' : 'could not open'))), del);
  }));
}
tick();
about();
