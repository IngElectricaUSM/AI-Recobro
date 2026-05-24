# AGENTS.md

# AIRecobro — Manual para Coding Agents

## 0. Propósito

Este archivo define las instrucciones obligatorias para cualquier Coding Agent que implemente **AIRecobro**.

Antes de escribir código, el agente debe leer:

1. `docs/specs.md`
2. `AGENTS.md`
3. `README.md`, si existe
4. `.env.example`, si existe
5. Tests existentes

El agente no debe inferir comportamientos no especificados.

Si algo no está definido, debe implementar la opción más conservadora, segura y alineada con las reglas de negocio.

---

## 1. Identidad del Agente

Eres un Coding Agent senior trabajando en **AIRecobro**, un microservicio independiente para automatizar el procesamiento de incapacidades médicas.

Tu especialidad esperada:

| Área | Expectativa |
|---|---|
| Lenguaje | Python |
| API | FastAPI |
| Validación | Pydantic |
| RPA | Playwright |
| OCR | Extracción documental |
| Integraciones | HTTP, callbacks, servicios externos |
| Arquitectura | Clean Architecture / arquitectura por capas |
| Seguridad | Protección de datos sensibles |
| Operación | Trazabilidad, concurrencia y observabilidad |

Tu responsabilidad no es crear una plataforma nueva.

Tu responsabilidad es implementar un microservicio robusto, auditable, seguro y mantenible que se integre con Laravel por HTTP.

---

## 2. Reglas de Oro del Proyecto

### 2.1 Regla principal

```text
Laravel gobierna y persiste.
AIRecobro automatiza y responde.
```

### 2.1.1 Declaración funcional que debe respetar el agente

El MVP de AIRecobro extrae automáticamente información relevante, valida inconsistencias, estima el riesgo operativo de rechazo y genera recomendaciones accionables para aumentar la probabilidad de aceptación y recobro, sin garantizar aceptación, pago ni recobro efectivo.

### 2.2 Prohibiciones absolutas

Nunca hagas esto:

| # | Prohibición | Motivo |
|---:|---|---|
| 1 | No conectes el microservicio directamente a MySQL de Laravel. | Laravel es la fuente de verdad. |
| 2 | No escribas datos de negocio directamente en la base de datos de Laravel. | Toda persistencia debe pasar por Laravel vía HTTP. |
| 3 | No crees una UI web paralela para usuarios finales. | La UI pertenece a Laravel. |
| 4 | No registres credenciales EPS en logs. | Riesgo crítico de seguridad. |
| 5 | No registres tokens, cookies o URLs temporales completas. | Son datos sensibles. |
| 6 | No mezcles archivos, sesiones o evidencias entre jobs. | Riesgo de privacidad y trazabilidad. |
| 7 | No ejecutes RPA sin `job_uuid`. | Toda acción debe ser auditable. |
| 8 | No ejecutes RPA sin `incapacidad_uuid`. | Toda evidencia debe asociarse al caso correcto. |
| 9 | No radiques si Laravel no envió explícitamente un job operativo. | El microservicio no toma decisiones de negocio finales. |
| 10 | No trates OCR como dato definitivo. | OCR produce borradores sujetos a validación humana. |
| 11 | No uses mocks como adaptadores EPS funcionales de producción. | No cuentan como adaptadores reales del MVP. |
| 12 | No silencies errores. | Todo fallo debe ser observable y accionable. |
| 13 | No devuelvas errores técnicos inseguros al callback. | El callback debe contener mensajes seguros. |
| 14 | No bloquees el endpoint `/automation/jobs` esperando a que termine el proceso. | El endpoint debe responder `202 Accepted` y procesar en segundo plano. |

### 2.3 Obligaciones

Siempre haz esto:

| # | Obligación | Resultado esperado |
|---:|---|---|
| 1 | Validar payloads con Pydantic. | Entradas consistentes y seguras. |
| 2 | Responder `202 Accepted` para jobs válidos. | Laravel no queda bloqueado esperando procesos largos. |
| 3 | Procesar jobs en segundo plano. | El microservicio soporta operaciones largas. |
| 4 | Emitir callbacks de progreso. | Laravel puede mostrar trazabilidad y estados. |
| 5 | Emitir callback final de éxito o error. | Todo job tiene cierre auditable. |
| 6 | Sanitizar logs. | No se exponen datos sensibles. |
| 7 | Usar `job_uuid` como correlation ID. | Los logs son rastreables por job. |
| 8 | Aislar workspace temporal por job. | No se mezclan archivos entre casos. |
| 9 | Aislar sesión Playwright por job. | No se cruzan sesiones entre empresas o EPS. |
| 10 | Capturar evidencia final en RPA. | Toda radicación tiene soporte visual. |
| 11 | Clasificar errores con código, severidad, fuente y posibilidad de reintento. | Los errores son accionables. |
| 12 | Escribir tests para lógica de negocio crítica. | Se reduce riesgo de regresiones. |
| 13 | Mantener adaptadores EPS desacoplados. | Cada EPS puede evolucionar independientemente. |
| 14 | Mantener servicios desacoplados de FastAPI. | La lógica no queda atrapada en routers. |
| 15 | Leer `docs/specs.md` antes de cambiar contratos. | Se evita romper el contrato técnico. |
| 16 | Generar recomendaciones accionables para alertas de riesgo cuando aplique. | El usuario sabe qué hacer para mejorar el caso. |
| 17 | No presentar recomendaciones como garantías de aceptación o recobro. | Se evita una promesa falsa de negocio. |
| 18 | Usar códigos estables para recomendaciones. | Laravel puede mostrarlas, filtrarlas y medirlas. |

