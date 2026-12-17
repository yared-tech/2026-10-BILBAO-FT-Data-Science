# Docker — ejemplos para Data Science (guía para el alumnado)

Esta carpeta contiene **ejemplos de Docker ejecutables** en Python / Data Science. Complementan la
teoría del módulo (`docker.pdf`): los mismos conceptos (contenedores, Dockerfile, volúmenes, redes,
Compose), pero aplicados a un perfil de Data Science.

Todo se ejecuta **dentro de contenedores**: no necesitas instalar librerías de Python en tu equipo,
solo **Docker**.

---

## Antes de empezar

1. **Docker Desktop arrancado.** Compruébalo con:

   ```bash
   docker ps
   ```

   Debe listar contenedores (aunque esté vacío) sin errores. Si aparece
   *"Cannot connect to the Docker daemon"*, abre Docker Desktop y espera a que indique *running*.

2. **Conexión a internet** para descargar las imágenes la primera vez (algunas son grandes:
   `jupyter/base-notebook` ocupa ~1 GB). Después quedan guardadas en tu equipo.

3. Nada más. El resto ocurre dentro de los contenedores.

---

## Qué hay y dónde

```text
ejemplos_python_ds/
├── datos/
│   └── titanic.csv            # dataset que usan los ejemplos (891 filas)
├── m1_jupyter/                # Jupyter en contenedor
│   └── ENUNCIADO.md           # ← ejercicio opcional / tarea
├── m2_dockerfile/             # Dockerfile con pandas
│   └── ENUNCIADO.md           # ← ejercicio opcional / tarea
├── m3_compose/                # stack api + db + front (demo de Compose)
├── m3_ejercicio_etl/          # ← ejercicio ETL (práctica de hoy, EJ3)
│   └── ENUNCIADO.md
├── m4_multistage/             # build multi-stage en Python (ejemplo de referencia)
└── practica/
    └── ENUNCIADOS.md          # ← práctica de hoy (EJ1–EJ4)
```

### Tus ejercicios

| Qué | Dónde | Cuándo |
|---|---|---|
| **Práctica EJ1–EJ3** (ciclo de vida, volúmenes + red, ETL) | `practica/ENUNCIADOS.md` | Hoy por la tarde (evaluado) |
| **EJ4** (lectura crítica de una API Flask) | `practica/ENUNCIADOS.md` (última sección) | Tarea en casa |
| **Jupyter en contenedor** | `m1_jupyter/ENUNCIADO.md` | Opcional / tarea |
| **Construir una imagen con pandas** | `m2_dockerfile/ENUNCIADO.md` | Opcional / tarea |

> El resto de carpetas (`m3_compose/`, `m4_multistage/`) son ejemplos que se mostraron en las demos.
> Puedes explorarlas tú mismo/a con los comandos de más abajo.

---

## Carpeta por carpeta

### `m1_jupyter/` — Jupyter en contenedor

Ejecuta un servidor de Jupyter dentro de un contenedor y accede a él desde el navegador.

**Ejercicio:** abre **`m1_jupyter/ENUNCIADO.md`** (opcional / tarea). Ahí levantarás tu propio
contenedor y ejecutarás el notebook `analisis_bienvenida.ipynb`.

### `m2_dockerfile/` — Dockerfile con pandas

Un `Dockerfile` que construye una imagen que hace un análisis con pandas del dataset Titanic e
imprime un resumen por pantalla.

**Ejercicio:** abre **`m2_dockerfile/ENUNCIADO.md`** (opcional / tarea). Ahí construirás la imagen,
la ejecutarás y observarás la **caché de capas** de Docker.

### `m3_compose/` — stack api + db + front (demo)

Tres servicios orquestados con Docker Compose: una **API Flask** con un modelo de scikit-learn ya
entrenado, una base de datos **PostgreSQL** que registra las predicciones y un **frontend
Streamlit**.

Para levantarlo (opcional, para explorar):

```bash
cd m3_compose
cp .env.example .env          # obligatorio: crea la contraseña de la base de datos
docker compose up -d --build
```

- **Frontend (Streamlit):** <http://localhost:8501> — rellena el formulario y obtén una predicción.
- **API (Flask):** <http://localhost:5000> — `GET /health`, `GET /modelo`, `POST /predecir`.
- Ver las predicciones que quedan registradas en la base de datos:

  ```bash
  docker compose exec db psql -U analyst -d analytics -c "SELECT * FROM predicciones LIMIT 5;"
  ```

- Para pararlo y limpiarlo:

  ```bash
  docker compose down        # conserva los datos (volumen)
  docker compose down -v     # además borra los datos
  ```

El modelo **ya viene entrenado**: no tienes que entrenar nada.

### `m3_ejercicio_etl/` — ejercicio ETL (práctica de hoy)

Montas un pequeño **pipeline ETL** con Docker Compose: una base de datos PostgreSQL y un contenedor
*loader* que lee `titanic.csv` e inserta sus 891 filas.

**Ejercicio:** es el **EJ3** de `practica/ENUNCIADOS.md` (hoy por la tarde, evaluado). Las instrucciones
paso a paso están en `m3_ejercicio_etl/ENUNCIADO.md`.

> ⚠️ Esta carpeta tiene una subcarpeta `solucion/` con la solución del profesor. **No la abras hasta
> haber terminado el ejercicio.**

### `m4_multistage/` — build multi-stage en Python (ejemplo de referencia)

Un `Dockerfile` en dos etapas (*multi-stage*) que produce una imagen final mucho más pequeña que la
imagen de build intermedia.

Para explorarlo (opcional):

```bash
cd m4_multistage
docker build -t charts-titanic:1.0 .
docker run --name charts charts-titanic:1.0     # genera unos gráficos (PNG) dentro del contenedor
docker cp charts:/app/output ./output           # copia los gráficos a tu equipo
docker rm charts
```

### `practica/` — la práctica de hoy

**`ENUNCIADOS.md`** es el documento único con los ejercicios de esta tarde (EJ1–EJ4). Empieza por ahí.

---

## Comandos esenciales

| Comando | Para qué |
|---|---|
| `docker ps` | Lista los contenedores en ejecución |
| `docker ps -a` | Lista todos los contenedores (también los detenidos) |
| `docker logs <nombre>` | Muestra la salida de un contenedor |
| `docker exec -it <nombre> bash` | Abre una terminal dentro de un contenedor |
| `docker stop <nombre>` / `docker rm <nombre>` | Detiene / borra un contenedor |
| `docker build -t <nombre>:<tag> .` | Construye una imagen desde un Dockerfile |
| `docker run ...` | Crea y arranca un contenedor desde una imagen |
| `docker compose up -d --build` | Levanta un stack de Compose (construyendo si hace falta) |
| `docker compose down` | Para y borra un stack de Compose |

---

## Limpia al terminar

Cuando acabes un ejercicio, deja todo parado para no ocupar puertos ni recursos:

```bash
docker stop <nombre> && docker rm <nombre>     # contenedores sueltos
docker compose down                             # stacks de Compose (añade -v para borrar también los datos)
```

Comprueba con `docker ps` que ya no queda nada corriendo.