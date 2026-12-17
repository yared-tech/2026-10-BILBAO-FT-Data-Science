# Práctica Docker — Ejercicios de la tarde (documento único)

**Requisitos:** Docker Desktop arrancado (`docker ps` sin errores). Todos los ejercicios de clase usan
`postgres:14-alpine` — **imagen ya descargada: no necesitas descargar nada**. Al terminar cada
ejercicio, limpia los contenedores, volúmenes y redes que hayas creado.

**Qué se ejercita aquí (mapeo con la teoría del día):**

| Ejercicio | Módulo del PDF | Sustituye a | Duración |
|---|---|---|---|
| **EJ1** — Ciclo de vida de contenedores | M1 (teoría §1) | §1.3 (redis `mi-cache`) | ~10 min |
| **EJ2** — Volúmenes y redes | M2 (teoría §2) | §2.5.2 (mysql) y §2.5.3 (nginx+ubuntu) | ~25 min |
| **EJ3** — ETL CSV→PostgreSQL con Compose | M3 (teoría §3) | §3.3 (WordPress) | ~60–65 min (plato fuerte) |
| **EJ4** — Dockerizar una API Flask (tarea) | — | — | en casa (~20 min) |

> ⚠️ **Nota:** las carpetas `m1_jupyter/`, `m2_dockerfile/` y `m3_compose/` de esta ruta son los
> **materiales de las demos de la mañana** (las hace el profesor en vivo). Estos ejercicios son
> independientes de ellos: los practicas tú desde cero. El EJ3 se trabaja dentro de la carpeta
> `m3_ejercicio_etl/`.

---

## Ejercicio 1 — Ciclo de vida de contenedores: un servicio de datos (~10 min)

**Objetivo:** ejecutar, inspeccionar y parar un contenedor que sirve un servidor PostgreSQL.

1. **Teoría:** ¿qué diferencia hay entre un contenedor y una máquina virtual en cuanto a kernel,
   recursos y tiempo de arranque?
2. Arranca un "servidor de datos" en segundo plano:

   ```bash
   docker run --name mi-postgres -e POSTGRES_PASSWORD=1234 -d postgres:14-alpine
   ```

   - `-d`: *detached* (corre en segundo plano); `--name`: nombre personalizado;
     `-e`: variable de entorno (postgres exige `POSTGRES_PASSWORD` en el primer arranque).
3. Inspecciona:

   ```bash
   docker ps                    # ¿qué ves?
   docker logs mi-postgres      # localiza: "database system is ready to accept connections"
   ```
4. Conéctate a la base de datos con `psql` desde dentro del contenedor:

   ```bash
   docker exec -it mi-postgres psql -U postgres
   ```

   Ejecuta `SELECT version();` (salida esperada: PostgreSQL 14.25) y `\l` (lista de bases de
   datos). Sal con `\q`.
5. Para y elimina:

   ```bash
   docker stop mi-postgres
   docker ps        # ya no aparece
   docker ps -a     # ahora aparece como Exited
   docker rm mi-postgres
   ```

**Preguntas de reflexión:**

- ¿Qué pasa si haces `docker rm` de un contenedor que está corriendo?
- ¿Diferencia entre `docker stop` y `docker kill`?

---

## Ejercicio 2 — Volúmenes y redes (~25 min)

### 2a. Volumen: datos que sobreviven

**Objetivo:** demostrar que los datos viven en el volumen, no en el contenedor.

1. Crea un volumen:

   ```bash
   docker volume create datos-postgres-alumnos
   ```
2. Arranca postgres usando ese volumen y con una base de datos `alumnos`:

   ```bash
   docker run --name postgres-vol -e POSTGRES_PASSWORD=1234 -e POSTGRES_DB=alumnos \
     -v datos-postgres-alumnos:/var/lib/postgresql/data -d postgres:14-alpine
   ```

   Espera unos segundos a que inicialice. Si un `psql` da error de conexión, espera y reintenta
   (o comprueba con `docker exec postgres-vol pg_isready -U postgres`).
3. Crea una tabla e inserta datos:

   ```bash
   docker exec postgres-vol psql -U postgres -d alumnos -c "CREATE TABLE empleados(id serial primary key, nombre text, salario numeric(8,2));"
   docker exec postgres-vol psql -U postgres -d alumnos -c "INSERT INTO empleados(nombre, salario) VALUES ('Ana', 2500), ('Luis', 3100);"
   docker exec postgres-vol psql -U postgres -d alumnos -c "SELECT * FROM empleados;"
   ```