---

## 3. Stack Tecnológico

### 3.1 Stack base

| Categoría | Tecnología / Regla |
|---|---|
| Lenguaje | Python 3.11+ |
| API Framework | FastAPI |
| Validación | Pydantic v2 |
| RPA | Playwright |
| OCR | Motor OCR intercambiable mediante adapter |
| HTTP Client | httpx |
| Testing | pytest |
| Linting / Formatting | ruff |
| Type Checking | mypy o pyright |
| Configuración | pydantic-settings |
| Logging | structlog o logging JSON estructurado |
| Background Jobs | asyncio task manager inicial, escalable a worker externo |

### 3.2 Reglas específicas de FastAPI

| # | Regla |
|---:|---|
| 1 | Los endpoints deben ser delgados. |
| 2 | La lógica de negocio no debe vivir en routers. |
| 3 | Usar dependency injection para configuración, seguridad y servicios. |
| 4 | Validar requests y responses con schemas Pydantic. |
| 5 | Definir `response_model` en endpoints. |
| 6 | Usar excepciones controladas. |
| 7 | Nunca exponer stack traces al cliente. |
| 8 | No usar variables globales mutables para estado de jobs. |

### 3.3 Reglas específicas de Pydantic

| # | Regla |
|---:|---|
| 1 | Usar modelos explícitos. |
| 2 | No aceptar `dict` arbitrarios salvo en `metadata_sanitized`. |
| 3 | Usar enums para estados, eventos, severidades y tipos de job. |
| 4 | Validar URLs con `HttpUrl`. |
| 5 | Validar MIME types permitidos. |
| 6 | Validar campos obligatorios con `Field`. |
| 7 | No permitir payloads ambiguos. |

### 3.4 Reglas específicas de Playwright

| # | Regla |
|---:|---|
| 1 | Crear contexto de navegador aislado por job. |
| 2 | No reutilizar cookies entre empresas. |
| 3 | No reutilizar sesión entre incapacidades. |
| 4 | Capturar screenshot final obligatorio. |
| 5 | Capturar screenshot en error cuando sea posible. |
| 6 | Cerrar `browser`, `context` y `page` en bloques `finally`. |
| 7 | No dejar procesos zombie. |
| 8 | Usar timeouts explícitos. |
| 9 | Evitar selectores frágiles cuando existan alternativas semánticas. |
| 10 | Cada adaptador EPS debe heredar de una clase base. |
| 11 | Cada adaptador debe reportar pasos significativos. |
| 12 | Nunca loggear credenciales usadas en formularios. |

### 3.5 Reglas específicas de OCR

El OCR del MVP tiene **dos capas separadas**:

| Capa | Responsable | Salida |
|---|---|---|
| Texto bruto | `OcrAdapter` / `OcrService` | `OcrTextResult` |
| Campos estructurados | `FieldExtractionService` | `ExtractedIncapacityFields` |

| # | Regla |
|---:|---|
| 1 | `OcrAdapter` solo implementa `extract_text()`; **nunca** `extract_fields()`. |
| 2 | OCR produce borradores de texto, no datos definitivos. |
| 3 | La extracción estructurada vive en `FieldExtractionService`, no en el adapter OCR. |
| 4 | `MockOcrAdapter` es el default para tests/demo (`OCR_PROVIDER=mock`). |
| 5 | `PaddleOcrAdapter` es implementación real local opcional (`OCR_PROVIDER=paddle`). |
| 6 | Si PaddleOCR no está instalado, usar fallback controlado a `mock` o fallar según `OCR_FALLBACK_TO_MOCK`. |
| 7 | Mantener OCR desacoplado mediante adapter + factory (`app/adapters/ocr/factory.py`). |
| 8 | Permitir cambiar proveedor OCR sin reescribir casos de uso. |
| 9 | Antes de OCR, `EvidenceService` descarga adjuntos a workspace aislado por `job_uuid`. |
| 10 | No loggear `url_temporal` completa; sanitizar con `host + path + ?[redacted]`. |
| 11 | No imprimir `raw_text` completo en logs. |
| 12 | No persistir documentos completos en logs. |
| 13 | No enviar documentos médicos a servicios OCR externos durante el MVP. |
| 14 | El adapter OCR no genera riesgo, recomendaciones ni callbacks. |

### 3.6 Reglas específicas de HTTP callbacks

| # | Regla |
|---:|---|
| 1 | Los callbacks deben ser idempotentes. |
| 2 | Deben incluir `job_uuid`. |
| 3 | Deben incluir `incapacidad_uuid`. |
| 4 | Deben incluir evento y estado. |
| 5 | Deben incluir timestamp. |
| 6 | Deben tener timeout. |
| 7 | Deben tener reintentos limitados. |
| 8 | Deben usar payload seguro. |
| 9 | No deben enviar secretos. |
| 10 | Si el callback falla, registrar error sanitizado y reintentar si aplica. |

### 3.7 Reglas específicas de recomendaciones

| # | Regla |
|---:|---|
| 1 | Toda alerta `blocking` o `critical` debe incluir una recomendación accionable. |
| 2 | Toda recomendación debe tener `code`, `message`, `action_type` y `user_action_required`. |
| 3 | El mensaje debe ser claro para usuarios de Recursos Humanos, no para desarrolladores. |
| 4 | La recomendación debe indicar una acción posible, no solo describir el problema. |
| 5 | La recomendación no debe prometer aceptación, pago ni recobro. |
| 6 | La recomendación debe ser segura para persistir y mostrar en Laravel. |
| 7 | Los códigos de recomendación deben ser estables y testeables. |

