# Demo local: flujo `ocr_adres_rethus`

Prueba reproducible del pipeline OCR → ADRES → RETHUS → riesgo usando mocks y servicios locales.

## Requisitos

- Python 3.11+
- Dependencias instaladas (`pip install -e ".[dev]"`)
- Tokens locales coherentes entre microservicio y mock receiver

## Variables de entorno recomendadas

```env
INTERNAL_TOKEN=demo-internal
CALLBACK_TOKEN=demo-callback
CALLBACK_ALLOWED_HOSTS=127.0.0.1,localhost
ATTACHMENT_ALLOWED_HOSTS=127.0.0.1,localhost
OCR_PROVIDER=mock
ADRES_PROVIDER=mock
RETHUS_PROVIDER=mock
JOB_WORKSPACE_ROOT=/tmp/airecobro/jobs
LOCAL_SQLITE_PATH=/tmp/airecobro/airecobro_local.db
LOG_LEVEL=INFO
```

## Arquitectura del demo

```text
PDF server (:9100)
    ↑ descarga adjunto
AIRecobro (:8080)
    ↓ callbacks HTTP
Mock callback receiver (:9000)
```

## Pasos (4 terminales)

### Terminal 1 — PDF local

```bash
python scripts/serve_demo_pdf.py --host 127.0.0.1 --port 9100
```

Verifica: `http://127.0.0.1:9100/incapacidad_demo.pdf`

### Terminal 2 — Mock callback receiver

```bash
CALLBACK_TOKEN=demo-callback python scripts/mock_callback_receiver.py --host 127.0.0.1 --port 9000
```

Verifica: `http://127.0.0.1:9000/health`

### Terminal 3 — Microservicio AIRecobro

```bash
export INTERNAL_TOKEN=demo-internal
export CALLBACK_TOKEN=demo-callback
export CALLBACK_ALLOWED_HOSTS=127.0.0.1,localhost
export ATTACHMENT_ALLOWED_HOSTS=127.0.0.1,localhost
export OCR_PROVIDER=mock
export ADRES_PROVIDER=mock
export RETHUS_PROVIDER=mock

uvicorn app.main:app --host 127.0.0.1 --port 8080
```

### Terminal 4 — Enviar job y esperar cierre

```bash
export INTERNAL_TOKEN=demo-internal

python scripts/run_ocr_adres_rethus_demo.py \
  --api-url http://127.0.0.1:8080 \
  --fixture app/tests/fixtures/job_ocr_adres_rethus.demo.json \
  --wait
```

## Resultado esperado

Respuesta `202` al enviar el job:

```json
{
  "job_uuid": "job-ocr-demo-001",
  "incapacidad_uuid": "inc-456",
  "status": "accepted"
}
```

Callbacks intermedios (en mock receiver):

```text
job_received → ocr_started → ocr_finished → adres_started → adres_finished
→ rethus_started → rethus_finished → validation_finished → job_completed
```

Resumen del script con `--wait`:

```json
{
  "accepted_status": "accepted",
  "job_uuid": "job-ocr-demo-001",
  "incapacidad_uuid": "inc-456",
  "final_event": "job_completed",
  "final_status": "success",
  "progress": 100,
  "has_ocr": true,
  "has_risk": true
}
```

Consultar callbacks recibidos:

```bash
curl http://127.0.0.1:9000/callbacks
```

## Payload demo

Archivo: `app/tests/fixtures/job_ocr_adres_rethus.demo.json`

- `url_temporal`: `http://127.0.0.1:9100/incapacidad_demo.pdf`
- `callback_url`: `http://127.0.0.1:9000/api/internal/automation/jobs/job-ocr-demo-001/result`

## Troubleshooting

| Problema | Causa probable | Acción |
|---|---|---|
| `ATTACHMENT_URL_NOT_ALLOWED` | Host PDF no permitido | `ATTACHMENT_ALLOWED_HOSTS=127.0.0.1,localhost` |
| `CALLBACK_URL_NOT_ALLOWED` | Host callback no permitido | `CALLBACK_ALLOWED_HOSTS=127.0.0.1,localhost` |
| `401` al enviar job | Token incorrecto | Alinear `INTERNAL_TOKEN` |
| `401` en callbacks | Token callback distinto | Alinear `CALLBACK_TOKEN` en microservicio y receiver |
| Timeout en `--wait` | Microservicio o PDF server caídos | Revisar logs uvicorn y terminales 1–3 |
| `ATTACHMENT_DOWNLOAD_FAILED` | PDF server no responde | Levantar `serve_demo_pdf.py` |
