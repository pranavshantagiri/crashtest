// CrashTest dashboard: polls /api/state and renders the idle / running / result views.
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };

  // Mirrors crashtest/grading.py (WEIGHTS) so the page can show what each category cost.
  var CHECKS = [
    ['speed', 'Speed', 'Main content takes longer than 2.5 s to show, on a laptop and on a phone', 15],
    ['stability', 'Stability', 'JavaScript errors, reported live over WebDriver BiDi', 15],
    ['content', 'Images & links', 'Images that fail to load, links that return an error', 15],
    ['mobile', 'Mobile layout', 'Content wider than the phone, tiny text, small tap targets', 20],
    ['accessibility', 'Accessibility', 'Missing alt text, low contrast, unlabeled controls (axe-core)', 20],
    ['consistency', 'Cross-browser', 'Edge or Firefox render the page differently from Chrome', 10],
    ['basics', 'Page basics', 'No title, description or HTTPS', 5]
  ];
  var NAMES = {}, WEIGHTS = {};
  CHECKS.forEach(function (c) { NAMES[c[0]] = c[1]; WEIGHTS[c[0]] = c[3]; });
  // The steps a window goes through (crashtest/probe.py), used for per-window progress.
  var STEPS = ['Starting browser', 'Loading page', 'Measuring speed', 'Scrolling like a visitor', 'Checking images',
               'Checking layout', 'Accessibility audit (axe-core)', 'Taking screenshot', 'Checking links'];

  var shownResult = null, summaryShown = null, lastScanStatus = null, pinnedHistory = null;
  var builtScan = null, current = null, issueFilter = 'all', profilesKey = null;

  // ------------------------------------------------------------ helpers
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function add(parent) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]); return parent; }
  function show(view) {
    ['idle', 'running', 'result'].forEach(function (v) { $('view-' + v).classList.toggle('hidden', v !== view); });
  }
  function band(v) { return v == null ? 'b-none' : v >= 90 ? 'b-good' : v >= 50 ? 'b-avg' : 'b-poor'; }
  function gradeBand(g) { return /^A/.test(g) ? 'b-good' : /^[BC]$/.test(g) ? 'b-avg' : /^[DF]$/.test(g) ? 'b-poor' : 'b-none'; }
  function setBand(node, cls) { node.className = node.className.replace(/\bb-\w+\b/g, '').trim() + ' ' + cls; }
  function host(url) {
    try {
      var u = new URL(url);
      if (u.pathname.indexOf('/demo/') === 0 && /^(localhost|127\.0\.0\.1)$/.test(u.hostname))
        return 'Snack Order demo (' + (/bug=1/.test(u.search) ? 'buggy' : 'fixed') + ')';
      return u.host.replace(/^www\./, '');
    } catch (e) { return url; }
  }
  function browserOf(w) { return (w.browser || String(w.label || w.id).split(/[\s·-]/)[0]).toLowerCase(); }
  function deviceOf(w) { return w.device || String(w.label || '').split('·').pop().trim(); }
  function kindOf(w) { return w.kind || (/phone/i.test(w.label) ? 'mobile' : /tablet/i.test(w.label) ? 'tablet' : 'desktop'); }
  function logo(w) { return el('span', 'blogo ' + browserOf(w)); }
  function cap(w, extra) {
    var c = el('div', 'device-cap');
    add(c, logo(w), el('span', '', w.label));
    if (extra) c.appendChild(el('span', 'muted', extra));
    return c;
  }
  function deviceFrame(w, height, inner) {
    var vp = w.viewport || [16, 9];
    var d = el('div', 'device ' + kindOf(w));
    var s = el('div', 'screen');
    s.style.setProperty('--ar', vp[0] + ' / ' + vp[1]);
    s.style.setProperty('--h', height + 'px');
    if (inner) s.appendChild(inner);
    return add(d, s);
  }
  function stepPct(w) {
    if (w.status === 'done' || w.status === 'error' || w.status === 'blocked') return 100;
    if (w.status === 'queued') return 0;
    var i = STEPS.indexOf(w.step);
    return i < 0 ? 4 : Math.round((i + 1) / (STEPS.length + 1) * 100);
  }
  function toast(msg, ok) {
    var t = $('toast');
    t.textContent = msg; t.className = 'toast' + (ok ? ' ok' : '');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(function () { t.className = 'toast hidden'; }, 4500);
  }
  function post(path, body) {
    return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || 'Request failed'); return d; }); });
  }
  function retry(img) {  // one quiet retry if a screenshot fails to load
    img.onerror = function () { img.onerror = null; setTimeout(function () { img.src = img.src.split('?')[0] + '?r=' + Date.now(); }, 600); };
  }
  function countUp(node, target) {
    var start = performance.now();
    (function tick(now) {
      var t = Math.min(1, (now - start) / 1300);
      node.textContent = Math.round(target * (1 - Math.pow(1 - t, 3)));
      if (t < 1) requestAnimationFrame(tick);
    })(start);
  }

  // ------------------------------------------------------------ lightbox
  function openShot(src, caption) {
    $('lightbox-img').src = src; $('lightbox-img').alt = caption; $('lightbox-cap').textContent = caption;
    $('lightbox').classList.remove('hidden');
  }
  $('lightbox').addEventListener('click', function () { $('lightbox').classList.add('hidden'); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') $('lightbox').classList.add('hidden'); });

  // ------------------------------------------------------------ actions
  function startScan(url) {
    if (!url) { $('url').focus(); return; }
    $('go').disabled = true;
    pinnedHistory = null;
    post('/api/scan', { url: url }).then(poll).catch(function (e) { toast(e.message); $('go').disabled = false; });
  }
  $('scan-form').addEventListener('submit', function (e) { e.preventDefault(); startScan($('url').value.trim()); });
  document.querySelectorAll('[data-demo]').forEach(function (b) {
    b.addEventListener('click', function () {
      var url = location.origin + '/demo/' + (b.dataset.demo === 'bug' ? '?bug=1' : '');
      $('url').value = url;
      startScan(url);
    });
  });

  // ------------------------------------------------------------ render: idle
  (function renderChecks() {
    var tb = $('idle-checks');
    CHECKS.forEach(function (c) {
      var tr = el('tr');
      var bar = el('div', 'wbar'), i = el('i');
      i.style.width = (c[3] * 4) + 'px';
      add(bar, i, el('span', '', c[3] + '%'));
      var td = el('td'); td.appendChild(bar);
      add(tr, el('td', '', c[1]), el('td', '', c[2]), td);
      tb.appendChild(tr);
    });
  })();

  function renderProfiles(profiles) {
    var key = JSON.stringify(profiles);
    if (key === profilesKey) return;
    profilesKey = key;
    var box = $('idle-devices');
    box.textContent = '';
    $('idle-count').textContent = profiles.length + ' windows, opened in parallel';
    profiles.forEach(function (p) {
      var inner = el('div', 'idle-screen', p.viewport[0] + ' × ' + p.viewport[1]);
      var d = deviceFrame(p, 128, inner);
      d.appendChild(cap(p));
      box.appendChild(d);
    });
  }

  // ------------------------------------------------------------ render: running
  function buildRunning(scan) {
    var grid = $('win-grid');
    grid.textContent = '';
    scan.windows.forEach(function (w) {
      var card = el('div', 'win ' + kindOf(w));
      card.id = 'w-' + w.id;
      var head = el('div', 'device-cap');
      var who = add(el('span', 'who-b'), logo(w), el('span', '', w.label));
      add(head, who, el('span', 'pill'));
      var screen = el('div', 'win-screen');
      var outline = el('div', 'frame-outline');
      var vp = w.viewport || [16, 9];
      outline.style.setProperty('--ar', vp[0] + ' / ' + vp[1]);
      outline.appendChild(el('span', 'state-icon'));
      add(screen, el('div', 'scan-line'), outline);
      var prog = el('div', 'wprog'); prog.appendChild(el('i'));
      add(card, head, screen, el('div', 'step'), prog);
      grid.appendChild(card);
    });
    $('feed').textContent = '';
    builtScan = scan.id;
  }

  function renderRunning(scan) {
    show('running');
    if (builtScan !== scan.id || $('win-grid').children.length !== scan.windows.length) buildRunning(scan);
    $('run-time').textContent = scan.elapsed.toFixed(1);
    $('run-url').textContent = host(scan.url);
    $('run-source').textContent = scan.source.indexOf('audience:') === 0
      ? 'Suggested by ' + scan.source.slice(9) + ' from the audience' : 'Started by the presenter';

    var total = 0, finished = 0;
    scan.windows.forEach(function (w) {
      var card = $('w-' + w.id);
      if (!card) return;
      var pct = stepPct(w);
      total += pct;
      if (pct === 100) finished++;
      card.className = 'win ' + kindOf(w) + ' ' + w.status;
      var pill = card.querySelector('.pill');
      pill.className = 'pill' + (w.issues ? ' poor' : w.status === 'done' ? ' good' : '');
      pill.textContent = w.issues ? w.issues + ' found' : w.status === 'done' ? 'Clean'
        : w.status === 'queued' ? 'Waiting' : w.status === 'blocked' ? 'Blocked' : w.status === 'error' ? 'Error' : 'Running';
      card.querySelector('.state-icon').textContent = w.status === 'done' ? '✓' : (w.status === 'error' || w.status === 'blocked') ? '✕'
        : w.status === 'queued' ? '…' : pct + '%';
      card.querySelector('.step').textContent = w.step;
      card.querySelector('.wprog i').style.width = pct + '%';
    });
    var n = scan.windows.length || 1;
    $('run-progress').style.width = Math.round(total / n) + '%';
    $('run-progress-text').textContent = scan.status === 'scoring' ? 'Scoring and comparing screenshots' : scan.phase ? scan.phase
      : finished + ' of ' + scan.windows.length + ' browsers finished';

    var feed = $('feed');
    var key = scan.events.join('\n');
    if (feed.dataset.key !== key) {
      feed.dataset.key = key;
      feed.textContent = '';
      scan.events.slice().reverse().forEach(function (ev) {
        var at = ev.indexOf(': ');
        var li = el('li'), body = el('div');
        add(body, el('b', '', at > 0 ? ev.slice(0, at) : ''), document.createTextNode(at > 0 ? ' ' : ''), el('span', '', at > 0 ? ev.slice(at + 2) : ev));
        add(li, body);
        feed.appendChild(li);
      });
    }
  }

  // ------------------------------------------------------------ render: result
  function renderSummary(r) {
    var key = r.summary.source + r.summary.text;
    if (summaryShown === key) return;
    summaryShown = key;
    var sum = $('res-summary');
    sum.textContent = '';
    if (r.summary.source === 'ai') sum.appendChild(el('span', 'ai', 'AI summary'));
    sum.appendChild(document.createTextNode(r.summary.text));
  }

  function renderResult(r) {
    show('result');
    if (shownResult === r.id) { renderSummary(r); return; }
    shownResult = r.id; summaryShown = null; current = r; issueFilter = 'all';
    renderSummary(r);
    markActiveHistory();

    var gb = gradeBand(r.grade);  // gauge and grade chip always agree
    var ring = $('grade-ring'), chip = $('grade-letter');
    setBand(ring, gb);
    chip.className = 'grade-chip ' + gradeBand(r.grade);
    chip.textContent = r.grade;
    void chip.offsetWidth; chip.classList.add('reveal');
    var fill = $('ring-fill');
    fill.style.transition = 'none'; fill.style.strokeDashoffset = 327; void fill.getBoundingClientRect();
    fill.style.transition = '';
    setTimeout(function () { fill.style.strokeDashoffset = 327 * (1 - (r.overall || 0) / 100); }, 60);
    countUp($('res-score'), r.overall || 0);

    $('res-url').textContent = host(r.url);
    var who = r.source.indexOf('audience:') === 0 ? ' · suggested by ' + r.source.slice(9) : '';
    var when = r.when ? new Date(r.when).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
    $('res-meta').textContent = r.windows.length + ' browsers · ' + r.duration + ' s' + (when ? ' · ' + when : '') + who;

    renderStats(r);
    renderCosts(r);
    renderIssues();
    renderShots(r);
    renderDiff(r);
    $('res-report').href = '/reports/' + r.id + '/report.html';
  }

  function renderStats(r) {
    var by = { high: 0, medium: 0, low: 0 };
    r.issues.forEach(function (i) { by[i.severity] = (by[i.severity] || 0) + 1; });
    var ok = r.windows.filter(function (w) { return w.status === 'ok'; }).length;
    function secs(ms) { return ms == null ? '–' : (ms / 1000).toFixed(1); }
    function speedTile(name, ms) {  // same limits as Google's Core Web Vitals
      return [name, secs(ms), ms == null ? '' : 's', ms == null ? 'b-none' : ms <= 2500 ? 'b-good' : ms <= 4000 ? 'b-avg' : 'b-poor'];
    }
    var lab = r.speed || [];
    var speedTiles = lab.length ? lab.map(function (l) { return speedTile(l.id === 'phone' ? 'Content on phone' : 'Content on laptop', l.lcp); })
      : [speedTile('Load time', r.loadMs)];
    var tiles = [
      ['High', by.high, '', 'b-poor'], ['Medium', by.medium, '', 'b-avg'], ['Low', by.low, '', 'b-none']
    ].concat(speedTiles, [['Browsers finished', ok, '/ ' + r.windows.length, ok === r.windows.length ? 'b-good' : 'b-poor']]);
    var box = $('res-stats');
    box.textContent = '';
    box.style.setProperty('--tiles', tiles.length);
    tiles.forEach(function (t) {
      var s = el('div', 'stat ' + t[3]);
      var lab = el('p'); add(lab, el('i'), document.createTextNode(t[0]));
      var val = el('b', '', t[1]);
      if (t[2]) val.appendChild(el('small', '', ' ' + t[2]));
      add(s, lab, val);
      box.appendChild(s);
    });
  }

  function renderCosts(r) {
    var box = $('res-bars');
    box.textContent = '';
    var keys = Object.keys(r.scores);
    if (!keys.length) { box.appendChild(el('p', 'empty', 'Nothing could be measured.')); return; }
    var W = keys.reduce(function (s, k) { return s + (WEIGHTS[k] || 0); }, 0) || 1;
    var rows = keys.map(function (k) {
      return { k: k, s: r.scores[k], w: WEIGHTS[k] || 0, lost: (WEIGHTS[k] || 0) * (100 - r.scores[k]) / W };
    }).sort(function (a, b) { return b.lost - a.lost; });
    var lostTotal = 0;
    rows.forEach(function (row, i) {
      lostTotal += row.lost;
      var line = el('div', 'cost ' + band(row.s));
      var track = el('div', 'track'), bar = el('i');
      track.appendChild(bar);
      add(line, el('span', 'name', NAMES[row.k] || row.k), track, el('span', 'sc', row.s), el('span', 'wt', '×' + row.w + '%'),
          el('span', 'lost' + (row.lost < 0.05 ? ' zero' : ''), row.lost < 0.05 ? '0' : '−' + row.lost.toFixed(1)));
      box.appendChild(line);
      setTimeout(function () { bar.style.width = row.s + '%'; }, 250 + i * 90);
    });
    var tot = el('div', 'cost-total');
    add(tot, el('span', '', '100 − ' + lostTotal.toFixed(1) + ' points'), el('span', '', '= ' + r.overall + ' / 100 → ' + r.grade));
    box.appendChild(tot);
  }

  function renderIssues() {
    var r = current;
    var counts = { all: r.issues.length, high: 0, medium: 0, low: 0 };
    r.issues.forEach(function (i) { counts[i.severity]++; });
    $('res-count').textContent = r.issues.length;
    var tabs = $('issue-tabs');
    tabs.textContent = '';
    ['all', 'high', 'medium', 'low'].forEach(function (k) {
      var b = el('button', '', k === 'all' ? 'All' : k[0].toUpperCase() + k.slice(1));
      b.type = 'button'; b.setAttribute('role', 'tab');
      b.setAttribute('aria-selected', String(issueFilter === k));
      b.appendChild(el('span', '', counts[k]));
      b.onclick = function () { issueFilter = k; renderIssues(); };
      tabs.appendChild(b);
    });
    var list = $('res-issues');
    list.textContent = '';
    var n = r.windows.length;
    r.issues.filter(function (i) { return issueFilter === 'all' || i.severity === issueFilter; }).forEach(function (iss, idx) {
      var li = el('li');
      li.style.animationDelay = Math.min(idx * 0.04, 0.6) + 's';
      var sevBand = iss.severity === 'high' ? 'b-poor' : iss.severity === 'medium' ? 'b-avg' : 'b-none';
      var body = el('div');
      add(body, el('strong', '', iss.title), el('p', 'detail', iss.detail));
      var meta = el('div', 'meta');
      meta.appendChild(el('span', 'tag cat', NAMES[iss.category] || iss.category));
      var where = iss.where || [];
      if (where.length && where.length >= n && n > 1) meta.appendChild(el('span', 'tag', 'All ' + n + ' browsers'));
      else where.forEach(function (w) { meta.appendChild(el('span', 'tag', w)); });
      body.appendChild(meta);
      add(li, el('span', 'sev ' + iss.severity + ' ' + sevBand, iss.severity), body);
      list.appendChild(li);
    });
    if (!list.children.length) list.appendChild(el('li', 'empty', r.issues.length ? 'Nothing at this level.' : 'No problems found.'));
  }

  function renderShots(r) {
    var box = $('res-shots');
    box.textContent = '';
    r.windows.forEach(function (w) {
      var inner;
      var src = w.shot ? '/reports/' + r.id + '/' + w.shot : null;
      if (src) { inner = el('img'); inner.src = src; inner.alt = w.label + ' screenshot'; retry(inner); }
      else inner = el('div', 'err-screen', w.status === 'blocked' ? 'Blocked by the site' : (w.error || 'No screenshot'));
      var d = deviceFrame(w, 210, inner);
      var n = w.issueCount || 0;
      var c = cap(w);
      c.appendChild(el('span', 'pill' + (n ? ' poor' : w.status === 'ok' ? ' good' : ''),
        n ? n + ' issue' + (n > 1 ? 's' : '') : w.status === 'ok' ? 'Clean' : w.status));
      d.appendChild(c);
      if (src) d.onclick = function () { openShot(src, w.label + ' · ' + w.viewport[0] + '×' + w.viewport[1]); };
      box.appendChild(d);
    });
  }

  function renderDiff(r) {
    var box = $('res-diff');
    box.textContent = '';
    var pair = ((r.visual && r.visual.pairs) || []).slice().sort(function (a, b) { return b.pct - a.pct; })[0];
    if (!pair) return;
    var block = el('div', 'block');
    var head = el('div', 'block-head');
    add(head, el('h2', '', 'Same page, different browsers'), el('span', 'muted', pair.a + ' vs ' + pair.b));
    var d = el('div', 'diff ' + (pair.pct > 8 ? 'b-poor' : pair.pct > 2 ? 'b-avg' : 'b-good'));
    var src = '/reports/' + r.id + '/' + pair.image;
    var img = el('img'); img.src = src; img.alt = 'Pixel difference between ' + pair.a + ' and ' + pair.b; retry(img);
    img.onclick = function () { openShot(src, pair.a + ' vs ' + pair.b + ' · pixel difference'); };
    var txt = el('div');
    var legend = el('div', 'legend');
    var red = el('span'); var ri = el('i'); ri.style.background = '#e5484d'; add(red, ri, document.createTextNode('Different'));
    var grey = el('span'); var gi = el('i'); gi.style.background = '#b8bec6'; add(grey, gi, document.createTextNode('Moving content, ignored'));
    add(legend, red, grey);
    add(txt, el('div', 'big', pair.pct + '%'),
        el('p', '', 'of the screen differs between ' + pair.a + ' and ' + pair.b + ', after ignoring anything that moves on its own.'), legend);
    add(d, img, txt);
    add(block, head, d);
    box.appendChild(block);
  }

  // ------------------------------------------------------------ render: side + live bar
  function renderQueue(queue) {
    var ul = $('queue');
    ul.textContent = '';
    $('queue-count').textContent = queue.length;
    if (!queue.length) { ul.appendChild(el('li', 'empty', 'Waiting for suggestions')); return; }
    queue.forEach(function (q) {
      var li = el('li');
      var u = el('span', 'u', host(q.url));
      u.title = q.url;
      u.appendChild(el('span', 'by', q.by ? 'from ' + q.by : 'anonymous'));
      var run = el('button', 'run', 'Run'), rej = el('button', 'rej', '✕');
      rej.setAttribute('aria-label', 'Reject ' + q.url);
      run.onclick = function () { $('url').value = q.url; pinnedHistory = null; post('/api/queue/' + q.id + '/run').then(poll).catch(function (e) { toast(e.message); }); };
      rej.onclick = function () { post('/api/queue/' + q.id + '/reject').then(poll); };
      add(li, u, run, rej);
      ul.appendChild(li);
    });
  }

  function renderHistory(items) {
    var ul = $('history');
    ul.textContent = '';
    if (!items.length) { ul.appendChild(el('li', 'empty', 'No tests yet')); return; }
    items.forEach(function (h) {
      var li = el('li', band(h.overall));
      li.dataset.id = h.id;
      li.title = h.url;
      var bar = el('span', 'sbar'), fill = el('i');
      fill.style.width = (h.overall || 0) + '%';
      bar.appendChild(fill);
      add(li, el('span', 'gbadge ' + gradeBand(h.grade), h.grade), el('span', 'u', host(h.url)), bar,
          el('span', 'num', h.overall == null ? '–' : h.overall));
      li.onclick = function () {
        fetch('/api/result/' + h.id).then(function (r) { return r.json(); }).then(function (r) {
          if (r.error) return;
          pinnedHistory = h.id; shownResult = null; renderResult(r);
        });
      };
      ul.appendChild(li);
    });
    markActiveHistory();
  }
  function markActiveHistory() {
    document.querySelectorAll('#history li[data-id]').forEach(function (li) { li.classList.toggle('active', li.dataset.id === shownResult); });
  }

  function renderLive(scan) {
    var live = $('live'), chips = $('live-chips');
    var running = scan && (scan.status === 'running' || scan.status === 'scoring');
    live.classList.toggle('running', !!running);
    chips.textContent = '';
    if (!scan) return;
    if (running) {
      $('live-title').textContent = scan.status === 'scoring' ? 'Scoring' : 'Testing ' + host(scan.url);
      $('live-sub').textContent = scan.elapsed.toFixed(0) + ' s';
    } else {
      $('live-title').textContent = scan.status === 'error' ? 'Test failed' : 'Grade ' + (scan.grade || '?');
      $('live-sub').textContent = host(scan.url);
    }
    scan.windows.forEach(function (w) {
      var c = el('span', 'chip ' + w.status);
      add(c, logo(w), document.createTextNode(deviceOf(w)));
      if (w.issues) c.appendChild(el('b', '', w.issues));
      else if (w.status === 'done') c.appendChild(el('span', 'ok', '✓'));
      var u = el('u'); u.style.width = stepPct(w) + '%';
      c.appendChild(u);
      chips.appendChild(c);
    });
    $('live-ticker').textContent = running ? (scan.events.slice(-1)[0] || '') : '';
  }

  function setConn(ok) {
    var c = $('conn');
    c.className = 'conn ' + (ok ? 'ok' : 'down');
    c.lastChild.textContent = ok ? 'Live' : 'Server offline';
  }

  // ------------------------------------------------------------ poll loop
  function poll() {
    return fetch('/api/state').then(function (r) { return r.json(); }).then(function (s) {
      setConn(true);
      $('submit-url').textContent = s.submitUrl.replace(/^https?:\/\//, '');
      renderProfiles(s.profiles || []);
      // Redraw the lists only when they change, so clicks aren't lost mid-redraw.
      var q = JSON.stringify(s.queue), h = JSON.stringify(s.history);
      if (q !== poll.q) { poll.q = q; renderQueue(s.queue); }
      if (h !== poll.h) { poll.h = h; renderHistory(s.history); }
      var scan = s.scan;
      renderLive(scan);
      var running = scan && (scan.status === 'running' || scan.status === 'scoring');
      $('go').disabled = !!running;
      document.querySelectorAll('[data-demo]').forEach(function (b) { b.disabled = !!running; });
      if (running) { pinnedHistory = null; renderRunning(scan); }
      else if (pinnedHistory) { /* keep the clicked leaderboard entry */ }
      else if (scan && scan.status === 'done') {
        if (lastScanStatus !== 'done' || shownResult === scan.id) {
          return fetch('/api/result/' + scan.id).then(function (r) { return r.json(); }).then(renderResult);
        }
      } else if (scan && scan.status === 'error') { show('idle'); if (lastScanStatus !== 'error') toast('The test failed: ' + (scan.events.slice(-1)[0] || '')); }
      else show('idle');
      lastScanStatus = scan && scan.status;
    }).catch(function () { setConn(false); $('live-title').textContent = 'Server offline'; });
  }
  poll();
  setInterval(poll, 700);
})();