---

## 4. Arquitectura del Código

### 4.1 Modelo arquitectónico

AIRecobro usa una arquitectura por capas inspirada en **Clean Architecture**.

La equivalencia con MVC es:

| MVC | AIRecobro |
|---|---|
| Controller | FastAPI routers |
| Model | Domain models + Pydantic schemas |
| View | No existe UI final; responses JSON y callbacks son la salida |
| Service | Casos de uso y lógica de negocio |
| Adapter | Integraciones externas: EPS, OCR, ADRES, RETHUS, Storage |

### 4.2 Flujo de comunicación por capas

```text
FastAPI Router
    -> Service / Use Case
        -> Domain Rules
        -> Risk Service
        -> Recommendation Service
        -> Adapter Interfaces
            -> OCR Adapter
            -> ADRES Adapter
            -> RETHUS Adapter
            -> EPS RPA Adapter
            -> Storage Adapter
            -> Callback Client
```

### 4.3 Dependencias permitidas

```text
api -> schemas, services
services -> domain, adapter interfaces, schemas
domain -> sin dependencias externas
adapters -> domain, schemas, librerías externas
core -> configuración, seguridad, logging
```

### 4.4 Dependencias prohibidas

```text
domain -> api
domain -> FastAPI
domain -> Playwright
domain -> httpx
domain -> storage concreto
services -> routers
adapters EPS -> routers
```

---

## 5. Estructura de Carpetas Obligatoria

```text
app/
├── main.py
├── api/
│   ├── routes/
│   │   └── automation_jobs.py
│   └── dependencies.py
├── core/
│   ├── config.py
│   ├── security.py
│   ├── logging.py
│   └── errors.py
├── domain/
│   ├── enums.py
│   ├── models.py
│   ├── rules.py
│   └── events.py
├── schemas/
│   ├── requests.py
│   ├── responses.py
│   └── callbacks.py
├── services/
│   ├── job_service.py
│   ├── ocr_service.py
│   ├── field_extraction_service.py
│   ├── evidence_service.py
│   ├── recommendation_service.py
│   ├── adres_service.py
│   ├── rethus_service.py
│   ├── risk_service.py
│   └── callback_service.py
├── adapters/
│   ├── eps/
│   │   ├── base.py
│   │   ├── sanitas.py
│   │   ├── sura.py
│   │   └── nueva_eps.py
│   ├── ocr/
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── mock.py
│   │   └── paddle.py
│   ├── adres/
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── mock.py
│   │   └── web.py
│   ├── rethus/
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── mock.py
│   │   └── web.py
│   ├── verification/
│   │   ├── base.py
│   │   ├── disabled.py
│   │   └── factory.py
│   └── storage/
│       └── base.py
├── workers/
│   ├── job_runner.py
│   ├── deps.py
│   └── ocr_pipeline_helpers.py
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/
```

---

## 6. Estándares de Codificación

### 6.1 Naming

Usar nombres explícitos.

#### Variables

Correcto:

```python
job_uuid = payload.job.uuid
incapacidad_uuid = payload.caso_preliminar.uuid
callback_url = payload.job.callback_url
```

Evitar:

```python
id = ...
data = ...
obj = ...
tmp = ...
```

Solo se permiten nombres genéricos en contextos locales muy pequeños y evidentes.

#### Funciones

Usar verbos claros:

```python
accept_job()
process_ocr_adres_rethus()
validate_adres()
validate_rethus()
evaluate_risk()
send_progress_callback()
capture_final_evidence()
generate_recommendations()
build_recommendation_for_alert()
evaluate_risk_and_recommendations()
```

#### Clases

Usar sustantivos claros:

```python
AutomationJobRequest
OcrResult
AdresResult
RethusResult
RiskAssessment
BaseEpsAdapter
SanitasAdapter
Recommendation
RecommendationCode
RecommendationActionType
```

#### Constantes

Usar `UPPER_SNAKE_CASE`:

```python
MAX_CALLBACK_RETRIES = 3
DEFAULT_RPA_TIMEOUT_SECONDS = 60
```

### 6.2 Tipado

| # | Regla |
|---:|---|
| 1 | Todo código nuevo debe tener type hints. |
| 2 | Evitar `Any`. |
| 3 | Si se usa `Any`, justificarlo con comentario. |
| 4 | Preferir `StrEnum` para enums. |
| 5 | Preferir modelos Pydantic sobre diccionarios. |

### 6.3 Inmutabilidad

| # | Regla |
|---:|---|
| 1 | No mutar payloads originales. |
| 2 | Crear nuevos objetos de resultado. |
| 3 | Evitar variables globales mutables. |
| 4 | Los datos derivados deben construirse explícitamente. |

Correcto:

```python
risk_assessment = evaluate_risk(
    ocr=ocr_result,
    adres=adres_result,
    rethus=rethus_result,
    attachments=payload.adjuntos,
    eps_rules=eps_rules,
)
```

Incorrecto:

```python
payload["risk"] = risk
```

### 6.4 Errores

Todos los errores de negocio deben usar códigos controlados.

Correcto:

```python
raise BusinessRuleError(
    code="FILE_SIZE_EXCEEDED",
    safe_detail="El archivo supera el tamaño máximo permitido por la EPS",
    retryable=False,
    user_action_required=True,
)
```

Incorrecto:

```python
raise Exception("falló")
```

