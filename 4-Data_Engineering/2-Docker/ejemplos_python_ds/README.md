# `ejemplos_python_ds/` — material paralelo a `docker.pdf` (ejemplos Python / Data Science)

**Por qué existe:** en `docker.pdf` (material principal del módulo) casi todos los ejemplos son de
desarrollo web (NGINX, Node/Express, stack con frontend nginx, ejercicio WordPress). Esta carpeta los
sustituye por ejemplos adaptados al perfil Data Science del bootcamp, **sin modificar el PDF** (que
sigue siendo la referencia teórica) ni el resto del material del módulo.

**Estado (verificado 14/12/2026):** todo ensayado con Docker Desktop arrancado (Server 29.10.1):
builds de m2/m4/api/front/loader, `docker compose up` de m3_compose y de la solución ETL (891 filas),
demo Jupyter (token + `/api` → 200) y build/run del ZIP del profesor. Durante la verificación se
detectaron y corrigieron 2 bugs de la API (problema #15 del plan). Detalle completo en el §"Estado de
verificación" de este README y en `plan-clase-docker.md` §7 (checklist).

---

## Estructura

```text
ejemplos_python_ds/
├── datos/
│   └── titanic.csv            # dataset canónico (891 filas)
├── m1_jupyter/                # M1: Jupyter en contenedor      (sustituye a NGINX)
├── m2_dockerfile/             # M2: Dockerfile con pandas      (sustituye a Node Express)
├── m3_compose/                # M3: stack api + db + front     (sustituye al stack backend+nginx)
├── m3_ejercicio_etl/          # Ejercicio M3: ETL CSV→PostgreSQL (sustituye a WordPress)
├── m4_multistage/             # M4: multi-stage en Python      (sustituye al multi-stage Node)
└── practica/
    └── ENUNCIADOS.md          # Ejercicios del alumno M1–M2 (DS/DB con PostgreSQL)
```

Cada carpeta de ejemplo lleva **su propia copia** de `datos/titanic.csv`: el contexto de build de
Docker no puede salir de la carpeta del servicio.

## Mapeo PDF → carpetas

| PDF (original web) | Sustituido por | Carpeta |
|---|---|---|
| §1.2.4 — contenedor NGINX | Servidor Jupyter (`jupyter/base-notebook`) | `m1_jupyter/` |
| §2.2.2 — app Node Express | Análisis pandas sobre titanic.csv (batch) | `m2_dockerfile/` |
| §3.2 — stack backend + db + nginx | api Flask + modelo sklearn + postgres + front Streamlit | `m3_compose/` |
| §3.3 — ejercicio WordPress | ETL CSV→PostgreSQL con loader one-shot | `m3_ejercicio_etl/` |
| §4.1.3 — multi-stage Node | Multi-stage Python (`pip install --user` + `COPY --from`) | `m4_multistage/` |
| §1.3, §2.5.2–2.5.3 — ejercicios (redis, mysql, nginx+ubuntu) | Ejercicios DS/DB con PostgreSQL: ciclo de vida, volúmenes y red `mi-red-datos` | `practica/ENUNCIADOS.md` |

**Se conserva del PDF:** `hello-world` (§1.2.3), los conceptos de ciclo de vida de contenedores
(§2.1.2), volúmenes con PostgreSQL (§2.3), redes (§2.4) y todo M5 (ya usa Python/Flask). Los
ejercicios del PDF §1.3 (redis), §2.5.2 (mysql) y §2.5.3 (nginx+ubuntu) quedan **sustituidos por
sus versiones DS/DB** en `practica/ENUNCIADOS.md` (todo con `postgres:14-alpine`, cero descargas
adicionales; decidido el 14/12); el §2.5.1 queda como referencia diagnóstica (problema #3 del plan),
sin construir.

## Requisitos

- Docker Desktop / Engine **arrancado** (`docker ps` sin errores).
- Internet para descargar imágenes y para los `pip install` dentro de los builds
  (`jupyter/base-notebook` ocupa ~1 GB; `python:3.12-slim`, `postgres:14-alpine`, `streamlit`,
  `scikit-learn`, `psycopg2-binary`…).
- Nada más: todo corre dentro de contenedores. El venv del bootcamp solo hace falta para re-entrenar
  el modelo (`m3_compose/api/entrenar.py`).

---

## Uso por carpeta

### `m1_jupyter/` — Jupyter en contenedor (imagen ~1 GB, pre-descargar)

```bash
cd m1_jupyter
docker run --name jupyter-clase -p 8888:8888 \
  -v "$(pwd)/notebooks:/home/jovyan/work" \
  -d jupyter/base-notebook
docker logs jupyter-clase        # copiar la URL con el token de acceso
```

Abrir `http://localhost:8888/?token=...` en el navegador → `analisis_bienvenida.ipynb`
(solo stdlib de Python: `csv` + `collections`, sin instalaciones dentro del contenedor).

- Puntos didácticos: bind mount (`-v`) para ver ficheros del host dentro del contenedor; el token
  aparece en los logs (modo detached); desglose de flags `--name` / `-p` / `-d`.
- Limpieza: `docker rm -f jupyter-clase`.

### `m2_dockerfile/` — Dockerfile con análisis pandas (batch)

```bash
cd m2_dockerfile
docker build -t analisis-titanic:1.0 .
docker run analisis-titanic:1.0                    # imprime el resumen por stdout y termina
docker run -v "$(pwd)/output:/app/output" analisis-titanic:1.0   # para extraer output/resumen.csv
```

- Puntos didácticos: `COPY requirements.txt .` **antes** que el código → cambiar `analisis_titanic.py`
  y re-construir deja la capa de `pip install` en **CACHED** (caché de capas, §2.2.2 del PDF).
  Reconstruir sin cambios → todas las capas CACHED.
- **No tiene `EXPOSE`**: es un contenedor batch (proceso que termina), no un servicio. Buen momento
  para preguntar por qué no lleva.
- El build necesita internet (`pip install`).

### `m3_compose/` — stack de 3 servicios (api + db + front)

```bash
cd m3_compose
cp .env.example .env          # OBLIGATORIO: sin .env, DB_PASSWORD queda vacío y postgres no arranca
docker compose up -d --build
```

- **Front (Streamlit):** <http://localhost:8501> — formulario (clase, sexo, edad, tarifa, puerta de
  embarque) → llama a la API y muestra la predicción + si quedó registrada en la BD.
- **API (Flask + scikit-learn):** <http://localhost:5000>
  - `GET /health`, `GET /modelo` (metadata: features, accuracy ≈ 0.777), `GET /predicciones?limit=10`
  - `POST /predecir`:
    ```bash
    curl -X POST http://localhost:5000/predecir -H 'Content-Type: application/json' \
      -d '{"pclass":3,"sex":"male","age":25,"fare":7.25,"embarked":"S"}'
    ```
    Si faltan campos (`embarked`, `age`), la API los completa: la categórica con un valor seguro y las
    numéricas como NaN (las imputa el `SimpleImputer` del Pipeline).
- **DB (postgres:14-alpine):** cada predicción se registra en la tabla `predicciones`
  (`db/init.sql` la crea al primer arranque):
  ```bash
  docker compose exec db psql -U analyst -d analytics -c "SELECT * FROM predicciones LIMIT 5;"
  ```
- Ciclo de vida: `docker compose ps`, `docker compose logs -f api`, `docker compose down` (los datos
  sobreviven en el volumen `datos-predicciones`) y `docker compose down -v` (el volumen se borra).
- Puntos didácticos:
  - `healthcheck` con `pg_isready` + `depends_on: condition: service_healthy` → la api espera a que
    postgres acepte conexiones de verdad (no solo a que el contenedor "esté arriba").
  - Los **nombres de servicio son DNS** internos: el front usa `API_URL=http://api:5000` y la api
    conecta a `db:5432` — nunca `localhost`.
  - Secretos fuera del YAML con `.env` + `${DB_PASSWORD}` (§3.1.3 del PDF).
  - A diferencia del stack del PDF (problema #7 del plan: el backend no llega a conectarse a la BD),
    aquí la integración api↔BD **es real** y se puede verificar con psql.
- El modelo viene ya entrenado (`api/modelo_pipeline.joblib`, accuracy ≈ 0.777 en test). Para
  re-entrenarlo (necesita el venv del bootcamp, no Docker):
  ```bash
  cd m3_compose/api && <ruta-del-repo>/.venv/bin/python entrenar.py
  ```

### `m3_ejercicio_etl/` — ejercicio del alumno (sustituye a WordPress)

- **`ENUNCIADO.md`**: el alumno monta un pipeline ETL — `db` (postgres:14-alpine) + `loader` one-shot
  que inserta `titanic.csv` (891 filas) en la tabla `pasageros` y lo verifica con `SELECT COUNT(*)`;
  preguntas de reflexión sobre `down` vs `down -v`, idempotencia (`TRUNCATE`) y re-ejecución con
  `docker compose run --rm loader`.
- **`solucion/`**: solución completa para el profesor. Para probarla:
  ```bash
  cd m3_ejercicio_etl/solucion
  docker compose up -d --build
  docker compose exec db psql -U analyst -d etl_db -c "SELECT COUNT(*) FROM pasageros;"   # → 891
  docker compose logs loader
  ```

### `m4_multistage/` — multi-stage build en Python

```bash
cd m4_multistage
docker build -t charts-titanic:1.0 .
docker run --name charts charts-titanic:1.0     # genera los PNG en /app/output (dentro del contenedor)
docker cp charts:/app/output ./output           # extraer los gráficos al host
docker rm charts
# Comparar tamaños: OJO — las imágenes base NO aparecen en 'docker images' tras el build
# (BuildKit no las materializa como imágenes locales) → descargarlas explícitamente:
docker pull python:3.12 python:3.12-slim
docker images   # python:3.12 ≈ 1.6 GB (builder) | python:3.12-slim ≈ 180 MB | charts-titanic:1.0 ≈ 513 MB
```

- Puntos didácticos: exactamente el patrón del §4.3.1 del PDF — etapa `builder`
  (`python:3.12` completa) con `pip install --user` → etapa final `python:3.12-slim` que solo copia
  `/root/.local` + `ENV PATH`. La imagen final pesa una fracción del builder.
- `.dockerignore` incluye `output/` pero **no** `datos/` (el build lo necesita).
- `matplotlib` usa el backend `Agg` (entornos sin servidor gráfico).

### `practica/` — ejercicios del alumno (M1–M2, versión DS/DB)

`ENUNCIADOS.md` (fichero para repartir al alumno): ciclo de vida con un servicio PostgreSQL,
volúmenes (datos que sobreviven a borrar/recrear el contenedor) y red `mi-red-datos` (DNS por
nombre de servicio + test negativo); la lectura crítica del ejercicio del ZIP queda como tarea en
casa (decisión 14/12 noche). Todo con
`postgres:14-alpine` → **cero descargas adicionales**. Ensayado de punta a punta con Docker el
14/12. Detalle verificado: la conexión TCP entre contenedores exige `PGPASSWORD` (la auth de hosts
es scram-sha-256; solo el socket local dentro del servidor es trust).

---

## trampas didácticas integradas (a propósito)

1. **`flask run` / `streamlit run` sin `0.0.0.0`** se vinculan a `127.0.0.1` dentro del contenedor →
   el puerto mapeado es inaccesible desde el host (misma familia que el problema #3 del PDF). Por eso
   los `CMD` usan `python app.py` con `host='0.0.0.0'` y
   `streamlit run ... --server.address=0.0.0.0`, con nota didáctica en los Dockerfiles.
2. **Caché de capas**: `requirements.txt` antes que el código (m2) y, como contraste, el antipatrón
   del ZIP `API_flask_docker-main` (`pip install` después de `ADD .`, problema #13 del plan).
3. **Contenedor one-shot**: el loader del ETL termina y queda `Exited (0)` — un contenedor que
   cumple su misión y se apaga es el comportamiento normal (pregunta de control del enunciado).

## Estado de verificación (14/12/2026)

**Verificado con el venv del bootcamp:** `m2_dockerfile/analisis_titanic.py`,
`m4_multistage/analisis_charts.py` (backend Agg), `m1_jupyter/notebooks/analisis_bienvenida.ipynb`
(solo stdlib) y entrenamiento del modelo (accuracy 0.7765).

**Verificado con Docker (14/12, Docker Desktop arrancado, Server 29.10.1):**

- ✅ `m2_dockerfile`: build + run → resumen del análisis por stdout correcto.
- ✅ `m4_multistage`: build + run → 2 PNG generados y extraíbles con `docker cp`; tamaños:
  builder `python:3.12` ≈ 1.6 GB vs final `charts-titanic:1.0` ≈ 513 MB (base `python:3.12-slim` ≈ 180 MB).
- ✅ `m3_compose`: `up -d --build` con healthcheck (db healthy → api → front); `/health`, `/modelo`
  (acc 0.7765), `POST /predecir` con 5 y con 4 campos → 200 + `registrado:true`; `/predicciones` →
  filas JSON; front `:8501` → 200; persistencia: `down` → `up` conserva las filas (volumen nombrado)
  y `down -v` las borra. **2 bugs encontrados en esta verificación y corregidos en `api/app.py`:**
  (1) `/predecir` 400 si faltaba `embarked` (el Pipeline exige 5 features → la API completa las
  columnas faltantes y el front las incluye); (2) `/predicciones` 500 con BD real —
  `conn.cursor()` sin pasar el `cursor_factory` devolvía tuplas en vez de dicts; solo se manifestaba
  con filas reales (el smoke test con venv devolvía 503 al no haber BD).
- ✅ `m3_ejercicio_etl/solucion`: loader one-shot carga 891 filas (`SELECT COUNT(*)` = 891 ✓),
  queda `Exited` tras cargar (comportamiento one-shot correcto); `down -v` limpio.
- ✅ `m1_jupyter`: el contenedor arranca, el token sale en `docker logs` y
  `http://localhost:8888/api?token=...` responde HTTP 200.
- ✅ ZIP `API_flask_docker-main` (material del profesor, construido **sin modificar**):
  `GET /user/all` devuelve los 5 usuarios seed y `GET /` el mensaje de bienvenida.
- ✅ Ejercicios de práctica (`practica/ENUNCIADOS.md`): EJ1 ciclo de vida ✓ (logs + `psql` →
  PostgreSQL 14.25); EJ2a volumen ✓ (datos sobreviven a borrar/recrear el contenedor); EJ2b red ✓
  (DNS por nombre, tabla creada desde el cliente y verificada desde el servidor; test negativo
  "could not translate host name"). En la verificación se detectó que la conexión TCP exige
  `PGPASSWORD` → recogido en el enunciado. Recursos de prueba limpiados al terminar.

**Notas prácticas:** en `m3_compose/` existe ya un `.env` creado con `cp .env.example .env`
(gitignoreado). Imágenes ya descargadas en este equipo: `jupyter/base-notebook` (1.48 GB),
`python:3.12` (1.64 GB), `python:3.12-slim` (179 MB), `postgres:14-alpine`, `mysql:8.0`; imágenes
construidas y conservadas: `analisis-titanic:1.0`, `charts-titanic:1.0`, `mi-api-flask:latest` (93 MB).

Pins verificados contra PyPI (compatibles con Python 3.12): `pandas==2.3.3`,
`matplotlib==3.11.2`, `flask==3.1.3`, `scikit-learn==1.9.1`, `joblib==1.6.0`,
`psycopg2-binary==2.9.13`, `streamlit==1.68.0`, `requests==2.32.3`.