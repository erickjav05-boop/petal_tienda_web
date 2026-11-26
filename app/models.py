from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db

product_categories = db.Table(
    "producto_categoria",
    db.Column("producto_id", db.Integer, db.ForeignKey("productos.id"), primary_key=True),
    db.Column("categoria_id", db.Integer, db.ForeignKey("categorias.id"), primary_key=True),
)

class User(UserMixin, db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellidos = db.Column(db.String(120), default="")
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    telefono = db.Column(db.String(30))
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(30), nullable=False, default="cliente")
    activo = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Category(db.Model):
    __tablename__ = "categorias"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    tipo = db.Column(db.String(30), default="tipo")  # tipo u ocasion
    descripcion = db.Column(db.Text)
    productos = db.relationship("Product", secondary=product_categories, back_populates="categorias")

class Product(db.Model):
    __tablename__ = "productos"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(180), unique=True, nullable=False)
    sku = db.Column(db.String(50), unique=True)
    descripcion = db.Column(db.Text)
    flores_incluidas = db.Column(db.Text)
    cuidados = db.Column(db.Text)
    color = db.Column(db.String(60))
    tamano = db.Column(db.String(30), default="mediano")
    precio = db.Column(db.Numeric(10, 2), nullable=False)
    precio_oferta = db.Column(db.Numeric(10, 2))
    costo = db.Column(db.Numeric(10, 2), default=0)
    stock = db.Column(db.Integer, default=0, nullable=False)
    imagen = db.Column(db.String(255))
    activo = db.Column(db.Boolean, default=True, nullable=False)
    destacado = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    categorias = db.relationship("Category", secondary=product_categories, back_populates="productos")

    @property
    def precio_actual(self):
        return self.precio_oferta if self.precio_oferta else self.precio

class DeliveryZone(db.Model):
    __tablename__ = "zonas_envio"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    codigo_postal_inicio = db.Column(db.String(5), nullable=False)
    codigo_postal_fin = db.Column(db.String(5), nullable=False)
    costo = db.Column(db.Numeric(10, 2), default=0)
    activa = db.Column(db.Boolean, default=True)

class Address(db.Model):
    __tablename__ = "direcciones"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    alias = db.Column(db.String(60))
    destinatario = db.Column(db.String(160), nullable=False)
    telefono = db.Column(db.String(30), nullable=False)
    calle = db.Column(db.String(160), nullable=False)
    num_ext = db.Column(db.String(20), nullable=False)
    num_int = db.Column(db.String(20))
    colonia = db.Column(db.String(100), nullable=False)
    municipio = db.Column(db.String(100), nullable=False)
    estado = db.Column(db.String(100), nullable=False)
    codigo_postal = db.Column(db.String(5), nullable=False)
    referencias = db.Column(db.Text)