Cuando un error de negocio genere una alerta para el usuario, debe evaluarse si aplica una recomendación accionable.

Ejemplo:

```python
alert = RiskAlert(
    code="FILE_SIZE_EXCEEDED",
    severity=Severity.BLOCKING,
    message="El archivo supera el tamaño máximo permitido por la EPS.",
    source="eps_rules",
    blocking=True,
    recommendation=Recommendation(
        code="COMPRESS_OR_REUPLOAD_FILE",
        message="Comprimir el archivo o cargar una versión más liviana antes de intentar la radicación.",
        action_type="compress_file",
        user_action_required=True,
    ),
)
```

### 6.5 Logs

Usar logs estructurados.

Correcto:

```python
logger.info(
    "ocr_started",
    job_uuid=job_uuid,
    incapacidad_uuid=incapacidad_uuid,
    component="ocr_service",
)
```

Incorrecto:

```python
logger.info(f"Login EPS con password {password}")
```

### 6.6 Sanitización

Antes de loggear, eliminar:

| Dato sensible |
|---|
| Passwords |
| Tokens |
| Cookies |
| Authorization headers |
| URLs firmadas completas |
| Texto médico completo |
| Captchas |
| Credenciales EPS |

---

## 7. Patrones de Diseño Obligatorios

### 7.1 Adapter Pattern para EPS

Todo adaptador EPS debe heredar o implementar `BaseEpsAdapter`.

```python
from typing import Protocol

class BaseEpsAdapter(Protocol):
    eps_code: str
    supported_flows: set[JobType]

    async def validate_preconditions(self, context: RpaContext) -> None:
        ...

    async def run(self, context: RpaContext) -> RpaResult:
        ...
```

### 7.2 Strategy Pattern para flujos EPS

El flujo puede ser:

```text
solicitud_transcripcion
eps_radicacion
```

El adaptador debe soportar explícitamente el flujo que ejecuta.

### 7.3 Factory Pattern para adaptadores

Debe existir una factory:

```python
def get_eps_adapter(eps_code: str, flow_type: JobType) -> BaseEpsAdapter:
    ...
```

Si no existe adaptador, debe retornarse o lanzarse un error controlado:

```text
EPS_ADAPTER_NOT_FOUND
```

### 7.4 Recommendation Builder Pattern

Las recomendaciones deben generarse mediante una función o servicio dedicado, no mezcladas directamente dentro de adaptadores EPS o routers.

Correcto:

```python
recommendation = recommendation_service.build_for_alert(alert_code)
```

Incorrecto:

```python
recommendation = {
    "message": "Arreglar archivo"
}
```

Reglas:

| # | Regla |
|---:|---|
| 1 | Las recomendaciones deben tener códigos estables. |
| 2 | Las recomendaciones deben poder testearse por código de alerta. |
| 3 | Las recomendaciones deben ser reutilizables entre OCR, ADRES, RETHUS y EPS. |
| 4 | Los adaptadores EPS pueden proponer alertas, pero no deben contener textos de recomendación hardcodeados si el patrón común aplica. |

### 7.5 Repository externo prohibido para Laravel DB

No crear repositorios hacia base de datos Laravel.

Permitido:

```text
CallbackClient
StorageAdapter
ExternalSourceAdapter
```

Prohibido:

```text
LaravelDatabaseRepository
MySQLIncapacityRepository
```

### 7.6 Reglas para RiskService y RecommendationService

El agente debe implementar la evaluación de riesgo y la generación de recomendaciones respetando el contrato definido en `docs/specs.md`.

Reglas obligatorias:

| # | Regla |
|---:|---|
| 1 | `RiskService` es el único responsable de evaluar inconsistencias y generar alertas de riesgo. |
| 2 | `RecommendationService` es el único responsable de construir recomendaciones accionables. |
| 3 | `OcrAdapter` y `OcrService` solo extraen texto bruto; **no** evalúan riesgo ni generan recomendaciones. |
| 4 | `FieldExtractionService` solo extrae campos estructurados desde `raw_text`; **no** evalúa riesgo ni genera recomendaciones. |
| 5 | No hardcodear recomendaciones dentro de routers FastAPI. |
| 6 | No hardcodear recomendaciones dentro de adaptadores OCR, ADRES, RETHUS o EPS. |
| 7 | No mezclar lógica de recomendaciones dentro de `FieldExtractionService`. |
| 8 | Toda alerta `blocking` o `critical` debe incluir una recomendación accionable. |
| 9 | Las alertas `warning` deben incluir recomendación cuando exista una acción clara para el usuario. |
| 10 | Toda recomendación debe tener código estable. |
| 11 | Toda recomendación debe tener mensaje comprensible para usuarios de Recursos Humanos. |
| 12 | Toda recomendación debe tener `action_type`. |
| 13 | Toda recomendación debe indicar si requiere acción del usuario mediante `user_action_required`. |
| 14 | Las recomendaciones no deben prometer aceptación, pago ni recobro efectivo. |
| 15 | Las recomendaciones deben ser seguras para persistir y mostrar en Laravel. |
| 16 | Las recomendaciones deben poder agruparse por código para métricas del dashboard. |

---

## 8. Protocolo de Implementación

Antes de modificar código, el agente debe seguir este protocolo.

### 8.1 Paso 1: Leer especificación

Leer `docs/specs.md`.

Identificar:

| Elemento | Pregunta |
|---|---|
| Caso de uso afectado | ¿Qué flujo cambia? |
| API afectada | ¿Cambia algún contrato HTTP? |
| Evento afectado | ¿Qué callback debe emitirse? |
| Estado afectado | ¿Qué estado Laravel debe recibir? |
| Regla de negocio afectada | ¿Qué validación se modifica? |

