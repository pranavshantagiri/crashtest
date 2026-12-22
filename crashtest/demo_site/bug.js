/* PLANTED BUGS: only active when the page URL contains ?bug=1.
   Each one is a classic real-world mistake that CrashTest should catch:
   1. Slow page        - a heavy script blocks loading for ~3 seconds
   2. JavaScript error - calls an analytics function that was never loaded
   3. Broken image     - the hero image points at a file that doesn't exist
   4. Broken link      - "Terms" links to a page that was renamed
   5. Mobile overflow  - a promo banner with a fixed 980px width
   6. Accessibility    - image without alt text, unlabeled input, low-contrast text, tiny text
   7. Edge-only bug    - a style that only breaks the layout in Microsoft Edge
   8. Single point of failure - the page stays hidden until another domain's script arrives
   9. Keyboard focus   - the focus outline is switched off
  10. Misleading order button - see app.js. The truth test finds it
*/
(function () {
  if (!/[?&]bug=1/.test(location.search)) return;

  var end = Date.now() + 3000;               // 1. block the page for 3 s
  while (Date.now() < end) { /* busy */ }

  // 8. "Anti-flicker" snippets of testing tools really do this. Here 127.0.0.1 plays the outside company.
  var hide = document.createElement('style');
  hide.textContent = 'main, footer { display: none }';
  document.head.appendChild(hide);
  var vendor = document.createElement('script');
  vendor.src = '//' + (location.hostname === 'localhost' ? '127.0.0.1' : 'localhost') + ':' + location.port + '/demo/vendor.js';
  vendor.onload = function () { hide.remove(); };   // and no onerror: if it never comes, neither does the page
  document.head.appendChild(vendor);

  var focus = document.createElement('style');       // 9. nobody can see where the keyboard is
  focus.textContent = '*:focus, *:focus-visible { outline: none !important; box-shadow: none !important }';
  document.head.appendChild(focus);

  document.addEventListener('DOMContentLoaded', function () {
    var hero = document.getElementById('hero-img');
    hero.src = 'img/hero-banner-final.jpg';   // 3. file doesn't exist
    hero.removeAttribute('alt');              // 6. no alt text

    document.getElementById('terms-link').href = 'terms-and-conditions.html';  // 4. 404

    var promo = document.getElementById('promo');
    promo.style.width = '980px';              // 5. wider than any phone

    var label = document.querySelector('label[for="roll"]');
    label.parentNode.removeChild(label);      // 6. input loses its label

    document.querySelectorAll('.menu p').forEach(function (p) {
      p.style.color = '#c9d3cc';              // 6. low contrast
    });
    document.querySelectorAll('footer p').forEach(function (p) {
      p.style.fontSize = '10px';              // 6. tiny text
    });

    var desc = document.querySelector('meta[name="description"]');
    if (desc) desc.parentNode.removeChild(desc);

    if (/Edg\//.test(navigator.userAgent)) {  // 7. breaks only in Edge
      var menu = document.querySelector('.menu');
      menu.style.gridTemplateColumns = '1fr';
      document.querySelector('.hero').style.display = 'block';
      document.querySelector('.hero').style.background = '#fde8e8';
    }

    trackPageView('home');                   // 2. ReferenceError: never defined
  });
})();
