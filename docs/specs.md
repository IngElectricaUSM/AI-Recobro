# docs/specs.md

# AIRecobro — Especificación Técnica del MVP

## 0. Propósito del Documento

Este documento define el contrato técnico y funcional del MVP de **AIRecobro** bajo un enfoque **Specs-Driven Development**.

AIRecobro es un microservicio independiente que automatiza el procesamiento de incapacidades médicas mediante OCR, validaciones externas y RPA en portales EPS, integrándose con una plataforma Laravel existente.

Laravel es la fuente de verdad.

El microservicio:

- No reemplaza Laravel.
- No escribe directamente en base de datos.
- No implementa UI final para usuarios de negocio.
- No calcula indicadores financieros definitivos.
- No toma decisiones finales de radicación sin instrucción de Laravel.

## 0.1 Declaración funcional del MVP

El MVP de AIRecobro extrae automáticamente información relevante, valida inconsistencias, estima el riesgo operativo de rechazo y genera recomendaciones accionables para aumentar la probabilidad de aceptación y recobro, sin garantizar aceptación, pago ni recobro efectivo.

---

## 1. Principios de Arquitectura

### 1.1 Principio central

```text
Laravel gobierna y persiste.
AIRecobro automatiza y responde.
```

### 1.2 Reglas no negociables

| # | Regla |
|---:|---|
| 1 | El microservicio debe desplegarse de forma independiente. |
| 2 | El microservicio se comunica con Laravel únicamente por HTTP. |
| 3 | El microservicio no escribe directamente en la base de datos de Laravel. |
| 4 | Todo job debe tener trazabilidad auditable. |
| 5 | Toda acción relevante debe generar eventos. |
| 6 | Las credenciales EPS nunca deben aparecer en logs. |
| 7 | Las URLs temporales, tokens, cookies y secretos deben tratarse como información sensible. |
| 8 | Cada ejecución debe estar aislada por `job_uuid` e `incapacidad_uuid`. |
| 9 | OCR no es fuente definitiva de verdad. |
| 10 | Toda radicación debe tener validación humana previa desde Laravel. |
| 11 | El dashboard gerencial operativo vive en Laravel y consume datos persistidos por Laravel. |
| 12 | El microservicio solo reporta eventos, resultados, evidencias y métricas operativas base. |

---

## 2. Alcance del MVP

### 2.1 Procesos cubiertos

El MVP cubre cuatro procesos críticos:

| # | Proceso | Descripción |
|---:|---|---|
| 1 | Extracción y estructuración de datos | OCR sobre PDF/JPG/PNG para extraer datos relevantes de la incapacidad. |
| 2 | Validación oficial, estimación de riesgo y recomendaciones |  Validación contra ADRES, RETHUS y reglas mínimas por EPS; estimación del riesgo operativo de rechazo y generación de recomendaciones accionables para aumentar la probabilidad de aceptación y recobro. |
| 3 | Radicación o solicitud de transcripción | RPA en mínimo tres EPS priorizadas. |
| 4 | Dashboard gerencial operativo | Indicadores operativos en Laravel sobre volumen, riesgo, valor potencial y ahorro estimado. |

### 2.2 Procesos fuera del MVP

No hacen parte del MVP:

| # | Fuera de alcance |
|---:|---|
| 1 | Liquidación económica definitiva. |
| 2 | Conciliación de pagos. |
| 3 | Dashboard financiero-contable. |
| 4 | Integración directa con nómina. |
| 5 | Automatización de todas las EPS del país. |
| 6 | Creación de una nueva plataforma web. |
| 7 | Escritura directa del microservicio en base de datos. |
| 8 | Automatización de apelaciones o gestión jurídica. |
| 9 | Eliminación completa de validación humana. |

---

## 3. Arquitectura General

### 3.1 Diagrama de contexto

```mermaid
flowchart LR
    U["Usuario RRHH"] --> L["Plataforma Laravel Existente"]

    L -->|"POST /automation/jobs"| MS["Microservicio AIRecobro<br/>FastAPI"]
    MS -->|"Callbacks HTTP"| L

    MS --> OCR["Motor OCR"]
    MS --> ADRES["Fuente ADRES"]
    MS --> RETHUS["Fuente RETHUS"]
    MS --> RPA["RPA Playwright EPS"]

    RPA --> EPS1["Portal EPS 1"]
    RPA --> EPS2["Portal EPS 2"]
    RPA --> EPS3["Portal EPS 3"]

    MS --> STORAGE["Storage Seguro<br/>Evidencias Temporales"]
    L --> DASH["Dashboard Gerencial Operativo"]
```

### 3.2 Diagrama de flujo macro

```mermaid
flowchart TD
    A["Usuario carga incapacidad en Laravel"] --> B["Laravel guarda archivo"]
    B --> C["Laravel crea caso preliminar"]
    C --> D["Laravel envía job al microservicio"]
    D --> E["Microservicio responde 202 Accepted"]
    E --> F["Microservicio descarga adjuntos"]
    F --> G["Ejecuta OCR"]
    G --> H["Valida ADRES"]
    H --> I["Valida RETHUS"]
    I --> J["Evalúa riesgos"]
    J --> K["Callback resultado a Laravel"]
    K --> L["Laravel muestra borrador y alertas"]
    L --> M{"Validación humana"}
    M -->|"Aprobado"| N["Laravel envía job operativo"]
    M -->|"Corrección requerida"| O["Caso en riesgo o pendiente"]
    N --> P["Microservicio ejecuta RPA EPS"]
    P --> Q["Captura evidencia"]
    Q --> R["Callback final a Laravel"]
    R --> S["Laravel actualiza estado, radicado y dashboard"]
```

### 3.3 Separación de responsabilidades

| Componente | Responsabilidad |
|---|---|
| Laravel | Fuente de verdad, usuarios, empresas, trabajadores, incapacidades, archivos, credenciales, estados, dashboard, auditoría y validación humana. |
| AIRecobro Microservice | Descarga segura de adjuntos, OCR, extracción estructurada, validaciones ADRES/RETHUS, RPA EPS, captura de evidencia, callbacks y trazabilidad técnica. |
| Playwright | Automatización de portales EPS. |
| `EvidenceService` | Descarga adjuntos desde `url_temporal` a workspace aislado por `job_uuid`; valida MIME y hosts permitidos; no loggea URLs completas. |
| `OcrAdapter` / `OcrService` | Extracción de **texto bruto**, confianza global, páginas procesadas y warnings técnicos desde archivo local. **No** extrae campos de negocio. |
| `FieldExtractionService` | Normalización y extracción de campos estructurados (`ExtractedIncapacityFields`) a partir de `raw_text`. |
| `RiskService` / `RecommendationService` | Evaluación de riesgo y recomendaciones accionables a partir de datos estructurados y validaciones externas. |
| Storage seguro | Evidencias, screenshots y artefactos temporales por job. |
| Dashboard Laravel | Indicadores operativos, riesgo y valor estimado. |

---

## 4. Modelo AADADA del Dominio

En este proyecto, AADADA se interpreta como:

```text
A — Actores
A — Acciones
D — Datos
A — Automatizaciones
D — Decisiones
A — Auditoría
```

### 4.1 Actores

| Actor | Descripción |
|---|---|
| Usuario RRHH | Carga incapacidades, revisa alertas, corrige datos y aprueba radicación. |
| Líder Administrativo | Consulta dashboard gerencial operativo. |
| Laravel | Orquestador principal y fuente de verdad. |
| Microservicio AIRecobro | Motor externo de automatización. |
| EPS | Portal externo donde se radica o solicita transcripción. |
| ADRES | Fuente externa para validar EPS. |
| RETHUS | Fuente externa para validar médico. |

### 4.2 Acciones

| Acción | Responsable |
|---|---|
| Cargar incapacidad | Usuario RRHH / Laravel |
| Crear caso preliminar | Laravel |
| Enviar job | Laravel |
| Ejecutar OCR | Microservicio |
| Validar ADRES | Microservicio |
| Validar RETHUS | Microservicio |
| Generar alertas | Microservicio / Laravel |
| Validar/corregir caso | Usuario RRHH / Laravel |
| Aprobar radicación | Usuario RRHH / Laravel |
| Ejecutar RPA EPS | Microservicio |
| Capturar evidencia | Microservicio |
| Persistir estado final | Laravel |
| Mostrar dashboard | Laravel |

### 4.3 Datos

Datos mínimos del flujo:

| Dato | Descripción |
|---|---|
| Empresa | Organización empleadora asociada a la incapacidad. |
| Trabajador | Persona incapacitada. |
| Caso preliminar | Registro mínimo creado antes del OCR. |
| Incapacidad | Entidad principal del proceso. |
| Adjuntos | Documentos PDF/JPG/PNG y soportes. |
| Médico | Profesional emisor o relacionado con la incapacidad. |
| EPS | Entidad operativa para validación/radicación. |
| Job de automatización | Unidad de trabajo enviada al microservicio. |
| Eventos | Trazabilidad de acciones. |
| Evidencias | Screenshots, comprobantes y referencias de storage. |
| Alertas | Inconsistencias o riesgos detectados. |
| Métricas dashboard | Datos agregables para indicadores operativos. |

### 4.4 Automatizaciones

| Automatización | Responsable |
|---|---|
| OCR sobre documentos | Microservicio |
| Extracción estructurada | Microservicio |
| Validación ADRES | Microservicio |
| Validación RETHUS | Microservicio |
| Validación de reglas de tamaño por EPS | Microservicio |
| RPA Playwright para mínimo tres EPS | Microservicio |
| Captura de screenshot final | Microservicio |
| Callbacks de progreso y resultado | Microservicio |

### 4.5 Decisiones

| Decisión | Criterio |
|---|---|
| ¿El OCR tiene confianza suficiente? | Nivel de confianza global y por campo. |
| ¿La EPS del documento coincide con ADRES? | Comparación EPS detectada vs EPS validada. |
| ¿El médico fue validado en RETHUS? | Resultado de consulta externa. |
| ¿El archivo cumple tamaño máximo EPS? | Reglas por EPS. |
| ¿Faltan soportes? | Reglas por flujo y EPS. |
| ¿El caso queda listo para radicación? | Validaciones mínimas + revisión humana. |
| ¿El caso queda en riesgo? | Alertas warning/blocking/critical. |
| ¿El flujo requiere transcripción o radicación? | Decisión de Laravel según negocio. |
| ¿La radicación fue exitosa? | Radicado, comprobante o evidencia final. |
| ¿Debe reintentarse o pasar a intervención humana? | Tipo de error y `retryable`. |

### 4.6 Recomendaciones

El sistema debe generar recomendaciones accionables cuando detecte inconsistencias, riesgos o bloqueos.

Las recomendaciones tienen como objetivo ayudar al usuario a mejorar la calidad del caso antes de radicarlo.

Las recomendaciones no garantizan aceptación, pago ni recobro efectivo.