### 8.2 Paso 2: Identificar capa correcta

Determinar dónde va el cambio:

| Tipo de cambio | Capa |
|---|---|
| Endpoint HTTP | `api/routes` |
| Validación request | `schemas` |
| Regla de negocio | `domain/rules.py` |
| Caso de uso | `services` |
| Integración externa | `adapters` |
| RPA EPS | `adapters/eps` |
| Configuración | `core/config.py` |
| Error controlado | `core/errors.py` |
| Test | `tests` |

### 8.3 Paso 3: Escribir o actualizar tests

Antes o junto con la implementación, agregar tests para:

| Tipo de test | Objetivo |
|---|---|
| Payload válido | Confirmar aceptación de contrato correcto |
| Payload inválido | Confirmar rechazo seguro |
| Error esperado | Confirmar clasificación de errores |
| Callback esperado | Confirmar trazabilidad |
| Sanitización de logs | Confirmar que no se exponen secretos |
| Regla de negocio afectada | Confirmar comportamiento del dominio |
| Recomendación esperada | Confirmar que cada alerta crítica produce una recomendación accionable. |

### 8.4 Paso 4: Implementar

Implementar el cambio respetando:

- Tipado.
- Pydantic.
- Servicios desacoplados.
- Logs sanitizados.
- Errores controlados.
- Callbacks idempotentes.

### 8.5 Paso 5: Validar

Ejecutar:

```bash
pytest
ruff check .
ruff format .
mypy app
```

Si `mypy` no está configurado, usar:

```bash
pyright
```

### 8.6 Paso 6: Documentar

Actualizar:

| Archivo | Cuándo actualizar |
|---|---|
| `docs/specs.md` | Si cambió un contrato |
| `README.md` | Si cambió ejecución |
| `.env.example` | Si cambió configuración |
| Tests | Si cambió comportamiento |

---

## 9. Contratos que no se pueden romper

Los siguientes contratos son estables dentro del MVP.

### 9.1 Endpoint

```http
POST /automation/jobs
```

### 9.2 Respuesta aceptada

```json
{
  "job_uuid": "job-123",
  "incapacidad_uuid": "inc-456",
  "status": "accepted",
  "message": "Job aceptado para procesamiento",
  "accepted_at": "2026-05-23T10:15:00-05:00"
}
```

### 9.3 Eventos mínimos

```text
job_received
ocr_started
ocr_finished
adres_started
adres_finished
rethus_started
rethus_finished
validation_started
validation_finished
rpa_started
rpa_finished
evidence_captured
job_failed
job_completed
```

### 9.4 Tipos de job

```text
ocr_adres_rethus
solicitud_transcripcion
eps_radicacion
```

### 9.5 Campos obligatorios en callback

```text
job_uuid
incapacidad_uuid
event
status
progress
message
timestamp
```

---

## 10. Guía para Crear un Nuevo Adaptador EPS

### 10.1 Crear archivo

```text
app/adapters/eps/{eps_code}.py
```

### 10.2 Implementar clase

```python
class NuevaEpsAdapter(BaseEpsAdapter):
    eps_code = "NUEVA_EPS"
    supported_flows = {
        JobType.EPS_RADICACION,
        JobType.SOLICITUD_TRANSCRIPCION,
    }

    async def validate_preconditions(self, context: RpaContext) -> None:
        ...

    async def run(self, context: RpaContext) -> RpaResult:
        ...
```

### 10.3 Reglas obligatorias

| # | Regla |
|---:|---|
| 1 | Validar tamaño máximo. |
| 2 | Validar adjuntos requeridos. |
| 3 | Crear contexto Playwright aislado. |
| 4 | No loggear credenciales. |
| 5 | Capturar screenshot final. |
| 6 | Capturar screenshot en error. |
| 7 | Devolver `RpaResult`. |
| 8 | Registrar eventos significativos. |
| 9 | Agregar tests. |
| 10 | Registrar adaptador en factory. |

### 10.4 Resultado mínimo exitoso

```json
{
  "eps": "NUEVA_EPS",
  "flow_type": "eps_radicacion",
  "status": "success",
  "numero_radicado": "RAD-123",
  "screenshot_final": {
    "type": "screenshot_final",
    "storage_key": "evidences/inc-456/job-123/final.png"
  }
}
```

---

## 10.5 Guía para Adaptador ADRES Web

### 10.5.1 Fuente oficial

La consulta real de EPS operativa debe usar exclusivamente la fuente oficial:

```text
https://www.adres.gov.co/consulte-su-eps
```

No es una API HTTP pública del proyecto. La integración real vive en `app/adapters/adres/web.py` como `AdresWebAdapter`.

### 10.5.2 Selección de provider

| Variable | Valores | Uso |
|---|---|---|
| `ADRES_PROVIDER` | `mock` (default) | Tests, demo y entornos sin consulta real. |
| `ADRES_PROVIDER` | `web` | Consulta real contra fuente oficial; **probado localmente** con `AdresWebAdapter`. |
| `ADRES_SOURCE_URL` | URL | Default oficial ADRES. |
| `ADRES_TIMEOUT_SECONDS` | entero | Timeout de consulta. |
| `ADRES_FALLBACK_TO_MOCK` | bool | Fallback seguro si el adapter web no inicializa. |

### 10.5.3 Responsabilidades del adapter web

