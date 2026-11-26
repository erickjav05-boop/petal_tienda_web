-- Ejecuta esta migración UNA SOLA VEZ en la base de datos petal_db existente.
-- Primero identifica el nombre real de la llave foránea:
SELECT CONSTRAINT_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = 'petal_db'
  AND TABLE_NAME = 'movimientos_inventario'
  AND COLUMN_NAME = 'producto_id'
  AND REFERENCED_TABLE_NAME = 'productos';

-- Sustituye NOMBRE_REAL_FK por el nombre devuelto arriba y ejecuta:
-- ALTER TABLE movimientos_inventario DROP FOREIGN KEY NOMBRE_REAL_FK;
ALTER TABLE movimientos_inventario MODIFY producto_id INT NULL;
ALTER TABLE movimientos_inventario
  ADD CONSTRAINT fk_movimientos_producto
  FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE SET NULL;
