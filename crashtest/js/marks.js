// Hide (arg false) or restore (arg true) the outlines CrashTest drew, so the
// screenshots used for the Chrome-vs-Edge comparison show only the website itself.
var show = !!arguments[0];
(window.__ctMarks || []).forEach(function (m) {
  var el = m[0];
  if (!show) {
    if (el.__ctMarked === undefined) el.__ctMarked = el.getAttribute('style');
    if (m[1] === null) el.removeAttribute('style'); else el.setAttribute('style', m[1]);
  } else if (el.__ctMarked !== undefined) {
    el.setAttribute('style', el.__ctMarked);
  }
});
