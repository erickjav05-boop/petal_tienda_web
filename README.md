# Petal — tienda web inicial

Proyecto web de florería con Flask + MySQL + HTML/CSS/Jinja. Está pensado para abrirse en Visual Studio Code.

## Requisitos
- Python 3.10 o superior
- MySQL 8
- Visual Studio Code

## 1. Crear la base de datos
1. Abre MySQL Workbench.
2. Abre `database/schema.sql`.
3. Ejecuta el script completo. Crea `petal_db` y las tablas base.
4. Si ya tenías la base de una versión anterior: desde la v1 ejecuta `migracion_pago_cfdi.sql` y luego `migracion_v3.sql`; desde la v2 solo `migracion_v3.sql`.

## 2. Preparar Python
En la terminal de VS Code, desde la carpeta `petal_tienda_web`:

```bash
python -m venv .venv
```

Windows:
```bash
.venv\Scripts\activate
```

macOS/Linux:
```bash
source .venv/bin/activate
```

Instala dependencias:
```bash
pip install -r requirements.txt
```

## 3. Configurar conexión
1. Copia `.env.example` y renombra la copia a `.env`.
2. Cambia `TU_PASSWORD` por la contraseña real de tu MySQL.
3. No compartas ni subas el archivo `.env`.

Define también `SECRET_KEY` (obligatoria). Genera una con:
`python -c "import secrets; print(secrets.token_hex(32))"`

Ejemplo:
`DATABASE_URL=mysql+pymysql://root:MiClave@localhost/petal_db?charset=utf8mb4`

## 4. Crear datos de ejemplo
```bash
python -m app.seed
```
Crea categorías (incluye temporadas), 4 productos de ejemplo **sin imagen** y la cuenta administrativa.
La contraseña se toma de `ADMIN_PASSWORD` en `.env`; si está vacía se genera una al azar y se muestra una sola vez en la terminal.
La zona de envío `00000–99999` es solo de prueba: desde **Administrar > Zonas de envío** crea las reales y desactiva la de ejemplo.

## 5. Ejecutar
```bash
python run.py
```
Abre `http://127.0.0.1:5000`.

## Pagos con tarjeta
`PAYMENT_MODE` en `.env` define el modo:
- `demo` (por defecto): la página de pago muestra un formulario de tarjeta. Los campos **no se envían al servidor**; solo viajan la marca y los últimos 4 dígitos. Tarjetas de prueba: `4242 4242 4242 4242` aprueba y `4000 0000 0000 0002` rechaza.
- `mercadopago`: el formulario de tarjeta aparece dentro de la página, pero lo procesa Mercado Pago (Card Payment Brick), que entrega un token de un solo uso. Pon `MERCADOPAGO_PUBLIC_KEY` y `MERCADOPAGO_ACCESS_TOKEN` (credenciales de prueba al inicio) y `PUBLIC_BASE_URL` con una URL pública (por ejemplo con ngrok) para que llegue `/pago/webhook`.

Petal **nunca** guarda el número completo ni el CVV de la tarjeta; solo marca y últimos 4 dígitos (`pagos.marca`, `pagos.ultimos4`). El monto cobrado se toma siempre del pedido en la base de datos. El pedido pasa a *pagado* solo cuando la pasarela lo aprueba; entonces se descuenta el inventario en una transacción y, si se cancela, se devuelve.

## Carrito
Cada cambio de cantidad (botones − / + o escribir el número) se guarda y recalcula solo, sin botón "Actualizar". El contador del carrito aparece junto al enlace "Carrito".

## Usuarios y avisos
- **Administrar > Usuarios**: lista todas las cuentas con rol y estado (sin contraseñas). El administrador puede crear personal, cambiar roles y activar o desactivar cuentas.
- Para verlos directo en MySQL: `SELECT id, nombre, email, rol, activo, created_at FROM usuarios;` (no consultes `password_hash`).
- **Avisos de privacidad**: página pública en `/avisos` (también en el menú y el pie). Se editan en **Administrar > Avisos de privacidad**. Los textos de ejemplo son un borrador: complétalos con los datos reales del responsable y revísalos con un asesor legal.

## Imágenes
No se incluyen fotografías. Cada producto, el logo y la portada muestran un recuadro "Imagen pendiente":
- Productos: Administrar > Productos > Editar > Fotografía.
- Logo: coloca `app/static/uploads/logo.png` y sigue el comentario en `app/templates/base.html`.
- Portada: edita la regla `.hero-image` en `app/static/css/style.css` (y quita el texto del recuadro en `home.html`).

## Roles
`admin` y `gerente` gestionan catálogo, categorías, clientes, zonas, avisos, pagos manuales, cancelaciones de pedidos pagados, bitácora y ven la lista de usuarios; solo `admin` crea usuarios y cambia roles. `operador` maneja inventario y avanza pedidos pagados. `director` solo consulta el panel.

## Pruebas
```bash
pip install pytest
pytest
```

## Estructura
- `app/routes/`: rutas (tienda, carrito, pagos, auth, admin).
- `app/services.py`: confirmación de pago, inventario y bitácora.
- `app/payments.py`: cliente de Mercado Pago.
- `app/models.py`, `app/templates/`, `app/static/css/`, `database/schema.sql`, `app/seed.py`.

## Pendiente antes de producción
- Probar el flujo de Mercado Pago en sandbox de punta a punta y validar la firma del webhook.
- Recuperación de contraseña; correos de confirmación; PDF/ticket.
- Entrega (repartidor y horarios reales), reseñas, lotes/caducidad, órdenes de compra, favoritos y direcciones guardadas.
- KPIs de conversión, abandono, CAC, entregas a tiempo y satisfacción (necesitan analítica y los módulos anteriores).
- Texto legal definitivo del aviso de privacidad, respaldos, HTTPS (`COOKIE_SECURE=1`) y límite de intentos con almacenamiento compartido si hay varios procesos.
