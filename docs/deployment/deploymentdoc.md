# Despliegue de BGE-M3 zero-shot

**Fase 4 · Team Data Science Process · entrega del 17 de diciembre de 2026**

[Contrato](#contrato-del-servicio) · [Ejecución local](#ejecución-local) · [Verificación](#verificación) · [Ruta a producción](#ruta-opcional-a-producción) · [Infraestructura y costos](infrastructure.md)

La entrega empaqueta la configuración NLI seleccionada en la fase 3 como un servicio HTTP en contenedor OCI. **El estado de esta entrega es preparación y validación local.** La ruta de Cloud Run documenta una puesta en producción futura y requiere un proyecto y recursos autorizados. [Reporte de selección](../modeling/model_report.md#selección-de-modelos)

| Componente | Responsabilidad |
| --- | --- |
| [API en FastAPI](../../src/canticos_futbol/deployment/api.py) | Contrato, clave de acceso, validación, estados de salud y control de concurrencia. |
| [Adaptador del modelo](../../src/canticos_futbol/deployment/modelo.py) | Carga única, inicialización en CPU, inferencia zero-shot y agrupación por dimensión. |
| [Motor de fase 3](../../src/canticos_futbol/models/inferencia.py) | Tokenización, corte por versos, agrupación de pares por longitud, softmax y agregación. |
| [Imagen OCI](../../Dockerfile) y [Compose](../../compose.yaml) | Entorno reproducible y ejecución local en loopback. |
| [Adaptador de Cloud Run](../../deployment/cloud-run/deploy.sh) | Comando para crear el servicio o actualizarlo mediante una revisión candidata, con planificación local. |
| [Verificador](../../scripts/deployment/verificar.py) y [pruebas de contrato](../../tests/deployment/test_api.py) | Paridad con el corte de referencia y manejo de entradas inválidas o saturación. |

## Contrato del servicio

| Decisión | Configuración desplegable |
| --- | --- |
| Modelo | `MoritzLaurer/bge-m3-zeroshot-v2.0`, revisión `9abf1c8aaeb82a2447809c20753ed0b106b76652`. |
| Formulación | `B_hipotesis`, las 33 hipótesis explícitas aprobadas. |
| Dimensiones | 12 etiquetas emocionales, 6 de identidad, 7 de rivalidad y 8 de función. |
| Regla | Softmax de implicación frente al resto, por par premisa–hipótesis. |
| Texto largo | Ventana de 512 posiciones. Se reserva espacio para la hipótesis y se corta en límites de verso cuando es posible. El máximo entre fragmentos define la puntuación de cada etiqueta. |
| Activación | Puntuación ≥ 0,50. Se entregan las 33 puntuaciones continuas y sus indicadores de activación. El umbral es el evaluado en fase 3. |

La revisión y la taxonomía se leen de la configuración de la fase 3. Además de la revisión, la respuesta incluye una huella SHA-256 de las hipótesis serializadas en su orden original como JSON compacto UTF-8. Los puntajes representan implicación estimada para cada hipótesis. Pueden coexistir varias etiquetas, incluidas señales aparentemente opuestas. [Configuración fijada](../../data/modeling/configuracion.json) · [Alcance de la evaluación semántica](../modeling/model_report.md#evaluación-sin-un-conjunto-etiquetado)

### Rutas y límites

| Método y ruta | Clave de la API | Respuesta exitosa |
| --- | --- | --- |
| `GET /healthz` | — | Proceso activo. |
| `GET /readyz` | — | Modelo cargado y calentado, con revisión. |
| `GET /v1/modelo` | Bearer | Modelo, revisión, regla, formulación y huella. |
| `POST /v1/clasificar` | Bearer | Un resultado por texto, en el orden de entrada. |
| `GET /docs` y `GET /openapi.json` | — | Consola y especificación del contrato. |

El cuerpo `application/json` contiene un único campo `textos` con entre **1 y 8** letras. Cada letra admite hasta **4.000 caracteres**. El cuerpo admite **64 KiB** y el trabajo máximo es **8 fragmentos** en total, equivalentes a 264 pares de inferencia. Las letras deben tener el formato analítico `texto_modelo`. Conserve saltos de línea, mayúsculas y negaciones. Para obtener esa vista del corpus, use el preprocesamiento publicado. [Preparación de textos](../data/data_definition.md#fase-2-datos-de-trabajo)

La respuesta incluye `modelo` y `resultados`. Cada resultado tiene un `indice` desde cero, el número de `fragmentos` y las cuatro listas de `dimensiones`. Cada elemento de una dimensión incluye `etiqueta`, `puntuacion` y `activa`. La respuesta omite la letra de entrada.

| Código | Causa | Acción del cliente |
| --- | --- | --- |
| 401 | Clave ausente o inválida. | Revisar la credencial en el entorno o gestor de secretos. |
| 413 | Cuerpo o presupuesto de fragmentos excedido. | Reducir el lote de letras. |
| 415 | Tipo de contenido distinto de JSON. | Enviar `Content-Type: application/json`. |
| 422 | JSON o texto inválido, o texto sin subpalabras. | Corregir la entrada. |
| 429 | La instancia tiene una inferencia en curso. | Respetar `Retry-After`, aplicar espera incremental y limitar los reintentos. |
| 503 | Motor no disponible o límite del servidor HTTP. | Consultar salud y disponibilidad. Reintentar con espera si persiste y el servicio responde. |
| 504 | La pasarela agotó su tiempo de espera. | Reducir el lote y espaciar los reintentos. |

La clasificación es una operación repetible y sin persistencia. Un tiempo de espera agotado en el cliente puede coincidir con una inferencia todavía en curso. Limite reintentos y concurrencia desde el cliente para evitar duplicar trabajo.

## Ejecución local

### Con Docker Compose

Se requiere Docker con Compose, acceso al registro público de Python, PyPI, PyTorch y Hugging Face durante la construcción, y capacidad local para **4 vCPU**, **8 GiB de memoria** y **8 GiB de disco libre** como punto de partida. El contenedor se construye con Python 3.12 y funciona en Linux amd64 y arm64 con sus ruedas de CPU fijadas.

Desde la raíz del repositorio, genere una clave efímera para su sesión de prueba y mantenga el entorno para invocar el servicio.

```bash
export TDSP_API_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:8080/readyz
```

Espere a que el estado sea saludable antes de enviar inferencias. Compose publica el puerto únicamente en loopback. El contenedor usa un usuario sin privilegios, raíz de solo lectura en Compose y dependencias separadas del entorno de experimentación. Los pesos se incluyen en la imagen y el proceso arranca en modo sin conexión.

<details>
<summary><strong>Ejecutar sin Docker con Poetry</strong></summary>

```bash
poetry install --with modelamiento,despliegue
poetry run python -m scripts.deployment.preparar_modelo
export TDSP_API_KEY="$(poetry run python -c 'import secrets; print(secrets.token_urlsafe(32))')"
HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 TOKENIZERS_PARALLELISM=false \
  poetry run uvicorn canticos_futbol.deployment.api:app \
    --host 127.0.0.1 --port 8080 --workers 1 --limit-concurrency 32 \
    --no-access-log --no-proxy-headers
```

Si ya tiene la revisión en caché, utilice `preparar_modelo --solo-local` para verificarla. Use la misma clave en el cliente de prueba. La descarga usa seis archivos con huellas fijadas y trae la ficha del modelo cuando está disponible en la descarga. [Script de preparación](../../scripts/deployment/preparar_modelo.py)

</details>

### Primera solicitud

Este ejemplo imprime la revisión y las etiquetas activas para una letra ilustrativa. Funciona en la misma sesión donde se generó la clave, con el servicio levantado.

```python
import json
import os
from urllib.request import Request, urlopen

entrada = {"textos": ["Te seguimos en las buenas y en las malas.\nVamos a alentar al equipo."]}
peticion = Request(
    "http://127.0.0.1:8080/v1/clasificar",
    data=json.dumps(entrada, ensure_ascii=False).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.environ['TDSP_API_KEY']}",
    },
)
with urlopen(peticion, timeout=175) as respuesta:
    salida = json.load(respuesta)

print(salida["modelo"]["revision"])
for dimension, etiquetas in salida["resultados"][0]["dimensiones"].items():
    print(dimension, [e["etiqueta"] for e in etiquetas if e["activa"]])
```

También puede usar `http://127.0.0.1:8080/docs`. Inspeccione primero `/v1/modelo` y confirme la revisión. Al finalizar la prueba con Compose, ejecute `docker compose down`.

### Configuración

| Variable | Valor | Uso |
| --- | --- | --- |
| `TDSP_API_KEY` | Obligatoria. De 32 a 128 caracteres ASCII alfanuméricos o `._~-`. | Clave del consumidor, inyectada al proceso. Una configuración ausente o inválida impide el arranque. |
| `TDSP_TORCH_THREADS` | 4, rango 1–32. | Hilos de CPU del motor. Ajústelo a la cuota de la instancia. |
| `TDSP_LOTE_PARES` | 16, rango 1–32. | Pares por pasada del modelo. Aumentarlo puede aumentar el consumo de memoria. |
| `TDSP_PUERTO_LOCAL` | 8080. | Puerto del host en Compose. El puerto interno es 8080. |
| `HF_HOME` | Caché habitual en Poetry y `/opt/huggingface` en la imagen. | Ubicación del artefacto local. Defina la misma caché en preparación e inferencia. |
| `TDSP_ID_TOKEN` | Solo para verificar una instancia Cloud Run protegida por IAM. | Token de identidad del invocador. Se pasa en una cabecera separada de la clave de la API. |

## Verificación

La revisión y las hipótesis están fijadas. La comprobación contra la fase 3 usa tres letras de longitud corta, mediana y máxima, con **99 comparaciones por lote** y tolerancia absoluta de `1e-4`. Comprueba el orden, las 33 etiquetas por letra, la igualdad exacta de activaciones y al menos un texto fragmentado. Las pruebas de contrato aíslan el control de acceso, validación, límite de carga y concurrencia. [Evidencia de validación local](evidencia/validacion.json)

| Validación local | Resultado observado |
| --- | --- |
| Contrato HTTP | 5 pruebas correctas. |
| Paridad en macOS arm64 | 3 repeticiones de 99 puntuaciones. Delta máximo `2,21e-6`, activaciones idénticas y fragmentos 1 / 1 / 2. |
| Paridad en contenedor Linux arm64 | 3 repeticiones de 99 puntuaciones. Delta máximo `5,96e-6`, activaciones idénticas y fragmentos 1 / 1 / 2. |
| Contenedor Linux arm64 sin red | 33 etiquetas en una solicitud válida. HTTP 401 sin clave y 413 al exceder el presupuesto de fragmentos. |
| Contenedor Linux amd64 con Rosetta | 99 puntuaciones comparadas, delta máximo `3,81e-6` y activaciones idénticas. En una prueba sin red, una letra devolvió HTTP 200 con las 33 etiquetas y la solicitud sin clave recibió HTTP 401. |
| Adaptador cloud | Planes generados localmente para primera instalación y actualización. Pruebas con `gcloud` simulado y rechazo de imagen sin digest o secreto sin versión numérica. |

Con el servicio en ejecución y la clave en el entorno, regenere los datos si falta el corte local y ejecute:

```bash
poetry install --with despliegue
poetry run python -m scripts.preprocessing.main
poetry run python -m scripts.features.main
poetry run python -m unittest discover -s tests/deployment -v
poetry run python -m scripts.deployment.verificar --repeticiones 3
```

El verificador efectúa solicitudes HTTP reales al contenedor o proceso. La prueba de paridad verifica que el servicio reproduzca las puntuaciones del corte elegido. La calidad semántica y su alcance están documentados en la fase 3.

## Ruta opcional a producción

La infraestructura de referencia usa Cloud Run en `us-central1` y Artifact Registry en la misma región. Se asume un proyecto de facturación autorizado, APIs habilitadas, un repositorio de registro existente, una cuenta de servicio de ejecución, permiso de despliegue y un secreto versionado. El comando opera sobre un servicio dedicado. La administración del proyecto y de IAM se describe en el [documento de infraestructura](infrastructure.md#supuestos-y-accesos).

### Construir y preparar una revisión

1. Exporte `GCP_PROJECT` y defina `GCP_REGISTRY_REPOSITORY` con el repositorio autorizado de Artifact Registry. Construya **Linux amd64** desde un árbol limpio. Use una etiqueta trazable y resuelva el digest publicado para fijarlo como entrada del adaptador.

   ```bash
   export GCP_REGION="${GCP_REGION:-us-central1}" TDSP_SERVICE="${TDSP_SERVICE:-canticos-bge}"
   REGISTRY_HOST="$GCP_REGION-docker.pkg.dev"
   IMAGE_TAG="$REGISTRY_HOST/$GCP_PROJECT/$GCP_REGISTRY_REPOSITORY/canticos-bge:$(git rev-parse --short HEAD)"
   gcloud auth configure-docker "$REGISTRY_HOST"
   docker buildx build --platform linux/amd64 --target servicio --tag "$IMAGE_TAG" --push .
   DIGEST="$(gcloud artifacts docker images describe "$IMAGE_TAG" \
     --project "$GCP_PROJECT" --format='value(image_summary.digest)')"
   export TDSP_IMAGE="${IMAGE_TAG%:*}@$DIGEST"
   ```

2. Exporte `GCP_SERVICE_ACCOUNT`, `TDSP_KEY_SECRET` y `TDSP_KEY_SECRET_VERSION`. Use el correo de la cuenta de ejecución, el identificador del secreto y su versión numérica en el proyecto. Revise el plan localmente. Aplique la ruta que corresponda al estado del servicio solo en el entorno autorizado.

   **Primera instalación.** Use `--initial` para crear el servicio. El adaptador comprueba si el nombre ya existe antes de desplegar. La primera revisión recibe el tráfico de la URL base. Mantenga el acceso IAM limitado al verificador hasta aprobar la revisión.

   ```bash
   bash deployment/cloud-run/deploy.sh --plan --initial
   bash deployment/cloud-run/deploy.sh --apply --initial
   ```

   **Actualización.** El adaptador conserva la autenticación IAM, etiqueta la revisión como `candidate` y mantiene el tráfico normal en las revisiones existentes. Ejecute los cambios de un mismo servicio de forma secuencial.

   ```bash
   bash deployment/cloud-run/deploy.sh --plan
   bash deployment/cloud-run/deploy.sh --apply
   ```

3. Consulte las revisiones, las URL de etiqueta y la asignación de tráfico.

   ```bash
   gcloud run services describe "$TDSP_SERVICE" --project "$GCP_PROJECT" \
     --region "$GCP_REGION" --format='yaml(status.url,status.traffic)'
   ```

   Use la URL etiquetada como `CANDIDATE_URL` y la URL base como `SERVICE_URL`. Para un invocador con cuenta de servicio y permiso de impersonación, obtenga un token de identidad con audiencia de la URL base. Inyecte también la clave de aplicación para el verificador.

   ```bash
   export TDSP_ID_TOKEN="$(gcloud auth print-identity-token \
     --impersonate-service-account="$INVOKER_SA" --audiences="$SERVICE_URL" --include-email)"
   poetry run python -m scripts.deployment.verificar --url "$CANDIDATE_URL" --repeticiones 3
   unset TDSP_ID_TOKEN
   ```

   Cloud Run valida `X-Serverless-Authorization` y la API valida `Authorization: Bearer`. Ambos controles se usan para verificar la candidata. [Autenticación servicio a servicio](https://cloud.google.com/run/docs/authenticating/service-to-service)

### Promoción y reversión

Registre el digest, la revisión candidata, la versión del secreto y, cuando exista, la revisión estable. Tras verificar disponibilidad, paridad y un lote representativo, habilite a los consumidores de la primera instalación mediante IAM. En una actualización, asigne tráfico a la candidata validada. Si se degrada la disponibilidad o la latencia, reasigne el tráfico a la revisión estable anterior.

```bash
# Promoción
gcloud run services update-traffic "$TDSP_SERVICE" --project "$GCP_PROJECT" \
  --region "$GCP_REGION" --to-revisions "$REVISION_VALIDADA=100"

# Reversión
gcloud run services update-traffic "$TDSP_SERVICE" --project "$GCP_PROJECT" \
  --region "$GCP_REGION" --to-revisions "$REVISION_ESTABLE=100"
```

Conserve la imagen y la versión del secreto que usa la revisión estable durante el periodo de reversión. Consulte métricas, alertas, costos y operación en [Infraestructura](infrastructure.md). [Gestión de revisiones y tráfico](https://cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration)
