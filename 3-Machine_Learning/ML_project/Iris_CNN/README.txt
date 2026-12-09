================================================================================
RECONOCIMIENTO BIOMETRICO DE IRIS CON DEEP LEARNING (IRIS_CNN)
Guia de arranque, arquitectura y entrega para profesor y jurado
================================================================================

1. RESUMEN DEL PROYECTO
--------------------------------------------------------------------------------
Este proyecto aborda el reconocimiento biometrico de iris en infrarrojo cercano
sobre el dataset CASIA-Iris-Thousand (20.000 imagenes, 1.000 sujetos y 2.000
clases definidas como sujeto_ojo, con particion estratificada 80% train /
10% val / 10% test).

El trabajo evoluciona en tres fases iterativas:
- Fase I (Baseline): CNN inicial (IrisCNNBase) sobre imagen completa. La
  auditoria con Grad-CAM evidencio que parte de la atencion recaia fuera del
  tejido del iris (parpados, pestanas, piel o reflejos).
- Fase II (Normalizacion polar + convolucion circular + ArcFace): transformacion
  polar Daugman (128x512) con mascara de tejido valido, convoluciones
  circulares en el eje angular theta, pooling global y sectorial (8 sectores),
  penalizacion de fuga de mascara y perdida ArcFace (embeddings de 256-D),
  junto con evaluacion de verificacion 1:1 (multi-shift [-32..+32] px y
  quality gate de cobertura >= 35%).
- Fase III (Segmentacion semantica IrisUNet + normalizacion local):
  entrenamiento de IrisUNet a partir de pseudo-mascaras Daugman curadas,
  desenrollado polar guiado por mascaras segmentadas y normalizacion local
  invariante a cobertura, alcanzando AUC-ROC 0.99629, EER 2.89% y
  FRR @ FAR <= 0.01% de 20.13% (con el reto abierto de asimetria de apertura
  palpebral diff_cov >= 12%).


2. POR DONDE ARRANCAR (GUIA RAPIDA PARA PROFESOR Y JURADO)
--------------------------------------------------------------------------------
El entorno principal de ejecucion es Google Colab con aceleracion GPU (ej. T4)
conectado a Google Drive en la ruta:

  IA Bootcamp/Iris_CNN/

- Para revisar la memoria tecnica y los resultados consolidados de forma
  directa:
  Abrir `src/memoria.ipynb`.

- Para ejecutar o auditar el flujo completo de principio a fin (preparacion,
  baseline, normalizacion polar, entrenamiento, verificacion 1:1 y Fase III
  con IrisUNet):
  
  Abrir `src/notebooks/00_01_Iris_CNN_19_celdas_unet_polar.ipynb` y ejecutar
  las celdas en orden secuencial (las celdas de preparacion de datos y
  sincronizacion con Drive solo necesitan ejecutarse al abrir una sesion nueva
  o si faltan archivos locales en /content).

- Nota importante sobre la VM de Colab (/content):

  Las carpetas locales en `/content/dataset`, `/content/src` y las caches
  temporales son efimeras y pueden reiniciarse entre sesiones. Los notebooks
  incorporan celdas para sincronizar codigo y checkpoints desde/hacia Google
  Drive. Si se trabaja en local o en otro entorno, conviene revisar o adaptar
  las rutas base (/content/dataset, /content/src/data/splits.csv y rutas de
  checkpoints).


