import pandas as pd
import matplotlib.pyplot as plt
import os

# Usar el backend 'Agg' para evitar errores en entornos sin servidor gráfico (como Docker)
import matplotlib
matplotlib.use("Agg")

def run_analysis():
    # Definición de rutas relativas
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_file = os.path.join(base_dir, "datos", "titanic.csv")
    output_dir = os.path.join(base_dir, "output")
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    print(f"Leyendo datos desde: {data_file}")

    try:
        df = pd.read_csv(data_file)

        # 1. Gráfico de barras: tasa de supervivencia por sexo
        plt.figure(figsize=(8, 6))
        survival_by_sex = df.groupby('sex')['survived'].mean()
        survival_by_sex.plot(kind='bar', color=['pink', 'blue'])
        plt.title('Tasa de Supervivencia por Sexo')
        plt.ylabel('Tasa de Supervivencia')
        plt.xlabel('Sexo')
        plt.xticks(rotation=0)
        plt.savefig(os.path.join(output_dir, 'supervivencia_sexo.png'))
        plt.close()
        print("Gráfico 'supervivencia_sexo.png' guardado.")

        # 2. Histograma: distribución de Fare por superviviente
        plt.figure(figsize=(8, 6))
        df.groupby('survived')['fare'].hist(bins=20, alpha=0.5, color='green')
        plt.title('Distribución de Fare por Superviviente')
        plt.xlabel('Fare')
        plt.ylabel('Frecuencia')
        plt.savefig(os.path.join(output_dir, 'tasas_fare.png'))
        plt.close()
        print("Gráfico 'tasas_fare.png' guardado.")

        # Resumen numérico
        print("\nResumen de tasas de supervivencia por sexo:")
        print(survival_by_sex)
        print("\nAnálisis de gráficos completado.")

    except FileNotFoundError:
        print(f"Error: No se encontró el archivo en {data_file}")
    except Exception as e:
        print(f"Error durante el análisis gráfico: {e}")

if __name__ == "__main__":
    run_analysis()
