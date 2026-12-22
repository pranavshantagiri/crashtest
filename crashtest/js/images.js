// Broken images (outlined red) and images without alt text.
var out = { total: 0, broken: [], noAlt: 0 };
var imgs = Array.prototype.slice.call(document.images);
out.total = imgs.length;
imgs.forEach(function (img) {
  if (img.closest && img.closest('#__crashtest_hud')) return;
  var src = img.currentSrc || img.getAttribute('src') || '';
  if (!img.hasAttribute('alt')) out.noAlt++;
  if (src && img.complete && img.naturalWidth === 0 && !/^data:/.test(src)) {
    if (out.broken.length < 15) out.broken.push(img.currentSrc || img.src);
    (window.__ctMarks = window.__ctMarks || []).push([img, img.getAttribute('style')]); 
    img.style.outline = '6px solid #ff3b30';
    img.style.outlineOffset = '-3px';
    img.style.minWidth = '60px'; img.style.minHeight = '40px';
    img.style.background = 'rgba(255,59,48,.18)';
  }
});
return out;
