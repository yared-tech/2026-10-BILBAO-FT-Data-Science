# Taller Despliegue Flask API — PARTE II: API remota con PythonAnywhere (v2)

## 1. Recordatorio del caso y material

En la Parte I (clase del lunes 14/12) desplegamos **en local** una API que sirve un modelo de regresión (Lasso) que predice **ventas** a partir de la inversión en **TV, radio y periódico** de una empresa de mobiliario. Ahora vamos a subirla a un servidor real: **PythonAnywhere**, en su plan gratuito.

La app ya está hecha; el objetivo del taller es **desplegarla**, probarla desde Internet y aprender a actualizarla desde GitHub.

### Ficheros que usaremos (carpeta `Taller_Despliegue/`)

| Fichero                                | Para qué                                                                                                        |
| -------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `api_marketing.py`                   | La app Flask (endpoint `/`, `/v1/predict`, `/v1/retrain`)                                                  |
| `ad_model.pkl`                       | Modelo ya entrenado, pickleado con **sklearn 1.6.0** (encaja con Python 3.13 de PythonAnywhere)            |
| `data/Advertising_new.csv`           | 275 registros que usa `/v1/retrain` para reentrenar en el servidor                                             |
| `data/Advertising.csv`               | (Opcional) 200 registros con índice, para regenerar el modelo con `model.py`                                  |
| `model.py`                           | (Opcional) script de entrenamiento del modelo                                                                    |
| `hegoig2_pythonanywhere_com_wsgi.py` | Referencia: WSGI real desplegado en una edición anterior (misma estructura que configuraremos en la sección 6) |

### Endpoints de `api_marketing.py`

| Endpoint                                    | Método | Qué hace                                                                                                                                                   |
| ------------------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                                       | GET     | HTML de bienvenida                                                                                                                                          |
| `/v1/predict?tv=…&radio=…&newspaper=…` | GET     | Carga `ad_model.pkl` y devuelve `{"predictions": …}`. Los argumentos viajan en la **query string** (por eso el código usa `request.args.get`) |
| `/v1/retrain`                             | GET     | Si existe `data/Advertising_new.csv`, reentrena el Lasso con esos datos, **sobrescribe `ad_model.pkl` en el servidor** y devuelve RMSE/MAPE       |

---

## 2. PythonAnywhere: registro y límites del plan gratuito

