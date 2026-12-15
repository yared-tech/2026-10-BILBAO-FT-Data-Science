-- Script de inicialización de PostgreSQL
-- Este script se ejecuta automáticamente en /docker-entrypoint-initdb.d/ 
-- solo la primera vez que se crea el contenedor de la base de datos.

CREATE TABLE IF NOT EXISTS predicciones (
    id SERIAL PRIMARY KEY,
    fecha TIMESTAMP DEFAULT NOW(),
    pclass SMALLINT,
    sex TEXT,
    age REAL,
    fare REAL,
    probabilidad REAL,
    predicado SMALLINT
);

-- Comentario didáctico: La tabla almacena las predicciones hechas por la API para su posterior análisis.
