# Opcional / tarea — Construye tu propia imagen con pandas (ponlo en práctica tú mismo)

> La demo de esta parte la hizo el profesor en la mañana (Bloque 3: Dockerfile con análisis pandas).
> Aquí la construyes y ejecutas **tú**, y observas la **caché de capas**. **No forma parte de la
> práctica evaluada** (ésta está en `../practica/ENUNCIADOS.md`, ejercicios EJ1–EJ3).

**Requisitos:** Docker arrancado e internet (el build ejecuta `pip install`). En el equipo del aula
la imagen `analisis-titanic:1.0` ya está construida (14/12), así que el paso 1 será instantáneo
(todas las capas en CACHED); en tu máquina se construirá desde cero.

## Pasos

1. Desde esta carpeta (`m2_dockerfile/`), construye la imagen:

   ```bash
   docker build -t analisis-titanic:1.0 .
   ```

   Observa las capas del output: primero `COPY requirements.txt`, luego `RUN pip install`, y
   **después** `COPY` del script y los datos.

2. Ejecuta el contenedor (es **batch**: imprime un resumen y termina):

   ```bash
   docker run analisis-titanic:1.0
   ```

   Deberías ver la tasa de supervivencia global y por sexo / clase del Titanic.

3. **Caché de capas — parte A:** reconstruye **sin cambiar nada**:

   ```bash
   docker build -t analisis-titanic:1.0 .
   ```

   Todas las capas deberían salir `CACHED`.

4. **Caché de capas — parte B:** modifica `analisis_titanic.py` (por ejemplo, añade una línea
   `print` al final de `run_analysis`) y reconstruye:

   ```bash
   docker build -t analisis-titanic:1.0 .
   docker run analisis-titanic:1.0
   ```

   Fíjate **desde qué capa** se re-ejecuta el build: la de `pip install` debería seguir en CACHED
   (no se reinstalan dependencias) y solo se rehacen las capas posteriores al `COPY` del código.
   Ejecuta de nuevo el contenedor y comprueba tu `print`.

5. **(Opcional)** Extrae el `output/resumen.csv` que genera el script al host:

   ```bash
   docker run -v "$(pwd)/output:/app/output" analisis-titanic:1.0
   ```

6. Limpieza (opcional; la imagen ocupa ~200 MB):

   ```bash
   docker rmi analisis-titanic:1.0
   ```

## Preguntas de reflexión

- ¿Por qué se copia `requirements.txt` **antes** que el resto del código? ¿Qué pasaría si se
  copiara todo en un solo `COPY`?
- ¿Por qué este Dockerfile **no lleva** `EXPOSE`? ¿Tiene sentido mapear puertos con `-p` al
  ejecutarlo?
- El contenedor termina solo con estado `Exited (0)`: ¿es un error? (Compáralo con el loader del
  ejercicio ETL, que se comporta igual.)
- ¿Qué lección de esta parte comparte el `Dockerfile` de la API Flask del ZIP
  (`API_flask_docker-main/`, tarea en casa)? ¿En qué se diferencia su orden de `COPY`/`pip install`?