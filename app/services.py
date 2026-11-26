"""Reglas de negocio de pedidos: confirmación de pago, inventario y bitácora.

Todas las operaciones de inventario se hacen dentro de una transacción con
bloqueo de filas (SELECT ... FOR UPDATE) para evitar vender de más.
"""
from flask_login import current_user

from .extensions import db
from .models import AuditLog, InventoryMovement, Order, Payment, Product


def audit(accion, detalle=""):
    """Agrega un registro a la bitácora (el commit lo hace quien llama)."""
    user_id = current_user.id if getattr(current_user, "is_authenticated", False) else None
    db.session.add(AuditLog(usuario_id=user_id, accion=accion, detalle=detalle[:255]))


def _lock_order(order_id):
    return db.session.execute(
        db.select(Order).where(Order.id == order_id).with_for_update()
    ).scalar_one()


def _lock_products(product_ids):
    rows = db.session.execute(
        db.select(Product).where(Product.id.in_(product_ids)).order_by(Product.id).with_for_update()
    ).scalars().all()
    return {p.id: p for p in rows}


def confirm_payment(order_id, proveedor, referencia=None, marca=None, ultimos4=None):
    """Marca el pedido como pagado y descuenta inventario en una sola transacción.

    Es idempotente: si el pedido ya estaba pagado no vuelve a descontar.
    Devuelve "pagado", "ya_pagado" o "revision_stock" (pagado pero sin existencias).
    """
    try:
        order = _lock_order(order_id)
        if order.estado_pago == "pagado":
            db.session.rollback()
            return "ya_pagado"
        payment = (Payment.query.filter_by(pedido_id=order.id).order_by(Payment.id.desc()).first()
                   or Payment(pedido_id=order.id, monto=order.total))
        payment.proveedor = proveedor
        payment.estado = "aprobado"
        payment.referencia_externa = referencia
        payment.marca = marca
        payment.ultimos4 = ultimos4
        db.session.add(payment)
        order.estado_pago = "pagado"

        needed = {}
        for item in order.items:
            if item.producto_id:
                needed[item.producto_id] = needed.get(item.producto_id, 0) + item.cantidad
        products = _lock_products(list(needed))
        enough = all(pid in products and products[pid].stock >= qty for pid, qty in needed.items())
        if enough:
            for pid, qty in needed.items():
                products[pid].stock -= qty
                db.session.add(InventoryMovement(producto_id=pid, tipo="salida", cantidad=qty,
                                                 motivo=f"Venta {order.folio}"))
            order.stock_descontado = True
            order.estado_pedido = "pagado"
            result = "pagado"
        else:
            order.estado_pedido = "revision_stock"
            result = "revision_stock"
        audit("pago_confirmado", f"{order.folio} vía {proveedor} ({result})")
        db.session.commit()
        return result
    except Exception:
        db.session.rollback()
        raise


def reject_payment(order_id, proveedor, referencia=None, marca=None, ultimos4=None):
    """Registra un pago rechazado sin tocar el inventario."""
    order = _lock_order(order_id)
    payment = Payment.query.filter_by(pedido_id=order.id).order_by(Payment.id.desc()).first()
    if payment and order.estado_pago != "pagado":
        payment.estado = "rechazado"
        payment.proveedor = proveedor
        payment.referencia_externa = referencia
        payment.marca = marca
        payment.ultimos4 = ultimos4
        order.estado_pago = "rechazado"
        audit("pago_rechazado", f"{order.folio} vía {proveedor}")
    db.session.commit()


def cancel_order(order_id, motivo="Cancelación"):
    """Cancela el pedido y devuelve el inventario si ya se había descontado."""
    try:
        order = _lock_order(order_id)
        if order.estado_pedido == "cancelado":
            db.session.rollback()
            return
        if order.stock_descontado:
            needed = {}
            for item in order.items:
                if item.producto_id:
                    needed[item.producto_id] = needed.get(item.producto_id, 0) + item.cantidad
            products = _lock_products(list(needed))
            for pid, qty in needed.items():
                if pid in products:
                    products[pid].stock += qty
                    db.session.add(InventoryMovement(producto_id=pid, tipo="entrada", cantidad=qty,
                                                     motivo=f"{motivo} {order.folio}"))
            order.stock_descontado = False
        if order.estado_pago == "pagado":
            order.estado_pago = "reembolso_pendiente"
        order.estado_pedido = "cancelado"
        audit("pedido_cancelado", f"{order.folio}: {motivo}")
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
