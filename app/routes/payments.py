import re

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, url_for)

from .. import payments as gateway
from ..extensions import csrf
from ..models import Order
from ..services import confirm_payment, reject_payment

payments_bp = Blueprint("payments", __name__)
BRANDS = {"visa", "mastercard", "amex", "otra"}


def _mode():
    return current_app.config["PAYMENT_MODE"]


@payments_bp.get("/pago/<folio>")
def payment(folio):
    order = Order.query.filter_by(folio=folio).first_or_404()
    if order.estado_pago == "pagado":
        return redirect(url_for("cart.confirmation", folio=folio))
    return render_template("store/payment.html", order=order, mode=_mode(),
                           public_key=current_app.config["MERCADOPAGO_PUBLIC_KEY"])


@payments_bp.post("/pago/<folio>/tarjeta")
def card(folio):
    """Cobro con el token de Mercado Pago. Recibe JSON del formulario de tarjeta."""
    if _mode() != "mercadopago":
        abort(404)
    order = Order.query.filter_by(folio=folio).first_or_404()
    if order.estado_pago == "pagado":
        return jsonify(ok=True, redirect=url_for("cart.confirmation", folio=folio))
    form = request.get_json(silent=True) or {}
    if not form.get("token") or not form.get("payment_method_id"):
        return jsonify(ok=False, message="Datos de tarjeta incompletos."), 400
    try:
        mp = gateway.charge_card(order, form, current_app.config["PUBLIC_BASE_URL"])
    except gateway.PaymentError as exc:
        current_app.logger.error("Mercado Pago: %s", exc)
        return jsonify(ok=False, message="No pudimos procesar la tarjeta. Revisa los datos o intenta con otra."), 502
    last4 = (mp.get("card") or {}).get("last_four_digits")
    brand = mp.get("payment_method_id")
    status = mp.get("status")
    if status == "approved":
        if not gateway.amount_matches(mp, order):
            current_app.logger.warning("Monto no coincide en %s", order.folio)
            return jsonify(ok=False, message="El monto cobrado no coincide. Contacta a Petal."), 400
        confirm_payment(order.id, "mercadopago", str(mp.get("id")), marca=brand, ultimos4=last4)
        return jsonify(ok=True, redirect=url_for("cart.confirmation", folio=folio))
    if status in ("in_process", "pending"):
        return jsonify(ok=True, redirect=url_for("cart.confirmation", folio=folio))  # el webhook confirmará
    reject_payment(order.id, "mercadopago", str(mp.get("id")), marca=brand, ultimos4=last4)
    return jsonify(ok=False, message="La tarjeta fue rechazada. Intenta con otra."), 402


@payments_bp.post("/pago/<folio>/demo")
def demo(folio):
    """Simula la pasarela. Solo existe con PAYMENT_MODE=demo.

    El navegador manda únicamente marca y últimos 4 dígitos (los campos de la
    tarjeta no tienen atributo name, así que nunca se envían). Los 4 últimos
    dígitos 0002 simulan una tarjeta rechazada.
    """
    if _mode() != "demo":
        abort(404)
    order = Order.query.filter_by(folio=folio).first_or_404()
    last4 = request.form.get("ultimos4", "")
    brand = request.form.get("marca", "otra")
    if not re.fullmatch(r"\d{4}", last4) or brand not in BRANDS:
        flash("Revisa los datos de la tarjeta.", "error")
        return redirect(url_for("payments.payment", folio=folio))
    if last4 == "0002":
        reject_payment(order.id, "demo", marca=brand, ultimos4=last4)
        flash("Tarjeta rechazada (demostración). Prueba con otra.", "error")
        return redirect(url_for("payments.payment", folio=folio))
    result = confirm_payment(order.id, "demo", f"DEMO-{order.folio}", marca=brand, ultimos4=last4)
    if result == "revision_stock":
        flash("Pago recibido, pero faltan existencias; el equipo te contactará.", "warning")
    else:
        flash("Pago aprobado (demostración).", "success")
    return redirect(url_for("cart.confirmation", folio=folio))


@payments_bp.get("/pago/retorno/<folio>")
def back(folio):
    """Regreso a la tienda. El estado real viene del servidor, no de la URL."""
    Order.query.filter_by(folio=folio).first_or_404()
    return redirect(url_for("cart.confirmation", folio=folio))


@payments_bp.post("/pago/webhook")
@csrf.exempt
def webhook():
    """Notificación de Mercado Pago. Se verifica el pago consultando la API."""
    if _mode() != "mercadopago":
        abort(404)
    body = request.get_json(silent=True) or {}
    payment_id = (body.get("data") or {}).get("id") or request.args.get("data.id") or request.args.get("id")
    topic = body.get("type") or request.args.get("type") or request.args.get("topic")
    if topic != "payment" or not payment_id:
        return jsonify(ok=True), 200
    try:
        mp = gateway.fetch_payment(payment_id)
    except (gateway.PaymentError, ValueError):
        return jsonify(ok=False), 502  # Mercado Pago reintenta
    order = Order.query.filter_by(folio=mp.get("external_reference")).first()
    if not order:
        return jsonify(ok=False), 404
    last4 = (mp.get("card") or {}).get("last_four_digits")
    brand = mp.get("payment_method_id")
    if mp.get("status") == "approved":
        if not gateway.amount_matches(mp, order):
            current_app.logger.warning("Monto no coincide en %s", order.folio)
            return jsonify(ok=False), 400
        confirm_payment(order.id, "mercadopago", str(payment_id), marca=brand, ultimos4=last4)
    elif mp.get("status") in ("rejected", "cancelled"):
        reject_payment(order.id, "mercadopago", str(payment_id), marca=brand, ultimos4=last4)
    return jsonify(ok=True), 200