| Tipo de recomendación | Ejemplo |
|---|---|
| Corrección de datos | Corregir fecha de inicio o fecha fin porque no coincide con los días de incapacidad. |
| Validación manual | Revisar manualmente el médico porque no fue encontrado en RETHUS. |
| Soporte documental | Adjuntar soporte faltante requerido por la EPS. |
| Calidad documental | Cargar una versión más legible del documento. |
| Regla EPS | Comprimir archivo porque supera el tamaño máximo permitido por la EPS. |
| Revisión EPS | Validar EPS porque la detectada en el documento no coincide con ADRES. |
| Reintento operativo | Reintentar más tarde porque el portal EPS no respondió. |

### 4.7 Auditoría

Toda acción relevante debe registrar:

| Campo | Obligatorio | Descripción |
|---|---:|---|
| `job_uuid` | Sí | Identificador del job. |
| `incapacidad_uuid` | Sí | Identificador del caso. |
| `event` | Sí | Evento emitido. |
| `status` | Sí | Estado técnico del evento. |
| `timestamp` | Sí | Fecha/hora del evento. |
| `actor` | Recomendado | Actor o sistema que origina la acción. |
| `component` | Sí | Componente responsable. |
| `message` | Sí | Mensaje seguro y accionable. |
| `metadata_sanitized` | Recomendado | Datos técnicos sin secretos. |
| `correlation_id` | Sí | ID para trazabilidad distribuida. |

---

## 5. Entidades y Relaciones

### 5.1 Diagrama entidad-relación conceptual

```mermaid
erDiagram
    EMPRESA ||--o{ TRABAJADOR : tiene
    TRABAJADOR ||--o{ INCAPACIDAD : registra
    INCAPACIDAD ||--o{ ADJUNTO : contiene
    INCAPACIDAD ||--o{ AUTOMATION_JOB : procesa
    INCAPACIDAD ||--o{ EVENTO_AUDITORIA : genera
    INCAPACIDAD ||--o{ EVIDENCIA : produce
    INCAPACIDAD ||--o{ ALERTA_RIESGO : contiene
    INCAPACIDAD }o--|| EPS : pertenece
    INCAPACIDAD }o--o| MEDICO : emitida_por
    AUTOMATION_JOB ||--o{ EVENTO_AUDITORIA : reporta
    AUTOMATION_JOB ||--o{ EVIDENCIA : captura
    EPS ||--o{ EPS_ADAPTER : implementa
    DASHBOARD_METRIC }o--|| EMPRESA : resume

    EMPRESA {
        int id
        string tipo_identificacion
        string numero_identificacion
        string razon_social
        string correo_contacto
        string telefono_contacto
    }

    TRABAJADOR {
        int id
        string tipo_documento
        string numero_documento
        string nombres
        string apellidos
        string eps_actual
        string tipo_cotizante
        decimal ibc
    }

    INCAPACIDAD {
        int id
        string uuid
        string estado_actual
        date fecha_inicio
        date fecha_fin
        int dias_incapacidad
        string diagnostico
        string eps_detectada
        string eps_validada
        decimal valor_potencial_estimado
        decimal valor_en_riesgo_estimado
    }

    ADJUNTO {
        int archivo_id
        string tipo
        string nombre_original
        string mime_type
        int size_kb
        string url_temporal
    }

    AUTOMATION_JOB {
        string uuid
        string type
        string status
        int progress
        string callback_url
        datetime created_at
        datetime finished_at
    }

    EVENTO_AUDITORIA {
        string event
        string status
        string message
        datetime timestamp
        json metadata_sanitized
    }

    EVIDENCIA {
        string tipo
        string storage_key
        string mime_type
        string checksum
        datetime captured_at
    }

    ALERTA_RIESGO {
        string code
        string severity
        string message
        string source
        bool blocking
    }

    EPS {
        string code
        string name
        int max_file_size_kb
        bool active
    }

    MEDICO {
        string documento
        string nombre
        string registro_medico
        string rethus_status
    }

    EPS_ADAPTER {
        string eps_code
        string flow_type
        string adapter_version
        bool active
    }

    DASHBOARD_METRIC {
        string metric_name
        decimal metric_value
        date period_start
        date period_end
    }
```

---

## 6. Estados del Caso

### 6.1 Estados principales

| Estado | Descripción | Dueño |
|---|---|---|
| `pendiente_extraccion` | Caso creado, pendiente de OCR. | Laravel |
| `extraccion_en_proceso` | OCR en ejecución. | Microservicio reporta, Laravel persiste |
| `pendiente_validacion_humana` | Datos extraídos requieren revisión. | Laravel |
| `en_riesgo` | Caso con alertas críticas. | Laravel |
| `listo_para_radicacion` | Caso validado y aprobable. | Laravel |
| `en_radicacion` | RPA EPS en ejecución. | Microservicio reporta, Laravel persiste |
| `radicada` | Caso radicado exitosamente. | Laravel |
| `transcripcion_solicitada` | Solicitud de transcripción realizada. | Laravel |
| `fallida_con_accion_requerida` | Fallo que requiere intervención humana. | Laravel |
| `cancelada` | Caso cancelado por usuario o regla. | Laravel |

### 6.2 Máquina de estados

```mermaid
stateDiagram-v2
    [*] --> pendiente_extraccion

    pendiente_extraccion --> extraccion_en_proceso: job_received / ocr_started
    extraccion_en_proceso --> pendiente_validacion_humana: ocr/adres/rethus success
    extraccion_en_proceso --> en_riesgo: inconsistencias detectadas
    extraccion_en_proceso --> fallida_con_accion_requerida: error bloqueante

    pendiente_validacion_humana --> listo_para_radicacion: usuario aprueba
    pendiente_validacion_humana --> en_riesgo: usuario confirma alerta
    en_riesgo --> pendiente_validacion_humana: usuario corrige
    en_riesgo --> fallida_con_accion_requerida: no radicable

    listo_para_radicacion --> en_radicacion: usuario solicita radicación
    en_radicacion --> radicada: radicación exitosa
    en_radicacion --> transcripcion_solicitada: transcripción exitosa
    en_radicacion --> fallida_con_accion_requerida: error RPA

    fallida_con_accion_requerida --> pendiente_validacion_humana: usuario corrige
    radicada --> [*]
    transcripcion_solicitada --> [*]
    cancelada --> [*]
```

---

## 7. Eventos Mínimos de Trazabilidad

### 7.1 Eventos obligatorios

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

### 7.2 Estructura estándar de evento

```json
{
  "job_uuid": "job-123",
  "incapacidad_uuid": "inc-456",
  "event": "ocr_started",
  "status": "running",
  "progress": 20,
  "message": "OCR iniciado",
  "timestamp": "2026-05-23T10:15:00-05:00",
  "metadata": {
    "component": "ocr_service",
    "attempt": 1
  }
}
```

### 7.3 Reglas de eventos

| # | Regla |
|---:|---|
| 1 | Todo evento debe incluir `job_uuid`. |
| 2 | Todo evento debe incluir `incapacidad_uuid`. |
| 3 | Todo evento debe tener `status`. |
| 4 | Todo evento debe ser seguro para persistir. |
| 5 | Ningún evento puede incluir credenciales, cookies, tokens ni URLs sensibles completas. |
| 6 | Los errores deben ser accionables. |
| 7 | Los eventos deben permitir reconstruir la historia del caso. |

---

## 8. Contratos de API

### 8.1 Seguridad HTTP

Todas las llamadas Laravel → Microservicio deben usar:

```http
Authorization: Bearer INTERNAL_TOKEN
Content-Type: application/json
```

Recomendación para fases siguientes:

```http
X-Signature: HMAC_SHA256(payload, shared_secret)
X-Request-Id: correlation id
```

### 8.2 Endpoint principal

```http
POST /automation/jobs
```

#### 8.2.1 Descripción

Recibe jobs desde Laravel.

El microservicio debe responder rápido con `202 Accepted`.

El procesamiento real ocurre en segundo plano.

#### 8.2.2 Tipos de job soportados

```text
ocr_adres_rethus
solicitud_transcripcion
eps_radicacion
```

#### 8.2.3 Request

```json
{
  "job": {
    "uuid": "job-123",
    "type": "ocr_adres_rethus",
    "callback_url": "https://laravel-app.com/api/internal/automation/jobs/job-123/result"
  },
  "empresa": {
    "id": 33,
    "tipo_identificacion": "NIT",
    "numero_identificacion": "900123456",
    "razon_social": "EMPRESA SAS",
    "correo_contacto": "nomina@empresa.com",
    "telefono_contacto": "3000000000"
  },
  "trabajador": {
    "id": 789,
    "tipo_documento": "CC",
    "numero_documento": "123456789",
    "nombres": "JUAN CARLOS",
    "apellidos": "PEREZ LOPEZ",
    "eps_actual": "SANITAS",
    "tipo_cotizante": "DEPENDIENTE",
    "ibc": 2500000
  },
  "caso_preliminar": {
    "id": 456,
    "uuid": "inc-456",
    "estado_actual": "pendiente_extraccion"
  },
  "adjuntos": [
    {
      "tipo": "CERTIFICADO_INCAPACIDAD",
      "archivo_id": 1001,
      "nombre_original": "incapacidad.pdf",
      "mime_type": "application/pdf",
      "size_kb": 850,
      "url_temporal": "https://storage-temporal.example.com/signed-url"
    }
  ],
  "options": {
    "force_reprocess": false,
    "priority": "normal",
    "requested_by": "user-123"
  }
}
```

#### 8.2.4 Response inmediata

```json
{
  "job_uuid": "job-123",
  "incapacidad_uuid": "inc-456",
  "status": "accepted",
  "message": "Job aceptado para procesamiento",
  "accepted_at": "2026-05-23T10:15:00-05:00"
}
```

#### 8.2.5 HTTP status esperados

| Código | Uso |
|---:|---|
| `202` | Job aceptado. |
| `400` | Payload inválido. |
| `401` | Token ausente o inválido. |
| `403` | Callback URL no autorizada. |
| `409` | Job duplicado. |
| `413` | Payload demasiado grande. |
| `422` | Job no procesable por reglas de negocio. |
| `500` | Error interno no controlado. |

---

## 9. Callbacks Microservicio → Laravel

### 9.1 Callback de progreso

```http
POST {callback_url}
Content-Type: application/json
Authorization: Bearer CALLBACK_TOKEN
```

```json
{
  "job_uuid": "job-123",
  "incapacidad_uuid": "inc-456",
  "event": "adres_finished",
  "status": "running",
  "progress": 55,
  "message": "Validación ADRES finalizada",
  "timestamp": "2026-05-23T10:16:00-05:00",
  "result_partial": {
    "adres": {
      "status": "success",
      "eps_encontrada": "SANITAS",
      "matches_document_eps": true
    }
  }
}
```

### 9.2 Callback final exitoso

