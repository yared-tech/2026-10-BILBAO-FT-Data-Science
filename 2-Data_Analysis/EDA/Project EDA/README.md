# Radiografía Genómica Vikinga — Presentación EDA

Controlador web que centraliza el resumen ejecutivo, el mapa interactivo, las gráficas del análisis exploratorio de datos (EDA) y la galería de yacimientos a partir del estudio de genómica vikinga (*Margaryan et al., Nature 2020*, n = 442)[cite: 1, 7, 9].

## Estructura del proyecto

* **`controlador_de_presentacion.html`**: visor principal con barra lateral de bloques (0 a 6), botón de colapso del menú, modo pantalla completa y navegación por teclado[cite: 1].
* **Vistas incrustadas (cargadas en `<iframe>` desde el controlador)**[cite: 1]:
  * `Resumen_Hipotesis_EDA.html` (Bloque 0 — Resumen Ejecutivo)[cite: 1, 9]
  * `Mapa_Interactivo_Genoma_Vikingo_442-v2.html` (Bloque 1 — Mapa Interactivo, 442 restos)[cite: 1, 7]
  * `Grafica_1_Centrada_Definitiva.html` (Bloque 2 — Hipótesis Principal)[cite: 1, 3]
  * `Grafica_2_Centrada_Definitiva.html` (Bloque 3 — Ruta Oeste vs. Este)[cite: 1, 4]
  * `Grafica_3_Centrada_Definitiva.html` (Bloque 4 — Crisol del Sur)[cite: 1, 5]
  * `Grafica_4_Centrada_Definitiva.html` (Bloque 5 — Género y Linajes)[cite: 1, 6]
* **`Galeria_Yacimientos_Vikingos.html` y vista integrada del Bloque 6**: carrusel de 5 bloques temáticos con visor a pantalla completa y persistencia de estado en `localStorage` (`viking_eda_gallery_state_v2`)[cite: 1, 2].
* **`preparacion_datos_eda_vikingos.py`**: script en Python que procesa las hojas `TableS1_New samples`, `TableS6_Ancestry estimates` y `TableS5_mtDNA & Y haplogroups` desde `./Project Y/src/data/Supplementary_Tables.xlsx` (con respaldo a `Supplementary_Tables - v2.xlsx`)[cite: 8].

## Cómo arrancar el EDA desde el controlador

1. **Asegúrate de que todos los archivos HTML estén en el mismo directorio**[cite: 1].
2. **Abre `controlador_de_presentacion.html` directamente en tu navegador** (haciendo doble clic sobre el archivo o arrastrándolo a una ventana del navegador)[cite: 1]. La aplicación arranca directamente en el **Bloque 0 (`Resumen_Hipotesis_EDA.html`)**[cite: 1, 9].

## Controles y navegación

* **Cambio de bloque**: haz clic en cualquiera de los 7 bloques del menú lateral o usa las teclas `←` / `→` (`PageUp` / `PageDown`)[cite: 1].
* **Menú y pantalla completa**: usa el botón **Menú** en la cabecera para contraer o expandir la barra lateral, y **Pantalla Completa** para ampliar el contenedor del visor[cite: 1].
* **Galería de yacimientos (Bloque 6)**: usa las flechas o puntos para cambiar de bloque, haz clic en la tarjeta activa o pulsa `Enter` para abrir el visor a pantalla completa, haz clic en la mitad izquierda/derecha o usa `←` / `→` para pasar fotos, y pulsa `Esc` para cerrar[cite: 1].
* **Controles internos en gráficas**: varias gráficas incluyen selectores de modo (por ejemplo, cobertura `<1.0x` frente a resto con `ChromoPainter`, gradientes, vistas individuales o modo *Raincloud / Violín / Boxplot*) y botones para ver una gráfica sola[cite: 3, 4, 5, 6].

## Preparación de datos (opcional)

Si necesitas regenerar o verificar estructuras de datos a partir del Excel original, instala `pandas`, `numpy` y `openpyxl` y ejecuta:

```bash
python3 preparacion_datos_eda_vikingos.py