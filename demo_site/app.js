// Snack Order: tiny cart logic.
var cart = [];
document.querySelectorAll('.menu button').forEach(function (btn) {
  btn.addEventListener('click', function () {
    cart.push(btn.dataset.item);
    document.getElementById('cart-count').textContent = cart.length;
    document.getElementById('cart-summary').textContent = cart.join(', ');
  });
});
document.getElementById('order-form').addEventListener('submit', function (e) {
  e.preventDefault();
  document.getElementById('order-status').textContent =
    cart.length ? 'Order placed! Pick it up at the counter in 5 minutes.' : 'Add something to your order first.';
});
