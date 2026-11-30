# Definición y trazabilidad de los datos

[Inicio](../../README.md) · [Marco del proyecto](../business_understanding/project_charter.md) · [Diccionarios](data_dictionary.md) · [Cargador](../../scripts/data_acquisition/main.py) · [Datos de fase 2](#fase-2-datos-de-trabajo) · [Informe exploratorio](data_summary.md)

> [!NOTE]
> **Corte documental del 1 de septiembre de 2026.** El universo de referencia cubre 20 clubes de Primera A. En las fuentes revisadas se localizaron letras para 17 clubes. Cada fila del corpus conserva la letra transcrita y su URL de procedencia. Los ocho archivos del corte `fase1-2026-09-01` están incluidos en este repositorio. [Datos de entrada](../../data/source/) · [Manifiesto](../../scripts/data_acquisition/manifest.json)

## Procedencia del corpus

La adquisición inicial seleccionó páginas públicas con letras y una relación identificable con los clubes de interés. Se registraron títulos, transcripciones, direcciones de publicación y contexto editorial cuando aportaba información comprobable. De **610 capturas**, la integración eliminó **10 coincidencias canónicas exactas** dentro de un mismo club y conservó **600 registros**. Los casos de similitud, segmentación o asociación quedaron marcados para revisión. [Fuentes revisadas](../../data/source/fuentes_revisadas.csv) · [Bitácora de duplicados exactos](../../data/source/duplicados_exactos.csv)

| Procedencia de las letras | Registros | Porcentaje sobre 600 | Consideración |
| --- | ---: | ---: | --- |
| Barrabrava.net | 388 | 64,7 % | Principal fuente del corpus. |
| FanChants | 176 | 29,3 % | Algunas páginas aportan contexto editorial. |
| Attake Massivo Pasto & La Banda Tricolor | 18 | 3,0 % | Los bloques proceden de una página con varias letras. |
| Fortaleza Leoparda (4mg) | 18 | 3,0 % | El sitio está asociado con Atlético Bucaramanga. |

DIMAYOR delimita el universo de referencia. El catálogo de clubes reúne el desempeño entre 2021-II y 2026-I, la asistencia observada en 2025 y los seguidores de Instagram al corte. Las columnas `ref_*` identifican qué referencia respalda cada familia de atributos. [Reglamento de Liga BetPlay 2026](https://dimayor.com.co/wp-content/uploads/2026/01/REGLAMENTO-LIGA-2026-V11-1.pdf) · [Inventario bibliográfico](../../data/source/bibliografia_apa7.csv)

```mermaid
flowchart LR
    A["Páginas públicas de letras"] --> B["Captura y deduplicación inicial"]
    B --> C["Ocho CSV incluidos en data/source"]
    D["DIMAYOR y fuentes de contexto"] --> C
    C --> E["Validación de huellas, esquemas y claves"]
    E --> F["Copias en data/raw y recibo JSON"]
```

## Archivos incluidos

Cada archivo tiene cabecera y separador de comas. Los ocho están codificados en UTF-8 con BOM. `letra_original` admite saltos de línea dentro de un solo campo CSV entrecomillado. Los diccionarios detallan el tipo lógico, el significado y los faltantes de cada campo. [Diccionarios de datos](data_dictionary.md)

| Archivo | Filas × columnas | Función en la entrega |
| --- | ---: | --- |
| [`canticos.csv`](../../data/source/canticos.csv) | 600 × 19 | Corpus de adquisición. |
| [`clubes.csv`](../../data/source/clubes.csv) | 20 × 30 | Universo 2026 y variables de contexto. |
| [`control_cobertura.csv`](../../data/source/control_cobertura.csv) | 20 × 8 | Cobertura y conciliación del conteo por club. |
| [`duplicados_exactos.csv`](../../data/source/duplicados_exactos.csv) | 10 × 8 | Trazabilidad de las coincidencias exactas excluidas en la adquisición. |
| [`fuentes_revisadas.csv`](../../data/source/fuentes_revisadas.csv) | 31 × 8 | Páginas candidatas de las fuentes adicionales y decisiones de inclusión. |
| [`cambios_identidad_clubes.csv`](../../data/source/cambios_identidad_clubes.csv) | 2 × 8 | Correspondencia de identidades históricas con el universo 2026. |
| [`bibliografia_apa7.csv`](../../data/source/bibliografia_apa7.csv) | 75 × 6 | Referencias, fechas de consulta y datos respaldados. |
| [`decisiones_revision_fase2.csv`](../../data/source/decisiones_revision_fase2.csv) | 57 × 14 | Bitácora de decisiones disponible para la fase de preprocesamiento. |

## Carga y validación

Desde la raíz del repositorio, ejecuta el cargador con Python 3.11 o posterior. Usa la biblioteca estándar y lee los archivos locales, por lo que puede ejecutarse sin conexión.

```bash
python3 scripts/data_acquisition/main.py
```

| Elemento | Ruta o regla |
| --- | --- |
| Punto de entrada | [`scripts/data_acquisition/main.py`](../../scripts/data_acquisition/main.py) |
| Contrato de entrada | [`manifest.json`](../../scripts/data_acquisition/manifest.json), con versión del corte, huellas SHA-256, tamaños, cabeceras y conteos esperados. |
| Entrada predeterminada | [`data/source/`](../../data/source/), que contiene los ocho CSV incluidos en el repositorio. |
| Entrada alternativa | Una carpeta local con los mismos ocho archivos mediante `--origen-local`. Se aplica el mismo contrato. |
| Copias verificadas | `data/raw/<archivo>.csv`, con los bytes de la entrada. |
| Recibo de ejecución | `data/carga_fase1.json`, con dimensiones, huellas y controles agregados. |

La carga verifica las ocho huellas, cabeceras y dimensiones. Comprueba los identificadores, la procedencia y la fecha de consulta de los cánticos, y concilia las claves `club_id` con el catálogo y la cobertura. Las copias de `data/raw/` y el recibo son resultados locales excluidos de Git.

> [!IMPORTANT]
> `letra_original` es evidencia documental. La fase 2 aplica la limpieza y las decisiones de curaduría sobre una copia de trabajo. Cada texto conserva su URL y fecha de consulta.

## Evidencia del corte

| Control | Resultado esperado del corte incluido |
| --- | --- |
| Huellas, cabeceras y dimensiones | **8 de 8** CSV cumplen el manifiesto. |
| Identificadores y procedencia | **600** IDs y **600** URL únicas en el corpus. |
| Integración con clubes | **600 de 600** cánticos con `club_id` válido. La cobertura concilia en los **20** clubes de referencia. |
| Texto y cobertura | **33.077** palabras declaradas y **17 de 20** clubes con registros. |
| Banderas de calidad | **88** registros para revisión de similitud (67), segmentación (18) o asociación (3). |
| Sin letras localizadas | Águilas Doradas, Fortaleza CEIF y Llaneros FC. |

<details>
<summary>Cómo interpretar la cobertura y las banderas</summary>

- La proporción `17/20` mide presencia en la recopilación. La frecuencia de cada club depende del material digital disponible y de las fuentes consultadas.
- Las 88 banderas preservan observaciones para la curaduría. El corpus adquirido conserva los registros marcados.
- Una frecuencia igual a cero describe la disponibilidad de textos en el corte. El catálogo preserva las filas de los clubes sin letras localizadas.

</details>

## Fase 2: datos de trabajo

La unidad analítica es un cántico conservado después de aplicar la revisión de fuentes. `cantico_id` identifica cada texto y `club_id` enlaza su asociación analítica con el catálogo de clubes. El alcance del corte sigue siendo **20 clubes de referencia**, de los cuales **17** tienen textos. El resultado preparado tiene **566 filas y 60 columnas**. [Controles de ejecución](evidencia_fase2/metricas.json)

### Entradas y reglas de curaduría

| Entrada | Clave | Uso en la fase 2 |
| --- | --- | --- |
| [`canticos.csv`](../../data/source/canticos.csv) | `cantico_id` | Letra original, club registrado, título, fuente, URL, fecha y marcas de adquisición. |
| [`clubes.csv`](../../data/source/clubes.csv) | `club_id` | Catálogo completo para contextualizar el texto y medir cobertura, incluidos los clubes con cero registros. |
| [`decisiones_revision_fase2.csv`](../../data/source/decisiones_revision_fase2.csv) | `revision_id` | Bitácora cerrada para decidir sobre similitud, segmentación y asociación. |
| [Corpus oficial de stopwords de NLTK](https://github.com/nltk/nltk_data/blob/550b6625bcef1f2abff2ff770a5a0d272c9c6b2a/packages/corpora/stopwords.zip) | `stopwords/spanish` dentro de `stopwords.zip` | NLTK descarga la revisión fijada y valida el SHA-256 del archivo. El lector español devuelve 313 formas. |

El preprocesamiento compara las tres entradas del corpus con las huellas, cabeceras y dimensiones del manifiesto de adquisición. Valida identificadores únicos, integridad con el catálogo, decisiones cerradas y pertenencia del texto canónico al grupo revisado. Interrumpe la ejecución ante acciones desconocidas, identificadores inexistentes, exclusiones incompatibles o huellas discrepantes. [Preprocesamiento](../../scripts/preprocessing/main.py) · [Manifiesto de adquisición](../../scripts/data_acquisition/manifest.json)

| Acción | Regla aplicada | Casos |
| --- | --- | ---: |
| `conservar_uno` | Mantener el ID canónico indicado y registrar las copias excluidas. Uno de los grupos contiene tres registros. | 33 |
| `conservar_ambos` | Mantener el grupo completo cuando las versiones revisadas conservan una diferencia relevante. | 2 |
| `segmentacion_correcta` | Mantener el bloque original como unidad independiente. | 18 |
| `confirmar_club` | Conservar la asociación del catálogo. | 3 |
| `reasignar_club` | Actualizar la asociación analítica y preservar la clave original. | 1 |

`CAN0352` pasó de `CLU014` (Independiente Santa Fe) a `CLU008` (Cúcuta Deportivo). El valor de `equipo_mencionado_fuente` conserva la atribución de la página. Las dos revisiones vinculadas a la fila quedan en `revision_ids_aplicadas`.

### Transformaciones y faltantes

1. **Conservación de la evidencia.** `letra_original`, su título y los campos de procedencia se trasladan a la copia de trabajo. Se verifica la igualdad carácter por carácter de la letra y se concilia su conteo original de palabras.
2. **Normalización contextual.** `texto_modelo` decodifica HTML, aplica Unicode NFC, retira caracteres invisibles y normaliza espacios y saltos. Se retiran instrucciones editoriales como `bis`, `coro`, `se repite` y `×2`. Las líneas cantadas que ya están escritas, las tildes, las negaciones y la puntuación se conservan. Diez equivalencias explícitas reconstruyen 27 grafías censuradas. Las formas desconocidas quedan marcadas para revisión.
3. **Vista léxica.** `RegexpTokenizer` de NLTK 3.9.2 aplica `\w+(?:['’*]+\w+)*`. `texto_lexico_filtrado` regulariza la caja mediante `casefold`, descarta tokens de un carácter o sin letras y usa el inventario español de NLTK. El filtro protege `no`, `ni`, `nunca`, `jamás`, `jamas`, `sin` y `tampoco`. Se aplica exclusivamente a la exploración léxica. [Inventario NLTK fijado](https://github.com/nltk/nltk_data/blob/550b6625bcef1f2abff2ff770a5a0d272c9c6b2a/packages/corpora/stopwords.zip)
4. **Datos faltantes.** Los campos núcleo deben estar completos. Las fechas de publicación, el contexto editorial y la asistencia ausente se conservan vacíos. El EDA usa pares válidos para las asociaciones. Un cero en cobertura indica ausencia de letras en la recopilación y se registra a partir del catálogo de clubes.
5. **Controles del resultado.** Se comprueban el cierre de conteos, la unicidad, la conservación de las letras, la normalización NFC y la ausencia de marcas editoriales residuales y duplicados canónicos dentro de un club. El estado `apto_inferencia` solo documenta que el texto pasó esta preparación técnica.

### Variables de la salida analítica

Los 19 campos de adquisición y su semántica están descritos en los [diccionarios](data_dictionary.md). En el corpus preparado, `club_id` representa el club analítico y `club_id_original` registra el valor de entrada. Las variables incorporadas se agrupan así:

| Familia | Variables | Tipo, escala y lectura |
| --- | --- | --- |
| Auditoría | `club_id_original`, `revision_ids_aplicadas`, `estado_curacion_fase2`, `club_reasignado_fase2` | Código, lista separada por barra vertical, categoría y booleano. Un historial vacío indica que el registro conservado carece de revisión asociada. |
| Contexto de clubes | `nombre_corto`, `ciudad_sede`, `region`, `titulos_liga_hasta_2026_I`, `promedio_asistencia_2025`, `seguidores_instagram` | Texto y conteos. La asistencia expresa espectadores por partido observado y admite faltantes. |
| Longitud y tipos | `n_tokens`, `n_tipos`, `n_tokens_lexicos`, `proporcion_tokens_lexicos`, `n_caracteres`, `n_lineas`, `tokens_por_linea` | Enteros y razones derivados de la letra original. Los tipos se cuentan tras `casefold` y las líneas por saltos registrados. |
| Diversidad y estilo | `ttr`, `mattr_25`, `proporcion_lineas_repetidas`, `exclamaciones_por_100_tokens`, `proporcion_tokens_mayusculas`, `alargamientos_por_1000_tokens` | TTR es tipos/tokens. MATTR promedia esa razón en ventanas de 25 tokens, o en todo el texto si es más corto. Las proporciones se expresan en 0–1. Las tasas de exclamación y alargamiento indican su denominador. |
| Stopwords | `n_stopwords_nltk`, `n_stopwords_efectivas`, `n_negaciones_preservadas`, `n_tokens_otros_excluidos`, `proporcion_stopwords_nltk`, `proporcion_stopwords_efectivas`, `proporcion_negaciones` | Conteos y fracciones de la letra original. Las formas efectivamente filtradas excluyen las negaciones protegidas. Otros excluidos corresponden a las reglas de longitud o presencia de letras. |
| Limpieza editorial | `n_marcadores_editoriales`, `n_tokens_sin_marcadores`, `n_tokens_marcadores_eliminados`, `n_reemplazos_asterisco_aplicados`, `delta_tokens_equivalencias`, `formas_asterisco_pendientes` | Conteos de marcas y tokens, diferencia de conteo con signo y lista de formas pendientes. |
| Vistas preparadas | `texto_modelo`, `texto_lexico_filtrado`, `n_tokens_modelo`, `n_tokens_lexicos_filtrados`, `apto_inferencia` | Texto contextual, texto para conteos léxicos, sus longitudes y booleano de preparación. |

### Salidas y reproducción

```bash
poetry install
poetry run python -m scripts.preprocessing.main
poetry run python -m scripts.eda.main
```

Los CSV de trabajo se escriben con cabecera, separador de coma, UTF-8 con BOM, salto LF y comillas para campos multilínea. El recibo y el informe de métricas usan JSON UTF-8. El EDA verifica las huellas y dimensiones de las salidas antes de analizarlas. Las figuras se generan en PNG. [Código de EDA](../../scripts/eda/main.py) · [Figuras y evidencia](evidencia_fase2/)

| Ruta de salida | Dimensiones | Contrato |
| --- | ---: | --- |
| `data/fase2/corpus_preparado_fase2.csv` | 566 × 60 | Un registro por `cantico_id` con letra, procedencia, club original y analítico, descriptores y vistas derivadas. |
| `data/fase2/registros_excluidos_fase2.csv` | 34 × 6 | ID excluido, club original, fuente, URL, revisión e ID canónico conservado. |
| `data/fase2/bitacora_aplicacion_decisiones_fase2.csv` | 57 × 10 | Una fila por revisión, con tipo, acción, IDs vinculados, clave canónica o corregida, exclusiones y resultado. |
| `data/fase2/clubes_contexto_fase2.csv` | 20 × 9 | Clave, nombre, ciudad, región, títulos, asistencia, seguidores y conteos adquirido y preparado. |
| `data/fase2/preprocesamiento.json` | Un recibo | Versión, huellas de insumos y salidas, dimensiones, agregados de limpieza y validaciones ejecutadas. |
| `data/fase2/recursos_nltk/corpora/stopwords.zip` | Un ZIP | Caché del corpus oficial. El recibo registra la versión de NLTK, la revisión del corpus y su SHA-256. |
| `data/fase2/eda/` | Un JSON y seis PNG | Estadísticas y figuras generadas. La [evidencia publicada](evidencia_fase2/) contiene resultados agregados. |

Los resultados de trabajo se regeneran en `data/fase2/`. El primer uso requiere acceso a PyPI para la instalación y a los datos oficiales de NLTK para descargar el recurso. Las ejecuciones posteriores reutilizan la caché verificada. El análisis consume `letra_original` para estudiar estructura y procedencia. Las frecuencias y los términos distintivos se calculan sobre la vista léxica preparada. [Cuaderno ejecutado](../../scripts/eda/EDA.ipynb)

## Corte de modelamiento

La fase 3 aplica una bitácora adicional sobre los 566 textos preparados. Conserva **550 cánticos** con el mismo identificador, letra normalizada y procedencia. El archivo `indice.csv` fija la posición de cada texto en las matrices. Las matrices y las salidas semánticas se documentan con sus reglas y unidades en el reporte del modelo. [Decisiones de similitud](../../data/modeling/decisiones_similitud.csv) · [Contrato de las salidas de modelamiento](../modeling/model_report.md#reproducción)