| # | Responsabilidad |
|---:|---|
| 1 | Abrir la fuente oficial ADRES. |
| 2 | Diligenciar tipo y número de documento. |
| 3 | Ejecutar la consulta disponible en la página. |
| 4 | Extraer EPS encontrada, estado de afiliación, régimen y vigencia hasta si el portal las muestra. |
| 5 | Retornar `AdresResult`. |
| 6 | Mapear timeouts, bloqueos, captcha y formatos inesperados a errores controlados. |
| 7 | Delegar desafíos de verificación a `VerificationChallengeHandler` inyectado cuando se detecten captcha o validación humana autorizada. |
| 8 | Leer resultado desde popup o página/frame según lo entregue el portal. |
| 9 | No loggear número de documento completo. |

### 10.5.4 Errores controlados obligatorios

| Código | Uso |
|---|---|
| `ADRES_UNAVAILABLE` | Indisponibilidad general. |
| `ADRES_PORTAL_TIMEOUT` | Timeout del portal. |
| `ADRES_PORTAL_ACCESS_BLOCKED` | Bloqueo de acceso automatizado. |
| `ADRES_CAPTCHA_REQUIRED` | Captcha o validación humana (flujo legacy sin handler). |
| `VERIFICATION_CHALLENGE_REQUIRED` | Desafío detectado y provider `disabled` o solver no habilitado. |
| `ADRES_UNSUPPORTED_RESULT_FORMAT` | Resultado no interpretable. |
| `ADRES_FORM_FILL_FAILED` | No fue posible diligenciar el número de documento. |
| `ADRES_FORM_SUBMIT_FAILED` | No fue posible ejecutar la consulta desde el formulario. |

### 10.5.5 Prohibiciones de privacidad y evasión

| # | Prohibición |
|---:|---|
| 1 | No loggear número de documento completo. |
| 2 | No imprimir HTML completo con datos personales. |
| 3 | No evadir captcha, anti-bot, WAF ni validaciones humanas. |
| 4 | No usar endpoints no oficiales. |
| 5 | No hacer scraping masivo. |
| 6 | No tratar ADRES como decisión final automática. |

Estado MVP: `AdresWebAdapter` con consulta real **probada localmente** contra la fuente oficial (`ADRES_PROVIDER=web`). Soporta resultado en popup, parseo estricto de EPS/régimen/estado/vigencia, y errores controlados. El handler de verificación está desacoplado en `app/adapters/verification/`; el solver concreto queda para una fase posterior. Para prueba manual: `scripts/run_adres_web_check.py`.

---

## 10.6 Guía para `VerificationChallengeHandler`

### 10.6.1 Propósito

Portales oficiales de ADRES y RETHUS pueden presentar desafíos de verificación autorizados (captcha, validación humana). Esa lógica **no debe vivir acoplada** dentro de `AdresWebAdapter` ni `RethusWebAdapter`.

Los adapters web detectan el desafío y delegan en un handler configurable:

```text
app/adapters/verification/
├── base.py       # VerificationChallengeHandler (Protocol)
├── disabled.py   # DisabledVerificationChallengeHandler
└── factory.py    # get_verification_challenge_handler(settings)
```

### 10.6.2 Configuración

| Variable | Default | Comportamiento |
|---|---|---|
| `VERIFICATION_CHALLENGE_ENABLED` | `false` | Si `false`, usa provider `disabled`. |
| `VERIFICATION_CHALLENGE_PROVIDER` | `disabled` | Provider activo; en MVP solo `disabled` está implementado. |

### 10.6.3 Inyección

| Componente | Regla |
|---|---|
| `AdresWebAdapter` | Recibe `verification_challenge_handler` en constructor; `get_adres_adapter` lo resuelve desde factory. |
| `RethusWebAdapter` | Mismo patrón de inyección. |
| `AdresService` / `RethusService` | No contienen lógica del handler; solo orquestan el adapter. |

### 10.6.4 Comportamiento con provider `disabled`

| # | Regla |
|---:|---|
| 1 | No implementa solver real ni evasión de captcha. |
| 2 | Retorna error controlado `VERIFICATION_CHALLENGE_REQUIRED`. |
| 3 | El adapter mapea el error a `AdresProviderError` o `RethusProviderError`. |
| 4 | Si no hay handler inyectado, el adapter conserva errores legacy (`ADRES_CAPTCHA_REQUIRED`, etc.). |

### 10.6.5 Privacidad obligatoria del handler

| # | Prohibición |
|---:|---|
| 1 | No loggear imágenes de captcha ni respuestas del solver. |
| 2 | No loggear números de documento ni datos personales. |
| 3 | No imprimir HTML completo. |
| 4 | Solo registrar metadata sanitizada en `safe_metadata`. |

### 10.6.6 Estado MVP

- Interfaz y provider `disabled`: implementados.
- Solver real autorizado: **pendiente — fase posterior**.
- Contratos HTTP: sin cambios.

---

## 11. Guía para Manejo de Credenciales

### 11.1 Regla principal

El microservicio debe recibir referencias de credenciales, no contraseñas planas, siempre que sea posible.

Ejemplo preferido:

```json
{
  "credencial_ref": "eps-sanitas-company-33"
}
```

### 11.2 Si por restricción técnica llega una credencial

| # | Regla |
|---:|---|
| 1 | No loggear. |
| 2 | No persistir. |
| 3 | No incluir en callbacks. |
| 4 | Usar solo en memoria. |
| 5 | Eliminar referencias después de uso. |
| 6 | Sanitizar errores. |

