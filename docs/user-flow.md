# User Flow — Registro y gestión de manuscritos (Autor)

## 1. Contexto
- **Actor:** Autor (rol `AUTHOR`), autenticado.
- **Objetivo:** registrar un manuscrito, consultar su estado y corregir/actualizar metadatos cuando el flujo editorial lo permite, sin perder trazabilidad ni bloquearse por errores evitables.
- **Fuente funcional:** `specs/001-editorial-workflow/spec.md` (HU-1/2, FR-005..FR-012, FR-004a), `specs/002-manuscript-registration/spec.md` (REG-04.x) y comportamiento real del frontend (`core/services/manuscript.service.ts`, rutas `app.routes.ts`).
- **Pantallas del flujo principal (2):**
  1. **Listado de manuscritos propios** — `/app/author/manuscripts`
  2. **Formulario de registro/edición** — `/app/author/manuscripts/new` (crear) y `/app/author/manuscripts/:id/edit` (editar)

Pantallas de apoyo (ya existentes, fuera del alcance de prototipo nuevo): detalle `/app/author/manuscripts/:id`, historial `/app/author/manuscripts/:id/history`.

## 2. Recorrido (happy path)
1. Autor autenticado entra a `Mis manuscritos`.
2. El sistema carga el listado (paginado) con código, título, estado, versión, ronda, actualización y acción pendiente.
3. Autor pulsa **Nuevo manuscrito**.
4. Completa datos generales y autores (exactamente 1 autor responsable; el autor que registra debe figurar).
5. Guarda borrador. El sistema confirma guardado (feedback no intrusivo) y redirige al detalle.
6. Desde detalle o listado, el Autor entra a **Editar** (solo en `DRAFT` o `REQUIRES_CORRECTIONS`, y activo).
7. Ajusta datos y guarda cambios. El sistema confirma éxito y vuelve al detalle.

## 3. Rutas y acciones
| Ruta | Pantalla | Acción principal | Acción secundaria |
|---|---|---|---|
| `/app/author/manuscripts` | Listado | Ver manuscritos / filtrar / paginar | Ir a crear, ver detalle, editar (si editable) |
| `/app/author/manuscripts/new` | Formulario (crear) | Guardar borrador | Cancelar / volver al listado |
| `/app/author/manuscripts/:id/edit` | Formulario (editar) | Guardar cambios | Cancelar / volver al detalle |
| `/app/author/manuscripts/:id` | Detalle (apoyo) | Ver estado y siguiente acción | Editar, historial, adjuntar PDF, enviar, dar de baja |

Navegación: layout autenticado (`Shell`) con enlace de salto, encabezado y navegación por rol. Guards: `authGuard` + `rolesGuard(['AUTHOR'])`; `unsavedChangesGuard` en formularios.

## 4. Matriz de estados UI (por vista)

### 4.1 Listado `/app/author/manuscripts`
| Estado | Cuándo ocurre | UI / componente | Mensaje / comportamiento | Accesibilidad |
|---|---|---|---|---|
| Carga | petición `GET /manuscripts` en curso | `LoadingSpinner` / `app-ui-state-block kind="loading"` (skeleton/spinner) | “Cargando manuscritos…” | contenedor `role="status"` `aria-live="polite"`, texto sr-only |
| Vacío (sin datos) | respuesta 200 con `count=0` y sin filtros | `EmptyState` / state-block `empty` | “Aún no ha registrado manuscritos.” + acción primaria “Registrar mi primer manuscrito” | `role="status"`; acción enfocables por teclado |
| Vacío (filtro sin resultados) | 200 con filtros activos y 0 filas | `EmptyState` | “Ningún manuscrito coincide con los filtros aplicados.” | `role="status"` |
| Éxito | 200 con filas | tabla (desktop) / tarjetas (móvil) + paginación | muestra datos y “Acción pendiente” | `<table>` con `caption` sr-only, `th scope="col"`, links con texto claro |
| Error | red/5xx/403/401 | `ErrorState` / state-block `error` | mensaje humano accionable + “Reintentar” | `role="alert"`; botón reintento enfocable |

