// Snack Order: tiny cart logic.
var cart = [];
var broken = /[?&]bug=1/.test(location.search);
var button = document.querySelector('#order-form button');
var orderId = null;
document.querySelectorAll('.menu button').forEach(function (btn) {
  btn.addEventListener('click', function () {
    cart.push(btn.dataset.item);
    document.getElementById('cart-count').textContent = cart.length;
    document.getElementById('cart-summary').textContent = cart.join(', ');
  });
});

function say(text) { document.getElementById('order-status').textContent = text; }
function send(order, limit) {
  return fetch('order', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(order), signal: limit });
}

document.getElementById('order-form').addEventListener('submit', function (e) {
  e.preventDefault();
  if (!cart.length) return say('Add something to your order first.');
  var order = { roll: document.getElementById('roll').value, items: cart };

  if (broken) {
    // PLANTED BUG 10: a very common way to write it, and wrong in four ways. It never looks at whether the answer
    // was an error, sets no time limit, leaves the button on, and gives the order no ID.
    send(order).then(function () { say('Order placed! Pick it up at the counter in 5 minutes.'); })
      .catch(function () { say('Something went wrong. Please try again.'); });
    return;
  }

  orderId = orderId || Date.now().toString(36) + Math.random().toString(36).slice(2);  // one ID for every attempt at this order
  order.requestId = orderId;
  button.disabled = true;
  say('Placing your order…');
  send(order, AbortSignal.timeout(6000)).then(function (r) {
    if (r.ok) { orderId = null; return say('Order placed! Pick it up at the counter in 5 minutes.'); }
    say('The canteen could not take your order. It was not placed. Please try again.');
  }).catch(function () {
    say('We lost the connection, so we are not sure if your order arrived. Press "Place order" again: it will not be ordered twice.');
  }).finally(function () { button.disabled = false; });
});
