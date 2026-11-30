# Reporte del modelo final

**Fase 3 · Modelamiento y extracción de características · 10 de diciembre de 2026**

[Corpus](#corpus-y-trazabilidad) · [Características](#extracción-de-características) · [Protocolo](#evaluación-sin-un-conjunto-etiquetado) · [Selección](#selección-de-modelos) · [Evaluación](#resultados-del-flujo-final) · [Reproducción](#reproducción)

| Corpus analítico | Representación afectiva | Reconocimiento de entidades |
| :---: | :---: | :---: |
| **550 cánticos · 17 clubes** | **33 etiquetas en cuatro dimensiones** | **800 entidades en 309 cánticos** |

El flujo seleccionado usa **BGE-M3** con hipótesis explícitas para emociones, identidad, rivalidad y función. **BETO-NER** localiza entidades y un diccionario de nombres, territorios y apodos ayuda a enlazarlas. Se conservan **RoBERTuito** como referencia de polaridad y **Tabularis** como segunda lectura de emociones. Las comparaciones cubren doce modelos públicos con revisiones fijadas. [Reporte de líneas base](baseline_models.md) · [Evidencia cuantitativa](evidencia/modelamiento.json)

```mermaid
flowchart LR
    A["566 letras preparadas"] --> B["19 pares revisados"]
    B --> C["550 letras analíticas"]
    C --> D["TF-IDF, estructura y MiniLM"]
    C --> E["Polaridad y emociones"]
    C --> F["BGE-M3 · 33 etiquetas"]
    C --> G["BETO-NER y diccionario"]
    E --> H["Resultado por cántico"]
    F --> H
    G --> H
    D --> I["Diagnóstico con clubes reservados"]
```

## Corpus y trazabilidad

Se parte de los 566 registros habilitados por el preprocesamiento. La auditoría priorizó pares **del mismo club** con al menos un coseno mayor que **0,85** y un segundo método por encima de **0,70** entre TF-IDF de palabras, TF-IDF de caracteres y MiniLM. Los pares con al menos dos métodos sobre 0,85 tuvieron prioridad. La revisión humana registró **17 decisiones de equivalencia** y **2 de conservar ambos**. Al consolidar las equivalencias transitivas se obtienen **15 componentes** y se excluyen **16 identificadores únicos**. Se elige un representante por votos, longitud y, en empate, identificador. Las dos decisiones de conservar ambos se verifican contra el resultado. [Bitácora con pares, decisiones y cosenos](../../data/modeling/decisiones_similitud.csv) · [Exclusiones y representantes](evidencia/exclusiones.csv)

| Región de la sede | Cánticos | Clubes | Proporción |
| --- | ---: | ---: | ---: |
| Andina | 437 | 11 | 79,5 % |
| Pacífica | 77 | 3 | 14,0 % |
| Caribe | 36 | 3 | 6,5 % |
| **Total** | **550** | **17** | **100 %** |

La entrada de inferencia es `texto_modelo`, con sus saltos de línea, mayúsculas y negaciones. Suma **30.265 tokens superficiales**, con mediana de 46 y máximo de 695. Barrabrava.net aporta 363 letras y FanChants 152. Las dos fuentes restantes aportan 18 y 17. La unión usa `cantico_id`, y el orden de letras se comprueba con una huella SHA-256 que coincide con la evidencia de inferencia. [Recibo de características](evidencia/caracteristicas.json)

## Extracción de características

La extracción y selección de variables se desarrollan como ejercicio académico y de auditoría. Los espacios de texto sirven para priorizar pares similares y evaluar cómo cambia el diagnóstico regional. La caracterización de afecto y entidades usa la letra completa como entrada a los modelos preentrenados; sus tokenizadores y representaciones contextualizadas se conservan. [Selección léxica supervisada y ajuste por club](baseline_models.md#ejercicio-académico-de-entrenamiento)

| Método | Entrada y parámetros | Resultado y justificación |
| --- | --- | --- |
| **TF-IDF de palabras** | Vista léxica de fase 2 con stopwords de NLTK y negaciones protegidas. N-gramas 1–2, `min_df=1`, `max_df=0.95`, TF sublineal, IDF suavizado, norma L2. | **550 × 11.799**. Unigramas para el léxico y bigramas para expresiones breves. Conservar términos raros preserva apodos y voces locales. |
| **TF-IDF de caracteres** | `texto_modelo`. Analizador `char_wb`, n-gramas 3–5, `min_df=2`, `max_df=0.98`, hasta 8.000 columnas, TF sublineal, IDF suavizado, norma L2. | **550 × 8.000**. Comparte señal entre grafías, flexiones y elisiones aunque el token íntegro difiera. |
| **Estructura** | Longitud, líneas, tokens por línea, MATTR-25, repetición, proporciones léxica y de negación, exclamación, mayúsculas y alargamientos. Exportación cruda y estandarización z. | **550 × 10**. Permite aislar composición y forma editorial de la identidad léxica. |
| **MiniLM multilingüe** | `paraphrase-multilingual-MiniLM-L12-v2`. Ventana de 128 posiciones, 126 de contenido. Promedio ponderado de fragmentos por subpalabras y normalización L2. | **550 × 384**. Agrega proximidad contextual basada en un codificador fijo. Los 550 textos suman 642 fragmentos, con 78 letras de más de un fragmento. |

Ambas matrices TF-IDF tienen **cero filas vacías**. En el diagnóstico de procedencia, vocabularios y escaladores vuelven a ajustarse por pliegue. En la auditoría permiten medir similitud con todos los textos. Los modelos semánticos reciben la letra completa y aplican su propio tokenizador. [Código de extracción](../../scripts/features/main.py) · [Ficha de MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42)

![Proyección regional de palabras y caracteres con SVD y de MiniLM con PCA](evidencia/01_caracteristicas.png)

![Concordancia de similitudes por pares y curvas de varianza acumulada](evidencia/04_espacios.png)

En los **150.975** pares del corte final, el coseno mediano es **0,008**, **0,081** y **0,501** para palabras, caracteres y MiniLM. En palabras, el **31,9 %** de los pares tiene similitud cero, frente al **1,3 %** en caracteres. El vecino más cercano pertenece al mismo club en **38,5 %**, **48,9 %** y **33,3 %** de los textos respectivamente. La escala de cosenos depende de la representación. En 50 componentes, la varianza acumulada es **22,5 %**, **35,7 %** y **81,9 %**, respectivamente. Son diagnósticos descriptivos del corte y las matrices utilizadas para las proyecciones se ajustan sobre todo el corpus. [Cosenos](evidencia/distribucion_cosenos.csv) · [Histograma](evidencia/histograma_cosenos.csv) · [Vecinos](evidencia/vecinos_caracteristicas.csv) · [Varianza acumulada](evidencia/varianza_acumulada.csv)

La SVD se usa para visualizar matrices dispersas. Los dos primeros componentes explican **1,58 %** de la varianza de palabras y **2,95 %** de la de caracteres. En el recálculo sobre los 566 textos, los cosenos de palabras y caracteres tienen ρ ≈ **0,777**. MiniLM ordena los pares de otra manera, con ρ de **0,378** frente a palabras y **0,416** frente a caracteres. [Correlación de espacios recalculada](evidencia/correlacion_espacios.csv)

<details>
<summary><strong>Qué cambió al regenerar MiniLM</strong></summary>

El modo de referencia usa los vectores congelados de la ejecución aprobada. El recálculo directo conserva las subpalabras mediante sus IDs y evita la recodificación de fragmentos de texto. Volvió a priorizar 19 pares, **18** ya revisados. `CAN0325–CAN0411` entra a la lista y `CAN0361–CAN0424` sale. La salida informa la diferencia y aplica la misma bitácora humana, con el mismo resultado de 550 letras. [Recibo del recálculo](evidencia/minilm_recalculado.json) · [Pares recalculados](evidencia/pares_recalculados.csv)

</details>

## Evaluación sin un conjunto etiquetado

La caracterización semántica usa modelos preentrenados. El corpus conserva letras, procedencia y metadatos de los clubes, y carece de anotaciones de afecto y de entidades con alcance suficiente para ajustar o validar esos modelos en el dominio. Entrenar con marcadores del propio análisis como si fueran etiquetas de referencia habría premiado la reproducción de esas mismas reglas. Los pesos se congelan y se seleccionan las configuraciones que muestran mejor comportamiento conjunto en el corte. El entrenamiento regional y la selección de variables forman el **ejercicio académico supervisado** de la entrega. Su objetivo observado es la región de la sede. [Ejercicio, partición y resultados](baseline_models.md#ejercicio-académico-de-entrenamiento)

Se comparan **12 modelos**, con el mismo texto normalizado y los mismos 550 identificadores. Se aplican ventanas adecuadas al tokenizador, se comprueba la cobertura de fragmentos y se mantiene el texto sin retirar stopwords para las tareas semánticas. La familia NLI produce diez configuraciones de puntuación a partir de seis corridas, y NER compara agregación de primera subpalabra y agregación simple para cada modelo. [Revisiones y registro de ejecución](../../data/modeling/registro_inferencia.csv)

| Evidencia | Cómo interviene en la comparación | Alcance |
| --- | --- | --- |
| **Benchmarks externos** | Revisión de idioma, arquitectura, conjunto, métrica y protocolo de las fichas. Las comparaciones directas requieren protocolos comparables. | Resultados en tuits, noticias, NLI u otros dominios. |
| **Validez convergente débil** | AUC de las puntuaciones continuas frente a 16 patrones léxicos predefinidos. Se exige un mínimo de 10 cánticos con marcador y 10 sin él. | Contrasta expresiones literales. Los positivos y negativos del cálculo indican presencia y ausencia del patrón. |
| **Acuerdo** | κ para polaridad de una sola clase y ρ de Spearman por concepto comparable entre modelos. Para NLI se mantiene la formulación y la regla siempre que sea posible. | El acuerdo puede reflejar sesgos o errores compartidos. |
| **Capacidad discriminante** | Prevalencia, perfiles, mediana de activaciones y fracción de puntuaciones entre 0,40 y 0,60. Se cuentan saturadas por encima de 95 % y casi vacías por debajo de 2 %. | Detecta configuraciones poco selectivas, con el umbral declarado. Una prevalencia alta también puede reflejar el corpus. |
| **Recuperación y calidad de NER** | Solapamiento con el diccionario, coincidencias de cinco casos personales documentados, rendimiento en letras en mayúscula, corte de palabra, cruces de verso y ruido evidente. | El diccionario es parcial. Las reglas de ruido y calidad ayudan a comparar errores observables. |
| **Costo y trazabilidad** | Tiempo, tamaño en parámetros, ventana, pesos, revisiones fijadas y evidencia de ejecución. El costo se usa como desempate donde corresponde. | El tiempo depende del entorno. La memoria pico no se midió en esa corrida. |

Una AUC de 0,50 indica ordenamiento al azar respecto al marcador. La comparación premia que un texto con marcador reciba una puntuación mayor que otro sin él, con medio crédito para los empates. Los patrones se fijaron antes de observar predicciones. Por ejemplo, las fórmulas de lealtad pueden incluir «hasta la muerte», por lo que esa expresión quedó excluida del marcador de amenaza. Los 16 contrastes tienen soporte suficiente y van de **16 letras con marcador de amenaza** a **221 de aliento**. Cada comparación se interpreta como evidencia de comportamiento y se documenta la dependencia del resultado frente a las decisiones de selección. [Patrones y revisiones](../../data/modeling/configuracion.json) · [Soporte por marcador](evidencia/marcadores.csv) · [Fichas de los 12 modelos](../../data/modeling/fichas_modelos.csv)

## Selección de modelos

La búsqueda combina **dos** clasificadores de polaridad para establecer el contraste ternario, **cuatro** modelos especializados para comparar taxonomías emocionales, **tres** modelos NLI para poner a prueba idioma, formulación y regla de puntuación, y **tres** reconocedores de entidades para contrastar cobertura y agregación. La selección mantiene la mejor configuración para cada función del flujo. [Catálogo de candidatos y benchmarks](../../data/modeling/fichas_modelos.csv)

Las fichas de mDeBERTa-v3 y BETO-XNLI reportan exactitudes de **0,832** y **0,799** respectivamente en XNLI en español. Eso permite contrastarlos en su tarea de origen. BGE-M3 publica resultados con otro protocolo. Para NER, las fichas de BETO y XLM-R remiten a CoNLL-2002 en español y la documentación de la partición de BETO es menos precisa. La selección usa los controles sobre cánticos del presente corte. [Métricas, protocolos y procedencia](../../data/modeling/fichas_modelos.csv)

### Afecto y discurso con BGE-M3

BGE-M3 es un transformador multilingüe de inferencia textual de **567,8 millones de parámetros** en la corrida de referencia. Para cada dimensión se construyen hipótesis en español y se evalúa si la letra las implica. La taxonomía incluye **12 emociones, 6 etiquetas de identidad, 7 de rivalidad y 8 de función**. La premisa conserva los versos y las negaciones. Para textos largos, se corta preferentemente en saltos de línea, se reserva espacio para la hipótesis y se toma el máximo por etiqueta entre los fragmentos. En la configuración final se aplica **softmax de implicación frente al resto**, y una etiqueta activa requiere puntuación **≥ 0,50**. Se exportan las 33 puntuaciones continuas. [Hipótesis y configuración](../../data/modeling/configuracion.json) · [Ficha de BGE-M3](https://huggingface.co/MoritzLaurer/bge-m3-zeroshot-v2.0/tree/9abf1c8aaeb82a2447809c20753ed0b106b76652)

La comparación combina AUC media de 16 marcadores con al menos 10 casos por clase, acuerdo de Spearman con las otras arquitecturas y número de etiquetas con una prevalencia entre 2 % y 95 %. La AUC mide el ordenamiento de expresiones literales y favorece las hipótesis que repiten esas palabras. Los rangos promedian los tres criterios. El desempate adoptado al observar la igualdad de BGE-M3 favorece formulaciones sin hipótesis duplicadas, seguido por el costo de inferencia. La formulación explícita distingue **desprecio como emoción** y **desprecio hacia el rival**. [Tabla completa con AUC por etiqueta](evidencia/zero_shot.csv)

<details>
<summary><strong>Comparación de las diez configuraciones NLI</strong></summary>

| Modelo | Hipótesis | Regla | AUC media | Informativas / 33 | Saturadas | Casi vacías | Rango medio ↓ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| **BGE-M3** | **Explícita** | **Resto** | **0,766** | **33** | 0 | 0 | **3,17** |
| BGE-M3 | Plantilla | Resto | 0,789 | 33 | 0 | 0 | 3,17 |
| mDeBERTa-v3 | Plantilla | Resto | 0,776 | 30 | 3 | 0 | 4,00 |
| mDeBERTa-v3 | Plantilla | Contradicción | 0,759 | 23 | 10 | 0 | 5,00 |
| mDeBERTa-v3 | Explícita | Resto | 0,738 | 31 | 2 | 0 | 5,33 |
| mDeBERTa-v3 | Explícita | Contradicción | 0,719 | 24 | 9 | 0 | 5,67 |
| BETO-XNLI | Explícita | Contradicción | 0,679 | 33 | 0 | 0 | 6,50 |
| BETO-XNLI | Plantilla | Resto | 0,697 | 33 | 0 | 0 | 6,50 |
| BETO-XNLI | Plantilla | Contradicción | 0,690 | 32 | 1 | 0 | 6,67 |
| BETO-XNLI | Explícita | Resto | 0,677 | 25 | 0 | 8 | 9,00 |

«Resto» incorpora la neutralidad cuando existe. BGE-M3 usa dos clases y una sola regla efectiva. En mDeBERTa la regla de dos logits satura entre nueve y diez etiquetas, mientras la regla completa reduce la saturación a dos o tres.

</details>

**Efecto de la formulación y sensibilidad del ranking.** La hipótesis explícita mejora la AUC de amenaza de 0,857 a 0,946, burla de 0,602 a 0,716 e insultar de 0,831 a 0,865 en BGE-M3. Para orgullo baja de 0,918 a 0,725: el marcador detecta la palabra, mientras la hipótesis pide que el orgullo se dirija al equipo o la hinchada. La reformulación reduce duplicaciones y la mediana de activaciones pasa de 13 a 11. En el ranking, al omitir concordancia entre modelos gana BGE-M3 con plantilla y, al omitir etiquetas informativas, gana mDeBERTa con plantilla. La decisión documenta ese intercambio y el criterio de desempate se explicitó después del empate. [AUC por etiqueta y zona de puntuación](evidencia/zero_shot.csv) · [Sensibilidad de selección](evidencia/sensibilidad_seleccion.csv)

### Emociones especializadas

Los modelos Ekman eligen una clase dominante. Los modelos multietiqueta usan sigmoides y el máximo por fragmento, con 0,50 para Tabularis y los umbrales publicados para GoEmotions. El ranking combina conceptos cubiertos, AUC de los marcadores disponibles por candidato, proporción cuyo máximo pertenece a una clase no residual y acuerdo con las hipótesis equivalentes de BGE-M3. Las taxonomías tienen distinto alcance y las AUC agregadas incluyen marcadores diferentes. [Comparación de emociones](evidencia/emociones.csv)

| Modelo | Clases usadas / disponibles | Conceptos cubiertos | AUC media | ρ con BGE-M3 | Rango medio ↓ |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Tabularis** | **11 / 11** | **8** | **0,729** | 0,466 | **2,00** |
| RoBERTuito-emoción | 4 / 7 | 5 | 0,697 | 0,496 | 2,25 |
| XLM-T emoción ES | 4 / 7 | 5 | 0,726 | 0,454 | 2,50 |
| GoEmotions | 24 / 28 | 10 | 0,674 | 0,140 | 3,25 |

Tabularis gana por un margen de rango de **0,25**. Los dos modelos Ekman tienen κ = **0,504** y concentran sus clases dominantes en alegría. Los cuatro candidatos cubren alegría y tristeza, lo que permite contrastar un mismo marcador: Tabularis obtiene AUC **0,754** en alegría y **0,574** en tristeza, mientras XLM-T emoción ES obtiene **0,611** y **0,842**. El resultado de Tabularis se debilita si se retira cobertura conceptual o AUC del ranking, casos en los que gana RoBERTuito-emoción. La lectura especializada acompaña a las cuatro dimensiones discursivas. [Ficha de Tabularis](https://huggingface.co/tabularisai/multilingual-emotion-classification/tree/a2b9b4d9640c53e84ab7abdd2a66146d3dafb10c)

![Prevalencias de conceptos homólogos en cinco representaciones de emoción](evidencia/06_emociones.png)

Los modelos Ekman asignan alegría al **77,1 %** y **68,9 %** de las letras y utilizan cuatro clases dominantes. Tabularis activa amor en **62,4 %**, frente a **15,3 %** de GoEmotions. La figura muestra las categorías disponibles por modelo. La evidencia también registra cómo cambian las activaciones de GoEmotions al sustituir los umbrales de ficha por 0,50. [Acuerdo por concepto](evidencia/acuerdo_emocion.csv) · [Umbrales de GoEmotions](evidencia/umbrales_goemotions.csv) · [Comparación de prevalencias](evidencia/conceptos_emocion.csv)

### Entidades y referentes con BETO

BETO es un BERT en español sensible a mayúsculas, ajustado para clasificación de tokens. La agregación `first` toma la etiqueta de la primera subpalabra para decidir la etiqueta de la palabra y luego agrupa entidades. Comparamos tres arquitecturas, dos agregaciones, ocho criterios de cobertura y calidad y seis puntuaciones mínimas. El diccionario previsto contiene **119 formas de club y 27 territoriales**. Las formas homónimas pueden requerir artículo para enlazar un club. Se favorece la coincidencia más larga y se registran inicio y fin como índices de caracteres, con fin exclusivo. [Diccionario y procedencia](../../data/modeling/diccionario_referentes.csv) · [Revisiones de apodos](../../data/modeling/procedencia_apodos.csv) · [Ficha de BETO-NER](https://huggingface.co/mrm8488/bert-spanish-cased-finetuned-ner/tree/b11721d41d9e948da32fcdabeeef4fb0f3ebcdf7)

| Configuración | Entidades | Clubes recuperados¹ | Territorios recuperados¹ | Corta palabra | Cruza verso | Ruido evidente | Rango medio ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **BETO · first** | **800** | 34,8 % | 50,0 % | 0,13 % | 0,25 % | **6,8 %** | **3,00** |
| WikiNEuRal · first | 1.023 | 45,5 % | 60,5 % | 0,00 % | 5,77 % | 10,0 % | 3,25 |
| BETO · simple | 926 | 35,0 % | 50,0 % | 46,76 % | 0,22 % | 18,0 % | 3,50 |
| XLM-R grande · first | 837 | 39,8 % | 57,0 % | 0,00 % | 27,36 % | 11,2 % | 3,56 |
| WikiNEuRal · simple | 1.093 | 45,9 % | 61,4 % | 20,31 % | 5,58 % | 13,9 % | 3,69 |
| XLM-R grande · simple | 1.130 | 44,1 % | 63,2 % | 51,50 % | 0,88 % | 26,5 % | 4,00 |

¹ Proporción de menciones del diccionario solapadas. Hay **778** menciones automáticas de club y **114** de territorio. También se evalúan mayúsculas, tipo LOC para territorios y recuperación de cinco referentes personales de control. BETO con `first` recupera **4 de 5** referentes personales. Elevar el umbral a 0,50 reduciría el ruido de 6,75 % a 6,16 %, con **5,97** puntos de pérdida sumada en la cobertura de club y territorio. Con un límite de dos puntos se conserva el umbral **0,00**. [Métricas NER completas](evidencia/ner.csv) · [Sensibilidad NER](evidencia/sensibilidad_ner.csv)

BETO con `first` mantiene el primer lugar en seis de las ocho variantes que omiten un criterio. Al retirar los cinco referentes personales de control o el criterio de cruce de verso, WikiNEuRal con `first` pasa al frente. Esta sensibilidad contextualiza la elección y ayuda a explicar por qué la mayor recuperación bruta de menciones no fue suficiente. [Sensibilidad de selección NER](evidencia/sensibilidad_seleccion.csv)

Para tipificar las menciones del NER, BGE-M3 compara ocho categorías de dominio usando el verso y sus vecinos, con umbral 0,50 y una opción de abstención. Entre las 273 menciones enlazadas con un club, la coherencia estricta es **24,5 %** y llega a **78,0 %** al contar también hinchada, organización y símbolo. Entre los 57 enlaces territoriales, la coherencia estricta es **33,3 %**. Para cruces de clubes y territorios se conserva el enlace auditable del diccionario junto con el tipo estimado. [Coherencia de tipificación](evidencia/coherencia_tipificacion.csv) · [Distribución de tipos por enlace](evidencia/tipo_segun_diccionario.csv)

## Resultados del flujo final

### Contraste semántico y coocurrencia

![Prevalencia de las 33 etiquetas de las cuatro dimensiones, con barras para BGE-M3 y puntos para mDeBERTa-v3](evidencia/03_dimensiones.png)

- **Afecto e identidad.** BGE-M3 activa amor en **394/550** (71,6 %), pertenencia en **387/550** (70,4 %) y reafirmar identidad en **377/550** (68,5 %). Hostilidad aparece en **228/550** (41,5 %) y amenaza en **61/550** (11,1 %). Las 33 etiquetas generan **499 perfiles distintos**, con mediana de **11 activas** y rango intercuartílico **7–14**. Siete letras quedan sin activaciones. [Prevalencias](evidencia/prevalencias.csv)
- **Sensibilidad a la configuración.** En mDeBERTa con plantilla, territorialidad se activa en 98,9 % y recordar en 95,5 %, frente a 12,0 % y 16,2 % en la configuración seleccionada. Manteniendo BGE-M3, el cambio de formulación tiene ρ mediana **0,824** por etiqueta. Manteniendo la hipótesis explícita y la regla, cambiar a mDeBERTa o BETO-XNLI reduce ese acuerdo a **0,517** y **0,339**. *Aguante* es especialmente sensible a cómo se formula la hipótesis, con ρ = **0,156** entre plantilla e hipótesis explícita. [Contrastes por etiqueta](evidencia/nli_contraste.csv)
- **Sensibilidad al umbral.** El orden de prevalencias frente a 0,50 conserva τ de Kendall de **0,942** con 0,40 y **0,962** con 0,60. Entre 0,30 y 0,70 el promedio de etiquetas activas baja de **13,54 a 8,07**. La longitud se asocia con la cantidad de activaciones (ρ = **0,336**). [Sensibilidad NLI](evidencia/sensibilidad_nli.csv) · [Longitud y puntuaciones por etiqueta](evidencia/longitud_afecto.csv)

![Matriz de Spearman de las 33 puntuaciones continuas](evidencia/05_coocurrencia.png)

La media de ρ entre emociones negativas es **0,75**, y entre estas y las etiquetas de rivalidad es **0,70**. La media entre emociones positivas es **0,55** y entre estas e identidad es **0,34**. El patrón respalda una lectura de antagonismo y afirmación afectiva. También muestra la dificultad de interpretar por separado ira, asco, desprecio y frustración. La matriz usa puntuaciones continuas y la media por bloque excluye la diagonal. [Matriz por etiqueta](evidencia/correlacion_etiquetas.csv) · [Resumen por grupos](evidencia/correlacion_grupos.csv)

La coexistencia también aparece dentro de las clases de polaridad. Se define afecto propio como amor, orgullo, pertenencia, lealtad o alentar, y antagonismo como burla, provocación, hostilidad o insultar. De las **72** letras negativas para RoBERTuito, **55** activan afecto propio y **49** activan ambos grupos. Entre las **396** positivas, **183** activan antagonismo. En la representación semántica hay además 26 perfiles de Tabularis y 123 de GoEmotions con los umbrales de ficha, frente a 499 del zero-shot. La cantidad de perfiles ayuda a describir resolución, aunque también depende del tamaño de las taxonomías y de las reglas de activación. [Coocurrencias por polaridad](evidencia/coocurrencias.csv) · [Riqueza por representación](evidencia/riqueza_emocion.csv)

### Perfiles por región, club y fuente

![Mapas de las etiquetas con mayor diferencia regional, ponderados por cántico y por club](evidencia/07_regiones.png)

La prevalencia **micro** da el mismo peso a cada letra. La **macro** promedia primero por club, de modo que una barra con más textos no domine el promedio regional. Los intervalos de Wilson del 95 % acompañan las proporciones micro y describen su incertidumbre binomial. Para estimar diferencias poblacionales haría falta considerar el agrupamiento por club y la selección editorial de las letras. [Perfiles regionales con numeradores, denominadores e intervalos](evidencia/afecto_region.csv)

| Región | Euforia micro (Wilson 95 %) | Euforia macro | Euforia solo Barrabrava.net | Euforia con ajuste de longitud |
| --- | ---: | ---: | ---: | ---: |
| Andina · 437 letras, 11 clubes | 27,5 % (23,5–31,8) | **29,3 %** | 35,1 % de 288 | 27,9 % |
| Caribe · 36 letras, 3 clubes | **55,6 %** (39,6–70,5) | 27,8 % | **54,3 %** de 35 | **53,7 %** |
| Pacífica · 77 letras, 3 clubes | 20,8 % (13,2–31,1) | 21,3 % | 27,5 % de 40 | 20,8 % |

Caribe conserva el valor micro más alto al restringir a Barrabrava.net y al aplicar los mismos pesos a los terciles de longitud del corpus. Al dar el mismo peso a cada club, Andina supera a Caribe. Junior aporta **30 de las 36** letras caribeñas y activa euforia en **19 de 30**. Memoria colectiva también cambia de magnitud entre micro y macro. En contraste, *insultar* ronda **36 % micro** en las tres regiones. Los controles de fuente y longitud se aplican por separado y los denominadores por estrato están en la evidencia. [Controles de composición](evidencia/control_composicion.csv)

![Euforia, memoria colectiva, orgullo y amor en bruto, en la fuente mayoritaria y ajustados por longitud](evidencia/09_composicion.png)

<details>
<summary><strong>Mapa completo, perfiles por club y diferencias entre fuentes</strong></summary>

![Perfil de las 33 etiquetas por región, en prevalencia y diferencia frente al corpus](evidencia/15_perfil_region_completo.png)

![Proporción por etiqueta en clubes con al menos quince cánticos](evidencia/08_clubes.png)

En Andina, Barrabrava.net registra amor en **76,0 %** de 288 letras y FanChants en **56,5 %** de 131. Para pertenencia, las proporciones son **77,8 %** y **52,7 %**. En insultar son **34,7 %** y **34,4 %**. Son contrastes entre letras observadas, con repertorios y coberturas distintas por fuente. [Perfiles por club](evidencia/afecto_club.csv) · [Perfil por fuente](evidencia/afecto_fuente.csv) · [Cruce región–fuente](evidencia/afecto_region_fuente.csv)

</details>

### Referentes y diferencias de puntuación

El propio club se menciona en **31/36** letras caribeñas, **256/437** andinas y **24/77** pacíficas. El territorio propio aparece en **23/77** letras pacíficas frente a **41/437** andinas y **3/36** caribeñas. La distinción depende de cómo se resuelven homónimos como «Cali» o «Pasto». Al combinar club y territorio propios, Pacífica registra **40/77** (51,9 %). Las regiones presentan entre **26,1 y 28,5** entidades NER por cada mil tokens. Por mención, BETO solapa **249/723** referencias al club propio y **11/12** a Colombia. [Referentes e intervalos por región](evidencia/referentes_region.csv) · [Densidad NER](evidencia/densidad_ner_region.csv) · [Recuperación del diccionario](evidencia/cobertura_diccionario.csv)

![Matriz de diferencias de puntuación con y sin referente, marcada según el intervalo bootstrap por club](evidencia/10_referentes_afecto.png)

Se mide la **diferencia de medias de puntuación** entre letras con y sin cada referente en 16 etiquetas. Se hacen **2.000 remuestras** por letra dentro de cada grupo, como en el diseño de referencia, y otras 2.000 por conglomerado de club para comprobar la sensibilidad a la dependencia entre letras. Esta segunda variante conserva las letras del club remuestreado. Los intervalos son percentiles al 95 % y los 96 contrastes son exploratorios, sin ajuste simultáneo. Por ejemplo, en las 44 letras con personas tipificadas, el contraste de aliento excluye cero con la remuestra por club y lo incluye con la remuestra por letra. [Diferencias e intervalos de ambos esquemas](evidencia/referente_afecto.csv)

| Referente | Cánticos con mención | Etiqueta | Diferencia media | Intervalo por club |
| --- | ---: | --- | ---: | ---: |
| Club propio | 311 | Amor | +0,186 | +0,095 a +0,250 |
| Club propio | 311 | Orgullo | +0,169 | +0,061 a +0,247 |
| Club propio | 311 | Hostilidad | −0,134 | −0,217 a −0,059 |
| Otro club | 36 | Burla | +0,281 | +0,204 a +0,349 |
| Autoridad | 21 | Amenaza | +0,298 | +0,187 a +0,438 |
| Territorio propio | 67 | Territorialidad | +0,186 | +0,092 a +0,304 |

La mención al propio club acompaña puntuaciones más altas de amor y orgullo. La mención a otros clubes o a autoridades acompaña puntuaciones más altas de antagonismo. El contraste de territorialidad aporta convergencia con el diccionario, que aplica reglas distintas sobre la misma letra. Las asociaciones pueden compartir fuentes, vocabulario y estructura y se interpretan al nivel del texto.

<details>
<summary><strong>Redes de menciones y perfiles de entidades</strong></summary>

![Red bipartita de referentes y etiquetas para intervalos bootstrap por club que excluyen cero](evidencia/11_red_referente_afecto.png)

![Mapa de puntuaciones afectivas relativas al corpus para entidades en al menos cinco letras](evidencia/12_entidades_frecuentes.png)

Los perfiles por entidad descuentan la media del corpus y cuentan cada entidad una vez por letra. Por ejemplo, Independiente Santa Fe aparece como entidad enlazada en 44 cánticos y su tipo semántico más frecuente es animal o símbolo. Esa discrepancia es visible al conservar enlace y tipificación. [Perfiles relativos](evidencia/entidades_frecuentes.csv) · [Coocurrencia de tipos de referente](evidencia/coocurrencia_referentes.csv)

![Red dirigida del club de procedencia al club mencionado en la letra](evidencia/13_red_clubes.png)

La red agrega **41 pares cántico–club referido** a **18 enlaces dirigidos**. Atlético Nacional y Millonarios reciben **28/41**. El enlace más denso es Santa Fe → Millonarios, con siete cánticos, y el inverso reúne seis. [Aristas y frecuencias](evidencia/red_clubes.csv)

</details>

### Variables contextuales de los clubes

![Mapa de correlaciones de Spearman entre perfiles textuales y cuatro variables de club, con corrección por comparaciones múltiples](evidencia/14_contexto_club.png)

Se evalúan 15 indicadores de afecto o referentes y cuatro variables de contexto, sobre **12 clubes con al menos 15 letras**. El soporte mínimo evita que una sola letra cambie en más de siete puntos su prevalencia. Se calculan **60** correlaciones de Spearman y se corrigen conjuntamente con **Benjamini–Hochberg**. Euforia y tasa de clasificación a la fase final entre 2021-II y 2026-I son la única asociación con **q < 0,05** (ρ = **0,932**, q ≈ **0,001**). Al retirar Junior, ρ baja a **0,911**. Al retirar el club con mayor cobertura del corpus, queda en **0,914**. Las menciones a otros clubes y títulos de liga alcanzan ρ = **0,760**, con q = **0,063**. Estos resultados describen clubes observados, con variables contextuales correlacionadas y exposición desigual a las fuentes. [60 contrastes e influencia de clubes](evidencia/contexto_club.csv) · [Perfiles y denominadores](evidencia/perfil_contexto_club.csv)

### Límites de interpretación

- La ausencia de una prueba humana propia impide estimar exactitud, precisión, recobrado o F1 afectivo y de NER sobre el corpus. La AUC léxica, la recuperación de un diccionario, el acuerdo y las métricas externas son evidencias parciales.
- Los modelos se entrenaron con textos de otros dominios. Apodos, ironía, jerga, negación, grafías de las fuentes y versos ambiguos pueden inducir errores. Las etiquetas negativas se solapan y la tipificación de club, barra y organización es inestable.
- La denominación regional se deriva de la sede del club. Andina reúne 437 letras y Caribe solo 36. Una comparación descriptiva por región también refleja la composición de clubes y fuentes. El diagnóstico regional muestra cuánto cuesta transferir esa señal.
- El uso previsto es investigación descriptiva de textos públicos. Las asignaciones se interpretan al nivel del cántico y requieren inspección del texto antes de usarlas como evidencia cualitativa.

## Reproducción

Desde la raíz del clon, con Python **3.11 a 3.13** y Poetry, ejecutar:

```bash
poetry install
poetry run python -m scripts.preprocessing.main
poetry run python -m scripts.features.main
poetry run python -m scripts.training.main
poetry run python -m scripts.training.graficas
poetry run jupyter lab scripts/training/Modelamiento.ipynb
```

La ruta anterior reconstruye el corpus, recalcula TF-IDF, estructura y SVD, ajusta los candidatos regionales y evalúa las inferencias de referencia incluidas con su huella. La primera ejecución usa internet para el corpus de stopwords de NLTK si falta en caché. El cuaderno conserva resultados ejecutados y vuelve a usar los mismos scripts. [Cuaderno ejecutado](../../scripts/training/Modelamiento.ipynb) · [Configuración y huellas](../../data/modeling/configuracion.json)

<details>
<summary><strong>Recalcular con los pesos públicos</strong></summary>

```bash
poetry install --with modelamiento
poetry run python -m scripts.features.main --recalcular-minilm cpu --destino data/fase3/recalculo
poetry run python -m scripts.training.main --reinferir cpu --lote 16 --destino data/fase3/recalculo
```

La instalación usa PyPI. En este modo los modelos de Hugging Face bajan a la caché local con revisión fija. Se puede sustituir `cpu` por `cuda` o `mps` si el dispositivo y los modelos son compatibles. El registro de referencia suma aproximadamente **83 minutos** de inferencia para las 18 corridas de candidatos, más la tipificación, en CPU. Los tiempos y los decimales de las puntuaciones dependen del entorno. [Registro de ejecución](../../data/modeling/registro_inferencia.csv)

La validación directa repitió RoBERTuito, Tabularis y BETO-NER sobre las 550 letras. BETO reprodujo las **800 menciones** seleccionadas con sus intervalos y clases. Los otros nueve candidatos se comprobaron sobre nueve letras de las tres regiones, incluidas las tres más largas. La diferencia máxima de puntuación fue **0,0000062** y los intervalos y tipos de las menciones NER coincidieron con la referencia. La regla de implicación frente a contradicción de BETO-XNLI también coincidió con el pipeline de Transformers en cinco letras cortas. [Detalle de validación directa](evidencia/validacion_inferencia.json)

</details>

| Salida generada en `data/fase3/` | Unidad y contrato |
| --- | --- |
| `indice.csv` y `corpus_modelamiento.csv` | Una fila por cántico. `fila_matriz` empieza en cero y fija el orden de TF-IDF, estructura y MiniLM. |
| `tfidf_*.npz`, `vocabulario_*.csv`, `descriptores*.csv/.npy` y `minilm.npy` | Matrices dispersas o densas, vocabularios ordenados, descriptores crudos y estandarizados, y vectores contextuales. |
| `puntuaciones_por_cantico.csv` | Una fila por ID con polaridad, emociones especializadas y 33 puntuaciones NLI continuas. |
| `entidades_finales.csv` y `referentes.csv` | Una fila por mención, con intervalo de caracteres y categoría o enlace cuando aplica. |
| `representacion_por_cantico.jsonl` | Un objeto por ID con las cuatro dimensiones, polaridad, emociones, entidades, enlaces y revisiones completas. Una lista vacía representa ausencia de detecciones. |
| `region_predicciones.csv`, `region_*.csv` y comparaciones semánticas | Predicciones fuera de muestra, métricas por clase y pliegue, comparaciones entre candidatos y sensibilidad. |

Los controles comprueban orden e integridad del corte, rango y normalización de puntuaciones, coincidencia de posiciones con la letra, cobertura de corridas y serialización JSON estricta. Las tablas de referencia y los resultados técnicos consultables desde GitHub se registran con el mismo corte. [Resumen de controles](evidencia/modelamiento.json) · [Catálogo de los doce modelos y benchmarks](../../data/modeling/fichas_modelos.csv) · [Caso de estudio TDSP](https://github.com/mindlab-unal/mlds6-case-study/tree/09574fa2f892919cd2fe73080c7648f1dfd296e1/docs/modeling)
