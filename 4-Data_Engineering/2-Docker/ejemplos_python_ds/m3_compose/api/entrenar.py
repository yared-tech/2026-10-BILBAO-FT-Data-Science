import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score
import joblib
import json
import os
from datetime import datetime

def train_model():
    # Ruta al dataset
    data_path = os.path.join(os.path.dirname(__file__), '../../datos/titanic.csv')
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"No se encontró el dataset en {data_path}")

    print(f"Cargando datos desde: {data_path}")
    df = pd.read_csv(data_path)

    # Selección de características y objetivo
    # Features: pclass, sex, age, fare, embarked
    # Target: survived
    features = ['pclass', 'sex', 'age', 'fare', 'embarked']
    target = 'survived'

    X = df[features].copy()
    y = df[target]

    # Preprocesamiento
    num_features = ['age', 'fare']
    cat_features = ['sex', 'embarked']

    # Pipeline para numéricas
    num_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler())
    ])

    # Pipeline para categóricas
    cat_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='most_frequent')),
        ('onehot', OneHotEncoder(handle_unknown='ignore'))
    ])

    # Combinar preprocesamiento
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', num_transformer, num_features),
            ('cat', cat_transformer, cat_features)
        ]
    )

    # Pipeline completo con LogisticRegression
    model_pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('classifier', LogisticRegression(max_iter=1000))
    ])

    # Split de datos
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    # Entrenamiento
    print("Entrenando el modelo...")
    model_pipeline.fit(X_train, y_train)

    # Predicciones y evaluación
    y_pred = model_pipeline.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    print(f"Accuracy en test: {accuracy:.4f}")

    # Guardar modelo
    model_filename = 'modelo_pipeline.joblib'
    joblib.dump(model_pipeline, model_filename)
    print(f"Modelo guardado en: {model_filename}")

    # Guardar metadata
    metadata = {
        "features": features,
        "accuracy": float(accuracy),
        "fecha_entrenamiento": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sklearn_version": pd.__version__, # Simplification for example
        "joblib_version": joblib.__version__
    }
    
    # Realmente deberíamos usar sklearn.__version__
    import sklearn
    metadata["sklearn_version"] = sklearn.__version__

    metadata_filename = 'metadata.json'
    with open(metadata_filename, 'w') as f:
        json.dump(metadata, f, indent=4)
    print(f"Metadata guardada en: {metadata_filename}")

    return accuracy

if __name__ == "__main__":
    try:
        acc = train_model()
        print(f"Proceso completado con éxito. Accuracy: {acc}")
        
        # Test de carga y predict de humo
        print("\n--- Verificación de carga del modelo ---")
        loaded_model = joblib.load('modelo_pipeline.joblib')
        # Crear una fila de ejemplo: pclass=3, sex='male', age=22.0, fare=7.25, embarked='S'
        # Usamos un DataFrame para mantener las columnas
        test_row = pd.DataFrame([[3, 'male', 22.0, 7.25, 'S']], columns=['pclass', 'sex', 'age', 'fare', 'embarked'])
        prediction = loaded_model.predict(test_row)
        prob = loaded_model.predict_proba(test_row)[0][1]
        print(f"Predicción para fila de prueba: {prediction[0]} (Probabilidad de supervivencia: {prob:.4f})")
        
    except Exception as e:
        print(f"Error durante el proceso: {e}")
        raise
