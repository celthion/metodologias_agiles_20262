# Fase 2 · Reporte de preprocesamiento y análisis exploratorio

[Inicio](../../README.md) · [Definición de datos](data_definition.md#fase-2-datos-de-trabajo) · [Calidad](#calidad-y-curaduría) · [Cobertura](#cobertura-y-procedencia) · [Estructura](#longitud-estructura-y-diversidad) · [Vocabulario](#vocabulario-y-contraste-regional) · [Conclusiones](#conclusiones-para-el-modelamiento)

> [!NOTE]
> **Entrega del 3 de diciembre de 2026.** El corpus preparado conserva **566 de 600 cánticos**, distribuidos en **17 de 20 clubes**. Las cifras y las figuras se calcularon después de aplicar las 57 decisiones de curaduría al corte documental del 1 de septiembre. [Evidencia numérica](evidencia_fase2/metricas.json)

## Resumen general

| Adquiridos | Copias excluidas | Preparados | Clubes con textos | Tokens originales | Tokens para modelo |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 600 | 34 | 566 | 17 de 20 | 31.221 | 31.046 |

El corpus preparado tiene **60 columnas** de adquisición, trazabilidad, contexto, descriptores y vistas textuales. La unidad de análisis es un cántico identificado por `cantico_id`. La cobertura y sus asociaciones se calculan por club sobre el catálogo de 20 equipos. [Contrato del corpus](data_definition.md#variables-de-la-salida-analítica)

El proyecto contempla extraer entidades y caracterizar sentimientos y emociones con modelos preentrenados. A este corte le faltan etiquetas de referencia para esas tareas. La longitud, procedencia, cobertura y diversidad se usan como descriptores. El ranking de términos indica su contraste regional y orienta la lectura de las letras.

## Calidad y curaduría

| Tipo de revisión | Decisiones | Resultado |
| --- | ---: | --- |
| Similitud | 35 | 33 grupos conservaron un registro y 2 conservaron ambas versiones. Un grupo de tres aportó dos exclusiones. En total se retiraron 34 copias. |
| Segmentación | 18 | Se confirmaron los bloques como unidades independientes. |
| Asociación | 4 | Se confirmaron tres clubes y se reasignó `CAN0352` de Independiente Santa Fe a Cúcuta Deportivo. |
| **Total** | **57** | **566 registros conservados**, 54 asociados al menos a una decisión. |

Las 34 exclusiones equivalen al **5,7 %** de la adquisición. Una decisión puede involucrar varios IDs y un texto puede aparecer en más de una revisión. `CAN0352` conserva `CLU014` como clave original, tiene `CLU008` como clave analítica y registra `SIM-018` y `ASO-CAN0352` en su historial. [Bitácora](../../data/source/decisiones_revision_fase2.csv)

| Campo o control | Resultado | Tratamiento |
| --- | ---: | --- |
| Campos núcleo, incluida la letra original | 0 faltantes de 566 | Requisito para procesar. |
| Fecha de publicación | 427 faltantes de 566 · 75,4 % | Se conserva vacía. El corte usa la fecha de consulta. |
| Contexto editorial | 561 faltantes de 566 · 99,1 % | Se conserva cuando la fuente lo aporta. |
| Fuente de contexto editorial | 562 faltantes de 566 · 99,3 % | Se conserva el enlace disponible. |
| Asistencia promedio en 2025 | 2 faltantes de 20 clubes · 10,0 % | Se conserva ausente. La correlación usa 18 pares completos. |
| IDs repetidos y duplicados canónicos intra-club | 0 y 0 | Controles ejecutados después de la limpieza. |

Se detectaron **129 marcas editoriales en 111 letras**. Su retiro redujo el conteo en 176 tokens. La normalización restante y las equivalencias de censura produjeron un aumento neto de un token. Así quedan **31.046 tokens** en la vista para modelo. Se reconstruyeron **27 apariciones** de diez formas censuradas. Los 566 textos preparados son no vacíos, no tienen marcas editoriales residuales y no tienen formas con asterisco pendientes. Las 566 letras originales coinciden carácter por carácter con el corte adquirido. [Recibo y controles](evidencia_fase2/metricas.json)

## Cobertura y procedencia

![Barras con 20 clubes, conservación por fuente y distribución de fuentes por región](evidencia_fase2/01_composicion.png)

*Figura 1. La matriz toma como denominador los cánticos preparados de cada región con textos.*

| Fuente | Adquiridos | Preparados | % de 566 | Mediana de tokens | RIC de tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Barrabrava.net | 388 | 370 | 65,4 % | 58,0 | 41–80 |
| FanChants | 176 | 161 | 28,4 % | 23,0 | 16–42 |
| Fortaleza Leoparda (4mg) | 18 | 18 | 3,2 % | 36,5 | 22,25–58,75 |
| Blog de Pasto | 18 | 17 | 3,0 % | 47,0 | 40–65 |

Independiente Santa Fe, Atlético Nacional y Millonarios FC concentran **254 de 566 textos (44,9 %)**. Al sumar Independiente Medellín y Once Caldas se llega a **357 de 566 (63,1 %)**. Águilas Doradas, Fortaleza CEIF y Llaneros FC figuran con cero registros localizados. Cúcuta Deportivo pasa de seis a siete después de la reasignación.

| Región | Cánticos | % de 566 | Clubes con textos / universo | Mediana de tokens (RIC) | Mediana MATTR-25 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Andina | 450 | 79,5 % | 11/13 | 45 (27–70,75) | 0,840 |
| Pacífica | 80 | 14,1 % | 3/3 | 45,5 (32,5–67) | 0,825 |
| Caribe | 36 | 6,4 % | 3/3 | 63,5 (41,25–84,5) | 0,861 |
| Orinoquía | 0 | 0,0 % | 0/1 | — | — |

De los 36 textos de Caribe, 35 vienen de Barrabrava.net y 30 corresponden a Junior FC. El blog de Pasto aporta 17 de los 80 textos del Pacífico. La mediana de tokens en mayúscula es 100 % en el blog de Pasto y en Fortaleza Leoparda. Estas concentraciones limitan la posibilidad de separar región, club y convenciones editoriales.

## Longitud, estructura y diversidad

![Histograma de longitud, cajas por región, dispersión de MATTR y relación entre líneas y tokens](evidencia_fase2/02_estructura.png)

*Figura 2. Los ejes logarítmicos permiten ver el máximo de 695 tokens y el rango donde se concentra la mayor parte del corpus.*

| Descriptor (n = 566) | Media | Mediana | Q1–Q3 | P95 | Mín.–máx. |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tokens | 55,16 | 46 | 28–71 | 119 | 4–695 |
| Caracteres | 292,49 | 244 | 154,5–375 | 624 | 43–3.596 |
| Líneas | 7,71 | 7 | 2–11 | 18 | 1–109 |
| Tokens por línea | 13,26 | 6,75 | 5,17–11,79 | 45,75 | 2,25–138 |
| TTR | 0,678 | 0,715 | 0,617–0,796 | 0,905 | 0,083–1,000 |
| MATTR-25 | 0,790 | 0,840 | 0,760–0,885 | 0,938 | 0,140–1,000 |
| Fracción de líneas repetidas | 0,066 | 0,000 | 0,000–0,000 | 0,500 | 0,000–0,875 |
| Fracción de tokens en mayúsculas | 0,082 | 0,000 | 0,000–0,031 | 1,000 | 0,000–1,000 |

La mediana es 46 tokens. Dieciocho textos superan el umbral exploratorio de **135,5 tokens** (Q3 + 1,5 × RIC) y se conservan. Los cinco textos más cortos proceden de FanChants y los cinco más largos de Barrabrava.net. El extremo mayor es `CAN0018`, con 695 tokens. En 120 letras se repite al menos una línea según el descriptor.

La longitud se asocia con TTR (ρ = −0,320) y MATTR-25 (ρ = 0,223). Al exigir al menos 25 tokens (n = 447), las asociaciones son −0,460 y 0,089. Esto favorece el uso de MATTR para describir diversidad local acompañada de la longitud y del soporte de cada grupo. Las distribuciones regionales de longitud se superponen, aunque la mediana del Caribe es mayor. [Método MATTR](https://doi.org/10.1080/09296171003643098)

## Stopwords y sensibilidad a la longitud

![Distribución de stopwords y relación con la longitud con medianas por estrato](evidencia_fase2/03_stopwords.png)

*Figura 3. Proporción de stopwords oficiales en la letra original. El estrato de 1–9 tokens tiene 11 letras y proporciones sensibles a cada palabra.*

| Indicador | Resultado |
| --- | ---: |
| Tokens que coinciden con la lista oficial | 14.730 de 31.221 · 47,18 % |
| Promedio de la proporción por cántico | 44,63 % |
| Mediana de la proporción por cántico (RIC) | 47,01 % (40,00–52,05 %) |
| Coincidencias efectivamente filtradas en la letra original | 14.098 |
| Apariciones de las siete negaciones protegidas | 731 |
| Otros tokens excluidos de la vista léxica original | 103 |

La proporción global da el mismo peso a cada token. El promedio de proporciones da el mismo peso a cada cántico. El reparto en la letra original concilia exactamente: **31.221 = 17.020 tokens léxicos + 14.098 stopwords efectivas + 103 otras exclusiones**. Se preservan 632 apariciones de formas que sí pertenecen al inventario oficial (`no`, `ni`, `sin`).

| Mínimo de tokens | Textos | ρ entre longitud y proporción de stopwords |
| ---: | ---: | ---: |
| 1 | 566 | 0,311 |
| 10 | 555 | 0,276 |
| 25 | 447 | 0,185 |
| 50 | 256 | 0,057 |

Con 2.000 remuestreos por cántico, el intervalo empírico del 95 % para ρ en el corte completo es **0,233–0,387**. El descenso al elevar el umbral muestra sensibilidad a la longitud. El intervalo describe estabilidad interna en una recopilación de conveniencia.

## Vocabulario y contraste regional

![Barras de unigramas y bigramas frecuentes sobre la vista léxica](evidencia_fase2/04_lexico.png)

*Figura 4. Tasas por 1.000 tokens o pares de la vista léxica preparada. Los pares se forman dentro de cada letra después del filtrado.*

La vista léxica preparada contiene **16.894 tokens**, **2.461 formas distintas** y **16.328 pares**. `vamos` aparece 548 veces en 210 letras, `no` aparece 543 veces en 281 y `dale` aparece 477 veces en 85. El bigrama `dale dale` registra 198 apariciones en 48 letras. La diferencia entre frecuencia y número de letras ayuda a identificar expresiones repetidas dentro de cada cántico. El filtrado puede acercar palabras originalmente separadas.

![Términos distintivos de Andina, Pacífica y Caribe frente al resto del corpus](evidencia_fase2/05_contraste_regional.png)

*Figura 5. El contraste usa términos con cinco apariciones globales o más y un prior del 1 % proporcional a la frecuencia global.*

En Andina resaltan `millos` (z = 3,54) y `huevos` (3,05). En Caribe destacan `fiesta` (4,32) y `frente` (4,28). En Pacífica sobresalen `dale` (8,18), `cali` (5,78) y `tricolor` (4,63). Parte de la señal puede proceder de nombres de clubes, estribillos y fuentes predominantes. La Orinoquía queda fuera del contraste por ausencia de textos. [Método de log-odds](https://doi.org/10.1093/pan/mpn018)

## Cobertura y contexto de los clubes

![Dispersiones de cobertura frente a títulos, asistencia y seguidores](evidencia_fase2/06_contexto.png)

*Figura 6. Cada punto representa un club. Se correlacionan rangos promedio en empates usando los pares completos de cada variable.*

| Variable de contexto | Pares del universo | ρ con cobertura | Pares con textos | ρ entre clubes con textos |
| --- | ---: | ---: | ---: | ---: |
| Títulos de liga | 20 | 0,818 | 17 | 0,739 |
| Asistencia promedio 2025 | 18 | 0,814 | 15 | 0,771 |
| Seguidores de Instagram | 20 | 0,731 | 17 | 0,710 |

Las asociaciones siguen siendo positivas al restringir el análisis a clubes con textos. Son compatibles con un sesgo de disponibilidad a favor de clubes con mayor visibilidad. La composición de las fuentes y el tamaño del catálogo limitan la interpretación causal. El cálculo de asistencia excluye los dos clubes con valores ausentes.

## Conclusiones para el modelamiento

1. **Usar `texto_modelo` en la inferencia contextual.** Conserva negaciones, tildes, puntuación y repeticiones cantadas. Reservar `texto_lexico_filtrado` para frecuencias y representaciones de bolsa de palabras.
2. **Mostrar soporte por club y fuente.** Tres clubes reúnen el 44,9 % de las letras y Barrabrava.net aporta el 65,4 %. Las comparaciones regionales requieren leer ambas concentraciones.
3. **Reportar mediana, RIC y longitud junto a MATTR.** La cola de longitud, los textos breves y las huellas de transcripción modifican la interpretación de los descriptores.
4. **Mantener trazabilidad de las etiquetas futuras.** Las 566 filas pasaron los controles de preparación. Evaluar entidades o afecto requeriría referencias específicas para esas tareas.

## Reproducción y referencias

```bash
poetry run python -m scripts.preprocessing.main
poetry run python -m scripts.eda.main
```

El informe se apoya en el [preprocesamiento](../../scripts/preprocessing/main.py), el [EDA](../../scripts/eda/main.py), el [cuaderno ejecutado](../../scripts/eda/EDA.ipynb) y el [JSON de evidencia](evidencia_fase2/metricas.json), que incluye perfiles completos, denominadores, huellas y controles. [Rutas y formatos](data_definition.md#salidas-y-reproducción)

- Covington, M. A., & McFall, J. D. (2010). Cutting the Gordian knot: The moving-average type–token ratio (MATTR). *Journal of Quantitative Linguistics, 17*(2), 94–100. [DOI](https://doi.org/10.1080/09296171003643098)
- Monroe, B. L., Colaresi, M. P., & Quinn, K. M. (2008). Fightin' words: Lexical feature selection and evaluation for identifying the content of political conflict. *Political Analysis, 16*(4), 372–403. [DOI](https://doi.org/10.1093/pan/mpn018)
- NLTK Project. (s. f.). *Stopwords Corpus*. Recurso español descargado por NLTK y verificado por SHA-256. [Fuente fijada](https://github.com/nltk/nltk_data/blob/550b6625bcef1f2abff2ff770a5a0d272c9c6b2a/packages/corpora/stopwords.zip)
