# Imagen base de Python ligera
FROM python:3.12-slim

# Directorio de trabajo
WORKDIR /app

# Copiar dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el script y el dataset directamente al WORKDIR
COPY cargar.py .
COPY titanic.csv .

# Comando para arrancar el script
CMD ["python", "cargar.py"]
