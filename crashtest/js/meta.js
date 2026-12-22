// Page basics + "is this a bot wall?" detection.
var q = function (s) { return document.querySelector(s); };
var desc = q('meta[name="description"]');
var text = ((document.title || '') + ' ' + (document.body ? document.body.innerText.slice(0, 2000) : '')).toLowerCase();
var wall = /just a moment|attention required|access denied|verify you are (a )?human|are you a robot|captcha|unusual traffic|request blocked/.test(text)
  && (document.body ? document.body.innerText.length < 3000 : true);
return {
  title: document.title || '',
  description: desc ? (desc.getAttribute('content') || '') : '',
  h1: document.querySelectorAll('h1').length,
  lang: document.documentElement.getAttribute('lang') || '',
  viewport: !!q('meta[name="viewport"]'),
  favicon: !!q('link[rel~="icon"]'),
  https: location.protocol === 'https:',
  finalUrl: location.href,
  blocked: wall
};
