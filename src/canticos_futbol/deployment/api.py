"""Servicio HTTP para el modelo zero-shot seleccionado."""

import asyncio
import hashlib
import hmac
import logging
import os
import re
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from canticos_futbol.deployment.modelo import MAX_FRAGMENTOS, METADATOS, Motor
from canticos_futbol.models.inferencia import LimiteFragmentos, TextoNoTokenizable

MAX_BYTES = 64 * 1024
MAX_TEXTOS = 8
MAX_CARACTERES = 4_000
FORMATO_CLAVE = re.compile(r"[A-Za-z0-9._~-]{32,128}")
BEARER = HTTPBearer(auto_error=False)
LOG = logging.getLogger("uvicorn.error")


def texto_valido(texto):
    if isinstance(texto, str):
        if not texto.strip():
            raise ValueError("Texto vacío.")
        texto.encode("utf-8")
    return texto


Texto = Annotated[str, Field(strict=True, min_length=1, max_length=MAX_CARACTERES), BeforeValidator(texto_valido)]


class Solicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")
    textos: Annotated[list[Texto], Field(min_length=1, max_length=MAX_TEXTOS)]


class Etiqueta(BaseModel):
    etiqueta: str
    puntuacion: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    activa: bool


class Dimensiones(BaseModel):
    emocional: list[Etiqueta]
    identidad: list[Etiqueta]
    rival: list[Etiqueta]
    funcion: list[Etiqueta]


class Resultado(BaseModel):
    indice: int
    fragmentos: int
    dimensiones: Dimensiones


class Modelo(BaseModel):
    modelo: str
    revision: str
    formulacion: str
    regla: str
    agregacion: str
    ventana: int
    umbral: float
    etiquetas: int
    sha256_hipotesis: str


class Respuesta(BaseModel):
    modelo: Modelo
    resultados: list[Resultado]


def entero_env(nombre, defecto, minimo, maximo):
    try:
        valor = int(os.getenv(nombre, str(defecto)))
    except ValueError:
        raise RuntimeError(f"{nombre} debe ser un entero.") from None
    if not minimo <= valor <= maximo:
        raise RuntimeError(f"{nombre} debe estar entre {minimo} y {maximo}.")
    return valor


def huella_clave(clave):
    return hashlib.sha256(clave.encode("ascii")).digest()


def autorizar(request, credencial):
    rechazada = HTTPException(401, "Se requiere una clave válida.", headers={"WWW-Authenticate": "Bearer"})
    if credencial is None or not FORMATO_CLAVE.fullmatch(credencial.credentials):
        raise rechazada
    if not hmac.compare_digest(request.app.state.clave_hash, huella_clave(credencial.credentials)):
        raise rechazada


async def leer_solicitud(request):
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(415, "Se requiere application/json.")
    contenido = bytearray()
    try:
        async for bloque in request.stream():
            if len(contenido) + len(bloque) > MAX_BYTES:
                raise HTTPException(413, "El cuerpo supera 64 KiB.")
            contenido.extend(bloque)
        return Solicitud.model_validate_json(contenido)
    except (ValidationError, ClientDisconnect):
        raise HTTPException(422, "Envíe un objeto con entre 1 y 8 textos válidos de hasta 4000 caracteres.") from None


def crear_app(cargar_motor=Motor):
    @asynccontextmanager
    async def vida(app):
        clave = os.getenv("TDSP_API_KEY", "")
        if not FORMATO_CLAVE.fullmatch(clave):
            raise RuntimeError("Inyecte TDSP_API_KEY con 32–128 caracteres alfanuméricos o ._~-.")
        app.state.clave_hash = huella_clave(clave)
        hilos = entero_env("TDSP_TORCH_THREADS", 4, 1, 32)
        lote = entero_env("TDSP_LOTE_PARES", 16, 1, 32)
        app.state.cupo = asyncio.Semaphore(1)
        inicio = perf_counter()
        try:
            app.state.motor = await run_in_threadpool(cargar_motor, hilos, lote)
        except Exception as error:
            LOG.error("inicio_fallido tipo=%s", type(error).__name__)
            raise RuntimeError("El motor no pudo iniciar. Verifique la caché del modelo y los recursos.") from None
        LOG.info("modelo_listo revision=%s duracion_ms=%.1f", METADATOS["revision"], (perf_counter() - inicio) * 1000)
        try:
            yield
        finally:
            app.state.motor = None

    app = FastAPI(
        title="Cánticos · clasificación zero-shot", version="1.0.0", lifespan=vida,
        description="Puntuaciones multietiqueta de emoción, identidad, rivalidad y función.",
        redoc_url=None,
    )

    @app.get("/healthz")
    async def salud():
        return {"estado": "activo"}

    @app.get("/readyz")
    async def listo(request: Request):
        if getattr(request.app.state, "motor", None) is None:
            raise HTTPException(503, "Modelo no disponible.")
        return {"estado": "listo", "revision": METADATOS["revision"]}

    @app.get("/v1/modelo", response_model=Modelo)
    async def ficha(request: Request, credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
        autorizar(request, credencial)
        return METADATOS

    @app.post(
        "/v1/clasificar", response_model=Respuesta,
        openapi_extra={"requestBody": {"required": True, "content": {
            "application/json": {"schema": Solicitud.model_json_schema()},
        }}},
        responses={
            401: {"description": "Clave ausente o inválida"},
            413: {"description": "Tamaño o cantidad de fragmentos excedidos"},
            415: {"description": "Tipo de contenido no admitido"},
            422: {"description": "Solicitud de clasificación inválida"},
            429: {"description": "Instancia ocupada"},
            503: {"description": "Motor no disponible"},
        },
    )
    async def clasificar(request: Request, credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
        autorizar(request, credencial)
        entrada = await leer_solicitud(request)
        motor = request.app.state.motor
        if motor is None:
            raise HTTPException(503, "Modelo no disponible.")
        if request.app.state.cupo.locked():
            raise HTTPException(429, "Instancia ocupada.", headers={"Retry-After": "2"})
        inicio = perf_counter()
        async with request.app.state.cupo:
            try:
                resultados = await run_in_threadpool(motor.clasificar, entrada.textos)
                respuesta = Respuesta(modelo=METADATOS, resultados=resultados)
            except LimiteFragmentos:
                raise HTTPException(413, f"Se permiten hasta {MAX_FRAGMENTOS} fragmentos en total.") from None
            except TextoNoTokenizable:
                raise HTTPException(422, "Hay un texto sin subpalabras.") from None
            except Exception as error:
                LOG.error("inferencia_fallida tipo=%s", type(error).__name__)
                raise HTTPException(503, "Inferencia no disponible.") from None
        LOG.info(
            "inferencia_ok duracion_ms=%.1f textos=%d fragmentos=%d",
            (perf_counter() - inicio) * 1000, len(resultados), sum(r["fragmentos"] for r in resultados),
        )
        return respuesta

    return app


app = crear_app()
