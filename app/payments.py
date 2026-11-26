"""Pasarela de pago: modo demo y Mercado Pago (formulario de tarjeta "Card Payment Brick").

Petal NUNCA recibe ni guarda números de tarjeta ni CVV. En modo Mercado Pago el
formulario se muestra dentro de la página pero lo procesa Mercado Pago, que
devuelve un token de un solo uso; el servidor cobra con ese token.
"""
import json
import urllib.error
import urllib.request
from decimal import Decimal

from flask import current_app

API = "https://api.mercadopago.com"


class PaymentError(Exception):
    """Error al hablar con la pasarela."""


def _request(method, path, payload=None, idempotency_key=None):
    token = current_app.config["MERCADOPAGO_ACCESS_TOKEN"]
    if not token:
        raise PaymentError("Falta MERCADOPAGO_ACCESS_TOKEN en .env")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    if idempotency_key:
        headers["X-Idempotency-Key"] = idempotency_key
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        # Mercado Pago responde 4xx con un JSON que explica el rechazo.
        try:
            detail = json.loads(exc.read().decode())
        except Exception:
            detail = {}
        raise PaymentError(detail.get("message") or f"Mercado Pago respondió {exc.code}") from exc
    except (urllib.error.URLError, ValueError) as exc:
        raise PaymentError(f"No se pudo contactar a Mercado Pago: {exc}") from exc


def charge_card(order, form, base_url):
    """Cobra el pedido con el token que generó el formulario de Mercado Pago.

    El monto se toma SIEMPRE del pedido en la base de datos, nunca del navegador.
    """
    payer = form.get("payer") or {}
    payload = {
        "transaction_amount": float(order.total),
        "token": form["token"],
        "description": f"Pedido {order.folio} - Petal",
        "installments": 1,
        "payment_method_id": form["payment_method_id"],
        "payer": {"email": order.email_cliente},
        "external_reference": order.folio,
        "notification_url": f"{base_url}/pago/webhook",
        "statement_descriptor": "PETAL",
    }
    if form.get("issuer_id"):
        payload["issuer_id"] = int(form["issuer_id"])
    if payer.get("identification"):
        payload["payer"]["identification"] = payer["identification"]
    return _request("POST", "/v1/payments", payload, idempotency_key=f"{order.folio}-{form['token'][:16]}")


def fetch_payment(payment_id):
    """Consulta un pago directamente a Mercado Pago (no se confía en lo que manda el webhook)."""
    return _request("GET", f"/v1/payments/{int(payment_id)}")


def amount_matches(mp_payment, order):
    """El monto y la moneda cobrados deben coincidir con el pedido."""
    try:
        paid = Decimal(str(mp_payment.get("transaction_amount")))
    except Exception:
        return False
    return paid == Decimal(order.total) and mp_payment.get("currency_id") == "MXN"