```json
{
  "job_uuid": "job-123",
  "incapacidad_uuid": "inc-456",
  "event": "job_completed",
  "status": "success",
  "progress": 100,
  "message": "Job completado exitosamente",
  "timestamp": "2026-05-23T10:20:00-05:00",
  "result": {
    "ocr": {
      "status": "processed",
      "confidence": 0.91,
      "pages_processed": 1,
      "warnings": []
    },
    "extracted_fields": {
      "fecha_inicio": "2026-05-01",
      "fecha_fin": "2026-05-05",
      "dias_incapacidad": 5,
      "eps_detectada": "SANITAS",
      "diagnostico": "Texto extraído",
      "medico_nombre": "NOMBRE MEDICO",
      "registro_medico": "RM123"
    },
    "adres": {
      "status": "success",
      "eps_encontrada": "SANITAS",
      "matches_document_eps": true
    },
    "rethus": {
      "status": "success",
      "rethus": "VALIDADO",
      "medico_nombre": "NOMBRE MEDICO"
    },
    "risk": {
      "overall_status": "listo_para_validacion",
      "alerts": []
    }
  },
  "evidences": []
}
```

### 9.3 Callback final de radicación exitosa

```json
{
  "job_uuid": "job-456",
  "incapacidad_uuid": "inc-456",
  "event": "job_completed",
  "status": "success",
  "progress": 100,
  "message": "Radicación completada",
  "timestamp": "2026-05-23T10:40:00-05:00",
  "result": {
    "radicacion": {
      "flow_type": "eps_radicacion",
      "eps": "SANITAS",
      "numero_radicado": "RAD-123456",
      "estado_sugerido": "radicada"
    }
  },
  "evidences": [
    {
      "type": "screenshot_final",
      "storage_key": "evidences/inc-456/job-456/final.png",
      "mime_type": "image/png",
      "checksum": "sha256:example",
      "captured_at": "2026-05-23T10:39:55-05:00"
    }
  ]
}
```

### 9.4 Callback de error

```json
{
  "job_uuid": "job-456",
  "incapacidad_uuid": "inc-456",
  "event": "job_failed",
  "status": "error",
  "progress": 80,
  "message": "El portal EPS no permitió cargar el archivo",
  "timestamp": "2026-05-23T10:40:00-05:00",
  "error": {
    "code": "EPS_FILE_SIZE_EXCEEDED",
    "severity": "blocking",
    "source": "eps_adapter",
    "retryable": false,
    "user_action_required": true,
    "safe_detail": "El archivo supera el tamaño máximo permitido por la EPS"
  },
  "evidences": [
    {
      "type": "screenshot_error",
      "storage_key": "evidences/inc-456/job-456/error.png",
      "mime_type": "image/png",
      "checksum": "sha256:example",
      "captured_at": "2026-05-23T10:39:55-05:00"
    }
  ]
}
```

---

## 10. Modelos Pydantic del Microservicio

### 10.1 `JobType`

```python
from enum import StrEnum

class JobType(StrEnum):
    OCR_ADRES_RETHUS = "ocr_adres_rethus"
    SOLICITUD_TRANSCRIPCION = "solicitud_transcripcion"
    EPS_RADICACION = "eps_radicacion"
```

### 10.2 `JobStatus`

```python
from enum import StrEnum

class JobStatus(StrEnum):
    ACCEPTED = "accepted"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    CANCELLED = "cancelled"
```

### 10.3 `Severity`

```python
from enum import StrEnum

class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"
    CRITICAL = "critical"
```

### 10.3 `RiskOverallStatus`

```python
from enum import StrEnum

class RiskOverallStatus(StrEnum):
    SIN_ALERTAS = "sin_alertas"
    REQUIERE_REVISION = "requiere_revision"
    EN_RIESGO = "en_riesgo"
    BLOQUEADO = "bloqueado"
```

### 10.4 `RecommendationActionType`

```python
from enum import StrEnum

class RecommendationActionType(StrEnum):
    CORRECT_DATA = "correct_data"
    MANUAL_VALIDATION = "manual_validation"
    UPLOAD_SUPPORT = "upload_support"
    IMPROVE_DOCUMENT_QUALITY = "improve_document_quality"
    COMPRESS_FILE = "compress_file"
    RETRY_LATER = "retry_later"
    CONTACT_EPS = "contact_eps"
    NO_ACTION_REQUIRED = "no_action_required"
```

### 10.5 Request principal

```python
from pydantic import BaseModel, Field, HttpUrl
from typing import Literal

class JobPayload(BaseModel):
    uuid: str = Field(min_length=1)
    type: JobType
    callback_url: HttpUrl

class EmpresaPayload(BaseModel):
    id: int
    tipo_identificacion: str
    numero_identificacion: str
    razon_social: str
    correo_contacto: str | None = None
    telefono_contacto: str | None = None

class TrabajadorPayload(BaseModel):
    id: int
    tipo_documento: str
    numero_documento: str
    nombres: str
    apellidos: str
    eps_actual: str | None = None
    tipo_cotizante: str | None = None
    ibc: float | None = None

class CasoPreliminarPayload(BaseModel):
    id: int
    uuid: str
    estado_actual: str

class AdjuntoPayload(BaseModel):
    tipo: str
    archivo_id: int
    nombre_original: str
    mime_type: Literal["application/pdf", "image/jpeg", "image/png"]
    size_kb: int
    url_temporal: HttpUrl

class JobOptions(BaseModel):
    force_reprocess: bool = False
    priority: Literal["low", "normal", "high"] = "normal"
    requested_by: str | None = None

class AutomationJobRequest(BaseModel):
    job: JobPayload
    empresa: EmpresaPayload
    trabajador: TrabajadorPayload
    caso_preliminar: CasoPreliminarPayload
    adjuntos: list[AdjuntoPayload]
    options: JobOptions = JobOptions()
```

---

## 11. OCR Engine para MVP

### 11.1 Motor OCR definido

El OCR del MVP se compone de dos capas separadas:

1. **`OcrAdapter` / `OcrService`**: extraen solo texto bruto desde un archivo local.
2. **`FieldExtractionService`**: transforma `raw_text` en campos estructurados de negocio.

#### Selección de proveedor OCR

| Variable | Valores | Comportamiento |
|---|---|---|
| `OCR_PROVIDER` | `mock` (default) | Usa `MockOcrAdapter` para tests y demo controlado. |
| `OCR_PROVIDER` | `paddle` | Usa `PaddleOcrAdapter` con PaddleOCR ejecutado **localmente**. |
| `OCR_FALLBACK_TO_MOCK` | `true` (default) | Si PaddleOCR no está instalado, cae a `MockOcrAdapter` con warning. |
| `OCR_FALLBACK_TO_MOCK` | `false` | Falla de forma controlada si PaddleOCR no está disponible. |

`PaddleOCR` es la implementación real opcional para entornos que requieran OCR local sobre PDF/JPG/PNG.

Razones para mantener OCR local:

- Evita enviar documentos médicos a proveedores externos.
- Permite procesar PDF, JPG y PNG.
- Soporta documentos escaneados o fotografiados.
- Entrega texto y confianza útiles para evaluación de riesgo posterior.

El OCR **no** es fuente definitiva de verdad.

El texto OCR debe tratarse como borrador y pasar por extracción estructurada, validación de riesgo, recomendaciones y revisión humana.

### 11.2 Arquitectura por adapter

El sistema implementa OCR mediante una interfaz común `OcrAdapter` y una factory de selección:

```python
def get_ocr_adapter(settings: Settings) -> OcrAdapter:
    ...
```

Implementaciones actuales y previstas:

| Adapter | Uso |
|---|---|
| `MockOcrAdapter` | **Default** para tests, demo controlado y fallback cuando PaddleOCR no está instalado. |
| `PaddleOcrAdapter` | Implementación real **local** seleccionable con `OCR_PROVIDER=paddle`. |
| `TesseractOcrAdapter` | Fallback local opcional (fase futura). |
| `CloudOcrAdapter` | Fase futura para AWS Textract, Azure Document Intelligence o Google Document AI. **No usar en MVP** por datos médicos sensibles. |

Archivos OCR relevantes:

```text
app/adapters/ocr/base.py
app/adapters/ocr/mock.py
app/adapters/ocr/paddle.py
app/adapters/ocr/factory.py
app/services/ocr_service.py
app/services/field_extraction_service.py
```

### 11.3 Contrato mínimo del adapter OCR

`OcrAdapter` expone **un único método**. No debe incluir `extract_fields()`.

```python
from typing import Protocol

class OcrAdapter(Protocol):
    async def extract_text(self, file_path: str) -> OcrTextResult:
        ...
```

La extracción de campos estructurados **no** pertenece al adapter OCR.

### 11.4 Salida mínima esperada del OCR

La única salida del adapter OCR es `OcrTextResult`:

```python
class OcrTextResult(BaseModel):
    raw_text: str
    confidence: float | None
    pages_processed: int
    warnings: list[str] = []
```

Reglas sobre esta salida:

| # | Regla |
|---:|---|
| 1 | `raw_text` es borrador técnico; no se envía completo en callbacks ni logs. |
| 2 | `confidence` es confianza global del motor cuando esté disponible. |
| 3 | `pages_processed` indica cuántas páginas/imágenes se procesaron. |
| 4 | `warnings` contiene alertas técnicas del motor (`OCR_EMPTY_TEXT`, `OCR_LOW_CONFIDENCE`, `PDF_CONVERSION_FAILED`, etc.). |

`OcrFieldResult` y `OcrExtractedField` **no** forman parte del contrato OCR. Eran un diseño anterior y quedaron reemplazados por la separación adapter + `FieldExtractionService`.

### 11.5 Extracción estructurada (`FieldExtractionService`)

Los campos de negocio se extraen **después** del OCR, en `FieldExtractionService.extract_fields(raw_text)`:

```python
class ExtractedIncapacityFields(BaseModel):
    trabajador_nombre: str | None
    trabajador_documento: str | None
    fecha_inicio: date | None
    fecha_fin: date | None
    dias_incapacidad: int | None
    eps_detectada: str | None
    diagnostico: str | None
    medico_nombre: str | None
    registro_medico: str | None
    ips_emisora: str | None
    tipo_incapacidad: str | None
    extraction_warnings: list[str] = []
```

Campos mínimos a extraer:

| Campo | Descripción |
|---|---|
| `trabajador_nombre` | Nombre del trabajador detectado en el documento. |
| `trabajador_documento` | Número de documento del trabajador. |
| `fecha_inicio` | Fecha inicial de la incapacidad. |
| `fecha_fin` | Fecha final de la incapacidad. |
| `dias_incapacidad` | Número de días de incapacidad. |
| `eps_detectada` | EPS mencionada en el documento. |
| `diagnostico` | Diagnóstico o descripción médica, si es legible. |
| `medico_nombre` | Nombre del médico tratante. |
| `registro_medico` | Registro médico o tarjeta profesional, si aparece. |
| `ips_emisora` | IPS, clínica o entidad que emitió el documento. |

`FieldExtractionService` **no** genera riesgo, recomendaciones ni callbacks.

### 11.6 Descarga segura de adjuntos (`EvidenceService`)

Antes de ejecutar OCR, `job_runner` debe descargar el adjunto principal mediante `EvidenceService`:

```python
local_path = await evidence_service.download_primary_attachment(
    job_uuid=job_uuid,
    incapacidad_uuid=incapacidad_uuid,
    adjunto=adjunto,
)
```

Reglas:

