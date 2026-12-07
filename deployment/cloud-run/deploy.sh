#!/usr/bin/env bash
# Despliegue opcional de una revisión. El modo por defecto solo imprime.
set -euo pipefail

modo=${1:---plan}
inicial=${2:-}
if [[ $# -gt 2 || ( "$modo" != --plan && "$modo" != --apply ) || ( -n "$inicial" && "$inicial" != --initial ) ]]; then
  printf 'Uso: bash deployment/cloud-run/deploy.sh [--plan|--apply] [--initial]\n' >&2
  exit 2
fi

: "${GCP_PROJECT:?Defina el proyecto de Google Cloud}"
: "${TDSP_IMAGE:?Defina la URI de la imagen publicada con digest SHA-256}"
: "${GCP_SERVICE_ACCOUNT:?Defina la cuenta de servicio de ejecución}"
: "${TDSP_KEY_SECRET:?Defina el nombre del secreto en Secret Manager}"
: "${TDSP_KEY_SECRET_VERSION:?Fije una versión numérica del secreto}"
region=${GCP_REGION:-us-central1}
servicio=${TDSP_SERVICE:-canticos-bge}

if [[ ! "$servicio" =~ ^[a-z]([a-z0-9-]{0,47}[a-z0-9])?$ ]]; then
  printf 'Indique un nombre de servicio válido de hasta 49 caracteres.\n' >&2
  exit 2
fi
if [[ ! "$TDSP_IMAGE" =~ ^[a-z0-9][a-z0-9.-]*/[A-Za-z0-9_./-]+@sha256:[0-9a-f]{64}$ ]]; then
  printf 'TDSP_IMAGE debe ser una URI de registro fijada por digest SHA-256.\n' >&2
  exit 2
fi
if [[ ! "$TDSP_KEY_SECRET" =~ ^[A-Za-z0-9_-]+$ || ! "$TDSP_KEY_SECRET_VERSION" =~ ^[1-9][0-9]*$ ]]; then
  printf 'Indique un ID de secreto del proyecto y una versión numérica explícita.\n' >&2
  exit 2
fi

comando=(
  gcloud run deploy "$servicio"
  "--project=$GCP_PROJECT" "--region=$region" "--image=$TDSP_IMAGE"
  "--service-account=$GCP_SERVICE_ACCOUNT" --no-allow-unauthenticated --invoker-iam-check
  --port=8080 --cpu=4 --memory=8Gi --concurrency=1 --min=0 --max=3
  --timeout=180s --cpu-throttling --no-cpu-boost
  --tag=candidate
  "--set-secrets=TDSP_API_KEY=$TDSP_KEY_SECRET:$TDSP_KEY_SECRET_VERSION"
  --set-env-vars=TDSP_TORCH_THREADS=4,TDSP_LOTE_PARES=16
  --startup-probe=httpGet.path=/readyz,httpGet.port=8080,periodSeconds=10,timeoutSeconds=3,failureThreshold=24
  --liveness-probe=httpGet.path=/healthz,httpGet.port=8080,periodSeconds=30,timeoutSeconds=3,failureThreshold=3
)
if [[ -z "$inicial" ]]; then
  comando+=(--no-traffic)
fi

if [[ "$modo" == --apply ]]; then
  if [[ "$inicial" == --initial ]]; then
    existente=$(gcloud run services list "--project=$GCP_PROJECT" "--region=$region" \
      "--filter=metadata.name=$servicio" --format='value(metadata.name)')
    if [[ -n "$existente" ]]; then
      printf 'El servicio ya existe. Ejecute sin --initial para conservar el tráfico actual.\n' >&2
      exit 2
    fi
  fi
  exec "${comando[@]}"
fi
printf '%q ' "${comando[@]}"
printf '\n'
