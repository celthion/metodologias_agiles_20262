# Infraestructura de inferencia

**Fase 4 · BGE-M3 zero-shot · referencia de producción**

[Arquitectura](#arquitectura) · [Supuestos](#supuestos-y-accesos) · [Capacidad](#capacidad-y-escalamiento) · [Costos](#estimación-de-costos) · [Mantenimiento](#mantenimiento-y-operación)

## Arquitectura

```mermaid
flowchart LR
  C["Cliente autorizado"] -->|"HTTPS y clave de aplicación"| G["Pasarela / balanceador"]
  G -->|"HTTP en puerto 8080"| A["API en una réplica OCI"]
  A -->|"Lotes de pares NLI"| B["BGE-M3 en CPU"]
  I["Imagen por digest<br/>código y pesos verificados"] --> A
  S["Gestor de secretos<br/>versión fijada"] --> A
  A --> O["Métricas y registros sin letras"]
  G -->|"Escalamiento horizontal"| R["Réplicas idénticas"]
```

| Componente | Base portable | Referencia en Google Cloud |
| --- | --- | --- |
| Artefacto | Imagen OCI con código, configuración, entorno de runtime y pesos. | Artifact Registry regional, imagen **Linux amd64** fijada por digest. |
| Cómputo | CPU, proceso único, HTTP en `8080`, salud y disponibilidad. | Cloud Run, facturación por solicitudes, 4 vCPU y 8 GiB por instancia. |
| Acceso | HTTPS en una pasarela administrada y clave de aplicación en `Authorization`. | TLS y control IAM de invocación de Cloud Run, más la clave de aplicación. |
| Secretos | Inyección de `TDSP_API_KEY` antes de iniciar el contenedor. | Secret Manager con versión explícita, leída por la identidad de ejecución. |
| Datos | Inferencia síncrona y sin estado. El resultado regresa al cliente. | Instancias descartables, sin base de datos ni volumen persistente de aplicación. |
| Observabilidad | Salud, disponibilidad y registros a stdout/stderr. | Cloud Logging y métricas de Cloud Run por servicio y revisión. |

La imagen, el contrato HTTP y las pruebas se pueden usar en otros destinos que ejecuten OCI. El adaptador de Cloud Run concentra las opciones propias del proveedor. Se elige Cloud Run para demanda académica intermitente, escalamiento a cero y reversión por revisión. Una plataforma OCI gestionada o un entorno Kubernetes existente también puede usar la misma imagen, la configuración de CPU y RAM, la inyección del secreto y los endpoints de salud. [Código portable](../../Dockerfile) · [Adaptador de referencia](../../deployment/cloud-run/deploy.sh)

## Supuestos y accesos

Estos son supuestos para una **implementación futura**. La entrega se valida en local y el modo de planificación del adaptador funciona sin proyecto de Google Cloud ni clave real.

| Supuesto | Requisito para una ejecución futura |
| --- | --- |
| Proyecto y región | Proyecto de Google Cloud con facturación autorizada. Habilitar Cloud Run, Artifact Registry y Secret Manager. Ubicar el registro y el servicio en `us-central1` si se adopta el presupuesto de referencia. |
| Registro OCI | Repositorio privado de Artifact Registry. El publicador tiene escritura en ese repositorio y la identidad que importa la imagen tiene acceso de lectura. Mantener visibles el digest y el hash del código de cada versión. |
| Identidad de despliegue | Quien aplica el plan puede listar y desplegar servicios, gestionar IAM del servicio dedicado y usar la cuenta de ejecución (`roles/iam.serviceAccountUser` sobre esa cuenta). Coordinar con el administrador del proyecto cuando la gestión de IAM esté delegada. |
| Identidad de ejecución | Cuenta de servicio dedicada con `roles/secretmanager.secretAccessor` sobre el secreto. El modelo y las dependencias ya están en la imagen. |
| Invocación | El consumidor previsto tiene `roles/run.invoker` en el servicio y recibe una clave de aplicación por un canal autorizado. Usar identidad administrada para automatizaciones. Las pruebas de terminal por impersonación requieren permiso para emitir el token de identidad de la cuenta invocadora. |
| Clave de aplicación | **Se asume que el operador genera y distribuye la clave.** Para producción, guárdela en Secret Manager con una versión numérica y entregue el valor solo a consumidores autorizados. Para pruebas locales se genera una clave temporal. |
| Pesos públicos | La revisión publicada en Hugging Face es pública y sin acceso condicionado. La construcción usa descarga anónima. Cada uno de los seis archivos de inferencia se verifica por SHA-256. La ficha anuncia licencia MIT. |
| Conectividad y tratamiento | El equipo de construcción accede por TLS a Docker Hub, PyPI, PyTorch y Hugging Face. En ejecución, el modelo se lee de la imagen. Se presupone uso académico con letras públicas o autorizadas para procesar. |

El acceso por IAM autoriza al invocador a llegar al servicio. La clave de aplicación autentica el consumo de las rutas de modelo. El servicio limita el cuerpo y los fragmentos, valida el contrato y omite la letra de entrada de respuestas y registros. La pasarela termina TLS y permite aplicar cuotas si el número de consumidores aumenta. [Control IAM de Cloud Run](https://cloud.google.com/run/docs/securing/managing-access) · [Secretos en Cloud Run](https://cloud.google.com/run/docs/configuring/services/secrets) · [Licencia y revisión del modelo](https://huggingface.co/MoritzLaurer/bge-m3-zeroshot-v2.0/tree/9abf1c8aaeb82a2447809c20753ed0b106b76652)

## Capacidad y escalamiento

| Parámetro inicial | Valor y justificación |
| --- | --- |
| Runtime | Python 3.12, imágenes Linux arm64 para validación local y Linux amd64 para Cloud Run. Torch 2.9.1 CPU, Transformers 4.57.6 y demás versiones fijadas. |
| Recursos | **4 vCPU y 8 GiB por réplica** como punto de partida. BGE-M3 tiene 567,8 M de parámetros. El checkpoint ocupa aproximadamente 1,1 GiB y durante inferencia se suman pesos cargados, activaciones, tokenización y entorno. |
| Concurrencia | Una inferencia activa por réplica y un proceso para mantener una sola copia del modelo. La ruta de salud sigue disponible mientras un hilo ejecuta la inferencia. |
| Lotes | Hasta 8 textos y 8 fragmentos agregados por solicitud. Se agrupan pares por longitud, se rellenan dentro de cada lote de 16 y se reutiliza el motor calentado. |
| Escalamiento | **0–3 instancias** a nivel del servicio de referencia. Una réplica verifica la disponibilidad tras el calentamiento. Más capacidad se dimensiona con una prueba representativa y el presupuesto aprobado. |
| Inicio y tiempos | Startup HTTP en `/readyz` con presupuesto de hasta 240 s, liveness en `/healthz`, tiempo de solicitud de 180 s. Los límites contemplan la carga en frío y las letras largas. |
| Almacenamiento | La imagen ya contiene el checkpoint. Para construir localmente se recomiendan al menos 8 GiB libres por arquitectura para capas y el entorno de construcción. |

El lote de paridad de tres letras incluye la de mayor longitud del corte. Con cuatro hilos, la mediana de tres solicitudes fue **26,4 s en macOS** y **88,4 s en Linux arm64**. El contenedor arm64 alcanzó **3,54 GiB** de memoria pico y procesó una letra corta en **2,47 s** en una prueba aparte. En una ejecución por Rosetta, el contenedor Linux amd64 completó el lote de paridad en **164,7 s** y alcanzó **3,86 GiB**. Las mediciones corresponden al equipo de prueba y muestran la sensibilidad a la longitud y al entorno de ejecución. [Evidencia local](evidencia/validacion.json)

Antes de promover una revisión, mida arranque en frío, latencia caliente, memoria pico y tasa de 429/503/504 en el destino elegido. Ensaye peticiones de una letra, lotes variados, entradas en el límite de fragmentos y solicitudes concurrentes. Confirme que la carga admitida termina dentro del tiempo de espera con margen. Si hace falta, ajuste la capacidad, el límite de trabajo o el tiempo de solicitud y repita la verificación. [Límites de Cloud Run](https://cloud.google.com/run/quotas)

## Estimación de costos

**USD, estimación bruta para `us-central1` al 7 de diciembre de 2026.** Se usa la tarifa publicada por solicitudes con costo activo de **USD 0,000024 por vCPU·s**, **USD 0,0000025 por GiB·s** y **USD 0,40 por millón de solicitudes**. Con 4 vCPU y 8 GiB resulta **USD 0,000116 por segundo activo de una instancia**. Para los ejemplos se suman segundos calientes y tiempo de inicio atribuido a cada arranque. Son escenarios de planeación. [Precios de Cloud Run](https://cloud.google.com/run/pricing)

| Escenario mensual | Solicitudes | Media caliente asumida | Arranques supuestos de 20 s | Cómputo y solicitudes |
| --- | ---: | ---: | ---: | ---: |
| Prueba académica | 1.000 | 6 s | 100 | **USD 0,93** |
| Uso intermitente | 10.000 | 6 s | 500 | **USD 8,12** |
| Uso con lotes largos | 10.000 | 25 s | 500 | **USD 30,16** |
| Sensibilidad a lotes largos lentos | 10.000 | 90 s | 500 | **USD 105,56** |

Los cálculos excluyen cuota gratuita, descuentos, impuestos, transferencia, compilación remota y telemetría. La facturación depende del tiempo que cobre la plataforma y puede incluir apagado o redondeos. Con mínimo cero, el servicio puede quedar sin instancias facturables en ausencia de tráfico. Si se mantiene una instancia ociosa todo el mes, a la tarifa inactiva publicada el ejemplo de 730 horas suma cerca de **USD 78,84** para 4 vCPU y 8 GiB antes de uso activo. El límite de instancias controla capacidad simultánea. Gestione el gasto con alertas y revisión de consumo. [Detalles de facturación](https://cloud.google.com/run/docs/configuring/billing-settings)

| Costo complementario | Supuesto de planeación |
| --- | --- |
| Artifact Registry | Cerca de **USD 0,10 por GiB·mes** tras la franquicia de almacenamiento. Para 4 GiB facturables de capas retenidas, reserve aproximadamente **USD 0,40/mes** antes de ajustes. |
| Secret Manager | Cerca de **USD 0,06 por versión activa al mes** por encima de la franquicia. Accesos adicionales a **USD 0,03 por 10.000**, según las tarifas y cuotas de la cuenta. |
| Red, registros y operación | Presupuestar egreso y retención según volumen real. Los registros de aplicación conservan metadatos mínimos y se establece una política de retención del proyecto. Revisar el consumo después de la primera semana de uso. |

Fuentes de precios de los componentes adicionales. [Artifact Registry](https://cloud.google.com/artifact-registry/pricing) · [Secret Manager](https://cloud.google.com/secret-manager/pricing) · [Cloud Logging](https://cloud.google.com/stackdriver/pricing)

## Mantenimiento y operación

| Frecuencia | Responsable | Control verificable |
| --- | --- | --- |
| Por revisión | Ingeniería en ML | Registrar digest, revisión del modelo, versión del secreto y resultado de paridad. Verificar arranque en frío y ensayo de carga antes de promover. |
| Semanal durante uso | Ingeniería en ML | Revisar p50/p95, memoria, reinicios, 429/503 y costo. Ante saturación, reducir lote o distribuir demanda antes de aumentar instancias. |
| Mensual o ante aviso de dependencias | Ingeniería en ML | Revisar imagen base, versiones del entorno y huellas. Reconstruir con cambios fijados y repetir pruebas de contrato y paridad. Retener candidata y estable mientras se pueda revertir. |
| Ante rotación o pérdida de la clave | Ingeniería en ML y líder del proyecto | Crear una versión nueva del secreto y probar una revisión candidata. Coordinar el cambio de credencial de los consumidores con la promoción. Retirar la versión anterior al cerrar la ventana de reversión o revocarla de inmediato si se comprometió. |
| Ante cambio de hipótesis, umbral o modelo | Líder del proyecto | Tratarlo como cambio de comportamiento. Registrar nueva configuración y repetir la evaluación de modelamiento antes de liberar. |

**Diagnóstico de incidencias.** Si falla la disponibilidad, inspeccione el evento de inicio y valide arquitectura, secreto, RAM y hashes de la revisión. Si suben los 429, mida carga y concurrencia, revise reintentos y ajuste capacidad en función del presupuesto. Si cae la paridad, confirme modelo, revisión y huella de hipótesis. Use la revisión estable para recuperar servicio y registre la causa. [Procedimiento de promoción y reversión](deploymentdoc.md#promoción-y-reversión)