| # | Regla |
|---:|---|
| 1 | Descargar desde `url_temporal` a `{JOB_WORKSPACE_ROOT}/{incapacidad_uuid}/{job_uuid}/`. |
| 2 | Aislar workspace por `job_uuid`; no mezclar archivos entre jobs. |
| 3 | Validar MIME permitido (`application/pdf`, `image/jpeg`, `image/png`). |
| 4 | Validar host si `ATTACHMENT_ALLOWED_HOSTS` está configurado. |
| 5 | No loggear `url_temporal` completa; usar referencia sanitizada (`host + path + ?[redacted]`). |
| 6 | Pasar solo la ruta local a `OcrService`. |
| 7 | Si la descarga falla, emitir `job_failed` con código `ATTACHMENT_DOWNLOAD_FAILED`. |

### 11.7 Reglas OCR

| # | Regla |
|---:|---|
| 1 | OCR produce borradores de texto, no datos definitivos. |
| 2 | `OcrAdapter` solo implementa `extract_text()`; nunca `extract_fields()`. |
| 3 | La extracción estructurada pertenece a `FieldExtractionService`. |
| 4 | Si `confidence` es baja, el adapter puede agregar warning `OCR_LOW_CONFIDENCE`; `RiskService` evalúa alertas de negocio. |
| 5 | Si no se detecta `fecha_inicio` en campos extraídos, `RiskService` genera alerta `MISSING_START_DATE`. |
| 6 | Si no se detecta documento del trabajador, `RiskService` genera alerta `MISSING_WORKER_DOCUMENT`. |
| 7 | Si el documento es ilegible, debe generarse recomendación para cargar una versión más clara. |
| 8 | No imprimir `raw_text` completo en logs. |
| 9 | No imprimir `url_temporal` completa en logs. |
| 10 | Los documentos médicos no deben enviarse a proveedores externos durante el MVP. |
| 11 | `MockOcrAdapter` permanece como default para tests/demo; `PaddleOcrAdapter` es opcional vía `OCR_PROVIDER=paddle`. |

## 12. Lógica de Casos de Uso

### 12.1 Caso de uso: recibir job

#### Función

```python
async def accept_job(payload: AutomationJobRequest) -> AcceptedJobResponse:
    ...
```

#### Input

```text
AutomationJobRequest
```

#### Output

```python
class AcceptedJobResponse(BaseModel):
    job_uuid: str
    incapacidad_uuid: str
    status: Literal["accepted"]
    message: str
    accepted_at: datetime
```

#### Validaciones

| # | Validación |
|---:|---|
| 1 | Token interno válido. |
| 2 | `job.uuid` no vacío. |
| 3 | `callback_url` permitida por allowlist o firma. |
| 4 | Debe existir al menos un adjunto. |
| 5 | El tipo MIME debe ser permitido. |
| 6 | Job type debe estar soportado. |
| 7 | Si el job ya fue aceptado, responder `409`. |
| 8 | Para jobs `ocr_adres_rethus`, debe existir `caso_preliminar.uuid`. |
| 9 | Para jobs `eps_radicacion` o `solicitud_transcripcion`, debe existir `incapacidad.uuid`. |

---

### 12.2 Caso de uso: OCR + ADRES + RETHUS

#### Función

```python
async def process_ocr_adres_rethus(payload: AutomationJobRequest) -> ProcessingResult:
    ...
```

#### Input requerido

| Input | Descripción |
|---|---|
| Documento adjunto | PDF/JPG/PNG a procesar. |
| Datos del trabajador | Tipo y número de documento, nombres, EPS actual e IBC si aplica. |
| Caso preliminar | Registro creado por Laravel antes del OCR. |
| Callback URL | Endpoint Laravel para progreso y resultado. |

#### Output esperado

```python
class ProcessingResult(BaseModel):
    ocr: OcrResult
    extracted_fields: ExtractedIncapacityFields
    adres: AdresResult | None
    rethus: RethusResult | None
    risk: RiskAssessment
    evidences: list[EvidenceRef]
```

#### Flujo legible por agente

```mermaid
sequenceDiagram
    participant L as Laravel
    participant MS as Microservicio
    participant E as EvidenceService
    participant OCR as OcrService/OcrAdapter
    participant F as FieldExtractionService
    participant A as ADRES
    participant R as RETHUS
    participant RS as RiskService

    L->>MS: POST /automation/jobs type=ocr_adres_rethus
    MS-->>L: 202 Accepted

    MS->>L: callback job_received
    MS->>E: descargar adjunto seguro
    MS->>L: callback ocr_started
    MS->>OCR: extract_text(file_path)
    OCR-->>MS: OcrTextResult
    MS->>F: extract_fields(raw_text)
    F-->>MS: ExtractedIncapacityFields
    MS->>L: callback ocr_finished

    MS->>L: callback adres_started
    MS->>A: consultar fuente oficial ADRES web con tipo_documento y numero_documento
    A-->>MS: AdresResult con eps_encontrada, estado o error controlado
    MS->>L: callback adres_finished

    MS->>L: callback rethus_started
    MS->>R: validar médico
    R-->>MS: RethusResult
    MS->>L: callback rethus_finished

    MS->>RS: evaluar riesgo y recomendaciones
    RS-->>MS: RiskAssessment
    MS->>L: callback validation_finished
    MS->>L: callback job_completed
```

#### Reglas

| # | Regla |
|---:|---|
| 1 | Si OCR falla completamente, el job debe terminar con `job_failed`. |
| 2 | OCR solo extrae texto bruto, confianza, páginas procesadas y warnings técnicos. |
| 3 | `FieldExtractionService` extrae datos estructurados desde `raw_text`. |
| 4 | Si OCR tiene baja confianza, debe generarse alerta `OCR_LOW_CONFIDENCE`. |
| 5 | ADRES debe consultarse con `tipo_documento`, `numero_documento` y `fecha_inicio`. |
| 6 | Si no existe `fecha_inicio`, ADRES no debe ejecutarse y debe retornar estado controlado. |
| 7 | RETHUS debe ejecutarse si hay información mínima del médico. |
| 8 | Si RETHUS no puede validar, no siempre bloquea; depende de severidad. |
| 9 | El resultado nunca debe sobrescribir datos definitivos en Laravel sin validación humana. |
| 10 | No se debe incluir `raw_text` completo en callbacks ni logs. |
| 11 | Los documentos médicos no deben enviarse a proveedores externos en modo demo/local. |

---

#### 12.2.1 Consulta real ADRES

Para la validación real de EPS operativa, la fuente oficial disponible será:

    https://www.adres.gov.co/consulte-su-eps

Esta fuente corresponde a una consulta web oficial de ADRES, no a una API HTTP pública del proyecto.

Por lo tanto, la integración real está implementada mediante un adapter web desacoplado detrás de la interfaz `AdresAdapter` (`AdresWebAdapter`).

Nombres permitidos para la implementación:

    AdresWebAdapter
    PlaywrightAdresAdapter

La decisión final del nombre debe mantenerse consistente con la estructura de carpetas del proyecto.

#### Responsabilidades del adapter real ADRES

| # | Responsabilidad |
|---:|---|
| 1 | Abrir la fuente oficial ADRES. |
| 2 | Diligenciar tipo de documento. |
| 3 | Diligenciar número de documento. |
| 4 | Ejecutar la consulta disponible en la página. |
| 5 | Extraer EPS encontrada, estado de afiliación y demás datos visibles si existen. |
| 6 | Retornar `AdresResult`. |
| 7 | Manejar timeouts, indisponibilidad, iframes, errores de portal o bloqueos. |
| 8 | Delegar desafíos de verificación (captcha, validación humana autorizada) a `VerificationChallengeHandler` inyectado cuando aplique. |
| 9 | No persistir datos directamente. |
| 10 | No loggear documento completo ni información sensible innecesaria. |
| 11 | No usar endpoints no oficiales ni técnicas de evasión. |

#### Reglas

| # | Regla |
|---:|---|
| 1 | ADRES debe consultarse con `tipo_documento`, `numero_documento` y `fecha_inicio`. |
| 2 | Si falta `fecha_inicio`, ADRES no debe ejecutarse. |
| 3 | Si falta documento del trabajador, ADRES no debe ejecutarse. |
| 4 | Si la fuente ADRES no está disponible, debe retornarse error controlado `ADRES_UNAVAILABLE`. |
| 5 | Si la página genera timeout, debe retornarse error controlado `ADRES_PORTAL_TIMEOUT`. |
| 6 | Si la página bloquea automatización, debe retornarse error controlado `ADRES_PORTAL_ACCESS_BLOCKED`. |
| 7 | Si la página exige captcha o validación humana, debe retornarse error controlado `ADRES_CAPTCHA_REQUIRED` cuando no hay handler inyectado, o delegarse al `VerificationChallengeHandler` configurado. |
| 8 | Si el handler de verificación está `disabled`, debe retornarse error controlado `VERIFICATION_CHALLENGE_REQUIRED`. |
| 9 | Si el resultado visible no puede interpretarse, debe retornarse error controlado `ADRES_UNSUPPORTED_RESULT_FORMAT`. |
| 10 | La consulta ADRES debe tratarse como validación complementaria reportada a Laravel. |
| 11 | Laravel decide si actualiza la EPS del caso con base en reglas de negocio. |
| 12 | El microservicio solo reporta el resultado. |

#### Resultado esperado del adapter

El adapter real ADRES debe retornar un `AdresResult` equivalente a:

    status = success | error | skipped
    eps_encontrada = EPS encontrada si existe y es interpretable
    estado_afiliacion = estado visible si existe
    regimen = CONTRIBUTIVO | SUBSIDIADO | ESPECIAL | EXCEPCION | NO APLICA si existe
    vigencia_hasta = fecha de afiliación/vigencia visible si el portal la muestra
    matches_document_eps = comparación contra eps_detectada (calculada en AdresService)
    message = mensaje seguro si aplica

El parseo rechaza encabezados de tabla y textos institucionales del portal. Si solo hay headers sin fila de datos, debe reportarse `ADRES_UNSUPPORTED_RESULT_FORMAT`.

#### Comportamiento probado (`ADRES_PROVIDER=web`)

| # | Comportamiento |
|---:|---|
| 1 | Consulta la fuente oficial configurada en `ADRES_SOURCE_URL`. |
| 2 | Diligencia tipo y número de documento dentro del iframe de consulta. |
| 3 | Ejecuta submit robusto (Consultar, Enter, submit de formulario). |
| 4 | Lee resultado desde popup si aparece; si no, desde página/frame. |
| 5 | Extrae `eps_encontrada`, `estado_afiliacion`, `regimen` y `vigencia_hasta` cuando están visibles. |
| 6 | `AdresService` calcula `matches_document_eps` sin loggear el documento. |
| 7 | Ante fallo, retorna errores controlados (timeout, captcha, formato, fill/submit). |

#### Restricciones

| # | Restricción |
|---:|---|
| 1 | No hacer scraping masivo. |
| 2 | No evadir captcha, anti-bot, WAF o validaciones humanas. |
| 3 | No guardar números de documento en logs. |
| 4 | No imprimir HTML completo si contiene datos personales. |
| 5 | No tratar el resultado de ADRES como decisión final automática. |