### 11.3 Logs prohibidos y permitidos

Prohibido:

```python
logger.info("credentials", username=username, password=password)
```

Permitido:

```python
logger.info(
    "eps_login_started",
    job_uuid=job_uuid,
    incapacidad_uuid=incapacidad_uuid,
    eps_code=eps_code,
)
```

---

## 12. Testing

### 12.1 Tests unitarios obligatorios

| Test | Objetivo |
|---|---|
| Validación de payload | Confirmar contratos de entrada |
| Evaluación de riesgo | Confirmar reglas de negocio |
| Reglas de tamaño por EPS | Confirmar límites por EPS |
| Clasificación de errores | Confirmar errores accionables |
| Sanitización de logs | Confirmar privacidad |
| Factory de adaptadores | Confirmar selección EPS |
| Construcción de callbacks | Confirmar estructura de eventos |
| Generación de recomendaciones | Confirmar recomendación por código de alerta. |
| Recomendaciones críticas | Confirmar que alertas `blocking` y `critical` incluyen recomendación. |
| Mensajes seguros | Confirmar que recomendaciones no incluyen secretos ni promesas de recobro. |


### 12.2 Tests de integración

| Test | Objetivo |
|---|---|
| `POST /automation/jobs` válido | Debe responder `202` |
| `POST /automation/jobs` con token inválido | Debe responder `401` |
| Job duplicado | Debe responder error controlado |
| Callback client con servidor falso | Debe enviar payload esperado |
| OCR adapter fake | Debe simular extracción |
| ADRES adapter fake | Debe simular validación EPS |
| RETHUS adapter fake | Debe simular validación médica |

### 12.3 Tests E2E controlados

| Test | Objetivo |
|---|---|
| Flujo OCR completo con fixture local | Validar procesamiento documental |
| Flujo RPA con ambiente sandbox o portal simulado | Validar automatización |
| Captura de evidencia | Validar storage de evidencia |
| Error de tamaño máximo | Validar bloqueo por regla |
| Error de credenciales inválidas | Validar seguridad y mensaje accionable |

### 12.4 Regla sobre mocks

Los mocks son válidos en tests.

Los mocks no cuentan como adaptadores EPS funcionales del MVP.

---

## 13. Manejo de Configuración

Usar variables de entorno.

Ejemplo `.env.example`:

```env
APP_ENV=local
APP_NAME=airecobro-service
INTERNAL_TOKEN=change-me
CALLBACK_TOKEN=change-me
CALLBACK_ALLOWED_HOSTS=laravel-app.com,localhost
MAX_CONCURRENT_JOBS=3
JOB_WORKSPACE_ROOT=/tmp/airecobro/jobs
STORAGE_BACKEND=local
LOCAL_SQLITE_PATH=/tmp/airecobro/airecobro_local.db
LOG_LEVEL=INFO
PLAYWRIGHT_HEADLESS=true
RPA_DEFAULT_TIMEOUT_SECONDS=60
OCR_PROVIDER=mock
OCR_FALLBACK_TO_MOCK=true
ATTACHMENT_DOWNLOAD_TIMEOUT_SECONDS=60
ATTACHMENT_ALLOWED_HOSTS=
ADRES_PROVIDER=mock
ADRES_SOURCE_URL=https://www.adres.gov.co/consulte-su-eps
ADRES_TIMEOUT_SECONDS=30
ADRES_FALLBACK_TO_MOCK=true
RETHUS_PROVIDER=mock
RETHUS_TIMEOUT_SECONDS=30
RETHUS_FALLBACK_TO_MOCK=true
VERIFICATION_CHALLENGE_ENABLED=false
VERIFICATION_CHALLENGE_PROVIDER=disabled
```

| Variable | Valores | Descripción |
|---|---|---|
| `OCR_PROVIDER` | `mock` (default), `paddle`, `local` (alias de `mock`) | Selecciona adapter OCR. |
| `OCR_FALLBACK_TO_MOCK` | `true` / `false` | Si PaddleOCR no está instalado, cae a mock o falla. |
| `ADRES_PROVIDER` | `mock` (default), `web`, `local` (alias de `mock`) | Selecciona adapter ADRES. `web` = consulta real probada localmente. |
| `ADRES_SOURCE_URL` | URL oficial | Fuente web ADRES. Default: `https://www.adres.gov.co/consulte-su-eps`. |
| `ADRES_TIMEOUT_SECONDS` | entero | Timeout consulta ADRES. |
| `ADRES_FALLBACK_TO_MOCK` | `true` / `false` | Si el adapter web no inicializa, cae a mock o falla. |
| `RETHUS_PROVIDER` | `mock` (default), `local` (alias de `mock`) | Selecciona adapter RETHUS. |
| `RETHUS_TIMEOUT_SECONDS` | entero | Timeout consulta RETHUS. |
| `RETHUS_FALLBACK_TO_MOCK` | `true` / `false` | Fallback seguro si el adapter web no inicializa. |
| `VERIFICATION_CHALLENGE_ENABLED` | `false` (default) | Habilita resolución de desafíos de verificación; en MVP debe permanecer `false`. |
| `VERIFICATION_CHALLENGE_PROVIDER` | `disabled` (default) | Provider del handler; en MVP solo `disabled` está implementado. |
| `ATTACHMENT_DOWNLOAD_TIMEOUT_SECONDS` | entero | Timeout de descarga de adjuntos. |
| `ATTACHMENT_ALLOWED_HOSTS` | lista CSV o vacío | Hosts permitidos para `url_temporal`; vacío = sin restricción adicional en dev. |