3. ESTRUCTURA DEL PROYECTO EN GOOGLE DRIVE (IA Bootcamp/Iris_CNN)
--------------------------------------------------------------------------------
Iris_CNN/
└── src/
    ├── data/
    │   ├── processed/              # Datos/resultados procesados intermedios
    │   ├── raw/
    │   │   └── casia-iris-thousand.zip  # Dataset original comprimido
    │   └── splits.csv            # Particion estratificada train/val/test
    ├── extra/
    │   └── Screenshot 2026-12-01 153005.png  # Captura / material de apoyo
    ├── model/
    │   ├── Original MODEL Copies/               # Copias de respaldo de los checkpoints del modelo original(.pt)
    │   ├── production/           # Carpeta prevista para artefactos de produccion
    │   └── *.pt                  # Checkpoints de fases y experimentos
    ├── notebooks/
    │   ├── 00_01_Iris_CNN_19_celdas_unet_polar.ipynb  # Pipeline integral (19 celdas)
    │   ├── 00_setup_y_splits.ipynb                     # Configuracion inicial y splits
    │   ├── 01_train_baseline_cnn.ipynb                 # Entrenamiento baseline inicial
    │   └── Definicion_ML-v2.ipynb                      # Definicion y planteamiento ML
    ├── utils/
    │   ├── dataset.py            # Dataset y DataLoaders para Fase I (imagen completa)
    │   ├── dataset_ring.py       # Dataset polar limpio y cache (.npz) para Fase II
    │   ├── dataset_ring_v3.py    # Dataset polar con mascaras U-Net para Fase III
    │   ├── iris_norm.py          # Normalizador polar Daugman y mascara de tejido (Fase II)
    │   ├── iris_norm_v3.py       # Normalizador guiado por IrisUNet y norm. local (Fase III)
    │   ├── iris_seg_unet.py      # Pseudo-mascaras Daugman, arquitectura IrisUNet y train
    │   └── models.py             # Modelos base (IrisCNNBase, ResNet-18) y bucles train/eval
    └── memoria.ipynb             # Memoria tecnica del proyecto


4. ESTRUCTURA LOCAL EN LA VM (/content/src)
--------------------------------------------------------------------------------
Durante la ejecucion en Colab, los modulos y metadatos se sincronizan en
`/content/src`:
├── data/
│   ├── processed/
│   └── splits.csv
└── utils/
    ├── __pycache__/            # Bytecode compilado de Python (generado automaticamente)
    ├── dataset.py
    ├── dataset_ring.py
    ├── dataset_ring_v3.py
    ├── iris_norm.py
    ├── iris_norm_v3.py
    ├── iris_seg_unet.py
    └── models.py


5. QUE HACE CADA MODULO Y NOTEBOOK
--------------------------------------------------------------------------------
A) Notebooks (`src/notebooks/` y `src/memoria.ipynb`):
- `00_setup_y_splits.ipynb`: prepara el entorno, descomprime el dataset y genera
  o verifica `splits.csv`.
  
- `01_train_baseline_cnn.ipynb`: entrena el modelo baseline inicial.

- `Definicion_ML-v2.ipynb`: recoge la formulacion del problema de machine
  learning, metricas y criterios de evaluacion.
  
- `00_01_Iris_CNN_19_celdas_unet_polar.ipynb`: notebook principal que integra
  conexion con Drive, generacion de splits, diagnostico de arbol de archivos,
  entrenamiento y Grad-CAM del baseline, desenrollado polar, entrenamiento
  ResNet-34 circular + ArcFace, verificacion 1:1 (ROC, FAR/FRR, EER),
  auditoria de errores, multi-shift y quality gate, reentrenamiento sectorial
  (Medida 3), ajuste fino asimetrico (Medida 4) y pipeline de Fase III con
  IrisUNet.
  
- `memoria.ipynb`: documento de memoria con introduccion, EDA, preprocesamiento,
  iteraciones, tabla y graficos de resultados finales y conclusiones.

B) Modulos de codigo (`src/utils/`):

- `dataset.py` y `models.py`: definen `IrisDataset`, `build_label_maps`,
  `create_dataloaders`, `IrisCNNBase`, `build_resnet18_iris`, `train_one_epoch`
  y `evaluate` para el baseline sobre imagen completa.
  
- `iris_norm.py` y `dataset_ring.py`: implementan `IrisRingNormalizer` (deteccion
  de pupila y limbo, tratamiento de reflejos especulares, desenrollado polar
  128x512 y mascara de estroma valido) e `IrisPolarDataset` /
  `create_polar_dataloaders` (cache en disco y aumentacion con desplazamiento
  circular en theta).
  
- `iris_seg_unet.py`, `iris_norm_v3.py` y `dataset_ring_v3.py`: implementan
  `generate_daugman_pseudomask`, `IrisUNet`, `train_iris_unet_from_splits`,
  `IrisUNetNormalizer` y `IrisPolarUNetDataset` / `create_unet_polar_dataloaders`
  para la segmentacion semantica y normalizacion local de la Fase III.


6. CHECKPOINTS DE MODELOS (`src/model/`)
--------------------------------------------------------------------------------
En `src/model/` (y con copias en `src/model/Copies/`) se almacenan los pesos
guardados durante las distintas etapas:

