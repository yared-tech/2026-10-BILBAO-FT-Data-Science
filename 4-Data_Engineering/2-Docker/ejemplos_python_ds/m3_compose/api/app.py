import os
import json
import logging
import pandas as pd
import joblib
from flask import Flask, request, jsonify
from datetime import datetime

# Configuración de logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuración por variables de entorno
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_NAME = os.environ.get("DB_NAME", "postgres")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")

# Cargar modelo y metadata al arrancar
MODEL_PATH = 'modelo_pipeline.joblib'
METADATA_PATH = 'metadata.json'

model = None
metadata = None

try:
    if os.path.exists(MODEL_PATH) and os.path.exists(METADATA_PATH):
        model = joblib.load(MODEL_PATH)
        with open(METADATA_PATH, 'r') as f:
            metadata = json.load(f)
        logger.info("Modelo y metadata cargados correctamente.")
    else:
        logger.error("No se pudo cargar el modelo o la metadata. Asegúrate de ejecutar entrenar.py primero.")
except Exception as e:
    logger.error(f"Error cargando el modelo: {e}")

# Helper para conexión a la BD (lazy loading)
def get_db_connection():
    conn = None
    try:
        # El import va dentro del try: si psycopg2 no está instalado (p. ej. al
        # probar la API fuera de Docker, con el venv), la función devuelve
        # (None, None) y las rutas responden con un JSON de error en vez de un 500.
        import psycopg2
        from psycopg2.extras import RealDictCursor
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            connect_timeout=2
        )
        return conn, RealDictCursor
    except Exception as e:
        logger.warning(f"No se pudo conectar a la base de datos: {e}")
        return None, None

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"}), 200

@app.route('/modelo', methods=['GET'])
def get_model():
    if metadata:
        return jsonify(metadata), 200
    return jsonify({"error": "Metadata no disponible"}), 500

@app.route('/predecir', methods=['POST'])
def predict():
    if model is None:
        return jsonify({"error": "Modelo no cargado en el servidor"}), 500

    data = request.get_json()
    if not data:
        return jsonify({"error": "No se proporcionaron datos"}), 400

    # Datos de entrada esperados: pclass, sex, age, fare, embarked
    try:
        # Crear DataFrame para el modelo.
        # NOTA DIDÁCTICA: el Pipeline fue entrenado con 5 features. Si el cliente
        # omite alguna (p. ej. 'embarked'), ColumnTransformer lanza
        # "columns are missing". La API se defiende completando las columnas
        # faltantes: la categórica con un valor seguro y las numéricas como NaN
        # (el SimpleImputer del Pipeline se encarga de los NaN).
        df_input = pd.DataFrame([data])
        if metadata:
            for col in metadata["features"]:
                if col not in df_input.columns:
                    df_input[col] = "S" if col == "embarked" else float("nan")
        
        # Realizar predicción
        prob = model.predict_proba(df_input)[0][1]
        prediction = int(model.predict(df_input)[0])
        
        resultado = {
            "probabilidad_supervivencia": round(float(prob), 4),
            "prediccion": prediction,
            "registrado": False
        }

        # Intento de registro en BD
        conn, cursor_factory = get_db_connection()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO predicciones (pclass, sex, age, fare, probabilidad, predicado)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (
                        data.get('pclass'),
                        data.get('sex'),
                        data.get('age'),
                        data.get('fare'),
                        round(float(prob), 4),
                        prediction
                    ))
                conn.commit()
                resultado["registrado"] = True
            except Exception as e:
                logger.error(f"Error al registrar en la BD: {e}")
                conn.rollback()
            finally:
                conn.close()
        
        return jsonify(resultado), 200

    except Exception as e:
        logger.error(f"Error en la predicción: {e}")
        return jsonify({"error": str(e)}), 400

@app.route('/predicciones', methods=['GET'])
def get_predicciones():
    limit = request.args.get('limit', default=10, type=int)
    
    conn, cursor_factory = get_db_connection()
    if not conn:
        return jsonify({"error": "Base de datos no disponible"}), 503
    
    try:
        # Ojo: el cursor_factory debe pasarse EXPLÍCITAMENTE a conn.cursor().
        # conn.cursor() sin argumentos devuelve el cursor por defecto (filas como
        # tuplas) y el acceso row['columna'] fallaría con TypeError.
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            cur.execute("SELECT id, fecha, pclass, sex, age, fare, probabilidad, predicado FROM predicciones ORDER BY fecha DESC LIMIT %s", (limit,))
            rows = cur.fetchall()
            
            results = []
            for row in rows:
                results.append({
                    "id": row['id'],
                    "fecha": row['fecha'].isoformat() if row['fecha'] else None,
                    "pclass": row['pclass'],
                    "sex": row['sex'],
                    "age": float(row['age']) if row['age'] is not None else None,
                    "fare": float(row['fare']) if row['fare'] is not None else None,
                    "probabilidad": float(row['probabilidad']),
                    "predicado": int(row['predicado'])
                })
            return jsonify(results), 200
    except Exception as e:
        logger.error(f"Error al consultar predicciones: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

if __name__ == "__main__":
    # NOTA DIDÁCTICA: Se usa `python app.py` y host 0.0.0.0 para que los puertos mapeados 
    # del contenedor Docker sean accesibles desde el host. `flask run` por defecto 
    # se vincula a 127.0.0.1, lo cual es un error común en Docker.
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