4. Borra el contenedor y arranca otro **con el mismo volumen**:

   ```bash
   docker stop postgres-vol && docker rm postgres-vol
   docker run --name postgres-vol2 -e POSTGRES_PASSWORD=1234 -e POSTGRES_DB=alumnos \
     -v datos-postgres-alumnos:/var/lib/postgresql/data -d postgres:14-alpine
   ```

   Espera a que inicialice y repite el `SELECT * FROM empleados;` → **los datos siguen ahí**.
5. Limpieza:

   ```bash
   docker stop postgres-vol2 && docker rm postgres-vol2
   docker volume rm datos-postgres-alumnos
   ```

**Preguntas de reflexión:**

- ¿Por qué `POSTGRES_DB` y `POSTGRES_PASSWORD` se "ignoran" el segundo arranque?
- ¿Diferencia entre `docker volume rm` y `docker rm`? ¿Qué pasa con los datos en cada caso?

### 2b. Red: contenedores que se hablan por nombre

**Objetivo:** dos contenedores en una red propia; el cliente conecta al servidor **por nombre**.

1. Crea la red y arranca el servidor:

   ```bash
   docker network create mi-red-datos
   docker run --name db --network mi-red-datos -e POSTGRES_PASSWORD=1234 -d postgres:14-alpine
   ```

   Espera unos segundos (`docker exec db pg_isready -U postgres`).
2. Conéctate desde un contenedor **cliente** (one-shot, `--rm`):

   ```bash
   docker run --rm -e PGPASSWORD=1234 --network mi-red-datos \
     postgres:14-alpine psql -h db -U postgres -c "SELECT version();"
   ```

   - `-h db`: conecta por **nombre de servicio** — el DNS de Docker resuelve `db` a la IP del
     contenedor servidor. `localhost` NO funciona (dentro del contenedor cliente, localhost es
     el propio cliente).
   - `-e PGPASSWORD=1234`: la conexión TCP exige contraseña (solo el socket local dentro del
     servidor es de confianza).
3. Crea una tabla desde el cliente y comprueba desde el servidor:

   ```bash
   docker run --rm -e PGPASSWORD=1234 --network mi-red-datos \
     postgres:14-alpine psql -h db -U postgres -c "CREATE TABLE empleados(id serial primary key, nombre text, salario numeric(8,2));"
   docker run --rm -e PGPASSWORD=1234 --network mi-red-datos \
     postgres:14-alpine psql -h db -U postgres -c "INSERT INTO empleados(nombre, salario) VALUES ('Ana', 2500), ('Luis', 3100);"
   docker exec db psql -U postgres -c "SELECT * FROM empleados;"
   ```
4. **Test negativo:** ejecuta el paso 2 **sin** `--network mi-red-datos` → error
   `could not translate host name "db" to address`. ¿Por qué?
5. Limpieza:

   ```bash
   docker rm -f db
   docker network rm mi-red-datos
   ```

**Preguntas de reflexión:**

- ¿Por qué la cadena de conexión usa `db` y no una dirección IP? ¿Qué pasaría con la IP si
  recrearas el servidor?
- En el EJ3 verás este mismo patrón con Docker Compose: los nombres de servicio son DNS.

---

## Ejercicio 3 (plato fuerte) — Pipeline ETL con Docker Compose (~60–65 min)

Trabaja dentro de la carpeta **`m3_ejercicio_etl/`** (crea ahí la estructura del proyecto; no toques
`solucion/`, es la referencia del profesor).

### Contexto

Vas a construir un pipeline **ETL (Extract, Transform, Load)** con contenedores Docker: mover datos
de un CSV al mundo de las bases de datos relacionales de forma automatizada. Montarás un stack con
una base de datos **PostgreSQL** y un script de carga (**Loader**) que procese el dataset del
Titanic y lo inserte en la base de datos.

### Estructura del proyecto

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

**Antes de empezar:** copia el dataset `datos/titanic.csv` (está en la raíz de `ejemplos_python_ds/`)
a tu carpeta `loader/titanic.csv`. El Dockerfile del loader lo copiará dentro de la imagen (el
contexto de build no puede salir de la carpeta del servicio).

### Instrucciones paso a paso

#### 1. Preparar la base de datos (`db/init.sql`)

Crea un script SQL que defina una tabla llamada `pasageros` con la siguiente estructura:

