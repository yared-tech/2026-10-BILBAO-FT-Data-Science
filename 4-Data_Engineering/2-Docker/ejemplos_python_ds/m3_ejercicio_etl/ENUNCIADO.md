# Ejercicio: Pipeline ETL con Docker Compose 🐳

> ⚠️ **Fusionado como EJ3 en `../practica/ENUNCIADOS.md`** (documento único de reparto para la
> tarde). Este fichero queda como referencia dentro de la carpeta del ejercicio; el contenido de
> ambos es el mismo.

## Contexto
En este ejercicio, aprenderás a construir un pipeline **ETL (Extract, Transform, Load)** utilizando contenedores Docker. El objetivo es mover datos de un archivo CSV al mundo de las bases de datos relacionales de forma automatizada.

## El Reto
Deberás montar un stack que contenga una base de datos **PostgreSQL** y un script de carga (**Loader**) que procese el dataset del Titanic y lo inserte en la base de datos.

---

## Estructura del Proyecto
Tu entorno de trabajo debe tener esta estructura:
```text
.
├── docker-compose.yml
├── db/
│   └── init.sql
└── loader/
    ├── Dockerfile
    ├── requirements.txt
    ├── cargar.py
    └── titanic.csv
```

**Antes de empezar:** copia el dataset `datos/titanic.csv` (está en la raíz de `ejemplos_python_ds/`) a tu carpeta `loader/titanic.csv`. El Dockerfile del loader lo copiará dentro de la imagen (el contexto de build no puede salir de la carpeta del servicio).

## Instrucciones paso a paso

### 1. Preparar la Base de Datos (`db/init.sql`)
Crea un script SQL que defina una tabla llamada `pasageros` con la siguiente estructura:
- `passenger_id`: INTEGER (Primary Key)
- `survived`: SMALLINT
- `pclass`: SMALLINT
- `sex`: TEXT
- `age`: REAL
- `fare`: REAL
- `embarked`: TEXT

### 2. El proceso de carga (`loader/cargar.py`)
Crea un script en Python que realice las siguientes acciones:
1. **Extraer**: Leer el archivo `titanic.csv` (el que copiaste a `loader/`) usando la librería `pandas`.
2. **Transformar**: (Opcional) Puedes limpiar datos o simplemente asegurar los tipos de datos.
3. **Cargar**: Conectarse a PostgreSQL y utilizar el método `execute_values` de `psycopg2.extras` para insertar todos los datos de forma eficiente. 
   *Consejo:* Utiliza `TRUNCATE TABLE pasageros;` antes de la carga para asegurar que el proceso sea **idempotente** (que puedas ejecutarlo varias veces sin duplicar datos).

### 3. Contenerizar el Loader (`loader/Dockerfile`)
Crea un `Dockerfile` que:
- Use una imagen base de Python 3.12-slim.
- Instale `pandas` y `psycopg2-binary`.
- Ejecute el script `cargar.py`.

### 4. Orquestar con `docker-compose.yml`
Define un archivo `docker-compose.yml` que levante:
- Un servicio `db` usando `postgres:14-alpine`.
- Un servicio `loader` que use el `build` de tu carpeta `loader`.
  - **Importante**: El `loader` debe depender de que la base de datos esté lista (`service_healthy`).
  - El `loader` **no** necesita exponer puertos.

---

## Verificación de la tarea

Una vez configurado, ejecuta el siguiente comando:
`docker compose up -d --build`

**Preguntas de control:**
1. Ejecuta `docker compose ps`. El servicio `db` debería estar `Up`. El servicio `loader` debería estar `Exited (0)`. ¿Por qué crees que ocurre esto?
2. Mira los logs con `docker compose logs loader`. ¿Cuántas filas se cargaron?
3. Entra en la base de datos para verificar:
   `docker compose exec db psql -U analyst -d etl_db -c "SELECT COUNT(*) FROM pasageros;"`
   (Asumiendo que configuraste las credenciales) ¿El resultado es 891?

## Retos Extra (Opcionales)
- **Ciclo de vida**: Si ejecutas `docker compose down`, ¿qué pasa con tus datos? ¿Y si usas `docker compose down -v`?
- **Idempotencia**: ¿Qué pasaría si el script de carga no tuviera el `TRUNCATE`?
- **Re-ejecución**: Intenta ejecutar solo el loader con `docker compose run --rm loader`.

---
*Consulta la carpeta `solucion/` si te quedas atascado.*
