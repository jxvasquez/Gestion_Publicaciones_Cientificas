# Design System & UI/UX Contract (ScientificPub Frontend)

## 1. Propósito
Definir el contrato técnico de UI/UX para la feature prioritaria **Registro y gestión de manuscritos (Autor)** sobre el frontend Angular existente, asegurando consistencia visual, accesibilidad WCAG 2.2 AA, arquitectura por features y trazabilidad con el contrato OpenAPI/servicios reales.

## 2. Usuarios y contexto
- **Usuario primario:** Autor (docente/investigador UNL) autenticado.
- **Contexto:** gestión administrativa/ editorial desde escritorio y móvil; tareas de concentración media, necesidad de claridad de estado, prevención de errores y recuperación ante fallos.
- **Necesidad central:** registrar, consultar y corregir manuscritos con certeza sobre el estado actual y la acción siguiente.

## 3. Principios UI/UX (DCU)
- **DCU (ISO 9241-210):** decisiones basadas en contexto de uso (autor autenticado, tareas reales del flujo editorial), objetivos explícitos por pantalla y feedback observable en cada acción.
- **Diferenciación UI/UX/CX:** UI = componentes visuales/tokens/patrones; UX = facilidad, claridad y prevención/recuperación de errores en el flujo; CX = experiencia integral del servicio editorial (confianza, trazabilidad, comunicación de estado/veredicto).
- **Prevención de errores:** labels persistentes, validación en línea, confirmación al abandonar con cambios, bloqueo optimista con mensaje y acción de recarga, botones con verbos específicos, mensajes humanos accionables.
- **Visibilidad del estado:** cada vista implementa Carga / Vacío / Éxito / Error.
- **No color-only:** estado siempre comunicado con texto/badge/iconografía semántica textual.

## 4. Identidad visual
- Tono: institucional, sobrio, confiable, legible.
- Paleta semántica: azul (primario/navegación), verde (éxito/confirmación), amarillo (advertencia/atención), rojo (error/destructivo), neutros grises para estructura.
- Componentes con bordes visibles, superficies claras, jerarquía tipográfica fuerte.

## 5. Tipografía
Base: `system-ui, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif` (rendimiento y disponibilidad; sin dependencia externa).

| Token | Valor | Uso |
|---|---:|---|
| `--font-size-xs` | 0.75rem (12) | metadatos/badges |
| `--font-size-sm` | 0.875rem (14) | ayuda, tabla secundaria |
| `--font-size-md` | 1rem (16) | cuerpo/base |
| `--font-size-lg` | 1.25rem (20) | h3/sección |
| `--font-size-xl` | 1.5rem (24) | h2 |
| `--font-size-2xl` | 2rem (32) | h1 |
| `--line-height-base` | 1.5 | cuerpo |
| `--line-height-tight` | 1.25 | títulos |

Jerarquía: `h1` (título de pantalla), `h2` (sección/card), `h3` (subsección). No saltar niveles.

## 6. Espaciado (grilla 8px)
Escala en `src/styles/tokens.scss`: `--space-1=4px`, `--space-2=8px`, `--space-3=12px`, `--space-4=16px`, `--space-5=24px`, `--space-6=32px`, `--space-7=40px`, `--space-8=48px`. Layouts y componentes usan solo tokens/escala.

## 7. Design Tokens
Fuente: `frontend/src/styles/tokens.scss` (cargada por `styles.scss`). Se exponen alias `--gpc-*` para compatibilidad con estilos existentes.

