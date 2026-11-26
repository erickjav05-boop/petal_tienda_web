"""Pruebas de pedidos, inventario y pagos (usan SQLite en memoria)."""
from datetime import date, timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models import DeliveryZone, Order, Product
from app.services import cancel_order, confirm_payment
from config import TestConfig


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        db.session.add(DeliveryZone(nombre="Prueba", codigo_postal_inicio="00000", codigo_postal_fin="99999", costo=50))
        db.session.add(Product(nombre="Ramo", slug="ramo", precio=100, stock=3))
        db.session.commit()
        yield app
        db.session.remove()
        db.drop_all()


def _checkout_data(**extra):
    data = dict(email="a@b.com", nombre="Ana", telefono="5555555555", destinatario="Luz",
                telefono_destinatario="5544444444", calle="Calle", num_ext="1", colonia="Centro",
                municipio="CDMX", estado="CDMX", codigo_postal="06000",
                fecha_entrega=(date.today() + timedelta(days=1)).isoformat(), horario_entrega="09:00 a 13:00",
                acepta_privacidad="on")
    data.update(extra)
    return data


def _buy(client, qty=2, **extra):
    client.post("/carrito/agregar/1")
    if qty > 1:
        client.post("/carrito/actualizar", data={"qty_1": str(qty)})
    return client.post("/checkout", data=_checkout_data(**extra))


def test_checkout_creates_unpaid_order_without_touching_stock(app):
    resp = _buy(app.test_client())
    assert resp.status_code == 302
    assert Product.query.get(1).stock == 3
    assert Order.query.one().estado_pago == "pendiente"


def test_payment_deducts_stock_once_and_cancel_returns_it(app):
    _buy(app.test_client())
    order = Order.query.one()
    assert confirm_payment(order.id, "demo") == "pagado"
    assert Product.query.get(1).stock == 1
    assert confirm_payment(order.id, "demo") == "ya_pagado"
    assert Product.query.get(1).stock == 1
    cancel_order(order.id)
    assert Product.query.get(1).stock == 3


def test_invoice_requires_valid_rfc(app):
    _buy(app.test_client(), requiere_factura="on", rfc="MAL", razon_social="X", regimen_fiscal="601",
         uso_cfdi="G03", cp_fiscal="06000")
    assert Order.query.count() == 0
    _buy(app.test_client(), requiere_factura="on", rfc="XAXX010101000", razon_social="X", regimen_fiscal="601",
         uso_cfdi="G03", cp_fiscal="06000")
    assert Order.query.one().rfc == "XAXX010101000"


def test_admin_panel_requires_login(app):
    assert app.test_client().get("/admin/").status_code == 302


def test_checkout_requires_privacy_consent(app):
    client = app.test_client()
    client.post("/carrito/agregar/1")
    client.post("/checkout", data=_checkout_data(acepta_privacidad=""))
    assert Order.query.count() == 0


def test_cart_quantity_updates_and_caps_at_stock(app):
    client = app.test_client()
    client.post("/carrito/agregar/1")
    data = client.post("/carrito/cantidad/1", json={"qty": 2}).get_json()
    assert data["qty"] == 2 and data["subtotal"] == "200.00"
    data = client.post("/carrito/cantidad/1", json={"qty": 99}).get_json()
    assert data["qty"] == 3 and data["limited"] is True
    data = client.post("/carrito/cantidad/1", json={"qty": 0}).get_json()
    assert data["empty"] is True


def test_demo_payment_stores_only_last4(app):
    client = app.test_client()
    _buy(client)
    order = Order.query.one()
    resp = client.post(f"/pago/{order.folio}/demo", data={"ultimos4": "4242", "marca": "visa"})
    assert resp.status_code == 302
    order = Order.query.one()
    assert order.estado_pago == "pagado"
    from app.models import Payment
    assert Payment.query.one().ultimos4 == "4242"
    assert Product.query.get(1).stock == 1


def test_demo_card_0002_is_rejected(app):
    client = app.test_client()
    _buy(client)
    order = Order.query.one()
    client.post(f"/pago/{order.folio}/demo", data={"ultimos4": "0002", "marca": "visa"})
    assert Order.query.one().estado_pago == "rechazado"
    assert Product.query.get(1).stock == 3
