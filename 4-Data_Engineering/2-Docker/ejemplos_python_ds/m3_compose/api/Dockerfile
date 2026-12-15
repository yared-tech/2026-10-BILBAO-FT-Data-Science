# Usamos una imagen ligera de Python 3.12
FROM python:3.12-slim

# Definir el directorio de trabajo en el contenedor
WORKDIR /app

# Copiar el archivo de requerimientos primero para aprovechar la caché de Docker
COPY requirements.txt .

# Instalar dependencias
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto de la aplicación (app.py, modelo, metadata)
COPY app.py modelo_pipeline.joblib metadata.json ./

# Exponer el puerto donde corre Flask
EXPOSE 5000

# Comando para ejecutar la aplicación
# NOTA DIDÁCTICA: Usamos `python app.py` directamente.
CMD ["python", "app.py"]