- `best_iris_cnn.pt`: mejor checkpoint del modelo baseline inicial (Fase I).

- `best_resnet34_arcface_polar_clean_256d*.pt` (incluyendo variantes
  `leak2e3`, `ep10` y `ep11`): checkpoints de ResNet-34 polar con ArcFace 256-D
  y regularizacion de fuga de mascara (Fase II).
  
- `best_resnet34_arcface_polar_sector_m3.pt`: modelo de la Medida 3 con
  pooling sectorial (8 sectores) y aumentaciones circulares/oclusion.
  
- `best_resnet34_arcface_polar_sector_m4.pt`: modelo de la Medida 4 con
  ajuste fino asimetrico y consistencia coseno.
  
- `best_iris_unet.pt`: pesos entrenados de la red de segmentacion `IrisUNet`
  (Fase III).
  
- `best_resnet34_arcface_polar_unet_v3.pt`: checkpoint final de la Fase III
  con desenrollado polar guiado por `IrisUNet` y normalizacion local.


7. RECOMENDACIONES PARA LA EVALUACION
--------------------------------------------------------------------------------
1. Activar GPU en el entorno antes de ejecutar celdas de entrenamiento o
   inferencia masiva sobre las 20.000 imagenes.
   
2. Verificar que `data/raw/casia-iris-thousand.zip` y `data/splits.csv` estan
   presentes en `Iris_CNN/src/data/`.
   
3. Consultar primero `memoria.ipynb` para una vision ejecutiva y usar
   `00_01_Iris_CNN_19_celdas_unet_polar.ipynb` para comprobar la
   reproducibilidad del pipeline y las metricas de verificacion.


8. NOTA SOBRE RESULTADOS Y REPRODUCIBILIDAD
--------------------------------------------------------------------------------
Los resultados mostrados en las salidas actuales del notebook de entrenamiento pueden diferir ligeramente de los reflejados en la presentación HTML, ya que se perdieron los outputs originales tras completar la presentación y fue necesario reentrenar el modelo.

Por qué pueden darse diferencias entre rondas aun con semillas manuales:

En el proyecto se fija semilla manual en Python (random), NumPy y PyTorch (torch.manual_seed, torch.cuda.manual_seed_all), y en algunos bloques también se activa torch.backends.cudnn.deterministic = True y benchmark = False. Aun así, en entrenamiento profundo sobre GPU pueden aparecer pequeñas divergencias entre ejecuciones por estos motivos:

- Operaciones no deterministas en CUDA / cuDNN: muchas primitivas de GPU (ciertas convoluciones, reducciones atómicas o funciones de pooling/normalización paralela) suman valores en coma flotante en distinto orden según el reparto de hilos. Como la suma flotante no es estrictamente asociativa ((a + b) + c puede diferir en el último bit respecto a a + (b + c)), esas microdiferencias se acumulan a lo largo de decenas de épocas.

- Precisión mixta automática (torch.amp.autocast con GradScaler): entrenar con FP16/BF16 acelera mucho en GPU, pero el rango dinámico más reducido y el escalado dinámico del gradiente (GradScaler) amplifican pequeñas diferencias numéricas o pueden provocar overflow/underflow puntual en algún paso si cambia mínimamente la distribución de activaciones.

- Concurrencia en DataLoader (num_workers > 0) y ThreadPoolExecutor: cuando hay varios workers cargando lotes o precomputando la caché en paralelo, el orden en que completan y se entregan los lotes o el estado de los generadores aleatorios por worker puede variar ligeramente entre sesiones si no se controla cada worker de forma idéntica.

- Diferencias de entorno o hardware entre sesiones: si la reejecución ocurre en otra GPU (por ejemplo, distinta arquitectura o versión de CUDA/cuDNN/PyTorch en Colab o en local) o tras reiniciar la máquina virtual, los núcleos optimizados elegidos por la librería pueden comportarse de forma ligeramente distinta.

- Orden o estado de ejecución del notebook: reejecutar celdas sueltas fuera de orden, reutilizar objetos ya creados en memoria o cambiar el punto de partida (reentrenar desde cero frente a cargar un checkpoint previo) modifica la trayectoria exacta de los pesos.

================================================================================