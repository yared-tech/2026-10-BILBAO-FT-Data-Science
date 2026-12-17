# Opcional / tarea — Jupyter en contenedor (ponlo en práctica tú mismo)

> La demo de esta parte la hizo el profesor en la mañana (Bloque 2: Jupyter en contenedor).
> Aquí lo levantas **tú** para afianzarlo. **No forma parte de la práctica evaluada** (ésta está
> en `../practica/ENUNCIADOS.md`, ejercicios EJ1–EJ3).

**Requisitos:** Docker arrancado. La imagen `jupyter/base-notebook` (~1,5 GB) ya está descargada en
el equipo del aula; en tu máquina la primera ejecución la descargará (necesita internet).

## Pasos

1. Desde esta carpeta (`m1_jupyter/`), arranca tu propio contenedor:

   ```bash
   docker run --name jupyter-alumno -p 8888:8888 \
     -v "$(pwd)/notebooks:/home/jovyan/work" \
     -d jupyter/base-notebook
   ```

   - `-v` monta tu carpeta `notebooks/` dentro del contenedor en `/home/jovyan/work`
     (**bind mount**: los ficheros son los del host, no una copia).
   - Si el puerto 8888 está ocupado (p. ej. la demo del profesor sigue corriendo), usa
     `-p 8889:8888` y abre el puerto 8889.

2. Comprueba que está corriendo y mira el mapeo de puertos:

   ```bash
   docker ps
   ```

3. Localiza el **token de acceso** en los logs:

   ```bash
   docker logs jupyter-alumno
   ```

   Busca una línea tipo `http://127.0.0.1:8888/?token=abc123...`.

4. Abre esa URL en tu navegador y navega a `work/` → abre
   `analisis_bienvenida.ipynb` → ejecuta todas las celdas (Run → Run All Cells).

   El notebook analiza la supervivencia del Titanic **solo con la librería estándar de Python**
   (`csv` + `collections`): no necesitas instalar nada dentro del contenedor. Los datos
   (`datos/titanic.csv`) están disponibles porque montaste `notebooks/` con el bind mount.

5. Limpieza al terminar:

   ```bash
   docker stop jupyter-alumno
   docker rm jupyter-alumno
   ```

## Preguntas de reflexión

- ¿Por qué el token aparece en los **logs** y no en la pantalla al arrancar?
- ¿Qué pasaría si quitas `-p 8888:8888`? ¿Y si quitas el `-v`?
- Borra el contenedor: ¿qué ocurre con el notebook? (Pista: el bind mount.) ¿Y si en su lugar
  hubieras usado un volumen nombrado?
- ¿Qué relación tiene este contenedor con los ejercicios EJ1–EJ2 de `practica/ENUNCIADOS.md`?
  (Mismo patrón: imagen + puerto + datos.)