# Reporte de líneas base

**Fase 3 · Modelamiento y extracción de características · 10 de diciembre de 2026**

[Protocolo](#protocolo) · [Ejercicio académico](#ejercicio-académico-de-entrenamiento) · [Polaridad](#polaridad-ternaria) · [Evidencia](#evidencia)

En el análisis afectivo, **RoBERTuito** es la referencia ternaria, con **0,715 de AUC media** frente a tres marcadores textuales. Su acuerdo con XLM-T es del **61,6 %**. El ejercicio académico de entrenamiento usa una etiqueta observada distinta, la región de la sede, para contrastar representaciones y selección de características con clubes reservados. [Selección y evaluación de los modelos preentrenados](model_report.md)

![F1 macro de siete alternativas para región y matriz de acuerdo de los dos modelos de polaridad](evidencia/02_lineas_base.png)

## Protocolo

| Comparación | Entrada | Variable de contraste | Evaluación |
| --- | --- | --- | --- |
| **Procedencia regional supervisada** | Letra normalizada o sus características | Región de la sede del club registrada en el catálogo | Exactitud, F1 macro, métricas por región y predicciones fuera de muestra. |
| **Polaridad con modelos preentrenados** | Letra completa, con mayúsculas, versos y negaciones | Presencia de insultos, expresiones de amor y vocabulario de alegría | AUC por marcador, distribución de salidas, acuerdo exacto y κ de Cohen. |

Los dos experimentos usan el mismo corte de **550 cánticos, 17 clubes y cuatro fuentes**. El diagnóstico supervisado comprueba cuánto generalizan las representaciones cuando se desconoce el club de prueba. La región procede del catálogo y puede evaluarse como variable observada. Para polaridad, emociones y entidades, la colección carece de anotaciones de referencia. Las AUC de marcadores miden ordenamiento frente a patrones literales y el solapamiento del NER mide recuperación parcial de un diccionario. [Definición de datos](../data/data_definition.md) · [Contrato del corte y modelos](../../data/modeling/configuracion.json)

## Ejercicio académico de entrenamiento

### Partición y ajuste

1. Para cada región se asignan clubes completos a tres pliegues. Los clubes se ordenan por tamaño y se asignan al pliegue con menor carga de su región. Los pliegues de prueba tienen **201, 177 y 172** letras de **5, 7 y 5** clubes respectivamente.
2. Cada ajuste usa las letras y regiones de los otros dos pliegues. El vocabulario, el IDF y el escalador se ajustan dentro de cada entrenamiento. MiniLM aporta vectores congelados e independientes por documento. Se excluyen los campos de club, región, fuente y título de referencia de las entradas de los modelos.
3. Se reúnen las 550 predicciones fuera de muestra. El **F1 macro** da el mismo peso a cada región y es la métrica primaria. Se reportan la exactitud y el rango del F1 macro por pliegue para mostrar la concentración de errores. Se fija la semilla `2402`. Las variantes estándar mantienen hiperparámetros fijos.

4. La variante de **selección supervisada χ²** ordena columnas no negativas de TF-IDF según su asociación con la región. En cada entrenamiento exterior se forman dos pliegues internos con clubes disjuntos y las tres regiones. Una búsqueda de nueve combinaciones cruza 250, 750 o todos los términos con `C` de 0,1, 1 o 10. TF-IDF y χ² se reajustan dentro de cada pliegue interno. El mejor F1 macro interno fija la configuración que se reajusta antes de predecir el club de prueba exterior.

| Alternativa | Características | Exactitud | F1 macro | F1 macro con peso por club | Rango por pliegue |
| --- | --- | ---: | ---: | ---: | ---: |
| **Clase mayoritaria** | Clase más frecuente en entrenamiento | **79,45 %** | 0,295 | 0,262 | 0,277–0,308 |
| **Regresión logística** | TF-IDF de unigramas y bigramas | 76,36 % | **0,321** | 0,285 | 0,314–0,336 |
| SVM lineal | TF-IDF de caracteres de 3 a 5 | 77,45 % | 0,306 | 0,273 | 0,294–0,317 |
| Regresión logística | MiniLM de 384 dimensiones | 55,09 % | 0,305 | **0,432** | 0,277–0,321 |
| SVM lineal | Concatenación de ambos TF-IDF | 78,00 % | 0,300 | 0,266 | 0,296–0,304 |
| Regresión logística con selección | TF-IDF filtrado por χ² y ajuste anidado | 76,55 % | 0,296 | 0,261 | 0,278–0,314 |
| Regresión logística | Diez descriptores estructurales | 36,91 % | 0,218 | 0,221 | 0,204–0,228 |

Las variantes fijas usan `C=1`, hasta 1.000 iteraciones y pesos de clase inversos a su frecuencia. El F1 macro con peso por club repondera cada letra por el inverso del número de letras de su club antes de calcular el F1 de cada región. La variante χ² eligió 750, todos y 250 términos en los tres pliegues exteriores respectivamente. Su F1 macro sobre las predicciones externas es 0,296, muy próximo al de la regla mayoritaria. Las configuraciones internas difieren. «Jaguares» encabeza el ranking χ² del primer ajuste, lo que ilustra cuánto puede pesar el vocabulario de un club conocido. La selección supervisada ofrece poca mejora estable al reservar clubes completos. [Código de entrenamiento y evaluación](../../src/canticos_futbol/training/region.py) · [Búsqueda anidada](evidencia/region_ajuste_anidado.csv) · [Términos con mayor χ² por pliegue](evidencia/region_variables_chi2.csv) · [Métricas por pliegue](evidencia/region_pliegues.csv)

<details>
<summary><strong>Matriz de errores del mejor diagnóstico regional</strong></summary>

| Región observada | Predice Andina | Predice Caribe | Predice Pacífica | Recobrado |
| --- | ---: | ---: | ---: | ---: |
| Andina | 415 | 4 | 18 | 95,0 % |
| Caribe | 35 | **0** | 1 | **0,0 %** |
| Pacífica | 72 | 0 | **5** | 6,5 % |

</details>

El mejor F1 macro mejora **0,026** puntos frente a la regla mayoritaria. Andina aporta **437/550** letras y concentra los aciertos. MiniLM recupera **17/77** casos de Pacífica y **2/36** del Caribe, con una caída marcada en exactitud total. MiniLM obtiene el mayor F1 con peso por club. En el F1 por letras lidera la regresión con palabras. Esa diferencia muestra cuánto influye la distribución desigual de repertorios en el resultado. Los apodos, las convenciones de las fuentes y la concentración de cánticos en pocos clubes también pueden influir. La elección del mejor diagnóstico se apoya en los tres pliegues evaluados y su rendimiento requeriría confirmación en clubes adicionales. [Métricas por región](evidencia/region_por_clase.csv) · [Matrices de confusión de todos los modelos](evidencia/region_confusiones.csv)

## Polaridad ternaria

Ambos clasificadores devuelven probabilidades para las clases **negativo**, **neutral** y **positivo**. Se usan sus pesos públicos ya entrenados y se procesa el texto preservando negaciones y versos. Si la letra ocupa más que la ventana, se fragmenta y se promedian las distribuciones ponderadas por número de subpalabras. La clase dominante es la de mayor puntuación. [Fichas y métricas externas](../../data/modeling/fichas_modelos.csv)

| Candidato | Negativo | Neutral | Positivo | AUC insultos | AUC amor | AUC alegría | AUC media | Textos fragmentados |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **RoBERTuito** | 72 (13,1 %) | 82 (14,9 %) | 396 (72,0 %) | 0,843 | 0,685 | 0,617 | **0,715** | 36 |
| XLM-T | 67 (12,2 %) | 211 (38,4 %) | 272 (49,5 %) | 0,777 | 0,636 | 0,551 | 0,654 | 1 |

Los marcadores contrastan negativo con insultos y positivo con amor y alegría. Se calcula la AUC sobre las puntuaciones continuas y se conserva el soporte de cada regla. La AUC toma **0,5** como referencia de ordenamiento aleatorio. El acuerdo exacto es **339/550 (61,6 %)** y κ = **0,328**. El desacuerdo más común comprende **143** letras positivas para RoBERTuito y neutrales para XLM-T. RoBERTuito se adopta por el mayor promedio de las tres AUC. Los dos candidatos se entrenaron en lenguaje de redes sociales y divergen en la frontera positivo–neutral. [Tabla de polaridad](evidencia/polaridad.csv) · [Marcadores y soporte](evidencia/marcadores.csv)

> [!IMPORTANT]
> Una letra puede combinar cariño por el equipo propio y hostilidad hacia el rival. Con los indicadores definidos en el reporte final, 174 de las 396 letras positivas de RoBERTuito activan ambos grupos. La etiqueta ternaria resume el tono y puede ocultar esa coexistencia. [Coocurrencias](evidencia/coocurrencias.csv)

## Evidencia

| Recurso | Uso |
| --- | --- |
| [Cuaderno ejecutado](../../scripts/training/Modelamiento.ipynb) | Ejecuta el flujo y muestra tablas, controles y figuras. |
| [Código de modelamiento](../../scripts/training/main.py) | Recalcula el diagnóstico regional y las comparaciones semánticas. |
| [Registro por candidato](../../data/modeling/registro_inferencia.csv) | Revisión, ventana, fragmentación y tiempo de las corridas de referencia. |
| [Resultados del modelo final](model_report.md) | Selección NLI, emociones especializadas, NER y análisis de sensibilidad. |

Los benchmarks externos solo se comparan dentro del mismo conjunto y protocolo. El clon incluye las puntuaciones congeladas para reproducir las comparaciones. [Instrucciones](model_report.md#reproducción) · [Caso de estudio TDSP](https://github.com/mindlab-unal/mlds6-case-study/tree/09574fa2f892919cd2fe73080c7648f1dfd296e1/docs/modeling)