| Grupo | Tokens | Nota AA |
|---|---|---|
| Primario | `--color-primary-900/700/100/50` | `primary-700` sobre blanco: 6.15:1 |
| Éxito | `--color-success-700/100` | 5.66:1 |
| Info | `--color-info-700/100` | 6.15:1 |
| Advertencia | `--color-warning-800/100` | 5.34:1 |
| Error | `--color-danger-700/100` | 5.76:1 |
| Neutros | `--color-text/text-muted/text-inverse/border/border-subtle/surface/surface-alt/surface-muted` | texto 14.7:1 / muted 7.56:1 / borde 4.83:1 |
| Foco | `--color-focus`, `--focus-ring`, `--focus-ring-offset` | visible, >=3:1 |
| Radio/sombra | `--radius-sm/md/lg/pill`, `--shadow-sm/md` | consistencia |

Regla: prohibido color/espaciado hardcoded en componentes del slice; usar `var(--token)`.

## 8. Estrategia responsiva
- **Enfoque:** Mobile-first para contenido del flujo (listado/formulario); layout de shell conserva patrón desktop con colapso a una columna.
- **Layout:** CSS Grid para estructura de página (`.shell__body`, grids de campos) y Flexbox para componentes (acciones, badges, headers).
- **Breakpoints por contenido (no por dispositivo):**
  - `48rem` (768px): listado pasa de tabla a tarjetas apiladas; filtros/form rows apilan; shell a 1 columna.
  - `72rem`: ancho confortable de lectura/contenedor.
- **Adaptación listado:** desktop = tabla semántica; móvil = tarjetas (`<article>`) con los mismos datos y acciones (código, estado, acción pendiente, ver/editar). No se pierde información.
- **Touch/teclado:** targets mínimos cómodos, foco visible, sin dependencia de hover.

## 9. Accesibilidad WCAG 2.2 AA
- **Semántica/landmarks:** `<header>`, `<nav>`, `<main>`, `<section>`, `<form>`, `<table>`; enlace “Saltar al contenido principal”.
- **Jerarquía:** un `h1` por vista; `h2` secciones; `h3` subsecciones.
- **Formularios:** `<label for>` persistente, `id` único, ayuda con `aria-describedby`, error en línea con `role="alert"`, `aria-invalid` en campos inválidos, resumen de errores.
- **Teclado:** todo operable por Tab/Shift+Tab/Enter/Space; `:focus-visible` con anillo de 3px; sin trampas de foco (diálogos nativos/controles estándar).
- **ARIA:** solo cuando HTML nativo no alcanza (`role="status"`/`alert` para feedback, `aria-live="polite"` en carga/éxito no intrusivo, `aria-label` en acciones ambiguas).
- **Color/contraste:** texto >=4.5:1, componentes/bordes >=3:1; estado no depende solo de color (badge + texto).
- **Imágenes/iconos:** decorativos con `aria-hidden`; iconos de acción con nombre accesible.
- **Movimiento:** respeta `prefers-reduced-motion` en spinner.

## 10. Estados UI y feedback (patrón)
| Estado | Patrón | Semántica |
|---|---|---|
| Carga | spinner/skeleton + texto | `role="status"` `aria-live="polite"` |
| Vacío | mensaje + CTA primaria | `role="status"` |
| Éxito | snackbar/callout no intrusivo | `role="status"` `aria-live="polite"` |
| Error | mensaje en línea + callout global | `role="alert"`; sin filtrar detalles técnicos |

Errores HTTP traducidos a lenguaje humano (ver `docs/user-flow.md`).

## 11. Componentes (base reutilizable)
- **Dumb (shared/ui, sin HttpClient):** `app-ui-state-block` (loading/empty/error/success/info), `app-ui-manuscript-card` (presentación de manuscrito). Inputs/outputs, OnPush-friendly.
- **Shared existentes (compatibilidad):** `loading-spinner`, `empty-state`, `error-state`, `status-badge`, `pagination`, `confirm-dialog`.
- **Smart (feature author):** `ManuscriptListComponent`, `ManuscriptFormComponent`, `ManuscriptDetailComponent` (estado con signals, consume servicios).

