import streamlit as st
import requests
import pandas as pd
import os

# Configuración de la página de Streamlit
st.set_page_config(page_title="Titanic Survival Predictor", page_icon="🛟")

# Configuración de la URL de la API mediante variable de entorno o default
API_URL = os.environ.get("API_URL", "http://localhost:5000")

st.title("🛟 ¿Sobreviviría?")
st.markdown("### API de predicción Titanic")

# --- BARRA LATERAL (Formulario de entrada) ---
st.sidebar.header("Datos del Pasajero")

with st.sidebar.form("prediction_form"):
    pclass = st.sidebar.selectbox("Clase (Pclass)", [1, 2, 3], index=2)
    sex = st.sidebar.selectbox("Sexo", ["male", "female"], index=1)
    age = st.sidebar.number_input("Edad", min_value=0.0, max_value=100.0, value=25.0, step=0.1)
    fare = st.sidebar.number_input("Tarifa (Fare)", min_value=0.0, max_value=500.0, value=7.25, step=0.01)
    embarked = st.sidebar.selectbox("Puerta de embarque (Embarked)", ["C", "Q", "S"], index=2)
    
    submit_button = st.sidebar.form_submit_button("Predecir")

# --- CUERPO PRINCIPAL ---

if submit_button:
    payload = {
        "pclass": pclass,
        "sex": sex,
        "age": age,
        "fare": fare,
        "embarked": embarked
    }
    
    try:
        response = requests.post(f"{API_URL}/predecir", json=payload, timeout=5)
        
        if response.status_code == 200:
            res_data = response.json()
            prob = res_data['probabilidad_supervivencia']
            pred = res_data['prediccion']
            registrado = res_data['registrado']
            
            st.subheader("Resultado de la predicción")
            
            if pred == 1:
                st.success(f"✅ **¡Sobreviviría!** (Probabilidad: {prob:.2%})")
            else:
                st.error(f"❌ **No sobreviviría** (Probabilidad: {prob:.2%})")
            
            if not registrado:
                st.warning("⚠️ La predicción se realizó, pero no se pudo guardar en la base de datos (DB no disponible).")
            else:
                st.info("💾 Predicción guardada correctamente en la base de datos.")
                
        elif response.status_code == 500:
            st.error(f"Error del servidor: {response.json().get('error', 'Error desconocido')}")
        else:
            st.error(f"Error inesperado: Código {response.status_code}")
            
    except requests.exceptions.ConnectionError:
        st.error(f"❌ No se pudo conectar con la API en {API_URL}. ¿Está el servicio API corriendo?")
    except Exception as e:
        st.error(f"❌ Error inesperado: {e}")

st.divider()

# --- SECCIÓN DE ÚLTIMAS PREDICCIONES ---
st.subheader("📊 Últimas predicciones registradas")

try:
    res_history = requests.get(f"{API_URL}/predicciones?limit=10", timeout=5)
    
    if res_history.status_code == 200:
        data_list = res_history.json()
        
        if data_list:
            df_history = pd.DataFrame(data_list)
            # Renombrar columnas para que se vean mejor
            df_history.columns = ["ID", "Fecha", "Clase", "Sexo", "Edad", "Tarifa", "Probabilidad", "Predicción"]
            st.table(df_history)
        else:
            st.info("No hay predicciones registradas aún.")
    elif res_history.status_code == 503:
        st.warning("⚠️ No se pudieron cargar las predicciones porque la base de datos no está disponible.")
    else:
        st.error("No se pudieron recuperar los datos de la API.")

except requests.exceptions.ConnectionError:
    st.error("No se pudo conectar con la API para obtener el historial.")
except Exception as e:
    st.error(f"Error al cargar el historial: {e}")