class Order(db.Model):
    __tablename__ = "pedidos"
    id = db.Column(db.Integer, primary_key=True)
    folio = db.Column(db.String(30), unique=True, nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    email_cliente = db.Column(db.String(160), nullable=False)
    nombre_cliente = db.Column(db.String(160), nullable=False)
    telefono_cliente = db.Column(db.String(30), nullable=False)
    destinatario = db.Column(db.String(160), nullable=False)
    telefono_destinatario = db.Column(db.String(30), nullable=False)
    calle = db.Column(db.String(160), nullable=False)
    num_ext = db.Column(db.String(20), nullable=False)
    colonia = db.Column(db.String(100), nullable=False)
    municipio = db.Column(db.String(100), nullable=False)
    estado = db.Column(db.String(100), nullable=False)
    codigo_postal = db.Column(db.String(5), nullable=False)
    fecha_entrega = db.Column(db.Date, nullable=False)
    horario_entrega = db.Column(db.String(40), nullable=False)
    dedicatoria = db.Column(db.Text)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    envio = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    total = db.Column(db.Numeric(10, 2), nullable=False)
    estado_pedido = db.Column(db.String(30), default="pendiente_pago")
    estado_pago = db.Column(db.String(30), default="pendiente")
    stock_descontado = db.Column(db.Boolean, default=False, nullable=False)
    # Datos fiscales (CFDI). Solo se llenan si el cliente pide factura.
    requiere_factura = db.Column(db.Boolean, default=False, nullable=False)
    rfc = db.Column(db.String(13))
    razon_social = db.Column(db.String(200))
    regimen_fiscal = db.Column(db.String(10))
    uso_cfdi = db.Column(db.String(10))
    cp_fiscal = db.Column(db.String(5))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship("OrderItem", backref="pedido", cascade="all, delete-orphan")

class OrderItem(db.Model):
    __tablename__ = "detalle_pedidos"
    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey("pedidos.id"), nullable=False)
    producto_id = db.Column(db.Integer, db.ForeignKey("productos.id"))
    nombre_producto = db.Column(db.String(160), nullable=False)
    precio_unitario = db.Column(db.Numeric(10, 2), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    total_linea = db.Column(db.Numeric(10, 2), nullable=False)

class Payment(db.Model):
    __tablename__ = "pagos"
    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey("pedidos.id"), nullable=False)
    proveedor = db.Column(db.String(40), default="mercadopago")
    metodo = db.Column(db.String(30), default="tarjeta")
    marca = db.Column(db.String(30))      # visa, mastercard, amex... (solo informativo)
    ultimos4 = db.Column(db.String(4))    # nunca se guarda el número completo ni el CVV
    referencia_externa = db.Column(db.String(180))
    monto = db.Column(db.Numeric(10, 2), nullable=False)
    estado = db.Column(db.String(30), default="pendiente")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class InventoryMovement(db.Model):
    __tablename__ = "movimientos_inventario"
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey("productos.id", ondelete="SET NULL"), nullable=True)
    tipo = db.Column(db.String(30), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    motivo = db.Column(db.String(180))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    producto = db.relationship("Product")

class Coupon(db.Model):
    __tablename__ = "cupones"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(40), unique=True, nullable=False)
    tipo_descuento = db.Column(db.String(20), default="porcentaje")
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    compra_minima = db.Column(db.Numeric(10, 2), default=0)
    usos_maximos = db.Column(db.Integer)
    usos = db.Column(db.Integer, default=0)
    activo = db.Column(db.Boolean, default=True)
    fecha_inicio = db.Column(db.Date)
    fecha_fin = db.Column(db.Date)

class Supplier(db.Model):
    __tablename__ = "proveedores"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(160), nullable=False)
    contacto = db.Column(db.String(120))
    telefono = db.Column(db.String(30))
    email = db.Column(db.String(160))
    activo = db.Column(db.Boolean, default=True)

class Guide(db.Model):
    __tablename__ = "guias"
    id = db.Column(db.Integer, primary_key=True)
    titulo = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(180), unique=True, nullable=False)
    resumen = db.Column(db.String(300))
    contenido = db.Column(db.Text)
    publicado = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ContactMessage(db.Model):
    __tablename__ = "mensajes_contacto"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), nullable=False)
    asunto = db.Column(db.String(180))
    mensaje = db.Column(db.Text, nullable=False)
    leido = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class AuditLog(db.Model):
    """Bitácora de acciones sensibles (cobros, cambios de estado, inventario)."""
    __tablename__ = "bitacora"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    accion = db.Column(db.String(60), nullable=False)
    detalle = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Notice(db.Model):
    """Avisos legales editables desde el panel (privacidad, cookies, términos...)."""
    __tablename__ = "avisos"
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(80), unique=True, nullable=False)
    titulo = db.Column(db.String(160), nullable=False)
    resumen = db.Column(db.String(300))
    contenido = db.Column(db.Text, nullable=False)
    publicado = db.Column(db.Boolean, default=True, nullable=False)
    orden = db.Column(db.Integer, default=0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
