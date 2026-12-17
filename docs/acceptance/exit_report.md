# Informe de salida

**Corpus auditable de cánticos del fútbol profesional colombiano · Fase 5 TDSP · Universidad Nacional de Colombia**

[Resultados](#resultados-del-proyecto) · [Evaluación](#evaluación-del-modelo-final) · [Cumplimiento](#cumplimiento-de-los-objetivos) · [Reproducción](#reproducción-y-entrega-final) · [Presentación](presentacion_final.html)

## Resumen ejecutivo

El proyecto caracterizó los referentes y el contenido afectivo de **550 cánticos de 17 clubes** mediante modelos preentrenados. El flujo rastrea cada resultado hasta la letra y vincula las salidas con el catálogo de clubes. **BGE-M3** aporta 33 puntuaciones por texto en emoción, identidad, rivalidad y función. **BETO-NER** detectó 800 menciones, de las cuales 330 se enlazaron con el diccionario de dominio. La API local reproduce la configuración afectiva seleccionada. [Evidencia de evaluación](evaluacion_final.json) · [Guía de despliegue](../deployment/deploymentdoc.md)

La lectura conjunta permite encontrar patrones que una etiqueta de polaridad resume en una sola clase. De las 72 letras clasificadas como negativas por RoBERTuito, 55 activaron afecto propio y 49 combinaron afecto propio con antagonismo. Los hallazgos describen letras públicas recopiladas al 1 de septiembre de 2026. La calidad semántica se examinó con evidencia indirecta y requiere anotación humana para una estimación de exactitud en este dominio. [Marco del proyecto](../business_understanding/project_charter.md#objetivo-del-proyecto) · [Coocurrencias](../modeling/evidencia/coocurrencias.csv)

## Resultados del proyecto

| Fase | Entregable y resultado verificable |
| --- | --- |
| **1 · Entendimiento del negocio y carga** | El marco convirtió el problema de fuentes dispersas en cinco objetivos comprobables. La adquisición pasó de 610 capturas a 600 registros tras eliminar 10 coincidencias exactas. La carga verificó ocho tablas e identificó los 17 clubes cubiertos del universo de 20. [Marco](../business_understanding/project_charter.md) · [Diccionario](../data/data_dictionary.md) · [Carga](../../scripts/data_acquisition/main.py) |
| **2 · Preprocesamiento y análisis exploratorio** | Se aplicaron 57 decisiones, se retiraron 34 copias y se conservaron 566 originales. El proyecto produjo una vista para inferencia que conserva negaciones y versos, y otra léxica con stopwords de NLTK. El EDA documentó la concentración por fuente y club, incluida la procedencia de 35 de 36 letras caribeñas de un solo sitio. [Reporte EDA](../data/data_summary.md) · [Cuaderno ejecutado](../../scripts/eda/EDA.ipynb) |
| **3 · Modelamiento y características** | TF-IDF de palabras y caracteres, descriptores de estructura y MiniLM apoyaron la auditoría de 19 pares. Las 16 exclusiones dejaron 550 letras. Se compararon 12 modelos en 18 corridas registradas y se seleccionaron BGE-M3, BETO, RoBERTuito y Tabularis para funciones complementarias. El ejercicio supervisado de región reservó clubes completos. [Líneas base](../modeling/baseline_models.md) · [Modelo final](../modeling/model_report.md) · [Cuaderno ejecutado](../../scripts/training/Modelamiento.ipynb) |
| **4 · Despliegue** | FastAPI y Docker Compose sirven BGE-M3 en CPU con revisión fijada, clave Bearer y límites de trabajo. La imagen incluye los pesos para inferencia sin conexión. El diseño de infraestructura documenta costos, operación y la ruta a Cloud Run. [Despliegue](../deployment/deploymentdoc.md) · [Infraestructura](../deployment/infrastructure.md) |
| **5 · Evaluación y entrega final** | El evaluador recalcula cobertura, comparación con la línea base, sensibilidad y verificaciones de entidades sobre el corte fijado. El informe integra los cinco objetivos y la presentación reúne los resultados en un guion de 4:50. [Evaluador](../../scripts/evaluation/main.py) · [Evidencia](evaluacion_final.json) · [Presentación](presentacion_final.html) |

## Evaluación del modelo final

### Afecto y discurso

La configuración de **BGE-M3** usa hipótesis explícitas en español, puntuación de implicación frente al resto, máximo entre fragmentos y umbral de 0,50. En las **550 letras** generó **18.150 puntuaciones** válidas. Las 33 etiquetas tuvieron prevalencias entre 2 % y 95 %, con **11 activaciones en mediana**, **499 perfiles distintos** y **7 letras sin activaciones**. Una salida con todas las puntuaciones por debajo del umbral sigue siendo una ejecución válida. [Evidencia y configuración](evaluacion_final.json) · [Selección del modelo](../modeling/model_report.md#afecto-y-discurso-con-bge-m3)

La selección entre diez configuraciones NLI combina ordenamiento frente a 16 marcadores léxicos, acuerdo entre modelos y cantidad de etiquetas informativas. BGE-M3 explícito obtuvo **0,766 de AUC léxica media** y empató en rango con la plantilla de BGE-M3. La formulación explícita distingue el desprecio emocional del dirigido al rival. Una configuración de mDeBERTa saturó 10 de las 33 etiquetas. Al retirar el criterio de acuerdo gana la plantilla BGE-M3. Al retirar el de etiquetas informativas gana mDeBERTa con plantilla. El orden de prevalencias resultó estable al variar el umbral de 0,50 a 0,40 o 0,60, con τ de Kendall de **0,942** y **0,962**. [Comparación de configuraciones](../modeling/evidencia/zero_shot.csv) · [Sensibilidad](../modeling/evidencia/sensibilidad_seleccion.csv)

### Comparación con la línea base

El evaluador comparó a BGE-M3 con **RoBERTuito** sobre las mismas letras y tres marcadores compartidos. La AUC mide el ordenamiento de letras con y sin cada patrón literal. Para calcular intervalos del 95 %, se remuestrearon los 17 clubes completos con reemplazo, usando en cada réplica las mismas letras para ambos modelos. Las **2.000 remuestras** conservaron al menos diez casos con y diez sin cada marcador. [Comparación reproducible y soporte](evaluacion_final.json)

| Marcador | Con / sin | AUC BGE-M3 | AUC RoBERTuito | Δ AUC e IC del 95 % por club |
| --- | ---: | ---: | ---: | ---: |
| Insultos | 86 / 464 | 0,865 | 0,843 | +0,022 [−0,039, +0,060] |
| Amor | 122 / 428 | 0,848 | 0,685 | +0,163 [+0,110, +0,223] |
| Alegría | 131 / 419 | 0,783 | 0,617 | +0,166 [+0,113, +0,208] |
| **Media de los tres** | **550 letras** | **0,832** | **0,715** | **+0,117 [+0,087, +0,141]** |

La ventaja léxica se concentra en amor y alegría. El intervalo para insultos incluye cero. Los patrones se usaron también en la selección de fase 3 y los intervalos describen la estabilidad interna del mismo corte. La ventaja práctica es la resolución multietiqueta, que permite observar coexistencia de afecto y antagonismo. En el ejercicio supervisado, el **F1 macro de 0,321 frente a 0,295** corresponde exclusivamente a la predicción de la región de sede con clubes reservados. [Reporte de líneas base](../modeling/baseline_models.md) · [Comparación de salidas](evaluacion_final.json)

### Entidades y contexto

- **Extracción.** Las 800 menciones de BETO con agregación first se ubicaron en 309 letras. El evaluador verificó sus posiciones sobre el texto y encontró un corte de palabra. El solapamiento cubrió **271/778** menciones automáticas de club y **57/114** territoriales. La tipificación conserva el enlace auditable y el tipo estimado. [Evidencia del evaluador](evaluacion_final.json) · [Coherencia de tipificación](../modeling/evidencia/coherencia_tipificacion.csv)
- **Referente y afecto.** En 311 letras que mencionan al club propio, la puntuación media de amor fue **0,186** superior a la de las restantes. Entre las 36 letras que mencionan otro club, la diferencia media en burla fue **+0,281**. Los intervalos por club excluyen cero para esos contrastes exploratorios. [Diferencias e intervalos](../modeling/evidencia/referente_afecto.csv)
- **Composición.** Caribe registró **20/36** letras con euforia y Andina **120/437**. Al dar igual peso a cada club, la prevalencia pasó a **27,8 %** en Caribe y **29,3 %** en Andina. La euforia y la tasa de clasificación deportiva fueron la única asociación de contexto que conservó q inferior a 0,05 tras corregir 60 contrastes sobre 12 clubes con soporte suficiente. Los resultados orientan comparaciones descriptivas del corte. [Perfiles regionales](evaluacion_final.json) · [Contrastes de contexto](../modeling/evidencia/contexto_club.csv)

### Aceptación técnica

| Control | Resultado |
| --- | --- |
| Contrato de la API | **5 de 5** pruebas de acceso, esquema, validación y concurrencia. |
| Paridad en tres letras | **99 puntuaciones por lote**, incluidas las de una letra fragmentada en dos. Delta absoluto máximo de **5,96 × 10⁻⁶** entre los entornos de fase 4, por debajo de la tolerancia **10⁻⁴**. Las activaciones coincidieron. |
| Portabilidad | Ejecución local en macOS ARM64 y contenedores Linux ARM64 y AMD64, este último con Rosetta. La API devolvió las 33 etiquetas en una prueba sin red. |
| Infraestructura | Cloud Run quedó como referencia de operación futura. Los ensayos del adaptador fueron locales y el registro reporta **0 recursos aprovisionados**. |

La paridad mide si el servicio entrega las puntuaciones del corte de referencia dentro de la tolerancia. En una nueva ejecución local de fase 5, el evaluador hizo una solicitud al modelo en CPU y observó un delta máximo de **2,21 × 10⁻⁶** en las 99 puntuaciones, con las mismas activaciones. El registro de fase 4 conserva arquitectura, muestra, tiempos y memoria de sus pruebas. [Ejecución de fase 5](evaluacion_final.json) · [Validación de despliegue](../deployment/evidencia/validacion.json)

## Cumplimiento de los objetivos

| Objetivo específico | Resultado y alcance |
| --- | --- |
| **1. Validar el corte y documentar la curaduría** | **600/600** registros válidos en la carga. Las exclusiones de 34 y 16 se concilian con el corte de 550. Los tres clubes sin letras localizadas figuran en la definición de los datos. [Definición](../data/data_definition.md) · [Auditoría de similitud](../modeling/model_report.md#corpus-y-trazabilidad) |
| **2. Preparar para inferencia y preservar el original** | **566/566** originales preservados carácter a carácter. El texto normalizado conserva versos y negaciones y su huella ordenada por identificador coincide con la referencia de modelamiento. [Calidad y curaduría](../data/data_summary.md#calidad-y-curaduría) · [Integridad](evaluacion_final.json) |
| **3. Extraer y organizar referentes** | El registro de BETO confirma **550/550 letras procesadas**, con menciones en 309. Se registran posición, tipo y enlace cuando corresponde. La recuperación frente al diccionario cuantifica la cobertura parcial de nombres y territorios. [Evaluación de entidades](evaluacion_final.json) · [Tipificación](../modeling/model_report.md#entidades-y-referentes-con-beto) |
| **4. Obtener un perfil afectivo más informativo** | **550/550** letras con 33 puntuaciones y configuración identificada. La coexistencia dentro de la polaridad ternaria muestra el aporte de las dimensiones. La AUC léxica y la estabilidad por club son evidencia indirecta. [Evaluación afectiva](evaluacion_final.json) |
| **5. Integrar y comunicar el contexto** | **550/550** filas vinculadas al catálogo mediante club y región. Los cruces muestran denominadores, peso por club e intervalos donde corresponde, con límites de cobertura y composición explícitos. [Integridad y prevalencias](evaluacion_final.json) · [Perfiles de contexto](../modeling/model_report.md#perfiles-por-región-club-y-fuente) |

## Lecciones aprendidas e impacto

- **La trazabilidad cambia el análisis.** Conservar el original, las decisiones y la configuración permite revisar duplicados, apodos y fenómenos editoriales antes de interpretar un patrón. [Bitácora de curaduría](../../data/source/decisiones_revision_fase2.csv)
- **La granularidad depende de la configuración.** La redacción de las hipótesis, el umbral y la agregación por verso cambian las activaciones. Fijar la revisión del modelo y probar la paridad protege la reproducibilidad del servicio. [Sensibilidad del modelo](../modeling/evidencia/sensibilidad_nli.csv) · [Contrato de inferencia](../deployment/deploymentdoc.md#contrato-del-servicio)
- **El soporte determina qué comunicar.** El resultado permite localizar letras y comparar patrones para lectura cualitativa. La concentración por club y por fuente limita las generalizaciones a hinchadas o repertorios completos. Una evaluación semántica futura requeriría anotación independiente, acuerdo entre anotadores y cobertura de clubes y fuentes. [Límites de interpretación](../modeling/model_report.md#límites-de-interpretación)

## Reproducción y entrega final

Desde la raíz del repositorio, las primeras dos etapas reconstruyen el corte analítico. El evaluador lee las inferencias de referencia versionadas, comprueba su alineación y recalcula las métricas. La preparación obtiene el recurso oficial de NLTK al crear su caché por primera vez. Los pesos de los modelos se requieren para ejecutar la ruta adicional de la API.

~~~bash
poetry install
poetry run python -m scripts.preprocessing.main
poetry run python -m scripts.features.main
poetry run python -m scripts.evaluation.main
~~~

La ejecución escribe `data/fase3/evaluacion_final.json`. Para comprobar una instancia local en marcha, exporte su clave en `TDSP_API_KEY` y use el verificador integrado. La evidencia incorpora entonces el resultado HTTP observado, con tres letras por lote. [Guía de ejecución local](../deployment/deploymentdoc.md#ejecución-local)

~~~bash
poetry run python -m scripts.evaluation.main --url http://127.0.0.1:8080 --repeticiones 3
~~~

El cierre integra el informe, la evidencia reproducible y la presentación para grabación. En GitHub, descargue el HTML y ábralo en un navegador para usar el modo presentador, el cronómetro y los gráficos interactivos. [Presentación final](presentacion_final.html) · [Evidencia reproducida](evaluacion_final.json)

## Equipo

| Integrante | Rol |
| --- | --- |
| David Cardona Duque | Líder del proyecto y científico de datos |
| Manuela Zapata Jiménez | Ingeniera de datos |
| Federico Viviescas Ramirez | Ingeniero en ML |
