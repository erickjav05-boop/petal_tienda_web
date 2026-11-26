-- Para bases ya creadas con la versión anterior. Ejecutar una sola vez en petal_db.
USE petal_db;
ALTER TABLE pedidos
  ADD COLUMN stock_descontado BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN requiere_factura BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN rfc VARCHAR(13), ADD COLUMN razon_social VARCHAR(200),
  ADD COLUMN regimen_fiscal VARCHAR(10), ADD COLUMN uso_cfdi VARCHAR(10), ADD COLUMN cp_fiscal CHAR(5);
ALTER TABLE pagos ADD COLUMN metodo VARCHAR(30) DEFAULT 'tarjeta';
CREATE TABLE IF NOT EXISTS bitacora (
 id INT AUTO_INCREMENT PRIMARY KEY, usuario_id INT NULL, accion VARCHAR(60) NOT NULL,
 detalle VARCHAR(255), created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
) ENGINE=InnoDB;