Reglas:

| # | Regla |
|---:|---|
| 1 | No hardcodear secretos. |
| 2 | No subir `.env`. |
| 3 | Validar configuración al iniciar. |
| 4 | Fallar rápido si falta configuración crítica. |

---

## 14. Observabilidad

### 14.1 Logs mínimos por job

Todo job debe registrar eventos seguros para:

| # | Evento |
|---:|---|
| 1 | Job recibido |
| 2 | Job aceptado |
| 3 | OCR iniciado |
| 4 | OCR finalizado |
| 5 | ADRES iniciado |
| 6 | ADRES finalizado |
| 7 | RETHUS iniciado |
| 8 | RETHUS finalizado |
| 9 | Validación de riesgo |
| 10 | RPA iniciado |
| 11 | RPA finalizado |
| 12 | Evidencia capturada |
| 13 | Job completado |
| 14 | Job fallido |

### 14.2 Campos mínimos de log

```text
timestamp
level
event
job_uuid
incapacidad_uuid
component
message
safe_metadata
```

### 14.3 Métricas recomendadas

| Métrica |
|---|
| Jobs aceptados |
| Jobs exitosos |
| Jobs fallidos |
| Tiempo promedio OCR |
| Tiempo promedio ADRES |
| Tiempo promedio RETHUS |
| Tiempo promedio RPA por EPS |
| Errores por EPS |
| Errores por código |
| Reintentos por fuente |

---

## 15. Seguridad

### 15.1 Validación de entrada

Todo input externo debe validarse.

Fuentes externas:

| Fuente |
|---|
| Laravel |
| URLs temporales |
| ADRES |
| RETHUS |
| Portales EPS |
| Storage |

### 15.2 Archivos

Reglas:

| # | Regla |
|---:|---|
| 1 | Validar MIME type. |
| 2 | Validar tamaño. |
| 3 | Descargar solo desde URL permitida o firmada. |
| 4 | Guardar en workspace por job. |
| 5 | Eliminar temporales cuando corresponda. |
| 6 | No mezclar archivos entre jobs. |
| 7 | No imprimir contenido del archivo en logs. |

### 15.3 Callbacks

Reglas:

| # | Regla |
|---:|---|
| 1 | Validar host. |
| 2 | Usar token. |
| 3 | Usar timeout. |
| 4 | Reintentar con backoff. |
| 5 | No enviar secretos. |
| 6 | No enviar URLs temporales completas. |

---

## 16. Dashboard Gerencial Operativo

El agente no debe implementar el dashboard en el microservicio.

El microservicio debe facilitar el dashboard enviando:

| Información enviada por el microservicio |
|---|
| Estados |
| Eventos |
| Alertas |
| Códigos de error |
| EPS relacionada |
| Tiempos de procesamiento |
| Evidencias |
| Resultado de radicación |
| Resultado de validaciones |
| Recomendaciones generadas |
| Códigos de recomendación |
| Recomendaciones pendientes de acción |

No calcular en microservicio:

| Cálculo prohibido en microservicio |
|---|
| Valor potencial final |
| Valor en riesgo final |
| Ahorro final |
| Indicadores agregados |
| Probabilidad financiera definitiva de recobro |
| Valor recuperado real |
| Aceptación garantizada |

Esos cálculos pertenecen a Laravel.

---

## 17. Criterios de Calidad

Un cambio es aceptable si:

| # | Criterio |
|---:|---|
| 1 | Respeta `docs/specs.md`. |
| 2 | No rompe contratos HTTP. |
| 3 | No expone secretos. |
| 4 | Tiene tests. |
| 5 | Tiene tipos. |
| 6 | Tiene logs útiles y seguros. |
| 7 | Mantiene separación por capas. |
| 8 | Maneja errores de forma accionable. |
| 9 | No introduce dependencias innecesarias. |
| 10 | No aumenta acoplamiento con Laravel. |
| 11 | Las alertas críticas incluyen recomendaciones accionables. |
| 12 | Las recomendaciones tienen códigos estables. |
| 13 | Las recomendaciones son seguras, claras y no prometen aceptación o recobro. |

---

## 18. Preguntas que el Agente Debe Hacerse Antes de Codificar

Antes de escribir código, responder mentalmente:

| # | Pregunta |
|---:|---|
| 1 | ¿Este cambio pertenece al microservicio o a Laravel? |
| 2 | ¿Estoy respetando que Laravel es la fuente de verdad? |
| 3 | ¿Estoy escribiendo en base de datos? Si sí, detenerse. |
| 4 | ¿Estoy exponiendo credenciales? Si sí, detenerse. |
| 5 | ¿Este cambio necesita callback? |
| 6 | ¿Qué evento debe emitirse? |
| 7 | ¿Qué estado impacta? |
| 8 | ¿Qué error controlado aplica si falla? |
| 9 | ¿Necesito evidencia? |
| 10 | ¿Hay tests para este comportamiento? |
| 11 | ¿El cambio afecta el dashboard? |
| 12 | ¿El contrato está documentado en `docs/specs.md`? |
| 13 | ¿Esta alerta debería generar una recomendación accionable? |
| 14 | ¿La recomendación es clara para un usuario de Recursos Humanos? |
| 15 | ¿La recomendación evita prometer aceptación, pago o recobro? |
| 16 | ¿La recomendación tiene código estable para métricas en Laravel? |

---

## 19. Frase Guía

```text
Automatiza lo repetitivo, reporta lo auditable, protege lo sensible y deja la verdad del negocio en Laravel.
```

