# Usamos una imagen base ligera de Python
FROM python:3.12-slim

# Establecemos el directorio de trabajo dentro del contenedor
WORKDIR /app

# Copiamos primero el archivo de requerimientos para aprovechar la caché de Docker
# Si el archivo de requerimientos no cambia, Docker saltará la reinstalación de librerías en el siguiente build
COPY requirements.txt .

# Instalamos las dependencias necesarias
RUN pip install --no-cache-dir -r requirements.txt

# Copiamos el resto del código fuente y los datos
COPY analisis_titanic.py .
COPY datos/ ./datos/

# Ejecutamos el script de análisis
CMD ["python", "analisis_titanic.py"]