---

#### 12.2.2 Configuración ADRES

##### Selección de proveedor ADRES

| Variable | Valores | Comportamiento |
|---|---|---|
| `ADRES_PROVIDER` | `mock` (default) | Usa `MockAdresAdapter` para tests y demo controlado. |
| `ADRES_PROVIDER` | `web` | Usa `AdresWebAdapter` contra la fuente oficial web ADRES; **probado localmente**. |
| `ADRES_SOURCE_URL` | URL oficial | Default: `https://www.adres.gov.co/consulte-su-eps`. |
| `ADRES_TIMEOUT_SECONDS` | entero | Timeout de la consulta web ADRES. Default: `30`. |
| `ADRES_FALLBACK_TO_MOCK` | `true` / `false` | Si el adapter web no puede inicializarse, cae a mock o falla. |

Alias aceptado en factory: `local` → `mock`.

##### Estructura esperada del adapter web

```text
app/adapters/adres/base.py      # Protocol AdresAdapter
app/adapters/adres/mock.py      # MockAdresAdapter (tests/demo)
app/adapters/adres/web.py       # AdresWebAdapter — consulta real probada; popup + parseo estricto
app/adapters/adres/portal_consultation.py  # Formulario, submit y parseo de resultado ADRES
app/adapters/adres/factory.py   # Selección por ADRES_PROVIDER; inyecta VerificationChallengeHandler
app/adapters/rethus/web.py      # RethusWebAdapter (estructura base; consulta real pendiente)
app/adapters/verification/      # Handler desacoplado para desafíos de verificación
app/services/adres_service.py   # Orquestación y enriquecimiento de resultado
```

##### Errores controlados ADRES (adapter web)

| Código | Cuándo aplica |
|---|---|
| `ADRES_UNAVAILABLE` | Fuente no disponible o fallo técnico general. |
| `ADRES_PORTAL_TIMEOUT` | La página no respondió dentro del timeout configurado. |
| `ADRES_PORTAL_ACCESS_BLOCKED` | Bloqueo o restricción de acceso automatizado. |
| `ADRES_CAPTCHA_REQUIRED` | Captcha o validación humana requerida (sin handler o flujo legacy). |
| `VERIFICATION_CHALLENGE_REQUIRED` | Desafío de verificación detectado y el provider configurado está `disabled` o no resuelve. |
| `ADRES_UNSUPPORTED_RESULT_FORMAT` | Resultado visible no interpretable de forma segura. |
| `ADRES_FORM_FILL_FAILED` | No fue posible diligenciar el número de documento en el formulario. |
| `ADRES_FORM_SUBMIT_FAILED` | No fue posible ejecutar la consulta desde el formulario. |
| `ADRES_PROVIDER_NOT_SUPPORTED` | Provider o configuración inválida en factory. |

##### Privacidad y no evasión

| # | Regla |
|---:|---|
| 1 | No registrar número de documento completo en logs. |
| 2 | No imprimir HTML completo de la página si contiene datos personales. |
| 3 | No usar endpoints no oficiales ni técnicas de evasión anti-bot, WAF o captcha. |
| 4 | No hacer scraping masivo. |
| 5 | Si aparece captcha o bloqueo, reportar error controlado y detener la consulta. |
| 6 | ADRES es validación complementaria; Laravel decide acciones de negocio. |

Estado actual del MVP:

- `AdresWebAdapter` con consulta real **probada localmente** (`ADRES_PROVIDER=web`).
- Soporta resultado en popup, parseo estricto y errores controlados de formulario/portal.
- `RethusWebAdapter` existe como estructura base desacoplada; consulta real RETHUS pendiente.
- `VerificationChallengeHandler` existe como interfaz configurable; la implementación concreta del solver queda para una fase posterior.
- Tests y demo automatizados pueden seguir usando `ADRES_PROVIDER=mock`.
- Prueba manual de consulta real: `scripts/run_adres_web_check.py`.

---

#### 12.2.3 Desafíos de verificación (`VerificationChallengeHandler`)

ADRES y RETHUS pueden presentar desafíos de verificación autorizados (por ejemplo captcha o validación humana en portales oficiales). Esos desafíos **no deben resolverse dentro de los adapters web** ni acoplarse a lógica específica de ADRES o RETHUS.

La resolución se delega a un handler desacoplado e inyectable:

```text
app/adapters/verification/
├── base.py       # Protocol VerificationChallengeHandler + VerificationChallengeContext
├── disabled.py   # DisabledVerificationChallengeHandler (default)
└── factory.py    # Selección por VERIFICATION_CHALLENGE_*
```

##### Interfaz

| Elemento | Descripción |
|---|---|
| `VerificationChallengeHandler` | Protocolo con `provider_name` y `handle_challenge(context)`. |
| `VerificationChallengeContext` | Contexto sanitizado: `source` (`adres` \| `rethus`), `challenge_type`, `page` opcional, `safe_metadata`. |
| `VerificationChallengeResult` | Resultado futuro del solver; en MVP solo existe la base. |

##### Inyección en adapters web

| Adapter | Inyección |
|---|---|
| `AdresWebAdapter` | Recibe `verification_challenge_handler` en constructor; la factory ADRES lo resuelve vía `get_verification_challenge_handler(settings)`. |
| `RethusWebAdapter` | Recibe `verification_challenge_handler` en constructor con el mismo patrón. |

Cuando el adapter detecta un desafío (`captcha_detected` o `captcha_required`), delega en el handler antes de continuar o fallar.

##### Configuración

| Variable | Default | Comportamiento |
|---|---|---|
| `VERIFICATION_CHALLENGE_ENABLED` | `false` | Si `false`, se usa provider `disabled`. |
| `VERIFICATION_CHALLENGE_PROVIDER` | `disabled` | Provider activo; en MVP solo `disabled` está implementado. |

Reglas de selección en factory:

| Condición | Resultado |
|---|---|
| `VERIFICATION_CHALLENGE_ENABLED=false` | `DisabledVerificationChallengeHandler` |
| `VERIFICATION_CHALLENGE_PROVIDER=disabled` | `DisabledVerificationChallengeHandler` |
| Provider habilitado distinto de `disabled` | Error de configuración hasta implementar solver real |

##### Comportamiento con provider `disabled`

| # | Regla |
|---:|---|
| 1 | El handler no intenta resolver captcha ni validación humana. |
| 2 | Retorna error controlado `VERIFICATION_CHALLENGE_REQUIRED`. |
| 3 | El adapter web mapea el error a `AdresProviderError` o `RethusProviderError` según la fuente. |
| 4 | Si no hay handler inyectado, el adapter mantiene errores legacy (`ADRES_CAPTCHA_REQUIRED`, etc.). |

##### Privacidad del handler

| # | Prohibición |
|---:|---|
| 1 | No loggear imágenes de captcha ni respuestas del solver. |
| 2 | No loggear números de documento ni datos personales del contexto. |
| 3 | No imprimir HTML completo de la página. |
| 4 | Solo registrar metadata sanitizada (`source`, `challenge_type`, señales detectadas, host). |

##### Estado MVP

| Elemento | Estado |
|---|---|
| Interfaz `VerificationChallengeHandler` | Implementada |
| Provider `disabled` | Implementado |
| Solver real autorizado | **Pendiente — fase posterior** |
| Contratos HTTP / callbacks | Sin cambios |

---

### 12.3 Caso de uso: radicación EPS

#### Función

```python
async def process_eps_radicacion(payload: AutomationJobRequest) -> RpaResult:
    ...
```

#### Input requerido

| Input | Descripción |
|---|---|
| Caso aprobado por Laravel | El microservicio no decide radicar por sí mismo. |
| EPS operativa validada | EPS destino del proceso. |
| Adjuntos requeridos | Documentos para cargar al portal. |
| Credencial referenciada | Debe usarse `credencial_ref`, no contraseña plana. |
| Tipo de flujo | `eps_radicacion`. |

#### Output esperado

```python
class RpaResult(BaseModel):
    eps: str
    flow_type: JobType
    status: Literal["success", "error"]
    numero_radicado: str | None = None
    numero_solicitud: str | None = None
    estado_sugerido: Literal[
        "radicada",
        "transcripcion_solicitada",
        "fallida_con_accion_requerida"
    ] | None = None
    evidences: list[EvidenceRef] = []
    error: ErrorPayload | None = None
```

#### Reglas

| # | Regla |
|---:|---|
| 1 | Solo se ejecuta si Laravel envía el job. |
| 2 | El microservicio no decide unilateralmente radicar. |
| 3 | Debe existir adaptador activo para la EPS. |
| 4 | Debe validarse tamaño máximo del archivo antes de entrar al portal. |
| 5 | Debe aislarse sesión de navegador por job. |
| 6 | Debe capturarse screenshot final obligatorio. |
| 7 | Si el portal no entrega radicado pero confirma recepción, se debe reportar como estado intermedio o evidencia de recepción. |
| 8 | Si ocurre error, debe capturarse evidencia cuando sea posible. |

---

### 12.3.1 Contrato técnico RPA/EPS

La ejecución RPA debe implementarse mediante adaptadores EPS desacoplados.

El microservicio solo ejecuta RPA cuando Laravel envía explícitamente un job operativo:

- `eps_radicacion`
- `solicitud_transcripcion`

El microservicio no decide unilateralmente radicar una incapacidad.

Laravel sigue siendo la fuente de verdad y conserva la persistencia del estado final.

#### Componentes obligatorios

| Componente | Responsabilidad |
|---|---|
| `BaseEpsAdapter` | Interfaz común para adaptadores EPS. |
| `EpsAdapterFactory` | Selecciona el adaptador EPS según `adapter_key` y flujo. |
| `RpaService` | Orquesta validaciones, selección de adaptador y ejecución RPA. |
| `RpaContext` | Contexto seguro de ejecución para un job RPA. |
| `RpaResult` | Resultado normalizado de radicación o transcripción. |

#### BaseEpsAdapter

Todo adaptador EPS debe implementar una interfaz común.

```python
from typing import Protocol

class BaseEpsAdapter(Protocol):
    eps_code: str
    adapter_key: str
    supported_flows: set[JobType]

    async def validate_preconditions(self, context: RpaContext) -> None:
        ...

    async def run(self, context: RpaContext) -> RpaResult:
        ...
```

Reglas:

| # | Regla |
|---:|---|
| 1 | Cada adaptador debe declarar `eps_code`. |
| 2 | Cada adaptador debe declarar `adapter_key`. |
| 3 | Cada adaptador debe declarar los flujos soportados en `supported_flows`. |
| 4 | Cada adaptador debe validar precondiciones antes de ejecutar RPA. |
| 5 | Cada adaptador debe retornar un `RpaResult`. |
| 6 | Cada adaptador debe capturar evidencia final si la ejecución llega al portal. |
| 7 | Cada adaptador debe capturar evidencia de error cuando sea posible. |
| 8 | Los adaptadores mock solo son válidos para tests/demo y no cuentan como adaptadores funcionales del MVP final. |

#### EpsAdapterFactory

Debe existir una factory para seleccionar el adaptador EPS correcto.

