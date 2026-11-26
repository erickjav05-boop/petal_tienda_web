/* Carrito: cada cambio se guarda y se recalcula solo, sin botón "Actualizar". */
(function () {
  var list = document.getElementById("cart-list");
  if (!list) return;
  var token = document.querySelector('meta[name="csrf-token"]').content;
  var baseUrl = list.dataset.url;           // termina en /0
  var timers = {};

  function urlFor(id) { return baseUrl.replace(/0$/, id); }

  function send(row, qty) {
    var id = row.dataset.id;
    fetch(urlFor(id), {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRFToken": token},
      body: JSON.stringify({qty: qty})
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d.ok) return;
      document.getElementById("subtotal").textContent = d.subtotal;
      var badge = document.getElementById("cart-count");
      if (badge) { badge.textContent = d.count; badge.hidden = d.count === 0; }
      if (d.qty === 0) {
        row.remove();
        if (d.empty) { window.location.reload(); }
        return;
      }
      row.querySelector(".qty-input").value = d.qty;
      row.querySelector(".line-total").textContent = "$" + d.line;
      row.querySelector(".stock-note").hidden = !d.limited;
    });
  }

  function schedule(row, qty) {
    clearTimeout(timers[row.dataset.id]);
    timers[row.dataset.id] = setTimeout(function () { send(row, qty); }, 250);
  }

  list.addEventListener("click", function (e) {
    var row = e.target.closest(".cart-row");
    if (!row) return;
    var input = row.querySelector(".qty-input");
    if (e.target.classList.contains("qty-btn")) {
      var next = Math.max(1, (parseInt(input.value, 10) || 1) + parseInt(e.target.dataset.delta, 10));
      input.value = next;
      schedule(row, next);
    } else if (e.target.classList.contains("remove")) {
      send(row, 0);
    }
  });

  list.addEventListener("input", function (e) {
    if (!e.target.classList.contains("qty-input")) return;
    var qty = parseInt(e.target.value, 10);
    if (qty >= 1) schedule(e.target.closest(".cart-row"), qty);
  });
})();
