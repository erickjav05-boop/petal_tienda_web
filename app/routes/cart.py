import re
from datetime import date
from decimal import Decimal
from uuid import uuid4
from flask import Blueprint, jsonify, render_template, session, request, redirect, url_for, flash
from flask_login import current_user
from ..extensions import db
from flask import current_app
from ..models import Product, Order, OrderItem, Payment, DeliveryZone

RFC_RE = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")
CP_RE = re.compile(r"^\d{5}$")

cart_bp = Blueprint("cart", __name__)

def cart_data():
    cart = session.get("cart", {})
    items, subtotal = [], Decimal("0.00")
    for product_id, qty in cart.items():
        product = db.session.get(Product, int(product_id))
        if product and product.activo:
            line = product.precio_actual * int(qty)
            subtotal += line
            items.append({"product": product, "qty": int(qty), "line": line})
    return items, subtotal

@cart_bp.get("/carrito")
def view_cart():
    items, subtotal = cart_data()
    return render_template("store/cart.html", items=items, subtotal=subtotal)

@cart_bp.post("/carrito/agregar/<int:product_id>")
def add_to_cart(product_id):
    product = db.session.get(Product, product_id)
    if not product or not product.activo:
        flash("Producto no disponible.", "error")
    else:
        cart = session.get("cart", {})
        key = str(product_id)
        if int(cart.get(key, 0)) + 1 > product.stock:
            flash("No hay más existencias de este producto.", "error")
        else:
            cart[key] = int(cart.get(key, 0)) + 1
            session["cart"] = cart
            flash("Producto agregado al carrito.", "success")
    return redirect(request.referrer or url_for("store.catalog"))

def _money(value):
    return f"{Decimal(value):,.2f}"


@cart_bp.post("/carrito/cantidad/<int:product_id>")
def set_quantity(product_id):
    """Cambia la cantidad de un producto (la usa el carrito sin botón de actualizar).

    Devuelve JSON con la cantidad real, el total de la línea y el subtotal.
    Una cantidad de 0 quita el producto.
    """
    data = request.get_json(silent=True) or {}
    try:
        qty = int(data.get("qty"))
    except (TypeError, ValueError):
        return jsonify(ok=False), 400
    requested = qty
    cart = session.get("cart", {})
    key = str(product_id)
    product = db.session.get(Product, product_id)
    if not product or not product.activo or qty <= 0:
        cart.pop(key, None)
        qty = 0
    else:
        qty = min(qty, product.stock)
        if qty <= 0:
            cart.pop(key, None)
        else:
            cart[key] = qty
    session["cart"] = cart
    items, subtotal = cart_data()
    line = product.precio_actual * qty if product and qty else Decimal("0")
    return jsonify(ok=True, qty=qty, line=_money(line), subtotal=_money(subtotal),
                   count=sum(i["qty"] for i in items), empty=not items,
                   limited=bool(product and 0 < qty < requested))


@cart_bp.post("/carrito/actualizar")
def update_cart():
    cart = {}
    for key, value in request.form.items():
        if key.startswith("qty_"):
            try:
                qty = int(value)
                product_id = key[4:]
                product = db.session.get(Product, int(product_id))
                if product and 0 < qty <= product.stock:
                    cart[product_id] = qty
            except (ValueError, TypeError):
                pass
    session["cart"] = cart
    return redirect(url_for("cart.view_cart"))