```python
def get_eps_adapter(adapter_key: str, flow_type: JobType) -> BaseEpsAdapter:
    ...
```

Reglas:

| # | Regla |
|---:|---|
| 1 | Debe seleccionar adaptador por `adapter_key`. |
| 2 | Debe validar que el adaptador soporte el flujo solicitado. |
| 3 | Si no existe adaptador, debe generar error controlado `EPS_ADAPTER_NOT_FOUND`. |
| 4 | Si el adaptador existe pero no soporta el flujo, debe generar error controlado `EPS_FLOW_NOT_SUPPORTED`. |
| 5 | No debe seleccionar adaptadores mock como adaptadores productivos. |

#### RpaService

El servicio RPA es el orquestador de la ejecución operativa EPS.

```python
async def process_rpa_job(payload: AutomationJobRequest) -> RpaResult:
    ...
```

Responsabilidades:

| # | Responsabilidad |
|---:|---|
| 1 | Validar que el job sea `eps_radicacion` o `solicitud_transcripcion`. |
| 2 | Validar que exista `radicacion.eps_code`. |
| 3 | Validar que exista `radicacion.adapter_key`. |
| 4 | Validar que exista `radicacion.credencial_ref`. |
| 5 | Validar tamaño máximo de adjuntos según configuración EPS. |
| 6 | Construir `RpaContext`. |
| 7 | Seleccionar adaptador mediante `EpsAdapterFactory`. |
| 8 | Ejecutar `validate_preconditions()`. |
| 9 | Ejecutar `run()`. |
| 10 | Retornar `RpaResult`. |
| 11 | No enviar callbacks directamente. |
| 12 | No escribir en base de datos Laravel. |
| 13 | No loggear credenciales, tokens, cookies ni URLs temporales completas. |

#### RpaContext

`RpaContext` representa el contexto seguro necesario para ejecutar un job RPA.

```python
class RpaContext(BaseModel):
    job_uuid: str
    incapacidad_uuid: str
    flow_type: JobType
    empresa: EmpresaPayload
    trabajador: TrabajadorPayload
    incapacidad: IncapacidadPayload
    medico: MedicoPayload | None = None
    radicacion: RadicacionPayload
    adjuntos: list[AdjuntoPayload]
    workspace_path: str
```

Reglas:

| # | Regla |
|---:|---|
| 1 | No debe contener contraseña plana. |
| 2 | Debe usar `credencial_ref` como referencia de credenciales. |
| 3 | Debe estar aislado por `job_uuid` e `incapacidad_uuid`. |
| 4 | Debe contener solo datos necesarios para ejecutar el flujo EPS. |
| 5 | No debe incluir tokens, cookies ni secretos. |
| 6 | No debe incluir URLs temporales completas en logs. |

#### EvidenceRef

Toda evidencia debe representarse mediante una referencia segura.

```python
class EvidenceRef(BaseModel):
    type: str
    storage_key: str
    mime_type: str
    checksum: str | None = None
    captured_at: datetime
```

Reglas:

| # | Regla |
|---:|---|
| 1 | No debe exponer URLs temporales completas si contienen tokens. |
| 2 | Debe permitir a Laravel recuperar o asociar la evidencia de forma segura. |
| 3 | Debe asociarse al `job_uuid` y `incapacidad_uuid`. |
| 4 | Debe capturarse evidencia final en ejecuciones exitosas. |
| 5 | Debe capturarse evidencia de error cuando sea posible. |

#### Eventos RPA

Para jobs `eps_radicacion` y `solicitud_transcripcion`, el flujo debe emitir como mínimo:

| Evento | Descripción |
|---|---|
| `job_received` | Job operativo recibido y aceptado en background. |
| `rpa_started` | Inicio de ejecución RPA. |
| `evidence_captured` | Evidencia capturada durante o al final del proceso. |
| `rpa_finished` | RPA finalizado correctamente. |
| `job_completed` | Job completado exitosamente. |
| `job_failed` | Job fallido con error controlado. |

Orden esperado en éxito:

```text
job_received
rpa_started
evidence_captured
rpa_finished
job_completed
```

Orden esperado en error:

```text
job_received
rpa_started
evidence_captured
job_failed
```

Si el error ocurre antes de iniciar navegador o portal, `evidence_captured` puede omitirse si no existe evidencia posible.

#### Validaciones RPA obligatorias

Antes de ejecutar el adaptador EPS, el sistema debe validar:

| # | Validación | Error sugerido |
|---:|---|---|
| 1 | `radicacion.eps_code` existe. | `MISSING_EPS_CODE` |
| 2 | `radicacion.adapter_key` existe. | `MISSING_ADAPTER_KEY` |
| 3 | `radicacion.credencial_ref` existe. | `MISSING_CREDENTIAL_REF` |
| 4 | La EPS existe en configuración. | `EPS_CONFIG_NOT_FOUND` |
| 5 | La EPS está activa. | `EPS_INACTIVE` |
| 6 | El `adapter_key` coincide con la configuración EPS. | `EPS_ADAPTER_KEY_MISMATCH` |
| 7 | Los adjuntos no superan `max_file_size_kb`. | `FILE_SIZE_EXCEEDED` |
| 8 | Existe adaptador para `adapter_key`. | `EPS_ADAPTER_NOT_FOUND` |
| 9 | El adaptador soporta el flujo solicitado. | `EPS_FLOW_NOT_SUPPORTED` |

#### Seguridad RPA

| # | Regla |
|---:|---|
| 1 | El payload debe usar `credencial_ref`, no contraseña plana. |
| 2 | El microservicio no debe persistir credenciales EPS. |
| 3 | El microservicio no debe loggear credenciales EPS. |
| 4 | El microservicio no debe incluir credenciales en callbacks. |
| 5 | Cada sesión Playwright debe estar aislada por job. |
| 6 | Las cookies o sesiones del portal EPS no deben reutilizarse entre empresas o incapacidades. |
| 7 | Los screenshots no deben exponerse mediante URLs públicas con tokens en logs. |

---

### 12.4 Caso de uso: solicitud de transcripción

#### Función

```python
async def process_solicitud_transcripcion(payload: AutomationJobRequest) -> RpaResult:
    ...
```

#### Reglas

| # | Regla |
|---:|---|
| 1 | Aplica cuando la incapacidad requiere registro, reconocimiento o transcripción previa. |
| 2 | Debe seleccionar adaptador EPS compatible con `solicitud_transcripcion`. |
| 3 | Debe validar adjuntos requeridos. |
| 4 | Debe capturar número de solicitud si el portal lo entrega. |
| 5 | Debe capturar screenshot final obligatorio. |
| 6 | Estado sugerido: `transcripcion_solicitada`. |

### 12.4.1 Contrato técnico

La solicitud de transcripción usa el mismo contrato RPA/EPS definido en `12.3.1 Contrato técnico RPA/EPS`.

Diferencias principales:

| Campo | Valor esperado |
|---|---|
| `flow_type` | `solicitud_transcripcion` |
| `numero_solicitud` | Número de solicitud si el portal lo entrega. |
| `estado_sugerido` | `transcripcion_solicitada` |
| Evidencia obligatoria | Screenshot final, comprobante o evidencia equivalente. |

Reglas adicionales:

| # | Regla |
|---:|---|
| 1 | Debe validar adjuntos requeridos por EPS. |
| 2 | Debe capturar número de solicitud si el portal lo entrega. |
| 3 | Si el portal confirma recepción sin número, debe reportarse evidencia de recepción. |
| 4 | Si falla, debe retornar error controlado y evidencia cuando sea posible. |

---

### 12.5 Caso de uso: evaluación de riesgo y generación de recomendaciones

#### Función

```python
def evaluate_risk_and_recommendations(
    ocr: OcrResult,
    adres: AdresResult | None,
    rethus: RethusResult | None,
    attachments: list[AdjuntoPayload],
    eps_rules: EpsRules
) -> RiskAssessment:
    ...
```

#### Output

```python
class Recommendation(BaseModel):
    code: str
    message: str
    action_type: RecommendationActionType
    user_action_required: bool

class RiskAlert(BaseModel):
    code: str
    severity: Severity
    message: str
    source: str
    blocking: bool
    recommendation: Recommendation | None = None

class RiskAssessment(BaseModel):
    overall_status: RiskOverallStatus
    alerts: list[RiskAlert]
```

#### Códigos mínimos de alerta

| Código | Severidad sugerida | Bloqueante |
|---|---|---:|
| `OCR_LOW_CONFIDENCE` | `warning` | false |
| `MISSING_START_DATE` | `blocking` | true |
| `MISSING_WORKER_DOCUMENT` | `blocking` | true |
| `EPS_MISMATCH_ADRES` | `warning` | false |
| `ADRES_UNAVAILABLE` | `warning` | false |
| `RETHUS_NOT_FOUND` | `warning` | false |
| `MISSING_DIAGNOSIS` | `warning` | false |
| `DATE_RANGE_INCONSISTENT` | `blocking` | true |
| `FILE_SIZE_EXCEEDED` | `blocking` | true |
| `MISSING_REQUIRED_ATTACHMENT` | `blocking` | true |
| `EPS_ADAPTER_NOT_FOUND` | `blocking` | true |
| `EPS_FLOW_NOT_SUPPORTED` | `blocking` | true |
| `EPS_PORTAL_UNAVAILABLE` | `blocking` | true |
| `EPS_CREDENTIALS_INVALID` | `blocking` | true |
| `ADRES_PORTAL_TIMEOUT` | `warning` | false |
| `ADRES_PORTAL_ACCESS_BLOCKED` | `warning` | false |
| `ADRES_CAPTCHA_REQUIRED` | `warning` | false |
| `VERIFICATION_CHALLENGE_REQUIRED` | `warning` | false |
| `ADRES_UNSUPPORTED_RESULT_FORMAT` | `warning` | false |

#### Reglas para recomendaciones

| # | Regla |
|---:|---|
| 1 | Toda alerta con severidad `blocking` o `critical` debe incluir una recomendación accionable. |
| 2 | Las alertas `warning` deben incluir recomendación cuando exista una acción clara para el usuario. |
| 3 | Las recomendaciones deben estar orientadas a mejorar la probabilidad de aceptación del caso. |
| 4 | Las recomendaciones no deben prometer aceptación, pago ni recobro efectivo. |
| 5 | Las recomendaciones deben ser comprensibles para usuarios no técnicos. |
| 6 | Las recomendaciones deben usar códigos estables para permitir métricas en Laravel. |
| 7 | Las recomendaciones deben ser seguras para persistir y mostrar en UI. |
| 8 | Si ADRES retorna error técnico temporal, debe generarse alerta `ADRES_UNAVAILABLE` o `ADRES_PORTAL_TIMEOUT`. |
| 9 | Si ADRES presenta bloqueo, captcha o validación humana, debe generarse alerta controlada y recomendación de validación manual. |
| 10 | Si ADRES no puede interpretarse, el caso debe quedar pendiente de revisión humana. |
| 11 | Ninguna alerta ADRES debe prometer actualización automática de EPS. |
| 12 | Laravel decide si actualiza la EPS del caso. |