## 12. Matriz de trazabilidad
| Feature | Vista/Prototipo | Componente Angular (smart/dumb) | Servicio / DTO | Endpoint (OpenAPI/servicio real) |
|---|---|---|---|---|
| Registro manuscrito (US2/SPEC-002) | Formulario crear `/app/author/manuscripts/new` | `ManuscriptFormComponent` (smart), `UiStateBlockComponent` (dumb) | `ManuscriptService.create` / `ManuscriptPayload`, `ManuscriptSnapshot` | `POST /api/v1/manuscripts/` (OpenAPI: multipart; implementación real: JSON body) |
| Edición metadatos (US2) | Formulario editar `/app/author/manuscripts/:id/edit` | `ManuscriptFormComponent` (smart) | `ManuscriptService.get/update` / `Manuscript`, `Partial<ManuscriptPayload>`, `ETag` | `GET /api/v1/manuscripts/{id}/`, `PATCH /api/v1/manuscripts/{id}/` (`If-Match`, 409 conflicto) |
| Listado propio (US2) | Listado `/app/author/manuscripts` | `ManuscriptListComponent` (smart), `UiStateBlockComponent`, `UiManuscriptCardComponent` (dumb) | `ManuscriptService.list` / `ManuscriptListParams`, `Paginated<Manuscript>` | `GET /api/v1/manuscripts/?status&date_from&date_to&archived&page&page_size` |
| Detalle/acción siguiente (US2) | Detalle `/app/author/manuscripts/:id` | `ManuscriptDetailComponent` (smart), `UiStateBlockComponent` | `ManuscriptService.get/submit/uploadDraft/withdraw` / `Manuscript`, `SubmissionResult`, `DraftUploadEvent` | `GET /api/v1/manuscripts/{id}/`, `POST .../submit/`, `POST .../draft-file/`, `POST .../withdraw/` (reales; submit/draft-file/withdraw no están en openapi.yaml actual) |
| Nueva versión (US2/US4) | Detalle + uploader | `PdfUploaderComponent` (smart) | `ManuscriptService.uploadVersion` / `VersionUploadEvent` | `POST /api/v1/manuscripts/{id}/versions/` (multipart, Idempotency-Key) |
| Historial/versiones (US5/FR-010a) | Historial `/app/author/manuscripts/:id/history` | `VersionHistoryComponent` (smart) | `ManuscriptService.listVersions/getHistory/downloadVersion` | `GET .../versions/`, `GET .../history/` (real), `GET .../versions/{id}/file/` |
| Auth/rol (US1) | Login / shell | `LoginComponent`, `ShellComponent` | `AuthService/AuthStore` | `POST /api/v1/auth/login/`, `/auth/refresh/` (OpenAPI); switch-role según contrato |

### Discrepancias contrato detectadas (corregidas por trazabilidad)
- `openapi.yaml` (001-editorial-workflow) no documenta: `draft-file`, `submit`, `history`, `withdraw`, descarga de versión; y modela `POST /manuscripts` como multipart mientras el servicio frontend actual envía JSON. **Fuente de verdad para implementación:** `core/services/manuscript.service.ts` + specs; la matriz anterior refleja ambos. Recomendación: actualizar `specs/001-editorial-workflow/contracts/openapi.yaml` en una tarea posterior de sincronización contrato-código.

## 13. Arquitectura frontend (slice)
```text
src/app/
  core/                 # singleton/infra (auth, http, guards, interceptors, layout, services compartidos)
  shared/
    components/         # existentes (compatibilidad)
    ui/                 # NUEVO: dumb/presentacionales (state-block, manuscript-card)
  features/
    author/
      author.routes.ts  # lazy-load del slice
      models/           # DTOs/re-exports del flujo
      services/         # fachada del slice (usa ManuscriptService/core)
      manuscript-list/  # smart page
      manuscript-form/  # smart page
      manuscript-detail/# smart page
```
Reglas: pages smart manejan estado/signals/servicios; `shared/ui` no inyecta `HttpClient` ni lógica de dominio; estilos por tokens.
