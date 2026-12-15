import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import os
import time

def load_data():
    # Configuración de conexión
    DB_HOST = os.environ.get("DB_HOST", "db")
    DB_NAME = os.environ.get("DB_NAME", "etl_db")
    DB_USER = os.environ.get("DB_USER", "analyst")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "secreto")

    # Ruta al dataset (el archivo estará en el mismo directorio que el script en el contenedor)
    csv_file = 'titanic.csv'

    if not os.path.exists(csv_file):
        print(f"Error: No se encuentra el archivo {csv_file}")
        return

    print(f"Leyendo {csv_file}...")
    df = pd.read_csv(csv_file)
    
    # Preparar los datos para la inserción
    # Queremos: passenger_id, survived, pclass, sex, age, fare, embarked
    # El CSV de Titanic tiene: survived, pclass, sex, age, sibsp, parch, fare, embarked, class, who, adult_male, deck, embark_town, alive, alone
    # El enunciado pide: passenger_id, survived, pclass, sex, age, fare, embarked
    
    # Como el CSV no tiene passenger_id, crearemos uno basado en el índice
    df['passenger_id'] = df.index + 1
    
    # Seleccionamos y ordenamos columnas según la tabla SQL
    df_to_load = df[['passenger_id', 'survived', 'pclass', 'sex', 'age', 'fare', 'embarked']]
    
    # Convertir a lista de tuplas para execute_values
    data_tuples = [tuple(x) for x in df_to_load.to_numpy()]

    print(f"Conectando a la base de datos {DB_NAME} en {DB_HOST}...")
    
    # Reintentos de conexión
    conn = None
    for i in range(10):
        try:
            conn = psycopg2.connect(
                host=DB_HOST,
                database=DB_NAME,
                user=DB_USER,
                password=DB_PASSWORD
            )
            break
        except Exception as e:
            print(f"Intento {i+1}: No se pudo conectar. Reintentando en 2s...")
            time.sleep(2)
    
    if not conn:
        print("No se pudo establecer la conexión tras varios intentos.")
        return

    try:
        with conn.cursor() as cur:
            print("Limpiando tabla (TRUNCATE)...")
            cur.execute("TRUNCATE TABLE pasageros;")
            
            print(f"Insertando {len(data_tuples)} filas...")
            insert_query = """
                INSERT INTO pasageros (passenger_id, survived, pclass, sex, age, fare, embarked)
                VALUES %s
            """
            execute_values(cur, insert_query, data_tuples)
            
        conn.commit()
        print("¡Carga completada con éxito!")
        print(f"Total filas insertadas: {len(data_tuples)}")
        
    except Exception as e:
        print(f"Error durante la carga: {e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    load_data()