### 4.2 Formulario `/new` y `/:id/edit`
| Estado | Cuándo ocurre | UI / componente | Mensaje / comportamiento | Accesibilidad |
|---|---|---|---|---|
| Carga | `GET /manuscripts/{id}` (modo edición) | spinner | “Cargando manuscrito…” | `role="status"` |
| Vacío / no aplica | — | — | (no hay “vacío” de formulario; hay valores iniciales) | — |
| Éxito (guardado) | POST/PATCH 201/200 | navegación al detalle + feedback de éxito no intrusivo | “Borrador guardado.” / “Cambios guardados.” (snackbar/callout) | `role="status"`/`aria-live="polite"` (no modal intrusivo) |
| Error de validación (400) | backend rechaza campos | errores en línea por campo + resumen | “Revise los campos marcados.”; detalle por campo (ej. “Escriba un correo válido.”) | `aria-invalid="true"`, `aria-describedby` al mensaje; resumen con `role="alert"` y foco al primer error |
| Conflicto (409 VERSION_CONFLICT) | ETag desactualizado | callout de advertencia + acción “Recargar datos” | “Los datos cambiaron mientras los editaba. Recargue para ver la versión vigente; sus cambios actuales se perderán.” | `role="alert"`; acción por teclado |
| No editable / prohibido (403/estado) | manuscrito no editable o sin permiso | callout warning + enlace volver | explica causa (estado/baja) sin exponer recurso ajeno | `role="status"` |
| Error de red/servidor (0/5xx/429/413) | fallo no recuperable por campo | callout/error global | mensaje humano (ver §5) + conservar datos en formulario | `role="alert"` |

## 5. Mapeo de errores HTTP → mensaje humano (accionable)
Mensajes alineados a `core/models/api-error.model.ts` (sin detalles técnicos/stack).

| HTTP/código | Causa | Mensaje al usuario |
|---|---|---|
| 400 `*` | datos inválidos | “Los datos enviados no son válidos. Revise los campos marcados e intente de nuevo.” (+ errores por campo) |
| 401 `AUTH_INVALID` | sesión inválida/expirada | “Su sesión expiró. Inicie sesión de nuevo para continuar.” |
| 403 `FORBIDDEN` | sin permiso/rol | “No tiene permisos para realizar esta acción.” (nunca confirmar existencia de recurso ajeno) |
| 404 `NOT_FOUND` | no existe/no disponible | “El recurso solicitado no existe o ya no está disponible.” |
| 409 `VERSION_CONFLICT` | copia desactualizada | “Los datos cambiaron mientras los editaba. Recargue la página e intente de nuevo.” |
| 409 `STATE_CONFLICT` | transición/estado inválido | “La acción no es válida en el estado actual. Vuelva a cargar los datos.” |
| 413 `PDF_TOO_LARGE` | PDF excede límite | “El archivo supera el tamaño máximo permitido (50 MB). Seleccione un archivo más liviano.” |
| 415 `PDF_UNSUPPORTED` / `PDF_INVALID` | formato inválido | “El archivo no es un PDF válido. Revise el archivo e intente de nuevo.” |
| 429 `RATE_LIMITED` | demasiados intentos | “Realizó demasiados intentos. Espere {n} segundos e intente de nuevo.” |
| 500/503 | error interno/no disponible | “No pudimos completar la operación. Intente de nuevo en unos minutos.” |
| 0 / red | sin conexión | “No fue posible conectar con el servidor. Verifique su conexión e intente de nuevo.” |

## 6. Reglas de prevención de errores / UX
- Labels persistentes (no solo placeholder); indicación de obligatoriedad en texto.
- Guardado de borrador permite metadatos incompletos (se informa lo faltante para envío).
- Confirmación antes de abandonar con cambios sin guardar (`unsavedChangesGuard`).
- Botones con verbos específicos (“Guardar borrador”, “Guardar cambios”, “Enviar manuscrito”).
- Nunca usar color como único indicador (estado = badge + texto).
- Feedback de éxito no bloqueante; errores permanecen hasta corrección.
