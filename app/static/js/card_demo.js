/* Formulario de tarjeta del modo demostración.
   Valida en el navegador y solo envía marca y últimos 4 dígitos. */
(function () {
  var form = document.getElementById("demo-card-form");
  if (!form) return;
  var num = document.getElementById("card-number");
  var exp = document.getElementById("card-exp");
  var cvv = document.getElementById("card-cvv");
  var holder = document.getElementById("card-holder");
  var err = document.getElementById("card-error");

  num.addEventListener("input", function () {
    var d = num.value.replace(/\D/g, "").slice(0, 16);
    num.value = d.replace(/(.{4})/g, "$1 ").trim();
  });
  exp.addEventListener("input", function () {
    var d = exp.value.replace(/\D/g, "").slice(0, 4);
    exp.value = d.length > 2 ? d.slice(0, 2) + "/" + d.slice(2) : d;
  });

  function luhn(n) {
    var sum = 0, alt = false;
    for (var i = n.length - 1; i >= 0; i--) {
      var x = parseInt(n[i], 10);
      if (alt) { x *= 2; if (x > 9) x -= 9; }
      sum += x; alt = !alt;
    }
    return sum % 10 === 0;
  }
  function brand(n) {
    if (/^4/.test(n)) return "visa";
    if (/^(5[1-5]|2[2-7])/.test(n)) return "mastercard";
    if (/^3[47]/.test(n)) return "amex";
    return "otra";
  }
  function fail(msg) { err.textContent = msg; err.hidden = false; }

  form.addEventListener("submit", function (e) {
    var n = num.value.replace(/\D/g, "");
    var m = /^(\d{2})\/(\d{2})$/.exec(exp.value);
    err.hidden = true;
    if (n.length < 13 || !luhn(n)) { e.preventDefault(); return fail("El número de tarjeta no es válido."); }
    if (!holder.value.trim()) { e.preventDefault(); return fail("Escribe el nombre del titular."); }
    if (!m || +m[1] < 1 || +m[1] > 12) { e.preventDefault(); return fail("La fecha de vencimiento no es válida."); }
    var now = new Date();
    if (2000 + +m[2] < now.getFullYear() || (2000 + +m[2] === now.getFullYear() && +m[1] < now.getMonth() + 1)) {
      e.preventDefault(); return fail("La tarjeta está vencida.");
    }
    if (!/^\d{3,4}$/.test(cvv.value)) { e.preventDefault(); return fail("El CVV debe tener 3 o 4 dígitos."); }
    document.getElementById("ultimos4").value = n.slice(-4);
    document.getElementById("marca").value = brand(n);
    // Se borran los campos sensibles antes de enviar.
    num.value = ""; cvv.value = ""; exp.value = ""; holder.value = "";
  });
})();