@cart_bp.post("/carrito/quitar/<int:product_id>")
def remove_item(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart.view_cart"))

@cart_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, subtotal = cart_data()
    if not items:
        flash("Tu carrito está vacío.", "error")
        return redirect(url_for("store.catalog"))
    if request.method == "POST":
        f = request.form
        required = ["email", "nombre", "telefono", "destinatario", "telefono_destinatario",
                    "calle", "num_ext", "colonia", "municipio", "estado", "codigo_postal",
                    "fecha_entrega", "horario_entrega"]
        if f.get("acepta_privacidad") != "on":
            flash("Debes aceptar el aviso de privacidad para continuar.", "error")
            return render_template("store/checkout.html", items=items, subtotal=subtotal)
        if any(not f.get(k, "").strip() for k in required):
            flash("Completa todos los campos obligatorios.", "error")
            return render_template("store/checkout.html", items=items, subtotal=subtotal)
        zone = DeliveryZone.query.filter_by(activa=True).filter(
            DeliveryZone.codigo_postal_inicio <= f["codigo_postal"],
            DeliveryZone.codigo_postal_fin >= f["codigo_postal"]
        ).first()
        if not zone:
            flash("Por ahora no tenemos cobertura para ese código postal. Contacta a Petal.", "error")
            return render_template("store/checkout.html", items=items, subtotal=subtotal)
        try:
            delivery_date = date.fromisoformat(f["fecha_entrega"])
            if delivery_date < date.today():
                raise ValueError()
        except ValueError:
            flash("Selecciona una fecha de entrega válida.", "error")
            return render_template("store/checkout.html", items=items, subtotal=subtotal)

        if not CP_RE.match(f["codigo_postal"].strip()):
            flash("El código postal debe tener 5 dígitos.", "error")
            return render_template("store/checkout.html", items=items, subtotal=subtotal)
        factura = f.get("requiere_factura") == "on"
        rfc = f.get("rfc", "").strip().upper()
        if factura:
            fiscal = [rfc, f.get("razon_social", "").strip(), f.get("regimen_fiscal", "").strip(),
                      f.get("uso_cfdi", "").strip(), f.get("cp_fiscal", "").strip()]
            if not all(fiscal) or not RFC_RE.match(rfc) or not CP_RE.match(f.get("cp_fiscal", "").strip()):
                flash("Revisa los datos fiscales: RFC válido, razón social, régimen, uso de CFDI y CP fiscal.", "error")
                return render_template("store/checkout.html", items=items, subtotal=subtotal)

        try:
            for item in items:
                product = db.session.execute(
                    db.select(Product).where(Product.id == item["product"].id).with_for_update()
                ).scalar_one()
                if product.stock < item["qty"]:
                    raise ValueError(f"No hay existencias suficientes de {product.nombre}.")
            folio = "PET-" + uuid4().hex[:12].upper()
            envio = Decimal(zone.costo or 0)
            order = Order(
                folio=folio, usuario_id=current_user.id if current_user.is_authenticated else None,
                email_cliente=f["email"], nombre_cliente=f["nombre"], telefono_cliente=f["telefono"],
                destinatario=f["destinatario"], telefono_destinatario=f["telefono_destinatario"],
                calle=f["calle"], num_ext=f["num_ext"], colonia=f["colonia"], municipio=f["municipio"],
                estado=f["estado"], codigo_postal=f["codigo_postal"], fecha_entrega=delivery_date,
                horario_entrega=f["horario_entrega"], dedicatoria=f.get("dedicatoria"),
                subtotal=subtotal, envio=envio, total=subtotal + envio,
                requiere_factura=factura, rfc=rfc if factura else None,
                razon_social=f.get("razon_social", "").strip() if factura else None,
                regimen_fiscal=f.get("regimen_fiscal") if factura else None,
                uso_cfdi=f.get("uso_cfdi") if factura else None,
                cp_fiscal=f.get("cp_fiscal", "").strip() if factura else None,
            )
            db.session.add(order)
            db.session.flush()
            for item in items:
                p = db.session.get(Product, item["product"].id)
                db.session.add(OrderItem(pedido_id=order.id, producto_id=p.id, nombre_producto=p.nombre,
                    precio_unitario=p.precio_actual, cantidad=item["qty"], total_linea=item["line"]))
            db.session.add(Payment(pedido_id=order.id, monto=order.total, metodo="tarjeta",
                                   proveedor=current_app.config["PAYMENT_MODE"]))
            db.session.commit()
            session["cart"] = {}
            return redirect(url_for("payments.payment", folio=folio))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "error")
        except Exception:
            db.session.rollback()
            raise
    return render_template("store/checkout.html", items=items, subtotal=subtotal)

@cart_bp.get("/pedido/confirmacion/<folio>")
def confirmation(folio):
    order = Order.query.filter_by(folio=folio).first_or_404()
    return render_template("store/confirmation.html", order=order)