- `passenger_id`: INTEGER (Primary Key)
- `survived`: SMALLINT
- `pclass`: SMALLINT
- `sex`: TEXT
- `age`: REAL
- `fare`: REAL
- `embarked`: TEXT

#### 2. El proceso de carga (`loader/cargar.py`)

Crea un script en Python que realice las siguientes acciones:

1. **Extraer**: leer el archivo `titanic.csv` (el que copiaste a `loader/`) usando `pandas`.
2. **Transformar**: (opcional) puedes limpiar datos o simplemente asegurar los tipos de datos.
3. **Cargar**: conectarte a PostgreSQL y utilizar el método `execute_values` de `psycopg2.extras`
   para insertar todos los datos de forma eficiente.
   *Consejo:* utiliza `TRUNCATE TABLE pasageros;` antes de la carga para asegurar que el proceso sea
   **idempotente** (que puedas ejecutarlo varias veces sin duplicar datos).

#### 3. Contenerizar el loader (`loader/Dockerfile`)

Crea un `Dockerfile` que:

- Use una imagen base de `python:3.12-slim`.
- Instale `pandas` y `psycopg2-binary` (desde un `requirements.txt`).
- Ejecute el script `cargar.py`.

#### 4. Orquestar con `docker-compose.yml`

Define un `docker-compose.yml` que levante:

- Un servicio `db` usando `postgres:14-alpine` (con credenciales vía `.env`, como viste en la demo
  de la mañana; healthcheck de `pg_isready` y `depends_on: condition: service_healthy` en el loader).
- Un servicio `loader` que use el `build` de tu carpeta `loader`.
  - **Importante**: el `loader` debe depender de que la base de datos esté lista (`service_healthy`).
  - El `loader` **no** necesita exponer puertos.

### Verificación

Una vez configurado, ejecuta:

```bash
docker compose up -d --build
```

**Preguntas de control:**

1. Ejecuta `docker compose ps`. El servicio `db` debería estar `Up`. El servicio `loader` debería
   estar `Exited (0)`. ¿Por qué crees que ocurre esto?
2. Mira los logs con `docker compose logs loader`. ¿Cuántas filas se cargaron?
3. Entra en la base de datos para verificar:
   `docker compose exec db psql -U analyst -d etl_db -c "SELECT COUNT(*) FROM pasageros;"`
   (asumiendo que configuraste las credenciales) ¿El resultado es 891?

### Retos extra (opcionales)

- **Ciclo de vida**: si ejecutas `docker compose down`, ¿qué pasa con tus datos? ¿Y si usas
  `docker compose down -v`?
- **Idempotencia**: ¿qué pasaría si el script de carga no tuviera el `TRUNCATE`?
- **Re-ejecución**: intenta ejecutar solo el loader con `docker compose run --rm loader`.
- **Limpieza final**: `docker compose down -v` cuando termines (para no dejar volúmenes ocupados).

*Consulta la carpeta `solucion/` si te quedas atascado.*

---

## Ejercicio 4 (tarea — lectura crítica en casa) — Dockerizar una API Flask (~20 min)

> Este ejercicio **no se hace en clase** (decisión 14/12: la tarde es para los ejercicios M1–M3).
> Se queda como tarea/lectura crítica en casa.

**Material:** la carpeta `API_flask_docker-main/` (una API REST CRUD de Flask ya dockerizada;
consulta su `README.md` para el listado de endpoints).

1. Construye y arranca:

   ```bash
   docker build -t mi-api-flask .
   docker run -p 5000:5000 -d mi-api-flask
   ```

   Prueba `http://localhost:5000/user/all` en el navegador o con `curl` → devuelve 5 usuarios de
   ejemplo (seed).
2. **Lectura crítica** (reporta lo que encuentres, no lo arregles):
   - ¿Por qué el `docker-compose.yml` de la carpeta **no persiste nada**? (Pista: ¿dónde vive la
     app dentro de la imagen y qué monta el volumen?)
   - ¿Qué hacen realmente PUT y POST en `app.py`? Compáralo con lo que documenta el README.
   - En el `Dockerfile`, ¿por qué es un antipatrón hacer `RUN pip install` **después** de
     `ADD . /src`? (Compáralo con el Dockerfile del análisis pandas que viste en clase.)
3. Limpieza al terminar:

   ```bash
   docker rm -f $(docker ps -q --filter ancestor=mi-api-flask)
   ```

**Nota:** el push a Docker Hub (que pide el taller original) es opcional/tarea: requiere cuenta
personal.