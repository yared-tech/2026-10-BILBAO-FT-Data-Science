# Etapa 1 — builder: imagen completa (con herramientas de build disponibles)
FROM python:3.12 AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Etapa 2 — final: solo el runtime + las librerías instaladas
# Esto reduce significativamente el tamaño de la imagen final
FROM python:3.12-slim
WORKDIR /app

# Copiamos las librerías instaladas en el paso anterior desde el builder
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

# Copiamos el código y los datos
COPY analisis_charts.py .
COPY datos/ ./datos/

# Comando para ejecutar el análisis
CMD ["python", "analisis_charts.py"]
