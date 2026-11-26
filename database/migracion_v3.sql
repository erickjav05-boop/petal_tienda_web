-- Para bases creadas con la versión 2. Ejecutar una sola vez.
USE petal_db;
ALTER TABLE pagos ADD COLUMN marca VARCHAR(30), ADD COLUMN ultimos4 CHAR(4);
CREATE TABLE IF NOT EXISTS avisos (
 id INT AUTO_INCREMENT PRIMARY KEY, slug VARCHAR(80) NOT NULL UNIQUE, titulo VARCHAR(160) NOT NULL,
 resumen VARCHAR(300), contenido TEXT NOT NULL, publicado BOOLEAN NOT NULL DEFAULT TRUE, orden INT DEFAULT 0,
 updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;
-- Después ejecuta: python -m app.seed   (carga los avisos si la tabla está vacía)