#### Recomendaciones sugeridas para ADRES

Agregar como ejemplos o al catálogo de recomendaciones:

| Alerta | Recomendación | action_type | user_action_required |
|---|---|---|---:|
| `ADRES_UNAVAILABLE` | `RETRY_ADRES_LATER` | `retry_later` | false |
| `ADRES_PORTAL_TIMEOUT` | `RETRY_ADRES_LATER` | `retry_later` | false |
| `ADRES_PORTAL_ACCESS_BLOCKED` | `MANUALLY_VALIDATE_EPS` | `manual_validation` | true |
| `ADRES_CAPTCHA_REQUIRED` | `MANUALLY_VALIDATE_EPS` | `manual_validation` | true |
| `VERIFICATION_CHALLENGE_REQUIRED` | `MANUALLY_VALIDATE_EPS` | `manual_validation` | true |
| `ADRES_UNSUPPORTED_RESULT_FORMAT` | `MANUALLY_VALIDATE_EPS` | `manual_validation` | true |

---

## 13. Reglas de Negocio Críticas

### 13.1 Laravel como fuente de verdad

| Regla |
|---|
| Laravel crea los casos. |
| Laravel guarda archivos. |
| Laravel guarda credenciales. |
| Laravel conserva estados finales. |
| Laravel muestra dashboard. |
| Laravel recibe callbacks. |
| Laravel decide cuándo enviar job operativo. |
| El microservicio nunca escribe directo en base de datos. |

---

### 13.2 OCR no definitivo

| Regla |
|---|
| OCR produce borradores. |
| OCR solo extrae texto bruto, confianza, páginas procesadas y warnings técnicos. |
| La extracción de campos estructurados vive en `FieldExtractionService`. |
| Datos con baja confianza deben generar alerta. |
| La validación humana es obligatoria antes de radicación. |
| El texto médico completo no debe imprimirse en logs ni callbacks. |

---

### 13.3 ADRES define EPS operativa

| Regla |
|---|
| ADRES se consulta con documento del trabajador y fecha de inicio. |
| La fuente oficial configurada para la consulta real es `https://www.adres.gov.co/consulte-su-eps`. |
| La integración real se implementa como adapter web desacoplado, no como API HTTP pública, salvo que ADRES provea un endpoint oficial autorizado. |
| Si no existe fecha de inicio, ADRES no debe ejecutarse. |
| Si no existe documento del trabajador, ADRES no debe ejecutarse. |
| Si ADRES devuelve una EPS diferente a la del documento, debe generarse alerta `EPS_MISMATCH_ADRES`. |
| Si ADRES no está disponible, debe generarse alerta `ADRES_UNAVAILABLE`. |
| Si la página presenta timeout, debe reportarse `ADRES_PORTAL_TIMEOUT`. |
| Si la página presenta captcha, bloqueo anti-bot o validación humana, debe reportarse como error controlado y no intentar evasión; puede delegarse en `VerificationChallengeHandler` si está configurado. |
| Si el handler de verificación está `disabled`, debe reportarse `VERIFICATION_CHALLENGE_REQUIRED`. |
| Si el resultado visible no puede interpretarse, debe reportarse `ADRES_UNSUPPORTED_RESULT_FORMAT`. |
| Laravel decide si actualiza EPS del caso con base en reglas de negocio. |
| El microservicio solo reporta resultado. |

---
### 13.4 RETHUS valida médico

| Regla |
|---|
| RETHUS debe validar médico si el documento contiene información suficiente. |
| Si no hay datos mínimos del médico, RETHUS debe omitirse de forma controlada. |
| `RethusWebAdapter` puede delegar desafíos de verificación en `VerificationChallengeHandler` con el mismo patrón que ADRES. |
| Si el handler está `disabled`, debe retornarse `VERIFICATION_CHALLENGE_REQUIRED`. |
| Si no se encuentra médico, debe generar alerta. |
| No bloquear siempre la radicación, salvo que Laravel configure esa regla. |
| El microservicio solo reporta resultado. |

---

### 13.5 Adaptadores EPS

| Regla |
|---|
| Mínimo tres adaptadores funcionales para el MVP final. |
| No cuentan adaptadores vacíos, mocks o sin interacción real. |
| Cada adaptador debe capturar evidencia. |
| Cada adaptador debe declarar EPS soportada, flujo soportado, tamaño máximo, versión y estado activo/inactivo. |
| Cada adaptador debe estar desacoplado del resto de EPS. |
| Cada adaptador debe usar `BaseEpsAdapter`. |
| La selección de adaptador debe hacerse mediante `EpsAdapterFactory`. |

---

### 13.6 Recomendaciones accionables

| Regla |
|---|
| Las recomendaciones son guías operativas, no decisiones automáticas. |
| Las recomendaciones deben ayudar a mejorar la calidad del caso antes de radicar. |
| Toda recomendación debe estar asociada a una alerta, inconsistencia o bloqueo. |
| Las recomendaciones no deben garantizar aceptación, pago ni recobro. |
| Las recomendaciones deben poder mostrarse en Laravel a usuarios no técnicos. |
| Las recomendaciones deben tener códigos estables para alimentar métricas del dashboard. |

---

### 13.7 Tamaño máximo por EPS

Valores iniciales:

| EPS | Tamaño máximo |
|---|---:|
| Compensar | 900 KB |
| EPS Sura | 4 MB |
| Coosalud | 1.1 MB |
| Sanitas | 12 MB |
| Nueva EPS | 10 MB |
| Salud Total | 4 MB |
| Famisanar | 5 MB |
| Mutual Ser | 1 MB |

Reglas:

| Regla |
|---|
| El tamaño máximo debe validarse antes de ejecutar RPA. |
| Si un archivo supera el límite de la EPS, debe generarse error controlado `FILE_SIZE_EXCEEDED`. |
| Si el portal EPS tiene un límite más restrictivo que la configuración, el adaptador debe reportarlo como error controlado. |

---

### 13.8 Configuración EPS para RPA

La configuración EPS puede cargarse desde un archivo runtime, por ejemplo:

```text
config/eps_config.json
```

Cada EPS debe declarar:

| Campo | Descripción |
|---|---|
| `eps_code` | Código canónico de EPS. |
| `name` | Nombre legible de la EPS. |
| `portal_url` | URL del portal EPS. |
| `max_file_size_kb` | Tamaño máximo permitido por archivo. |
| `adapter_key` | Llave usada por la factory para seleccionar adaptador. |
| `status` | Estado operativo de la EPS. |
| `notes` | Observaciones operativas. |

Reglas:

| # | Regla |
|---:|---|
| 1 | El microservicio debe validar que la EPS exista en configuración. |
| 2 | El microservicio debe validar que la EPS esté activa. |
| 3 | El microservicio debe validar que el `adapter_key` recibido coincida con la configuración. |
| 4 | El microservicio debe validar tamaño máximo antes de ejecutar RPA. |
| 5 | La configuración runtime no reemplaza la fuente de verdad Laravel; solo guía la ejecución técnica del adaptador. |

---

### 13.9 Concurrencia

| Regla |
|---|
| El servicio debe procesar múltiples jobs. |
| No debe bloquear el API por un job largo. |
| Cada job debe tener workspace temporal propio. |
| Cada job debe tener sesión Playwright aislada. |
| Cada job debe tener logs correlacionados. |
| No se deben mezclar evidencias entre jobs. |

---

### 13.10 Privacidad

#### Prohibido registrar

| Dato prohibido |
|---|
| Passwords |
| Tokens |
| Cookies |
| URLs temporales completas |
| Captchas |
| Credenciales EPS |
| Headers sensibles |
| Documentos médicos completos en logs |
| Datos médicos innecesarios |

#### Permitido registrar

| Dato permitido |
|---|
| IDs técnicos |
| `job_uuid` |
| `incapacidad_uuid` |
| Evento |
| Estado |
| Mensaje seguro |
| Código de error |
| Tiempos de ejecución |
| Checksums |
| Storage keys no públicas |

## 14. Manejo de Loading, Error y Retry

### 14.1 Estados de carga

| Estado técnico | Uso |
|---|---|
| `accepted` | Job recibido. |
| `running` | Job en proceso. |
| `success` | Job completado. |
| `error` | Job fallido. |
| `cancelled` | Job cancelado. |

### 14.2 Progress recomendado

| Evento | Progress |
|---|---:|
| `job_received` | 5 |
| `ocr_started` | 10 |
| `ocr_finished` | 30 |
| `adres_started` | 40 |
| `adres_finished` | 55 |
| `rethus_started` | 60 |
| `rethus_finished` | 70 |
| `validation_finished` | 80 |
| `rpa_started` | 85 |
| `rpa_finished` | 95 |
| `job_completed` | 100 |

### 14.3 Manejo de errores

Todo error debe clasificarse:

```json
{
  "code": "EPS_PORTAL_UNAVAILABLE",
  "severity": "blocking",
  "source": "eps_adapter",
  "retryable": true,
  "user_action_required": false,
  "safe_detail": "El portal EPS no respondió dentro del tiempo esperado"
}
```

---

#### Errores controlados ADRES

| Código | Fuente | Severidad | Retryable | Acción usuario | Descripción segura |
|---|---|---|---:|---:|---|
| `ADRES_UNAVAILABLE` | `adres_service` | `warning` | true | false | ADRES no estuvo disponible durante la validación. |
| `ADRES_PORTAL_TIMEOUT` | `adres_adapter` | `warning` | true | false | La consulta ADRES no respondió dentro del tiempo esperado. |
| `ADRES_PORTAL_ACCESS_BLOCKED` | `adres_adapter` | `warning` | false | true | La fuente ADRES bloqueó o restringió el acceso automatizado. |
| `ADRES_CAPTCHA_REQUIRED` | `adres_adapter` | `warning` | false | true | La consulta requiere captcha o validación humana. |
| `VERIFICATION_CHALLENGE_REQUIRED` | `adres_adapter` / `rethus_adapter` | `warning` | false | true | Desafío de verificación detectado; solver no habilitado o provider `disabled`. |
| `ADRES_UNSUPPORTED_RESULT_FORMAT` | `adres_adapter` | `warning` | false | true | El resultado visible de ADRES no pudo interpretarse de forma segura. |

Reglas:

| # | Regla |
|---:|---|
| 1 | Los errores ADRES no deben exponer documento del trabajador. |
| 2 | Los errores ADRES no deben exponer HTML completo de la página. |
| 3 | Los errores ADRES deben permitir que Laravel muestre una acción o advertencia clara. |
| 4 | Si ADRES falla, el caso puede continuar como pendiente de validación humana según reglas de Laravel. |
| 5 | No se debe bloquear todo el flujo documental solo por indisponibilidad temporal de ADRES, salvo que Laravel configure esa regla. |

---

### 14.4 Reintentos

| Error | Retry automático |
|---|---|
| Timeout temporal ADRES | Sí |
| Timeout temporal RETHUS | Sí |
| Portal EPS caído | Sí, limitado |
| Credenciales inválidas | No |
| Archivo excede tamaño | No |
| Falta soporte | No |
| OCR baja confianza | No |
| Captcha no resuelto | No, requiere intervención |

