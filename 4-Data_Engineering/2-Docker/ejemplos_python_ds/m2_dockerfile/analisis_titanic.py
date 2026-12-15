import pandas as pd
from pathlib import Path

def run_analysis():
    # Definición de rutas relativas
    base_dir = Path(__file__).parent
    data_file = base_dir / "datos" / "titanic.csv"
    output_dir = base_dir / "output"
    output_file = output_dir / "resumen.csv"

    print(f"Leyendo datos desde: {data_file}")

    try:
        # Carga de datos
        df = pd.read_csv(data_file)

        # 1. Tasa de supervivencia global
        global_survival_rate = df['survived'].mean()
        print(f"\nTasa de supervivencia global: {global_survival_rate:.2%}")

        # 2. Supervivencia por sexo y por pclass
        print("\nSupervivencia por Sexo:")
        print(df.groupby('sex')['survived'].mean())

        print("\nSupervivencia por Pclass:")
        print(df.groupby('pclass')['survived'].mean())

        # 3. Media de age y fare por superviviente
        # Manejo de nulos: tratamos age y fare con la mediana
        print("\nEstadísticos para supervivientes (Age y Fare):")
        stats = df.groupby('survived')[['age', 'fare']].agg(['mean', 'median'])
        print(stats)

        # Crear carpeta de salida si no existe
        output_dir.mkdir(exist_ok=True)

        # Escribir resumen a CSV
        stats.to_csv(output_file)
        print(f"\nResumen guardado en: {output_file}")
        print("\nContenido del resumen:")
        print(stats)

    except FileNotFoundError:
        print(f"Error: No se encontró el archivo en {data_file}")
    except Exception as e:
        print(f"Error durante el análisis: {e}")

if __name__ == "__main__":
    run_analysis()
