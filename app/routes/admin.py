from functools import wraps
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4
import re

from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from sqlalchemy import or_
from werkzeug.utils import secure_filename
from datetime import date, timedelta
from sqlalchemy import func
from ..models import DeliveryZone, Notice, Product, Order, User, Category, InventoryMovement, OrderItem, AuditLog
from ..extensions import db
from ..services import audit, cancel_order, confirm_payment

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ORDER_STATES = ["pendiente_pago", "pagado", "revision_stock", "preparando", "en_camino", "entregado", "cancelado"]
STATE_LABELS = {"pendiente_pago": "Pendiente de pago", "pagado": "Pagado", "revision_stock": "Revisar existencias",
                "preparando": "Preparando", "en_camino": "En camino", "entregado": "Entregado", "cancelado": "Cancelado"}
# Roles que pueden hacer cada tipo de acción (el PDF separa funciones por rol).
MANAGE_ROLES = ("admin", "gerente")
OPERATE_ROLES = ("admin", "gerente", "operador")


def roles_required(*roles):
    """Permite el acceso solo a usuarios activos con alguno de los roles indicados."""
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.rol not in roles or not current_user.activo:
                flash("No tienes permisos para esta acción.", "error")
                return redirect(url_for("admin.dashboard") if current_user.rol in ("admin", "gerente", "operador", "director") else url_for("store.home"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# Lectura del panel: incluye al director. Operación y gestión: ver constantes arriba.
staff_required = roles_required("admin", "gerente", "operador", "director")
operate_required = roles_required(*OPERATE_ROLES)
manage_required = roles_required(*MANAGE_ROLES)


def make_slug(value):
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value, flags=re.I).strip("-")
    return value or f"petal-{uuid4().hex[:8]}"


def unique_slug(model, value, current_id=None):
    base = make_slug(value)
    candidate, number = base, 2
    while model.query.filter(model.slug == candidate, model.id != (current_id or 0)).first():
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def save_product_image(file):
    if not file or not file.filename:
        return None
    safe_name = secure_filename(file.filename)
    extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Formato no permitido. Usa JPG, JPEG, PNG o WEBP.")
    filename = f"{uuid4().hex}.{extension}"
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    file.save(upload_dir / filename)
    return f"uploads/{filename}"


def money_field(name, label, required=True):
    raw = request.form.get(name, "").strip()
    if not raw and not required:
        return None
    try:
        value = Decimal(raw)
        if value < 0:
            raise ValueError
        return value
    except (InvalidOperation, ValueError):
        raise ValueError(f"Revisa el campo {label}; debe ser una cantidad válida y no negativa.")


def _paid_orders():
    return Order.query.filter(Order.estado_pago == "pagado", Order.estado_pedido != "cancelado")


def compute_kpis():
    """Calcula los indicadores del PDF que se pueden obtener con los datos actuales."""
    today = date.today()
    month_start = today.replace(day=1)
    paid = _paid_orders()
    month_total = paid.filter(Order.created_at >= month_start).with_entities(func.coalesce(func.sum(Order.total), 0)).scalar()
    try:
        last_year = month_start.replace(year=month_start.year - 1)
        next_m = (last_year.replace(day=28) + timedelta(days=4)).replace(day=1)
        prev_total = paid.filter(Order.created_at >= last_year, Order.created_at < next_m).with_entities(func.coalesce(func.sum(Order.total), 0)).scalar()
    except ValueError:
        prev_total = 0
    count, total = paid.with_entities(func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).one()
    ticket = (Decimal(total) / count) if count else None
    # Clientes recurrentes: correos con 2 o más pedidos pagados.
    per_client = paid.with_entities(Order.email_cliente, func.count(Order.id)).group_by(Order.email_cliente).all()
    recurring = (sum(1 for _, n in per_client if n >= 2) / len(per_client) * 100) if per_client else None
    # Margen: (venta - costo actual) / venta, sobre líneas de pedidos pagados.
    rows = db.session.query(func.coalesce(func.sum(OrderItem.total_linea), 0),
                            func.coalesce(func.sum(OrderItem.cantidad * Product.costo), 0)) \
        .join(Order, Order.id == OrderItem.pedido_id).outerjoin(Product, Product.id == OrderItem.producto_id) \
        .filter(Order.estado_pago == "pagado", Order.estado_pedido != "cancelado").one()
    margin = ((Decimal(rows[0]) - Decimal(rows[1])) / Decimal(rows[0]) * 100) if rows[0] else None
    # Merma: unidades dadas de baja por merma vs. unidades vendidas + merma.
    merma = db.session.query(func.coalesce(func.sum(InventoryMovement.cantidad), 0)).filter(InventoryMovement.tipo == "merma").scalar()
    sold = db.session.query(func.coalesce(func.sum(OrderItem.cantidad), 0)).join(Order, Order.id == OrderItem.pedido_id) \
        .filter(Order.estado_pago == "pagado", Order.estado_pedido != "cancelado").scalar()
    waste = (Decimal(merma) / Decimal(merma + sold) * 100) if (merma + sold) else None
    growth = ((Decimal(month_total) - Decimal(prev_total)) / Decimal(prev_total) * 100) if prev_total else None
    return [
        {"name": "Ventas del mes", "value": f"${Decimal(month_total):,.2f}", "goal": "+10 % vs. mismo mes del año anterior",
         "extra": f"{growth:+.1f} % vs. año anterior" if growth is not None else "Sin datos del año anterior"},
        {"name": "Ticket promedio", "value": f"${ticket:,.2f}" if ticket is not None else "—", "goal": "≥ $650 MXN", "extra": ""},
        {"name": "Clientes recurrentes", "value": f"{recurring:.0f} %" if recurring is not None else "—", "goal": "≥ 30 %", "extra": ""},
        {"name": "Margen de utilidad", "value": f"{margin:.0f} %" if margin is not None else "—", "goal": "≥ 40 %", "extra": "Con el costo actual del producto"},
        {"name": "Merma de flor", "value": f"{waste:.1f} %" if waste is not None else "—", "goal": "≤ 8 %", "extra": "Registra mermas en Inventario"},
        {"name": "Conversión, abandono de carrito, CAC", "value": "Pendiente", "goal": "≥ 3 % · ≤ 65 % · ≤ 15 % del ticket", "extra": "Requiere analítica de visitas"},
        {"name": "Entregas a tiempo", "value": "Pendiente", "goal": "≥ 95 %", "extra": "Requiere módulo de repartidor"},
        {"name": "Satisfacción", "value": "Pendiente", "goal": "≥ 4.5 / 5", "extra": "Requiere módulo de reseñas"},
    ]


@admin_bp.get("/")
@staff_required
def dashboard():
    return render_template("admin/dashboard.html",
        products=Product.query.count(), orders=Order.query.count(),
        pending=Order.query.filter_by(estado_pedido="pendiente_pago").count(),
        review=Order.query.filter_by(estado_pedido="revision_stock").count(),
        customers=User.query.filter_by(rol="cliente").count(),
        categories=Category.query.count(), low_stock=Product.query.filter(Product.stock <= 5, Product.activo.is_(True)).count(),
        kpis=compute_kpis())


@admin_bp.get("/bitacora")
@manage_required
def audit_log():
    return render_template("admin/audit.html", logs=AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all())


@admin_bp.route("/productos", methods=["GET", "POST"])
@staff_required
def products():
    if request.method == "POST":
        return redirect(url_for("admin.product_new"))
    search = request.args.get("q", "").strip()
    query = Product.query
    if search:
        query = query.filter(or_(Product.nombre.ilike(f"%{search}%"), Product.sku.ilike(f"%{search}%")))
    return render_template("admin/products.html", products=query.order_by(Product.id.desc()).all(), q=search)


@admin_bp.route("/productos/nuevo", methods=["GET", "POST"])
@manage_required
def product_new():
    categories = Category.query.order_by(Category.nombre).all()
    if request.method == "POST":
        try:
            name = request.form.get("nombre", "").strip()
            if not name:
                raise ValueError("El nombre del producto es obligatorio.")
            stock = int(request.form.get("stock", "0"))
            if stock < 0:
                raise ValueError("Las existencias no pueden ser negativas.")
            image_path = save_product_image(request.files.get("imagen"))
            product = Product(
                nombre=name, slug=unique_slug(Product, name), sku=request.form.get("sku", "").strip() or None,
                descripcion=request.form.get("descripcion", "").strip(), precio=money_field("precio", "precio"),
                precio_oferta=money_field("precio_oferta", "precio de oferta", required=False),
                costo=money_field("costo", "costo", required=False) or Decimal("0"), stock=stock,
                imagen=image_path, activo=request.form.get("activo") == "on",
                destacado=request.form.get("destacado") == "on")
            product.categorias = Category.query.filter(Category.id.in_(request.form.getlist("categorias", type=int))).all()
            db.session.add(product)
            db.session.flush()
            if stock:
                db.session.add(InventoryMovement(producto_id=product.id, tipo="entrada", cantidad=stock, motivo="Existencia inicial"))
            db.session.commit()
            flash("Producto agregado al catálogo.", "success")
            return redirect(url_for("admin.products"))
        except (ValueError, TypeError) as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/product_form.html", product=None, categories=categories)


@admin_bp.route("/productos/<int:product_id>/editar", methods=["GET", "POST"])
@manage_required
def product_edit(product_id):
    product = db.get_or_404(Product, product_id)
    categories = Category.query.order_by(Category.nombre).all()
    if request.method == "POST":
        try:
            name = request.form.get("nombre", "").strip()
            if not name:
                raise ValueError("El nombre del producto es obligatorio.")
            product.nombre = name
            product.slug = unique_slug(Product, name, product.id)
            product.sku = request.form.get("sku", "").strip() or None
            product.descripcion = request.form.get("descripcion", "").strip()
            product.precio = money_field("precio", "precio")
            product.precio_oferta = money_field("precio_oferta", "precio de oferta", required=False)
            product.costo = money_field("costo", "costo", required=False) or Decimal("0")
            product.activo = request.form.get("activo") == "on"
            product.destacado = request.form.get("destacado") == "on"
            product.categorias = Category.query.filter(Category.id.in_(request.form.getlist("categorias", type=int))).all()
            uploaded = request.files.get("imagen")
            if uploaded and uploaded.filename:
                product.imagen = save_product_image(uploaded)
            db.session.commit()
            flash("Producto actualizado.", "success")
            return redirect(url_for("admin.products"))
        except (ValueError, TypeError) as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/product_form.html", product=product, categories=categories)


@admin_bp.post("/productos/<int:product_id>/eliminar")
@manage_required
def product_delete(product_id):
    product = db.get_or_404(Product, product_id)
    # Las líneas de pedidos conservan nombre/precio; al borrar el producto, su FK queda en NULL.
    audit("producto_eliminado", product.nombre)
    db.session.delete(product)
    try:
        db.session.commit()
        flash("Producto eliminado. Los detalles históricos de pedidos se conservaron.", "success")
    except Exception:
        db.session.rollback()
        flash("No se pudo eliminar el producto. Revisa las relaciones de inventario de tu base de datos; aplica la actualización SQL indicada en las instrucciones.", "error")
    return redirect(url_for("admin.products"))


@admin_bp.route("/categorias", methods=["GET", "POST"])
@manage_required
def categories():
    if request.method == "POST":
        name = request.form.get("nombre", "").strip()
        if not name:
            flash("Escribe el nombre de la categoría.", "error")
        else:
            db.session.add(Category(nombre=name, slug=unique_slug(Category, name), tipo=request.form.get("tipo", "tipo"), descripcion=request.form.get("descripcion", "").strip()))
            db.session.commit()
            flash("Categoría creada.", "success")
            return redirect(url_for("admin.categories"))
    return render_template("admin/categories.html", categories=Category.query.order_by(Category.nombre).all())


@admin_bp.post("/categorias/<int:category_id>/editar")
@manage_required
def category_edit(category_id):
    category = db.get_or_404(Category, category_id)
    name = request.form.get("nombre", "").strip()
    if not name:
        flash("El nombre no puede quedar vacío.", "error")
    else:
        category.nombre = name
        category.slug = unique_slug(Category, name, category.id)
        category.tipo = request.form.get("tipo", category.tipo)
        category.descripcion = request.form.get("descripcion", "").strip()
        db.session.commit()
        flash("Categoría actualizada.", "success")
    return redirect(url_for("admin.categories"))


@admin_bp.post("/categorias/<int:category_id>/eliminar")
@manage_required
def category_delete(category_id):
    category = db.get_or_404(Category, category_id)
    category.productos = []
    db.session.delete(category)
    db.session.commit()
    flash("Categoría eliminada. Los productos se conservaron.", "success")
    return redirect(url_for("admin.categories"))


@admin_bp.get("/clientes")
@staff_required
def customers():
    q = request.args.get("q", "").strip()
    query = User.query.filter_by(rol="cliente")
    if q:
        query = query.filter(or_(User.nombre.ilike(f"%{q}%"), User.apellidos.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    return render_template("admin/customers.html", customers=query.order_by(User.created_at.desc()).all(), q=q)


@admin_bp.post("/clientes/<int:user_id>/estado")
@manage_required
def customer_toggle(user_id):
    customer = db.get_or_404(User, user_id)
    if customer.rol != "cliente":
        flash("Solo puedes cambiar el estado de cuentas de cliente desde aquí.", "error")
    else:
        customer.activo = not customer.activo
        db.session.commit()
        flash("Estado del cliente actualizado.", "success")
    return redirect(url_for("admin.customers"))


@admin_bp.get("/inventario")
@staff_required
def inventory():
    return render_template("admin/inventory.html", products=Product.query.order_by(Product.nombre).all(), movements=InventoryMovement.query.order_by(InventoryMovement.created_at.desc()).limit(50).all())


@admin_bp.post("/inventario/ajustar")
@operate_required
def inventory_adjust():
    product = db.get_or_404(Product, request.form.get("producto_id", type=int))
    try:
        quantity = int(request.form.get("cantidad", "0"))
        if quantity <= 0:
            raise ValueError
        kind = request.form.get("tipo")
        if kind not in ("entrada", "salida", "merma"):
            raise ValueError
        new_stock = product.stock + quantity if kind == "entrada" else product.stock - quantity
        if new_stock < 0:
            raise ValueError
        product.stock = new_stock
        db.session.add(InventoryMovement(producto_id=product.id, tipo=kind, cantidad=quantity, motivo=request.form.get("motivo", "Ajuste administrativo")[:180]))
        audit("inventario_" + kind, f"{product.nombre} x{quantity}")
        db.session.commit()
        flash("Inventario actualizado.", "success")
    except ValueError:
        db.session.rollback()
        flash("Cantidad o movimiento inválido; verifica que no dejes existencias negativas.", "error")
    return redirect(url_for("admin.inventory"))


@admin_bp.route("/pedidos", methods=["GET", "POST"])
@operate_required
def orders():
    if request.method == "POST":
        order = db.session.get(Order, request.form.get("order_id", type=int) or 0)
        new_state = request.form.get("estado_pedido")
        if not order or new_state not in ORDER_STATES:
            flash("No se pudo actualizar el pedido.", "error")
        elif new_state == order.estado_pedido:
            flash("El pedido ya tenía ese estado.", "warning")
        elif new_state == "cancelado":
            if current_user.rol not in MANAGE_ROLES and order.estado_pago == "pagado":
                flash("Solo un gerente o administrador puede cancelar un pedido pagado.", "error")
            else:
                cancel_order(order.id, "Cancelación desde panel")
                flash("Pedido cancelado y existencias devueltas.", "success")
        elif new_state == "pagado":
            if current_user.rol not in MANAGE_ROLES:
                flash("Solo un gerente o administrador puede registrar un pago manual.", "error")
            else:
                confirm_payment(order.id, "manual", f"manual-{current_user.id}")
                flash("Pago registrado y existencias descontadas.", "success")
        elif order.estado_pago != "pagado" or order.estado_pedido == "cancelado":
            flash("Solo se puede avanzar un pedido que esté pagado y no cancelado.", "error")
        else:
            audit("pedido_estado", f"{order.folio}: {order.estado_pedido} -> {new_state}")
            order.estado_pedido = new_state
            db.session.commit()
            flash("Estado del pedido actualizado.", "success")
    return render_template("admin/orders.html", orders=Order.query.order_by(Order.created_at.desc()).all(),
                           states=ORDER_STATES, labels=STATE_LABELS)


@admin_bp.route("/zonas", methods=["GET", "POST"])
@manage_required
def zones():
    if request.method == "POST":
        try:
            start, end = request.form.get("cp_inicio", "").strip(), request.form.get("cp_fin", "").strip()
            if not (re.fullmatch(r"\d{5}", start) and re.fullmatch(r"\d{5}", end)) or start > end:
                raise ValueError("Revisa el rango de códigos postales.")
            cost = money_field("costo", "costo de envío")
            db.session.add(DeliveryZone(nombre=request.form.get("nombre", "").strip() or "Zona", codigo_postal_inicio=start,
                                        codigo_postal_fin=end, costo=cost))
            audit("zona_creada", f"{start}-{end}")
            db.session.commit()
            flash("Zona agregada.", "success")
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
        return redirect(url_for("admin.zones"))
    return render_template("admin/zones.html", zones=DeliveryZone.query.order_by(DeliveryZone.codigo_postal_inicio).all())


@admin_bp.post("/zonas/<int:zone_id>/estado")
@manage_required
def zone_toggle(zone_id):
    zone = db.get_or_404(DeliveryZone, zone_id)
    zone.activa = not zone.activa
    audit("zona_estado", f"{zone.nombre}: {'activa' if zone.activa else 'inactiva'}")
    db.session.commit()
    return redirect(url_for("admin.zones"))


# ---------------------------------------------------------------- Usuarios
ALL_ROLES = ["cliente", "operador", "repartidor", "gerente", "director", "admin"]


@admin_bp.get("/usuarios")
@manage_required
def users():
    """Lista de todos los usuarios (nunca se muestran contraseñas ni hashes)."""
    q = request.args.get("q", "").strip()
    role = request.args.get("rol", "")
    query = User.query
    if q:
        query = query.filter(or_(User.nombre.ilike(f"%{q}%"), User.apellidos.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    if role in ALL_ROLES:
        query = query.filter_by(rol=role)
    return render_template("admin/users.html", users=query.order_by(User.created_at.desc()).all(),
                           roles=ALL_ROLES, q=q, selected_role=role)


@admin_bp.post("/usuarios/nuevo")
@roles_required("admin")
def user_new():
    """Crea una cuenta del personal (solo administrador)."""
    name = request.form.get("nombre", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("rol", "")
    if not name or "@" not in email or len(password) < 8 or role not in ALL_ROLES:
        flash("Completa nombre, correo válido, rol y una contraseña de al menos 8 caracteres.", "error")
    elif User.query.filter_by(email=email).first():
        flash("Ese correo ya está registrado.", "error")
    else:
        user = User(nombre=name, apellidos=request.form.get("apellidos", "").strip(), email=email, rol=role)
        user.set_password(password)
        db.session.add(user)
        audit("usuario_creado", f"{email} ({role})")
        db.session.commit()
        flash("Usuario creado.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.post("/usuarios/<int:user_id>/rol")
@roles_required("admin")
def user_role(user_id):
    user = db.get_or_404(User, user_id)
    role = request.form.get("rol", "")
    if user.id == current_user.id:
        flash("No puedes cambiar tu propio rol.", "error")
    elif role not in ALL_ROLES:
        flash("Rol no válido.", "error")
    else:
        audit("usuario_rol", f"{user.email}: {user.rol} -> {role}")
        user.rol = role
        db.session.commit()
        flash("Rol actualizado.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.post("/usuarios/<int:user_id>/estado")
@roles_required("admin")
def user_state(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("No puedes desactivar tu propia cuenta.", "error")
    else:
        user.activo = not user.activo
        audit("usuario_estado", f"{user.email}: {'activo' if user.activo else 'inactivo'}")
        db.session.commit()
        flash("Estado actualizado.", "success")
    return redirect(url_for("admin.users"))


# ----------------------------------------------------------------- Avisos
@admin_bp.get("/avisos")
@manage_required
def notices():
    return render_template("admin/notices.html", notices=Notice.query.order_by(Notice.orden, Notice.id).all())


@admin_bp.route("/avisos/<int:notice_id>", methods=["GET", "POST"])
@manage_required
def notice_edit(notice_id):
    item = db.get_or_404(Notice, notice_id)
    if request.method == "POST":
        title = request.form.get("titulo", "").strip()
        content = request.form.get("contenido", "").replace("\r\n", "\n").strip()
        if not title or not content:
            flash("El título y el contenido son obligatorios.", "error")
        else:
            item.titulo = title
            item.resumen = request.form.get("resumen", "").strip()[:300]
            item.contenido = content
            item.publicado = request.form.get("publicado") == "on"
            audit("aviso_editado", item.slug)
            db.session.commit()
            flash("Aviso actualizado.", "success")
            return redirect(url_for("admin.notices"))
    return render_template("admin/notice_form.html", notice=item)