---

## 15. Dashboard Gerencial Operativo

### 15.1 Dueño funcional

El dashboard es propiedad de Laravel.

El microservicio solo envía eventos y resultados que permiten a Laravel calcular indicadores.

### 15.2 Indicadores MVP

| Indicador | Tipo | Fuente |
|---|---|---|
| Incapacidades procesadas | Conteo | Eventos `ocr_finished`, `job_completed`. |
| Casos listos para radicar | Conteo | Estado Laravel `listo_para_radicacion`. |
| Casos en riesgo | Conteo | Alertas y estado `en_riesgo`. |
| Valor potencial a recobrar | Estimado | IBC, días, porcentaje parametrizado. |
| Valor en riesgo | Estimado | Casos con alertas críticas. |
| Principales causales de rechazo | Ranking | Alertas y errores. |
| EPS con más observaciones | Ranking | Alertas agrupadas por EPS. |
| Tiempo estimado ahorrado | Estimado | Casos procesados x tiempo manual. |
| Costo estimado ahorrado | Estimado | Horas ahorradas x costo hora. |
| Recomendaciones generadas | Conteo | Recomendaciones asociadas a alertas. |
| Recomendaciones pendientes de acción | Conteo | Recomendaciones con `user_action_required = true`. |
| Principales recomendaciones | Ranking | Recomendaciones agrupadas por código. |

### 15.3 Fórmulas conceptuales

#### Valor potencial estimado

```text
valor_potencial_estimado =
IBC / 30 * dias_incapacidad * porcentaje_reconocimiento_estimado
```

#### Valor en riesgo

```text
valor_en_riesgo =
sum(valor_potencial_estimado de casos con alertas críticas)
```

#### Tiempo ahorrado

```text
tiempo_ahorrado =
tiempo_manual_estimado_por_caso * casos_procesados
-
tiempo_intervencion_humana
```

#### Costo ahorrado

```text
costo_ahorrado =
horas_ahorradas * costo_hora_operador
```

### 15.4 Restricciones del dashboard

| Restricción |
|---|
| No muestra liquidación oficial. |
| No concilia pagos. |
| No reemplaza contabilidad. |
| No promete recuperación efectiva. |
| Toda cifra económica debe marcarse como estimada. |
| Los parámetros deben vivir en Laravel. |

---

## 16. Navegación y UI

### 16.1 Responsabilidad UI

La UI vive en Laravel.

El microservicio no implementa pantallas para usuarios finales.

### 16.2 Flujo de pantallas sugerido

```mermaid
flowchart TD
    A["Login Laravel"] --> B["Listado de incapacidades"]
    B --> C["Cargar incapacidad"]
    C --> D["Detalle de caso preliminar"]
    D --> E["Procesando OCR / Validaciones"]
    E --> F{"Resultado"}
    F -->|"Sin alertas"| G["Pendiente validación humana"]
    F -->|"Con alertas"| H["Casos en riesgo"]
    G --> I["Revisión y aprobación"]
    H --> I
    I --> J["Listo para radicar"]
    J --> K["En radicación"]
    K --> L["Radicada / Transcripción solicitada"]
    K --> M["Fallida con acción requerida"]
    B --> N["Dashboard gerencial operativo"]
```

### 16.3 Componentes atómicos UI recomendados

| Componente | Responsabilidad |
|---|---|
| `StatusBadge` | Mostrar estado del caso. |
| `RiskBadge` | Mostrar severidad de alertas. |
| `ProgressTimeline` | Mostrar eventos del job. |
| `EvidenceViewer` | Mostrar screenshots y comprobantes. |
| `ExtractedFieldReview` | Comparar dato extraído vs dato corregido. |
| `RiskAlertList` | Listar alertas accionables. |
| `RadicationActionButton` | Enviar job operativo si el caso está listo. |
| `DashboardMetricCard` | Mostrar indicadores gerenciales. |
| `EpsObservationRanking` | Ranking de EPS con observaciones. |
| `RejectionCauseRanking` | Ranking de causales. |
| `EstimatedValueCard` | Mostrar valor potencial o valor en riesgo estimado. |

### 16.4 Estados UI mínimos

| Estado UI | Descripción |
|---|---|
| Loading | Esperando callback o procesamiento. |
| Success | Resultado exitoso. |
| Warning | Caso requiere revisión. |
| Error | Fallo técnico o bloqueo. |
| Empty | No hay datos para mostrar. |
| Disabled | Acción no permitida por estado. |

---

## 17. Estructura de Carpetas del Microservicio

```text
airecobro-service/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── routes/
│   │   │   └── automation_jobs.py
│   │   └── dependencies.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── logging.py
│   │   └── errors.py
│   ├── domain/
│   │   ├── enums.py
│   │   ├── models.py
│   │   ├── rules.py
│   │   └── events.py
│   ├── schemas/
│   │   ├── requests.py
│   │   ├── responses.py
│   │   └── callbacks.py
│   ├── services/
│   │   ├── job_service.py
│   │   ├── ocr_service.py
│   │   ├── field_extraction_service.py
│   │   ├── evidence_service.py
│   │   ├── recommendation_service.py
│   │   ├── adres_service.py          # pendiente
│   │   ├── rethus_service.py         # pendiente
│   │   ├── rpa_service.py
│   │   ├── risk_service.py
│   │   └── callback_service.py
│   ├── adapters/
│   │   ├── adres/
│   │   │   ├── base.py
│   │   │   ├── factory.py
│   │   │   ├── mock.py
│   │   │   └── web.py
│   │   ├── rethus/
│   │   │   ├── base.py
│   │   │   ├── factory.py
│   │   │   ├── mock.py
│   │   │   └── web.py
│   │   ├── verification/
│   │   │   ├── base.py
│   │   │   ├── disabled.py
│   │   │   └── factory.py
│   │   ├── eps/
│   │   │   ├── base.py
│   │   │   ├── factory.py
│   │   │   ├── mock.py
│   │   │   ├── sanitas.py
│   │   │   ├── sura.py
│   │   │   └── nueva_eps.py
│   │   ├── ocr/
│   │   │   ├── base.py
│   │   │   ├── factory.py
│   │   │   ├── mock.py
│   │   │   └── paddle.py
│   │   └── storage/
│   │       └── base.py
│   ├── workers/
│   │   ├── job_runner.py
│   │   ├── deps.py
│   │   └── ocr_pipeline_helpers.py
│   ├── data/                         # persistencia local SQLite (no Laravel)
│   │   ├── database.py
│   │   ├── entities/
│   │   ├── daos/
│   │   └── dtos/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── e2e/
├── docs/
│   └── specs.md
├── AGENTS.md
├── pyproject.toml
├── README.md
└── .env.example
```

Notas de implementación:

| Elemento | Estado |
|---|---|
| `app/adapters/ocr/factory.py` | Selección por `OCR_PROVIDER=mock\|paddle` |
| `app/adapters/ocr/mock.py` | Default para tests/demo |
| `app/adapters/ocr/paddle.py` | OCR real local opcional |
| `app/adapters/adres/factory.py` | Selección por `ADRES_PROVIDER=mock\|web` |
| `app/adapters/adres/mock.py` | Default para tests/demo |
| `app/adapters/adres/web.py` | `AdresWebAdapter` — consulta real probada; popup, parseo estricto; inyecta `VerificationChallengeHandler` |
| `app/adapters/rethus/web.py` | Estructura adapter web RETHUS; consulta real pendiente; inyecta `VerificationChallengeHandler` |
| `app/adapters/verification/` | Handler desacoplado para desafíos de verificación; provider `disabled` en MVP |
| `app/services/evidence_service.py` | Descarga segura a workspace por `job_uuid` |
| `app/services/field_extraction_service.py` | Extracción estructurada desde `raw_text` |
| `app/services/recommendation_service.py` | Recomendaciones accionables por código de alerta |

Nota:

- `mock.py` es válido para tests/demo.
- `sanitas.py`, `sura.py` y `nueva_eps.py` representan adaptadores reales futuros del MVP.
- Los mocks no cuentan como adaptadores funcionales finales.

| Archivo | Rol |
|---|---|
| `base.py` | Define `AdresAdapter`. |
| `factory.py` | Selecciona provider ADRES según configuración. |
| `mock.py` | Adapter mock para tests y demo. |
| `web.py` | Adapter real para fuente oficial ADRES web. |

Si el proyecto decide llamarlo `playwright.py` en vez de `web.py`, debe mantenerse un solo nombre consistente en código, tests y documentación.

---

## 18. Requisitos No Funcionales

### 18.1 Seguridad

| Requisito |
|---|
| Autenticación HTTP interna. |
| Validación de callback URL. |
| Sanitización de logs. |
| Cifrado en tránsito. |
| No exponer secretos. |
| No guardar credenciales planas. |

### 18.2 Observabilidad

| Requisito |
|---|
| Logs estructurados JSON. |
| Correlation ID. |
| Métricas por job. |
| Métricas por EPS. |
| Métricas por error. |
| Tiempos de ejecución por etapa. |

### 18.3 Performance

| Requisito |
|---|
| El endpoint `/automation/jobs` debe responder rápido. |
| El procesamiento debe ocurrir en segundo plano. |
| Debe soportar concurrencia controlada. |
| Playwright no debe bloquear el event loop principal. |

### 18.4 Mantenibilidad

| Requisito |
|---|
| Adaptadores EPS independientes. |
| Servicios desacoplados. |
| Reglas centralizadas. |
| Tests por servicio y adaptador. |
| Contratos Pydantic estrictos. |

### 18.5 Tolerancia a fallos

| Requisito |
|---|
| Reintentos limitados. |
| Errores clasificados. |
| Evidencia en fallos. |
| Callbacks idempotentes. |
| Manejo de duplicados. |

---

## 19. Definition of Done Técnica

El MVP se considera listo cuando:

| # | Criterio |
|---:|---|
| 1 | Laravel puede enviar jobs por HTTP. |
| 2 | El microservicio responde `202 Accepted`. |
| 3 | El microservicio procesa en segundo plano. |
| 4 | OCR funciona sobre PDF/JPG/PNG. |
| 5 | ADRES se consulta usando fecha de inicio. |
| 6 | RETHUS valida médico cuando hay datos suficientes. |
| 7 | Existen mínimo tres adaptadores EPS funcionales. |
| 8 | Cada adaptador captura evidencia. |
| 9 | El sistema valida tamaño máximo por EPS. |
| 10 | Los callbacks reportan progreso y resultado final. |
| 11 | No se escriben datos directamente en base de datos. |
| 12 | No se imprimen credenciales en logs. |
| 13 | Cada acción relevante queda auditada. |
| 14 | Los errores son seguros y accionables. |
| 15 | Laravel puede alimentar el dashboard gerencial operativo con la información recibida. |
| 16 | Las alertas `blocking` y `critical` incluyen recomendaciones accionables. |
| 17 | Las recomendaciones usan códigos estables y mensajes comprensibles para usuarios no técnicos. |
| 18 | Las recomendaciones no prometen aceptación, pago ni recobro efectivo. |