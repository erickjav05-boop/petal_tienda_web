"""Carga datos iniciales. Uso: python -m app.seed

La cuenta administrativa se toma de ADMIN_EMAIL / ADMIN_PASSWORD en .env.
Si no hay contraseña, se genera una aleatoria y se muestra UNA sola vez.
"""
import os
import secrets

from app import create_app
from app.extensions import db
from app.models import Category, DeliveryZone, Guide, Notice, Product, User

app = create_app()
with app.app_context():
    db.create_all()
    email = os.getenv("ADMIN_EMAIL", "admin@petal.local").strip().lower()
    if not User.query.filter_by(email=email).first():
        password = os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(12)
        admin = User(nombre="Administración", apellidos="Petal", email=email, rol="admin")
        admin.set_password(password)
        db.session.add(admin)
        print(f"Cuenta administrativa creada: {email}")
        if not os.getenv("ADMIN_PASSWORD"):
            print(f"Contraseña generada (guárdala, no se vuelve a mostrar): {password}")
    if Category.query.count() == 0:
        cats = [
            Category(nombre="Ramos", slug="ramos", tipo="tipo"),
            Category(nombre="Arreglos", slug="arreglos", tipo="tipo"),
            Category(nombre="Plantas", slug="plantas", tipo="tipo"),
            Category(nombre="Cumpleaños", slug="cumpleanos", tipo="ocasion"),
            Category(nombre="Aniversario", slug="aniversario", tipo="ocasion"),
            Category(nombre="San Valentín", slug="san-valentin", tipo="ocasion"),
            Category(nombre="10 de mayo", slug="10-de-mayo", tipo="ocasion"),
            Category(nombre="Día de Muertos", slug="dia-de-muertos", tipo="ocasion"),
            Category(nombre="Navidad", slug="navidad", tipo="ocasion"),
        ]
        db.session.add_all(cats)
        db.session.flush()
        # Productos de ejemplo SIN imagen: sube las fotos desde Administrar > Productos.
        samples = [
            ("Ramo Primavera", "ramo-primavera", "Ramo de temporada con flores frescas.", 650, 12, [0, 3]),
            ("Rosas para Ti", "rosas-para-ti", "Rosas seleccionadas para una ocasión especial.", 890, 10, [0, 5]),
            ("Jardín de Amor", "jardin-de-amor", "Arreglo floral en tonos suaves.", 1150, 6, [1, 4]),
            ("Orquídea Serena", "orquidea-serena", "Planta ornamental para iluminar cualquier espacio.", 780, 8, [2]),
        ]
        for name, slug, desc, price, stock, idx in samples:
            p = Product(nombre=name, slug=slug, descripcion=desc, precio=price, stock=stock, destacado=True)
            p.categorias = [cats[i] for i in idx]
            db.session.add(p)
    if DeliveryZone.query.count() == 0:
        db.session.add(DeliveryZone(nombre="Zona de ejemplo (configurar)", codigo_postal_inicio="00000",
                                    codigo_postal_fin="99999", costo=99))
        print("Aviso: la zona de envío de ejemplo es solo de prueba. Configura tus zonas reales antes de vender.")
    if Guide.query.count() == 0:
        db.session.add(Guide(titulo="Cómo cuidar tus flores", slug="cuidado-de-flores",
            resumen="Consejos para prolongar la frescura de tu ramo.",
            contenido="Corta los tallos en diagonal, utiliza agua limpia y cambia el agua cada dos días.",
            publicado=True))
    if Notice.query.count() == 0:
        db.session.add_all([
            Notice(slug="privacidad", orden=1, titulo="Aviso de privacidad integral",
                   resumen="Qué datos recabamos, para qué los usamos y cómo ejercer tus derechos.",
                   contenido="""Borrador para revisión: antes de publicar el sitio, completa los datos del responsable (nombre o razón social, domicilio y correo de contacto) y valida el texto con un asesor legal.

## Responsable
Petal es responsable del tratamiento de tus datos personales.

## Datos que recabamos
Nombre, correo electrónico, teléfono, dirección de entrega y, si solicitas factura, tus datos fiscales (RFC, razón social, régimen fiscal, uso de CFDI y código postal fiscal).

## Para qué los usamos
Procesar y entregar tu pedido, emitir tu factura, atender dudas o aclaraciones y mejorar el servicio.

## Con quién los compartimos
Con la pasarela de pago para procesar tu compra y con el servicio de entrega, únicamente en lo necesario para completar tu pedido. No vendemos tus datos.

## Tus derechos (ARCO)
Puedes solicitar el acceso, rectificación o cancelación de tus datos, así como oponerte a su tratamiento, escribiendo al correo de contacto del responsable.

## Cambios a este aviso
Cualquier cambio se publicará en esta página con su fecha de actualización."""),
            Notice(slug="pagos", orden=2, titulo="Aviso sobre pagos con tarjeta",
                   resumen="Cómo protegemos los datos de tu tarjeta.",
                   contenido="""## Quién procesa tu tarjeta
El número de tu tarjeta, la fecha de vencimiento y el CVV los procesa directamente la pasarela de pago. Petal no los recibe ni los almacena.

## Qué conservamos
Solo la marca de la tarjeta (por ejemplo, Visa), los últimos 4 dígitos, el monto y el estado del pago, como comprobante de tu compra.

## Recomendaciones
Verifica que la dirección de la página comience con https:// antes de capturar tus datos y no compartas tu CVV con nadie."""),
            Notice(slug="cookies", orden=3, titulo="Aviso de cookies",
                   resumen="Qué cookies usa el sitio y para qué.",
                   contenido="""## Cookies que usamos
Usamos una cookie de sesión necesaria para mantener tu carrito y tu inicio de sesión. No usamos cookies publicitarias.

## Cómo controlarlas
Puedes borrar o bloquear las cookies desde la configuración de tu navegador, pero el carrito y el inicio de sesión dejarán de funcionar."""),
            Notice(slug="terminos", orden=4, titulo="Términos y condiciones",
                   resumen="Reglas de compra, entrega y cancelaciones.",
                   contenido="""Borrador para revisión: ajusta estos puntos a las políticas reales de tu florería.

## Pedidos y precios
Los precios están en pesos mexicanos (MXN) e incluyen los impuestos aplicables. El envío se calcula según el código postal de entrega.

## Entregas
Entregamos solo en las zonas con cobertura. La fecha y el horario se confirman al pagar el pedido.

## Cancelaciones
Un pedido pagado puede cancelarse antes de que pase a preparación. Los reembolsos se hacen al mismo método de pago."""),
        ])
    db.session.commit()
    print("Petal: datos de ejemplo creados.")