1. Regístrate en [https://www.pythonanywhere.com/](https://www.pythonanywhere.com/) con un email. **No pide tarjeta de crédito**: el plan *Beginner* (gratuito, $0) es suficiente para este taller.
2. Las cuentas nuevas se crean sobre la imagen del sistema **`innit`** (Ubuntu 22.04), con Python **3.11.11, 3.12.8 y 3.13.1** disponibles.

### Límites del plan gratuito

| Recurso                     | Límite                                   | Implicaciones para el taller                                                                                                                                                                                                                          |
| --------------------------- | ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Disco**             | **512 MB** ("private file storage") | Todo lo que vive en `/home/<username>` cuenta: ficheros subidos, venvs **y caché de pip**. Por eso la vía recomendada es el *system environment* (sección 5)                                                                             |
| **CPU**               | 100 CPU-segundos/día                     | **Solo cuentan las consolas** in-browser, scheduled tasks y always-on tasks. **Las web apps NO consumen CPU allowance** → la API desplegada no "gasta" CPU. Si agotas las 100 s, tus procesos siguen pero en *tarpit* (prioridad baja) |
| **Web apps**          | 1 web app, 1 worker                       | Si ya tenías una web app creada, elimínala o reutilízala antes de crear la nueva                                                                                                                                                                   |
| **Consolas**          | 2 a la vez                                | Suficiente                                                                                                                                                                                                                                            |
| **SSH**               | No incluido                               | Todo se hace con las consolas in-browser y la pestaña *Files*                                                                                                                                                                                      |
| **Internet saliente** | Solo *allowlist*                        | Están permitidos **PyPI** (`pypi.org`, `files.pythonhosted.org`, …) y **GitHub** (`.github.com`, `.githubusercontent.com`, …) → `pip install` y `git clone` funcionan. Otros dominios quedan bloqueados                   |

### Qué viene preinstalado en `innit` (system environment)

Los paquetes del *system environment* **no consumen disco** (cita textual de la documentación de PythonAnywhere: los paquetes del system environment "don't use up any of your disk space"). Para Python 3.13, lo relevante para este taller:

| Paquete                | Versión en innit (py3.13)                                        |
| ---------------------- | ----------------------------------------------------------------- |
| Flask                  | 3.0.3                                                             |
| Werkzeug               | 3.0.4                                                             |
| Jinja2                 | 3.1.4                                                             |
| pandas                 | 2.2.2                                                             |
| numpy                  | 2.1.0                                                             |
| scipy                  | 1.14.1                                                            |
| **scikit-learn** | **1.6.0** ← encaja exactamente con `ad_model.solved.pkl` |
| joblib                 | 1.4.2                                                             |
| requests               | 2.32.3                                                            |

> En Python 3.11/3.12 el scikit-learn preinstalado es 1.5.2. Si tu cuenta solo ofrece 3.11/3.12, no importa: la sección 4 incluye una alternativa que genera el modelo en el propio servidor.

---

## 3. Paso 0 — Corrige el código ANTES de subirlo

`api_marketing.py` termina con esta línea:

```python
app.run()
```

Eso está bien para probar **en local**, pero en el servidor el fichero se **importa** desde el WSGI: si `app.run()` se ejecuta al importar, el servidor de desarrollo de Flask intenta arrancar dentro del worker y el despliegue falla (típicamente error 504). Sustituye esa última línea por la guarda:

```python
if __name__ == '__main__':
    app.run()
```

Conviene hacerlo **antes** de subir, no después.

Puedes editarlo en local (y luego subirlo) o directamente en el servidor con `nano` una vez subido.

> Nota: `app.config["DEBUG"] = True` se puede dejar; en el servidor facilita ver tracebacks en la pestaña *Web*. `api_marketing.py` hace `os.chdir(os.path.dirname(__file__))` al arrancar, así que las rutas relativas (`ad_model.pkl`, `data/…`) se resuelven siempre contra la carpeta de la app, independientemente de desde dónde se importe.

---

## 4. Paso 1 — Subir los archivos

### 4.1 Estructura recomendada

En la pestaña **Files** de PythonAnywhere, crea una carpeta para el proyecto y sube los ficheros (drag & drop funciona bien):

```
/home/<username>/TallerDespliegue/
├── api_marketing.py
├── ad_model.pkl
└── data/
    └── Advertising_new.csv
```

### 4.2 Qué pickle subir (importante)

Sube **`ad_model.old.pkl`** y renómbralo en la consola de PythonAnywhere:

```bash
mv ad_model.old.pkl ad_model.pkl
```

**Por qué:** `ad_model.old.pkl` está pickleado con **sklearn 1.6.0**, que es la versión exacta que trae Python 3.13 en `innit` → carga sin avisos. El `ad_model.pkl` del aula está pickleado con sklearn 1.9.1 (más nuevo): al cargarlo en un servidor con 1.6.0 aparecería `InconsistentVersionWarning` (riesgo bajo con un Lasso, pero mejor evitarlo).

### 4.3 Alternativa: generar el modelo en el servidor (recomendada si usas Python 3.11/3.12)

Sube también `model.py` y `data/Advertising.csv`, y ejecuta en la consola:

```bash
python model.py
```

Esto entrena el Lasso en el propio servidor (imprime métricas de cross-validation y test) y genera `ad_model.pkl` con el pickle **nativo** del servidor → encaje perfecto de versiones sea cual sea. Cuesta < 1 segundo de CPU (y las consolas tienen 100 CPU-s/día de sobra para esto).

> `data/Advertising.csv` solo hace falta para esta alternativa; para la vía 4.2 basta con `Advertising_new.csv` (que necesita `/v1/retrain`).

---

## 5. Paso 2 — Crear la web app (system environment, SIN venv)

1. Pestaña **Web** → **Add a new web app**.
2. Elige **Manual configuration** → **Next**.
3. En la versión de Python, elige **3.13** (la más nueva disponible en `innit`).
4. **Deja el campo "virtualenv" VACÍO.** Al no indicar entorno virtual, la web app usará el *system environment* con todos los paquetes preinstalados (Flask, pandas, scikit-learn…) **sin gastar disco**.

> El dashboard también ofrece un asistente "Flask" que usa el system environment; usamos *Manual configuration* porque da control total sobre el fichero WSGI (sección 6), que es exactamente el patrón del WSGI de referencia de la edición anterior (`hegoig2_pythonanywhere_com_wsgi.py`).
>
> Recuerda: el plan gratuito permite **1 sola web app**. Si tenías otra creada, elimínala primero (o reutilízla).

---

## 6. Paso 3 — Configurar el WSGI

El **WSGI** es el fichero de configuración que permite servir una app Python por HTTP. En la pestaña **Web**, haz clic en el enlace del *WSGI configuration file* (algo como `/var/www/<username>_pythonanywhere_com_wsgi.py`) y edítalo (botón de edición en línea o `nano` en una consola).

Deja el fichero con esta parte activa (el resto de plantillas comentadas del fichero original se pueden borrar o dejar):

```python
import sys

# "/home/<username>" es tu directorio home en PythonAnywhere;
# "TallerDespliegue" la carpeta donde subiste el código.
# ¡La ruta debe terminar en "/"!
path = '/home/<username>/TallerDespliegue'
if path not in sys.path:
    sys.path.append(path)

# "api_marketing" = fichero sin extensión; "app" = objeto Flask del código
# (app = Flask(__name__))
from api_marketing import app as application
```

Sustituye `<username>` por tu usuario de PythonAnywhere. **Guarda** el fichero.

> Referencia: `hegoig2_pythonanywhere_com_wsgi.py` (en la carpeta del taller) es el WSGI real de una edición anterior: misma estructura, con su ruta `/home/hegoig2/TallerDespliegue2503/`. Úsalo como modelo, cambiando usuario y carpeta.

---

## 7. Paso 4 — Reload y pruebas

1. Pestaña **Web** → botón verde **Reload** `http://<username>.pythonanywhere.com/`.
2. Prueba en el navegador (o con `curl` desde una consola):

| URL                                                                                    | Resultado esperado                                            |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `http://<username>.pythonanywhere.com/`                                              | HTML "My API" con la bienvenida                               |
| `http://<username>.pythonanywhere.com/v1/predict?tv=230.1&radio=37.8&newspaper=69.2` | `{"predictions": ~19702.06}` (con `ad_model.old.pkl`)     |
| `http://<username>.pythonanywhere.com/v1/predict`                                    | `"Args empty, the data are not enough to predict"`          |
| `http://<username>.pythonanywhere.com/v1/retrain`                                    | `Model retrained. New evaluation metric RMSE: …, MAPE: …` |

3. Observa que tras `/v1/retrain` las predicciones **cambian ligeramente**: el endpoint reentrenó con `data/Advertising_new.csv` (275 registros) y sobrescribió `ad_model.pkl` **en el servidor** (con el pickle nativo del servidor). Vuelve a llamar a `/v1/predict` y comprueba el cambio.

Si algo falla: pestaña **Web** → *Error log* / *Server log*, y la tabla de la sección 9.

---

## 8. Opcional — Entornos virtuales sin exceder la cuota

### Por qué la vía del PDF original ya no funciona

El PDF original hacía `mkvirtualenv` + `pip install flask` (y en la práctica, instalar el stack completo). Medido sobre un entorno real: el stack pandas + scikit-learn + scipy + numpy + Flask ocupa **≈ 330 MB instalados**, y hay que sumarle la **caché de pip** (wheels descargados, ≈ 100 MB) y temporales de build → **pico de 450–500 MB frente a una cuota de 512 MB**. Sin margen: es justo el problema de "instalo las librerías y ya no queda espacio".

Además, en la imagen `innit` hay un **bug documentado oficialmente**: `/usr/bin` contiene symlinks a `/usr/local/bin`, y un venv creado usando el symlink `/usr/bin/python3.x` queda **roto** (no permite instalar nada). El comando del PDF original (`mkvirtualenv --python=/usr/bin/python3.8 …`) cae exactamente en ese patrón.

### La vía segura: venv heredando los paquetes del sistema

Si quieres practicar con entornos virtuales **sin gastar disco**, créalo con `--system-site-packages` (hereda Flask/pandas/sklearn del system environment → no hay que instalar nada) y usando el intérprete de `/usr/local/bin`:

```bash
mkvirtualenv --system-site-packages -p /usr/local/bin/python3.13 mi-venv
workon mi-venv        # activar (alternativas: source ~/.virtualenvs/mi-venv/bin/activate, deactivate)
```

Y en la configuración de la web app (pestaña Web → configurar), indica la ruta del venv: `/home/<username>/.virtualenvs/mi-venv`. La web app seguirá usando los paquetes del sistema a través del venv, con huella de disco ≈ 0.

### Higiene de disco

```bash
du -sh ~                      # cuánto ocupas en total
du -sh ~/.virtualenvs ~/.cache   # venvs y caché
pip cache purge               # limpia la caché de pip (recupera ~100 MB)
```

---

## 9. Errores comunes (troubleshooting)

| Síntoma                                                            | Causa probable                                                                                                                | Solución                                                                                                        |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Error 502/504 o "Internal Server Error" al Reload                   | `app.run()` sin la guarda (se ejecuta al importar), o excepción en la importación                                         | Sección 3 (guarda). Mira el *Error log* en la pestaña Web                                                    |
| `ModuleNotFoundError: No module named 'api_marketing'`            | Ruta del WSGI mal escrita (falta el `/` final, nombre de carpeta o usuario)                                                 | Sección 6: `path = '/home/<username>/TallerDespliegue'` con `/` final                                       |
| `ModuleNotFoundError: No module named 'flask'` (o pandas/sklearn) | Se configuró un virtualenv **sin** `--system-site-packages` y sin instalar nada, o un venv roto del bug `/usr/bin` | Deja el campo virtualenv **vacío** (system environment) o usa la vía de la sección 8                    |
| `InconsistentVersionWarning` al predecir                          | El `.pkl` fue pickleado con otra versión de scikit-learn                                                                   | Usa `ad_model.solved.pkl` con Python 3.13, o regenera el modelo en el servidor con `model.py` (sección 4.3) |
| "Disk quota exceeded" / no cabe nada más                           | Venvs o caché de pip acumulados                                                                                              | `pip cache purge`, borra venvs que no uses (`rmvirtualenv <nombre>`), revisa con `du -sh ~`                |
| Las predicciones no cambian tras `/v1/retrain`                    | El retrain devolvió "NOT FOUND"                                                                                              | Comprueba que `data/Advertising_new.csv` está subida (en `data/`, con ese nombre exacto)                    |
| Las capturas del PDF original no coinciden con mi dashboard         | El PDF es de mayo 2025 (Python 3.8, dashboard anterior)                                                                       | Usa Python **3.13** y sigue este documento                                                                 |
| No puedo instalar/acceder a un dominio que no sea PyPI/GitHub       | Plan gratuito: internet saliente solo hacia la *allowlist*                                                                  | Es esperado; para el taller solo necesitamos PyPI y GitHub                                                       |

---

## 10. GitHub: desplegar y actualizar desde un repositorio (trabajo en grupo)

PythonAnywhere trae **git** instalado y GitHub está en la *allowlist*, así que podemos sincronizar el proyecto con un repositorio. Esto es lo que usaremos para el **trabajo en grupo durante el puente** y la **presentación del lunes 11/1**.

1. **Cread un repositorio** en GitHub (uno por grupo) con el código final: `api_marketing.py` (con la guarda de la sección 3), `data/Advertising_new.csv` y, si queréis, `model.py` + `data/Advertising.csv`. No subáis los `.pkl` grandes ni `__pycache__` (añadid un `.gitignore` sencillo).
2. En la consola de PythonAnywhere, **clonad** el repo en la carpeta del proyecto:

   ```bash
   git clone https://github.com/<usuario-o-org>/<repo>.git TallerDespliegue
   ```
3. Configurad la web app y el WSGI apuntando a esa carpeta (secciones 5 y 6; la ruta del WSGI será `/home/<username>/TallerDespliegue/`).
4. Para **actualizar** la app tras un `git push` desde cualquier miembro del grupo:

   ```bash
   git pull        # en la consola de PythonAnywhere, dentro de la carpeta del repo
   ```

   y luego botón **Reload** en la pestaña *Web*.
5. Cada miembro del grupo puede desplegar **su propia copia** desde el mismo repo en su propia cuenta (recuerda: 1 web app por cuenta).

> Nota: `/v1/retrain` sobrescribe `ad_model.pkl` en el servidor; ese fichero es un *artefacto* del despliegue, no hace falta versionarlo (cada servidor genera o recibe el suyo).

---

## 11. Checklist pre-presentación (lunes 11/1)

- [ ] La app responde en `http://<username>.pythonanywhere.com/` (cada miembro del grupo, desde su cuenta)
- [ ] `/v1/predict?tv=230.1&radio=37.8&newspaper=69.2` devuelve una predicción
- [ ] `/v1/retrain` se ejecutó al menos una vez y las métricas RMSE/MAPE cambiaron respecto a las de partida
- [ ] El repo del grupo en GitHub contiene el código final (con la guarda `if __name__ == '__main__':`)
- [ ] `git pull` + **Reload** actualiza la app desplegada (probado al menos una vez)
- [ ] Cada miembro sabe explicar: los 3 endpoints, qué hace el WSGI (`path` + `from api_marketing import app as application`), qué es un pickle y por qué la versión de scikit-learn importa, y qué hace `/v1/retrain`
- [ ] Disco bajo control: sin venvs innecesarios, caché de pip purgada (`du -sh ~` por debajo de los 512 MB)

---

*Documento generado el 15/12/2026 como versión alternativa actualizada del PDF original (mayo 2025). Límites del plan gratuito verificados en la documentación oficial de PythonAnywhere (pricing, Virtualenvs explained, blog "innit", 27/03/2025).*
