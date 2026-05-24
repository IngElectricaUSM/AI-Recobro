# AIRecobro Service

Microservicio FastAPI para automatización de incapacidades médicas. Se integra con Laravel por HTTP; **Laravel gobierna y persiste**, este servicio solo mantiene almacenamiento técnico local.

## Arquitectura

```text
FastAPI Router → Service → Domain Rules → Adapters
```

| Capa | Ubicación |
| --- | --- |
| API | `app/api/routes/` |
| Servicios | `app/services/` |
| Dominio | `app/domain/` |
| Contratos HTTP | `app/schemas/` |
| Workers | `app/workers/` |
| Persistencia local SQLite | `app/data/` (detalle interno) |

SQLite local (`LOCAL_SQLITE_PATH`) indexa workspaces, evidencias y adjuntos. No escribe en MySQL de Laravel.

## Proveedores externos

| Variable | Valores | Notas |
| --- | --- | --- |
| `OCR_PROVIDER` | `mock`, `paddle` | OCR local; default `mock`. |
| `ADRES_PROVIDER` | `mock`, `web` | `web` consulta la fuente oficial (`ADRES_SOURCE_URL`); probado localmente. Default `mock` para tests/demo. |
| `ADRES_SOURCE_URL` | URL | Fuente oficial: `https://www.adres.gov.co/consulte-su-eps`. |
| `RETHUS_PROVIDER` | `mock` | Validación médica simulada en MVP. |

### ADRES web (`ADRES_PROVIDER=web`)

Integración operativa vía `AdresWebAdapter` (`app/adapters/adres/web.py`) contra la fuente oficial configurada.

| Capacidad | Detalle |
| --- | --- |
| Consulta | Formulario web en iframe; submit robusto (botón Consultar, Enter, submit de formulario). |
| Resultado en popup | Soportado: lee el popup si aparece; si no, fallback en página/frame. |
| Campos extraídos | `eps_encontrada`, `estado_afiliacion`, `regimen`, `vigencia_hasta` (cuando el portal las muestra). |
| Comparación | `matches_document_eps` la calcula `AdresService` contra `eps_detectada` del caso. |
| Privacidad | No se loggea el número de documento completo ni HTML con datos personales. |
| Errores | Controlados: p. ej. `ADRES_CAPTCHA_REQUIRED`, `ADRES_UNSUPPORTED_RESULT_FORMAT`, `ADRES_FORM_FILL_FAILED`, `ADRES_FORM_SUBMIT_FAILED`, `ADRES_PORTAL_TIMEOUT`. |

Prueba local (requiere Playwright y red):

```bash
python scripts/run_adres_web_check.py \
  --tipo-documento CC \
  --numero-documento <documento> \
  --eps-detectada SANITAS \
  --timeout 90
```

Ver `.env.example` y `docs/specs.md` §12.2 para configuración y errores ADRES.

## Desarrollo

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
pytest
```
