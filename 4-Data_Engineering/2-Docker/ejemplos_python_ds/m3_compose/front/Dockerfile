# Imagen base de Python ligera
FROM python:3.12-slim

# Directorio de trabajo
WORKDIR /app

# Copiar dependencias
COPY requirements.txt .

# Instalar dependencias
RUN pip install --no-cache-dir -r requirements.txt

# Copiar la aplicación
COPY app.py .

# Exponer puerto de Streamlit
EXPOSE 8501

# Comando para arrancar Streamlit
# NOTA DIDÁCTICA: Es CRUCIAL usar `--server.address=0.0.0.0`. 
# Si no se pone, Streamlit se queda escuchando solo en localhost (127.0.0.1) 
# dentro del contenedor, y no será accesible desde fuera del contenedor (el host).
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
