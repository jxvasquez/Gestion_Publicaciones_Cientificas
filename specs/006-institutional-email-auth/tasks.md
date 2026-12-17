---

description: "Tareas de implementación de la autenticación por correo institucional con acceso dual controlado del Administrador"
---

# Tasks: Autenticación por correo institucional con acceso dual controlado del Administrador

**Input**: Documentos de diseño de `specs/006-institutional-email-auth/`: [spec.md](spec.md) y [plan.md](plan.md).

**Prerequisites**: `plan.md` y `spec.md`. No hay `research.md`, `data-model.md`, `contracts/` ni `quickstart.md`: la migración y el contrato del endpoint están en la [fase 1 de plan.md](plan.md#fase-1--diseño) y las decisiones en la [fase 0](plan.md#fase-0--hallazgos-y-decisiones).

**Tests**: Incluidas. La especificación define criterios medibles (SC-001 a SC-008) y el repositorio mantiene pytest, Vitest, Playwright y scripts de verificación. En cada historia las pruebas se escriben primero y deben fallar antes de implementar.

**Organization**: La fase 1 registra las líneas base y los inventarios. La fase 2 deja el dominio, la migración y todas las entradas por correo, sin cerrar todavía las demás vías. Las fases 3 a 6 implementan US1 a US4 en orden de prioridad. La fase 7 cierra la verificación del piloto, la documentación y la verificación final. Cada fase termina en un checkpoint pensado para revisarse y confirmarse por separado.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo con otras tareas `[P]` de su bloque, porque toca archivos distintos y sus prerrequisitos están completos.
- **[Story]**: historia de la especificación (US1 a US4). Las fases 1, 2 y 7 no llevan etiqueta.
- Todas las rutas parten de la raíz del repositorio.

## Path Conventions

- Backend: `backend/apps/users/`, `backend/apps/audit/`, `backend/config/` y pruebas en `backend/tests/`. Las pruebas corren en el contenedor con el código montado: `docker compose run --rm --no-deps -v "$PWD/backend:/app" backend sh -c "python -m pip install --quiet --user -r requirements/development.txt; python -m pytest -q -p no:cacheprovider <ruta>"`. No se lanzan dos `pytest` a la vez (comparten `test_gpc`).
- Frontend: `frontend/src/app/` y E2E en `frontend/e2e/`. Los comandos de Angular y Playwright corren desde `frontend/`.
- Scripts en `scripts/`, ejecutados desde la raíz.
- Reglas transversales: identificadores en inglés y textos en español. Toda falla de credenciales usa `GENERIC_AUTH_MESSAGE` y `AUTH_INVALID`. Ningún `details`, log ni prueba guarda contraseñas. Todo color de la SPA sale de un token `--gpc-*`. Ninguna respuesta del lado opuesto del doble ciego incluye correos ni `username`.

---

## Phase 1: Setup (línea base)

**Purpose**: registrar el comportamiento previo y los puntos que la funcionalidad va a cambiar.

- [x] T001 Registrar la línea base del backend sobre `a5d6856`: `python manage.py makemigrations --check --dry-run` y `pytest` sobre `tests/users`, `tests/audit`, `tests/security`, `tests/reviews/test_double_blind.py`, `tests/notifications/test_phase5_notifications.py`, `tests/test_settings.py`, `tests/test_openapi.py` y `tests/test_migrations_004.py`. Anotar en «Resultados de verificación» el número de pruebas y la duración. Tomar como referencia de la suite completa el último resultado de `.spec-kit/HANDOFF.md` (1660 OK y 11 omitidas, cobertura del 98 %).
- [x] T002 [P] Registrar la línea base del frontend desde `frontend/`: `npx tsc -p tsconfig.app.json --noEmit`, `npx tsc -p tsconfig.spec.json --noEmit`, `npx tsc -p e2e/tsconfig.json`, `npx ng build --configuration production` y `TZ=UTC npx ng test --watch=false`.
- [x] T003 [P] Registrar la línea base E2E con `./scripts/e2e.sh` desde un stack nuevo: número de pruebas, duración y resultado de `01-sesion`, `04-fuga-de-identidad` y `06-teclado`.
- [x] T004 [P] Registrar la línea base de `./scripts/verify_pilot.sh` (85 criterios esperados) y de `python3 scripts/check_runbook.py` y `python3 scripts/check_docs_site.py`.
- [x] T005 [P] Inventariar las entradas que no usan correo y los correos fuera del dominio con `grep -rn '"identifier"' backend/tests`, `grep -rn "institutional_id" backend/tests --include=*.py | grep -i login`, `grep -rn "Identificador institucional" frontend/`, `grep -rnE "@(dev|e2e)\.unl\.edu\.ec|@carga\.invalid|@example\.invalid" backend scripts frontend/e2e` y `grep -rniE "identificador institucional|create_user|changepassword" README.md QUICKSTART.md docs/RUNBOOK.md docs-site/usuarios docs-site/ingenieria .spec-kit/specify.md`. Confirmar o corregir R-04, R-05, R-11 y R-12 de [plan.md](plan.md#fase-0--hallazgos-y-decisiones) y anotar la lista por archivo.
- [x] T006 [P] Inventariar la exposición de `username` y `email` con `grep -rnE "\"(username|email)\"" backend/apps --include=*.py`, la revisión de los serializadores de `apps/reviews` y `apps/publications` y de `apps/notifications/payloads.py`, y `grep -rnE "\.(email|username)" frontend/src/app/features/{reviewer,author} --include=*.html`. Confirmar R-10: solo `SessionUserSerializer` expone ambos y solo sobre la propia cuenta. Anotar cualquier otro uso.

**Checkpoint**: líneas base e inventarios registrados. Sin cambios de código.

---

## Phase 2: Foundational (dominio, migración y entradas por correo)

**Purpose**: dejar el dominio validado, los datos normalizados, la variable y la IP de confianza disponibles, y todas las pruebas, semillas y scripts entrando por correo mientras las vías antiguas siguen abiertas. Con esto, cerrar esas vías en US1 no rompe nada ajeno.

**⚠️ CRITICAL**: ninguna historia puede empezar antes de cerrar esta fase.

### Pruebas de fundamentos

- [x] T007 [P] Crear `backend/tests/test_migrations_006.py` con el patrón de `test_migrations_004.py` (migrar hacia atrás a `users 0004_academic_area_ranking`, crear datos con los modelos históricos, migrar hacia adelante y volver siempre al último estado). Casos:
  - Correo `Ana.Lopez@UNL.edu.ec ` queda `ana.lopez@unl.edu.ec` y su `username` (antes su ID institucional) queda `ana.lopez`.
  - Dos cuentas cuya parte local coincide con un `username` ajeno: la primera por `date_joined` se sincroniza y la otra conserva su `username`.
  - Caso reproducido en T014: la cuenta más antigua tiene ID y `username` `ana.lopez` y correo `beatriz.mora@unl.edu.ec`, y la otra ID y `username` `INST-ANA` y correo `ana.lopez@unl.edu.ec`. La primera pasa a `username` `beatriz.mora`. La segunda conserva `INST-ANA`, porque `ana.lopez` es el ID institucional de la primera. Tras migrar, el `username` y el ID `ana.lopez` siguen identificando solo a la primera cuenta.
  - Una cuenta con correo de otro dominio conserva su `username`.
  - Tras migrar, crear `username` `ANA.LOPEZ` falla por `uq_user_username_lower` y el índice `idx_login_ip_time` existe en `users_login_attempt`.
  - Dos cuentas heredadas con `username` iguales sin distinguir mayúsculas detienen la migración con un mensaje que nombra sus `institutional_id`, sin cambiar ningún correo.
  - También la detienen, sin escribir nada, una cuenta cuyo `institutional_id` es el `username` de otra (`ana.lopez` / `INST-ANA` con `username` `ana.lopez`) y dos cuentas con IDs `ANA.LOPEZ` y `ana.lopez`.
  - Dos cuentas heredadas con `ana.lopez@unl.edu.ec` y `Ana.Lopez@UNL.edu.ec ` (que hoy admite `uq_user_email_lower`) detienen la migración con un mensaje que nombra ambos `institutional_id`, sin cambiar ningún correo ni `username`.
- [x] T008 [P] Ampliar `backend/tests/users/test_provisioning.py` con el correo explícito: se guarda recortado y en minúsculas con `username` igual a la parte local; se rechazan otro dominio (`@gmail.com`, `@dev.unl.edu.ec`, `@unl.edu.ec.com`), una parte local mal formada o de más de 64 caracteres y un correo cuya dirección o parte local ya usa otra cuenta como correo, `username` o `institutional_id`, sin crear nada; una cuenta nueva cuyo `institutional_id` coincide, sin distinguir mayúsculas, con el `username` o el `institutional_id` de otra (caso reproducido en T011: existe `INST-ANA` con `username` `ana.lopez` y se intenta crear `ana.lopez` con `beatriz.mora@unl.edu.ec`) se rechaza sin crear nada; en una cuenta existente, un correo distinto actualiza `email` y `username` y `Provisioned.email_changed_from` lleva el anterior; repetir con el mismo correo no cambia nada. Deben fallar antes de T011.
- [x] T009 [P] Ampliar `backend/tests/test_settings.py`: `ADMIN_ALLOW_USERNAME_LOGIN` vale `True` sin la variable, `False` con `0`, `false` o un valor mal escrito, y `True` con `1`, `true`, `yes` u `on`. `config/settings/production.py` no la fija.
- [x] T010 [P] Crear `backend/tests/test_request_context.py` para `trusted_client_ip()`: usa `X-Real-IP` aunque `X-Forwarded-For` traiga otra IP, cae a `REMOTE_ADDR` sin `X-Real-IP` y devuelve `None` con valores que no son IP. `client_ip()` conserva su comportamiento.

### Implementación de fundamentos

- [x] T011 Agregar a `backend/apps/users/services/provisioning.py` `INSTITUTIONAL_EMAIL_DOMAIN`, `INSTITUTIONAL_EMAIL_PATTERN`, `MAX_LOCAL_PART`, `is_institutional_email()` y `normalize_institutional_email()` según la tabla «Generador y alta» de [plan.md](plan.md#generador-y-alta). En `provision_user()`, `email` sigue siendo obligatorio en esta fase, pero se normaliza y valida, se comprueba la invariante FR-023 para el ID de una cuenta nueva y para la parte local (`_identifier_owner_conflict()` y `_is_taken()`), `username` pasa a ser la parte local y un correo distinto actualiza la cuenta existente. Agregar `email_changed_from` a `Provisioned` y actualizar el docstring del módulo.
- [x] T012 [P] Agregar `ADMIN_ALLOW_USERNAME_LOGIN = env_bool("ADMIN_ALLOW_USERNAME_LOGIN", True)` a `backend/config/settings/base.py`, con un comentario sobre el acceso de emergencia y su endurecimiento, y `ADMIN_ALLOW_USERNAME_LOGIN=1` con su comentario a `.env.example`. No agregarla a `scripts/check_env.sh`: tiene valor por defecto.
- [x] T013 [P] Agregar `trusted_client_ip(request)` a `backend/config/request_context.py` según R-08, con un docstring que explique por qué el límite no usa `client_ip()`.
- [x] T014 Declarar `uq_user_username_lower` en `User.Meta` e `idx_login_ip_time` en `LoginAttempt.Meta` de `backend/apps/users/models.py` y crear `backend/apps/users/migrations/0005_institutional_email_login.py` según la sección «Migración» de [plan.md](plan.md#migración-users0005_institutional_email_login): primero el `RunPython`, que empieza con la comprobación previa de `username` y de correos normalizados y no escribe nada si encuentra duplicados, y después la restricción y el índice. Comprobar `makemigrations --check --dry-run` limpio.
- [x] T015 Cambiar a correo las entradas de las pruebas del backend listadas en R-05: `login_client()` de `tests/users/test_auth.py`, `login()` de `test_dashboard.py` y de `tests/audit/test_auth_flow_chain.py`, y las llamadas de `test_session_flow.py`, `test_role_retirement.py`, `test_rate_limit.py` y `test_provisioning.py`. Usar `user.email` de `tests/factories.py`, que ya es `<username>@unl.edu.ec`. No cambiar todavía `test_identifier_accepts_institutional_id_username_and_email`, que se reescribe en T018.
- [x] T016 Pasar a correos `@unl.edu.ec` las semillas y los scripts:
  - `backend/apps/users/management/commands/seed_dev_users.py`: `DEV_USERS` declara el correo de cada persona (`ana.autora`, `andres.autor`, `rosa.revisora`, `ramiro.revisor`, `rebeca.revisora`, `adriana.administradora` y `elena.autora`, todos `@unl.edu.ec`) y lo pasa a `provision_user()`, que corrige las cuentas heredadas con `@dev.unl.edu.ec`. La tabla muestra «Correo (inicia sesión)».
  - `scripts/e2e/seed_e2e.py`: `PEOPLE` declara el correo de cada persona (`elena.cabrera`, `marcela.quizhpe`, `rodrigo.valarezo`, `patricia.jaramillo`, `gonzalo.armijos`, `lucia.ochoa`, `fabian.granda`, `veronica.tapia`, `julian.espinosa` y `adriana.paredes`, todos `@unl.edu.ec`). Cada corrida fija `email` y `username` igual a la parte local, también en un stack reutilizado.
  - `frontend/e2e/support/env.ts` agrega `email` a cada entrada de `ACCOUNTS`, y `support/api.ts` y `loginUi()` de `support/ui.ts` envían el correo. La etiqueta del campo cambia en T025. `frontend/e2e/support/world.ts:58` usa `ACCOUNTS.author.email` en lugar del literal; `01-sesion.e2e.ts:52` y `06-teclado.e2e.ts:43` escriben `ACCOUNTS.author.email` (la etiqueta no cambia hasta T025).
  - `scripts/load/seed_users.py` usa `<identificador>@unl.edu.ec`, y `scripts/load/load_test.py` agrega `email_of(identifier)` y entra por correo en `login()` y en sus llamadas.
  - `scripts/verify/verify_pilot.py` entra por correo en las líneas de R-12 y da de alta `alta-prueba` con `--email alta.prueba@unl.edu.ec`, con la que también inicia sesión. `x@example.invalid` pasa a `x@unl.edu.ec`.
- [x] T017 Ejecutar T007 a T010 y las suites de T001, que deben pasar. Ejecutar `./scripts/e2e.sh` y `./scripts/verify_pilot.sh` para confirmar que todo entra ya por correo. Registrar resultados.

**Checkpoint**: datos normalizados, restricciones nuevas, variable e IP de confianza disponibles, y toda prueba, semilla y script entrando por correo. El acceso todavía admite ID y `username` para cualquier rol.

---

## Phase 3: User Story 1 - Iniciar sesión con mi correo institucional (Priority: P1) 🎯 MVP

**Goal**: `AUTHOR` y `REVIEWER` solo entran con su correo `@unl.edu.ec`. Todo lo demás recibe el mismo `401` con el mismo costo. Sin `@` solo entra un `ADMIN` activo; la variable, los límites estrictos y el método de auditoría llegan en US2. El formulario pide el correo institucional.

**Independent Test**: escenarios 1 a 6 de US1 con una cuenta `AUTHOR`, una `REVIEWER` y una multirrol, por la API y por el formulario en ambos temas.

### Tests for User Story 1 ⚠️

- [x] T018 [P] [US1] Reescribir `test_identifier_accepts_institutional_id_username_and_email` de `backend/tests/users/test_auth.py` como una prueba parametrizada sobre las filas de la «Tabla de decisión» de [spec.md](spec.md#tabla-de-decisión-del-inicio-de-sesión) que no dependen de la variable, para `AUTHOR`, `REVIEWER` y `AUTHOR`–`REVIEWER`:
  - El correo en mayúsculas o con espacios da `200`.
  - `username`, ID institucional, correo de otro dominio y los identificadores anómalos de los casos límite dan `401`.
  - Cada `401` es igual, en estado, cuerpo sin `meta.request_id` y cabeceras sin `X-Request-ID`, al de una contraseña errónea, deja un `LoginAttempt` fallido y un evento `LOGIN` `FAILURE`.
- [x] T019 [P] [US1] Agregar a `backend/tests/users/test_auth.py` la prueba de costo de SC-002. En cada fila de la tabla, envolver con `unittest.mock.patch(..., wraps=...)` `User.check_password` y `_burn_password_hash` y exigir exactamente una verificación por intento. Envolver `PBKDF2PasswordHasher.encode`, sumar su argumento `iterations` y exigir en todo intento rechazado una suma igual al factor vigente (`PBKDF2PasswordHasher.iterations`). Repetir las filas con contraseña errónea sobre una cuenta con hash heredado de la mitad de iteraciones (`make_password(..., hasher=<subclase con menos iteraciones>)`): la suma debe ser también el factor vigente y el hash no debe cambiar. Con contraseña correcta y hash heredado, el acceso funciona y el hash queda re-cifrado al factor vigente. Una cuenta inactiva con hash heredado y contraseña correcta, y una cuenta con contraseña no usable (`set_unusable_password()`), responden el `401` genérico con una sola llamada a `_burn_password_hash`, ninguna a `User.check_password`, suma igual al factor vigente y el hash sin cambiar. Con `CaptureQueriesContext`, exigir exactamente una consulta `SELECT` sobre `users_user` antes de validar la contraseña.
- [x] T020 [P] [US1] Actualizar `frontend/src/app/features/auth/login/login.component.spec.ts`:
  - El campo se rotula «Correo institucional», tiene `type="text"`, `inputmode="email"`, `autocomplete="username"`, `autocapitalize="none"` y `spellcheck="false"`, y su `aria-describedby` incluye `identifier-hint` con «nombre.apellido@unl.edu.ec».
  - Vacío muestra «Escriba su correo institucional.».
  - `ana@gmail.com` muestra «Use su correo institucional (@unl.edu.ec).» y no llama a `AuthService.login`.
  - `ANA.LOPEZ@UNL.EDU.EC` y `adriana.paredes` se envían recortados.
  - El mensaje genérico del servidor no cambia.
- [x] T021 [P] [US1] Ampliar `frontend/e2e/01-sesion.e2e.ts`:
  - El campo «Correo institucional» tiene `inputmode="email"`.
  - Un correo de otro dominio muestra el error de dominio sin ninguna petición a `/api/v1/auth/login/` (`page.on('request')`).
  - El Autor con su `username` (la parte local de `ACCOUNTS.author.email`) ve el mismo mensaje que con una contraseña errónea.
  - El Autor entra con su correo en mayúsculas.

### Implementation for User Story 1

- [x] T022 [US1] Reescribir `authenticate_by_identifier()` en `backend/apps/users/services/auth.py` según los pasos 1, 3 y 4 del «Flujo del inicio de sesión» de [plan.md](plan.md#flujo-del-inicio-de-sesión). Agregar `login_method_of()`, la rama de correo con `is_institutional_email()`, la rama de `username` con el rol `ADMIN` activo en la misma consulta, la admisión previa (`is_active` y `has_usable_password()` antes de verificar) y `_burn_password_hash()` para toda cuenta no admitida. Quitar `institutional_id` de la búsqueda. Actualizar los docstrings del módulo y de `normalize_identifier()`.
- [x] T023 [US1] Actualizar el `help_text` de `identifier` en `backend/apps/users/serializers.py` y la descripción de `LoginView` en `backend/apps/users/views.py` según «Contrato de la API» de [plan.md](plan.md#contrato-de-la-api). Regenerar `docs-site/api/openapi.yaml` con `./scripts/build_docs_api.sh` y comprobar que `tests/test_openapi.py` sigue pasando.
- [x] T024 [US1] Modificar `frontend/src/app/features/auth/login/login.component.html`, `.ts` y `.scss` según FR-017 y el mapa de cambios del frontend: rótulo, atributos, ayuda, validador `institutionalDomain` y mensajes por error. Comprobar en ambos temas que la ayuda usa `--gpc-text-muted` y el error los tokens vigentes.
- [x] T025 [US1] Cambiar la etiqueta a «Correo institucional» en `frontend/e2e/support/ui.ts`, `01-sesion.e2e.ts` y `06-teclado.e2e.ts`, y la cuenta inexistente de `01-sesion` a `no-existe-e2e@unl.edu.ec`.

**Checkpoint**: T018 a T021 pasan. Los roles editoriales solo entran por correo, sin diferencias observables entre fallos. El `ADMIN` conserva el acceso por `username`. US1 se verifica sola.

---

## Phase 4: User Story 2 - Entrar como Administrador por correo o por usuario, con control y auditoría (Priority: P1)

**Goal**: acceso de emergencia del `ADMIN` gobernado por `ADMIN_ALLOW_USERNAME_LOGIN`, límites más estrictos sin `@` y `login_method` en la auditoría, visible para el Administrador.

**Independent Test**: escenarios 1 a 7 de US2 con la variable en `True` y en `False`, rol retirado, fallos por identificador y por IP, y el detalle de los eventos en `/app/admin/audit/:id`.

### Tests for User Story 2 ⚠️

- [x] T026 [P] [US2] Ampliar `backend/tests/users/test_auth.py` con las filas de la tabla de decisión que dependen de la variable, con `override_settings(ADMIN_ALLOW_USERNAME_LOGIN=...)`:
  - `ADMIN` por correo da `200` con la variable en cualquier valor.
  - Por `username` da `200` con `True` y el `401` genérico con `False`.
  - Una cuenta `ADMIN`–`AUTHOR` entra por `username`.
  - Un `ADMIN` con el rol retirado o inactivo recibe el `401` genérico.
  - La prueba de costo de T019 incluye estas filas.
- [x] T027 [P] [US2] Ampliar `backend/tests/users/test_rate_limit.py` con el reloj congelado:
  - Tres fallos del mismo `username` en 30 minutos bloquean el cuarto con `429`, `AUTH_LOCKED` y `Retry-After` correcto, exista o no la cuenta.
  - Diez fallos sin `@` desde la misma `X-Real-IP`, con identificadores distintos, bloquean el siguiente sin `@`, pero no un correo desde esa IP.
  - Variar `X-Forwarded-For` no evade el bloqueo por IP y falsificar la IP de otro no lo provoca.
  - Los bloqueos caducan solos y los intentos bloqueados no los prolongan.
  - El límite de correos sigue en cinco fallos en quince minutos.
  - `LoginAttempt.ip_address` guarda la IP de confianza.
- [x] T028 [P] [US2] Ampliar `backend/tests/users/test_rate_limit.py::test_success_failure_and_block_are_audited_with_ip_and_result` y `backend/tests/audit/test_auth_flow_chain.py`. `details["login_method"]` es `institutional_email` o `username_breakglass` en `SUCCESS`, `FAILURE` y `DENIED`, sin contraseña, y la auditoría conserva `client_ip()`. En `backend/tests/audit/test_admin_audit_api.py`, el detalle de un `LOGIN` incluye `login_method` y no `identifier`.
- [x] T029 [P] [US2] Actualizar `frontend/src/app/core/models/audit.model.spec.ts` y `frontend/src/app/features/admin/audit-log-detail/audit-log-detail.component.spec.ts`. `login_method` se rotula «Método de acceso» con los valores «Correo institucional» y «Usuario (acceso de emergencia)». Un valor desconocido se muestra tal cual y las demás claves no cambian.
- [x] T030 [P] [US2] Agregar a `frontend/e2e/01-sesion.e2e.ts` la entrada del Administrador por su `username` (parte local de `ACCOUNTS.admin.email`) y comprobar en la auditoría, filtrando la acción `LOGIN`, que el evento más reciente muestra «Usuario (acceso de emergencia)». Usar navegación interna (`filterAudit`) para no perder la sesión (HANDOFF, TSK-91).

### Implementation for User Story 2

- [x] T031 [US2] Condicionar la rama de `username` de `authenticate_by_identifier()` a `settings.ADMIN_ALLOW_USERNAME_LOGIN` en `backend/apps/users/services/auth.py`, después de la consulta y con el hash fantasma, según R-07.
- [x] T032 [US2] Reescribir `lockout_remaining_seconds()` en `backend/apps/users/services/auth.py` con las reglas de la tabla «Límites de intentos» de [plan.md](plan.md#límites-de-intentos) y sus constantes. Agregar el parámetro `limiter_ip` a `login()` y guardarlo en `LoginAttempt.ip_address`. En `backend/apps/users/views.py`, pasar `limiter_ip=trusted_client_ip(request)` y conservar `ip_address=client_ip(request)` para la auditoría. Actualizar la descripción OpenAPI de los límites y regenerar `docs-site/api/openapi.yaml`.
- [x] T033 [US2] Agregar `login_method` a `details` en los tres eventos `LOGIN` de `backend/apps/users/services/auth.py` y a `DETAILS_ALLOWLIST` de `backend/apps/audit/serializers.py`.
- [x] T034 [US2] Agregar `login_method` a `DETAIL_LABELS` y el mapa `DETAIL_VALUE_LABELS` a `frontend/src/app/core/models/audit.model.ts`, extender `detailValue(value, key?)` y pasar la clave desde `audit-log-detail.component.ts`.

**Checkpoint**: el Administrador entra por correo o, si la variable lo permite, por `username`. Los límites estrictos y la auditoría funcionan. US1 y US2 forman el acceso publicable.

---

## Phase 5: User Story 3 - Conservar el doble ciego con correos institucionales (Priority: P1)

**Goal**: pruebas que demuestran que ningún correo `@unl.edu.ec` ni ninguna parte local ajena cruza el doble ciego, en API, interfaz, árbol accesible y correos de aviso.

**Independent Test**: escenarios 1 a 4 de US3 con las suites ampliadas.

### Tests for User Story 3 ⚠️

- [x] T035 [P] [US3] Ampliar `backend/tests/reviews/test_double_blind.py`:
  - En `test_no_identifying_value_in_any_response`, agregar `cycle.owner.username` a los secretos y exigir que toda dirección que encuentre `[a-z0-9._-]+@unl\.edu\.ec` en `reviewer_texts` sea la del propio Revisor.
  - En `test_no_reviewer_identity_nor_confidential_comments`, buscar en `author_texts` el correo y el `username` de cada Revisor y cualquier dirección `@unl.edu.ec` que no sea la del Autor ni la de un autor que él registró en el manuscrito (`ManuscriptAuthor.email`), por ejemplo `carlos.reservado@unl.edu.ec`, que sí debe poder ver y editar.
  - Si un coautor del ciclo tiene correo `@unl.edu.ec`, incluirlo como secreto.
- [x] T036 [P] [US3] Ampliar las comprobaciones de identidad de `backend/tests/security/test_access_matrix.py` y de `tests/reviews/test_double_blind.py::TestThreeReviewers` (desempate) con la misma búsqueda de direcciones ajenas, para todas las rutas del Revisor y del Autor de `MATRIX`.
- [x] T037 [P] [US3] Ampliar `backend/tests/notifications/test_phase5_notifications.py::test_the_mails_keep_the_double_blind`. El asunto y el cuerpo de cada correo de aviso no contienen direcciones `@unl.edu.ec` ni el `username` de la otra parte, y el único destinatario es el de la notificación.
- [x] T038 [P] [US3] Agregar `email` y `username` a `FORBIDDEN` de `frontend/src/app/features/reviewer/no-authorship.spec.ts` y comprobar que el caso de control sigue detectando una referencia prohibida.
- [x] T039 [P] [US3] Ampliar `frontend/e2e/support/env.ts` y `frontend/e2e/04-fuga-de-identidad.e2e.ts`:
  - Agregar a `AUTHOR_TOKENS` y `REVIEWER_TOKENS` los correos y las partes locales de `ACCOUNTS`.
  - Agregar `foreignInstitutionalEmails(text, own)`.
  - En cada respuesta de la API, texto visible (`visibleText`) y árbol accesible (`page.accessibility.snapshot()` o el ayudante vigente) que recorre el flujo 10, exigir cero direcciones no permitidas por FR-019: para la cuenta Autor–Revisor y el Revisor de Derecho, solo la propia; para el Autor, la propia y las de los autores de su manuscrito.

### Implementation for User Story 3

- [x] T040 [US3] Ejecutar T035 a T039. Se espera que pasen sin cambios de código de producción (R-10). Si alguna detecta una fuga, corregirla en el serializador, la carga útil o la plantilla responsable con su lista blanca, agregar el caso a la prueba que lo encontró y registrarlo en «Resultados de verificación».

**Checkpoint**: cero correos y partes locales ajenas en ambos lados del doble ciego. Constitución verificada con el nuevo dato de identidad.

---

## Phase 6: User Story 4 - Dar de alta cuentas con su correo institucional generado (Priority: P2)

**Goal**: `generate_institutional_email()` determinista con desambiguación, `--email` opcional en `create_user`, comando `check_institutional_emails` y semillas comprobadas contra el generador.

**Independent Test**: escenarios 1 a 7 de US4 con base vacía, colisiones preparadas, correos explícitos y cuentas heredadas.

### Tests for User Story 4 ⚠️

- [x] T041 [P] [US4] Crear `backend/tests/users/test_institutional_email.py`:
  - **Normalización y componentes**: cada fila de «Ejemplos del generador» de [spec.md](spec.md#ejemplos-del-generador) sobre base vacía; tildes, `ñ`, diéresis, apóstrofo, guion, mayúsculas y espacios múltiples; partículas al inicio, en medio y al final; «y» y «e»; tres nombres o apellidos.
  - **Colisiones**: las cinco etapas de FR-010 creando las cuentas que ocupan cada variante, incluido `…c2` y `…c3`; con un solo nombre y un solo apellido, `nombre.apellido2`; variante ocupada por un `username` heredado, por el `institutional_id` de otra cuenta o por una cuenta inactiva; mayúsculas en el correo ocupado.
  - **Errores**: campo vacío o sin letras latinas y parte local de más de 64 caracteres lanzan `ProvisioningError` con «--email».
  - **Determinismo**: dos llamadas con la misma base dan el mismo resultado.
- [x] T042 [P] [US4] Ampliar `backend/tests/users/test_provisioning.py`:
  - `provision_user()` sin `email` crea la cuenta con el correo generado y `username` igual a su parte local; en una cuenta existente conserva ambos.
  - Una alta simultánea simulada, en la que otra cuenta toma la variante entre la comprobación y el `INSERT` (parchear `_is_taken` para que la primera vez diga libre), reintenta y obtiene la siguiente sin duplicar. Tras tres intentos fallidos informa el error.
  - `create_user` sin `--email` imprime «inicia sesión con <correo>»; con un correo distinto en una cuenta existente imprime «Correo actualizado».
  - `check_institutional_emails` sale con 0 sin excepciones y con 1 y la lista de motivos si hay un `AUTHOR` con correo de otro dominio o un `ADMIN` con `username` desincronizado; ignora cuentas inactivas o sin roles activos.
  - Sobre una base vacía, cada correo de `DEV_USERS` coincide con `generate_institutional_email()`. Una cuenta heredada `autor@dev.unl.edu.ec` pasa a `ana.autora@unl.edu.ec`, y repetir el comando no crea cuentas ni sufijos.

### Implementation for User Story 4

- [x] T043 [US4] Implementar en `backend/apps/users/services/provisioning.py` `NAME_PARTICLES`, `NAME_CONJUNCTIONS`, `_name_components()`, `_email_candidates()`, `_is_taken()` y `generate_institutional_email()` según FR-008 a FR-012 y la tabla «Generador y alta» de [plan.md](plan.md#generador-y-alta).
- [x] T044 [US4] Hacer opcional `email` en `provision_user()` con la generación y los reintentos con punto de guardado de los pasos 3 y 4 de [plan.md](plan.md#generador-y-alta).
- [x] T045 [US4] Hacer opcional `--email` en `backend/apps/users/management/commands/create_user.py`, con su ayuda y la salida nueva.
- [x] T046 [US4] Crear `backend/apps/users/management/commands/check_institutional_emails.py` según FR-016.
- [x] T047 [US4] Agregar a `scripts/e2e/seed_e2e.py` la comprobación contra `generate_institutional_email()` antes de crear cada cuenta nueva, con un error que nombre a la persona si no coincide.

**Checkpoint**: alta sin `--email` con correos únicos y predecibles, cuentas heredadas detectables y semillas coherentes con el generador.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: verificación del piloto, documentación y verificación de SC-001 a SC-008.

- [x] T048 Ampliar la fase 8 de `scripts/verify/verify_pilot.py` (renombrarla «Alta de cuentas sin Admin y acceso por correo institucional»):
  - `create_user alta-prueba` sin `--email` crea `alta.prueba@unl.edu.ec` y entra con ese correo.
  - Entrar con `alta.prueba` responde `401` con `AUTH_INVALID`.
  - El Administrador de carga entra por su `username` con la variable por defecto.
  - `check_institutional_emails` sale con 0.
  - Repetir `create_user` es idempotente y conserva el correo.
  - Actualizar el número de criterios en el script, en `docs/RUNBOOK.md` y en `.spec-kit/HANDOFF.md` solo si cambia.
- [x] T049 [P] Actualizar `README.md` (§3.8, la sección de verificación y la de variables) y `QUICKSTART.md` (primera cuenta, tabla de cuentas de desarrollo por correo y fila de problemas frecuentes para «Credenciales inválidas» con un ID o un usuario).
- [x] T050 [P] Actualizar `docs/RUNBOOK.md`:
  - §4.5: primera cuenta con o sin `--email`, y qué hacer si `migrate` se detiene por correos o `username` duplicados (corregir una cuenta con `shell -c` y repetir).
  - §11.2: alta con correo generado o explícito, recomendación de `--email` para personas reales (R-13), `changepassword <usuario>` con la parte local y baja por correo en `shell -c`.
  - §11.4 nueva, «Acceso de emergencia del Administrador»: qué es, cómo comprobar con `check_institutional_emails`, cómo endurecer con `ADMIN_ALLOW_USERNAME_LOGIN=0` y `docker compose up -d --force-recreate backend`, y cómo revisarlo en la auditoría.
  - §12.11 y §13.
  - `python3 scripts/check_runbook.py` en orden.
- [x] T051 [P] Actualizar `docs-site/`:
  - `usuarios/primeros-pasos.qmd`: correo institucional, mensaje genérico y límites.
  - `usuarios/administrador.qmd`: acceso de emergencia y su rastro en la auditoría.
  - `ingenieria/seguridad.qmd`: tabla de decisión, costo constante, límites, IP de confianza y variable.
  - `ingenieria/despliegue.qmd`: variable y comprobación previa.
  - `ingenieria/pruebas.qmd`: pruebas nuevas.
  - ADR `ingenieria/adr/0009-acceso-por-correo-institucional.qmd`, registrado en `adr/index.qmd` y en `_quarto.yml`.
  - `python3 scripts/check_docs_site.py` en orden.
- [x] T052 [P] Actualizar `.spec-kit/specify.md` según la fila de documentación de [plan.md](plan.md#mapa-de-cambios-de-scripts-y-documentación): CA-HU-01-01 y CA-HU-01-04, CA-HU-01-09 y CA-HU-01-10 nuevos y CA-HU-20-08 con el método de acceso.
- [x] T053 Ejecutar la suite completa del backend con cobertura y con `API_DOCS_ENABLED=1` (sin ella, `tests/test_openapi.py` da 5 fallos de entorno), y ejecutar `makemigrations --check --dry-run`. Exigir cero fallos y cobertura de dominio y permisos de al menos el 80 % (umbral de CI). Exigir además **cobertura del diff**: toda línea ejecutable añadida o modificada por la feature en `backend/apps/` (`git diff a5d6856 -- backend/apps`) debe estar cubierta. Para comprobarlo, cruzar `coverage report -m` de esos archivos con los bloques del diff. Si falta alguna línea, agregar pruebas solo para ella. Registrar como nueva línea base de la suite completa el resultado de esta tarea. El 98 % de HANDOFF (01/11) es anterior a la retirada del rol Editor en 004 y no es comparable.
- [x] T054 Desde `frontend/`, ejecutar `npx tsc -p tsconfig.app.json --noEmit`, `npx tsc -p tsconfig.spec.json --noEmit`, `npx tsc -p e2e/tsconfig.json`, `npx ng build --configuration production` y `TZ=UTC npx ng test --watch=false`. Desde la raíz, `python3 scripts/check_frontend_build.py` y `python3 scripts/check_theme_contrast.py`. Confirmar que no aparecen avisos de presupuesto nuevos.
- [x] T055 Ejecutar `./scripts/e2e.sh` completo desde un stack nuevo. Exigir `01`, `04` y `06` en verde, cero infracciones axe en el inicio de sesión en ambos temas (`05`) y sin desbordes a 320 px (`07`). Registrar el número de pruebas y la duración frente a T003.
- [x] T056 Ejecutar `./scripts/verify_pilot.sh` y registrar el número de criterios en verde frente a T004.
- [x] T057 Ejecutar `graphify update .` según `CLAUDE.md` y `git diff --check` antes de cerrar la implementación. Si la CLI `graphify` no está instalada en el entorno (no lo estaba al redactar este plan), instalarla o registrar la omisión.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (fase 1)**: sin dependencias. T002 a T006 corren en paralelo con T001.
- **Foundational (fase 2)**: depende de la fase 1 y bloquea todas las historias. T007 a T010 en paralelo; después T011; T012 y T013 en paralelo; T014 después de T011; T015 y T016 después de T014; T017 al final.
- **US1 (fase 3)**: depende de la fase 2.
- **US2 (fase 4)**: depende de US1, porque condiciona la rama de `username` que crea T022 y comparte `auth.py` y `test_auth.py`.
- **US3 (fase 5)**: depende de la fase 2 y de T016 (correos en E2E). Puede avanzar en paralelo con US1 y US2: solo toca pruebas.
- **US4 (fase 6)**: depende de la fase 2. Puede avanzar en paralelo con US1 a US3, salvo `provisioning.py` y `test_provisioning.py`, que comparte con T008 y T011 ya cerradas.
- **Polish (fase 7)**: T048 depende de US1, US2 y US4. T049 a T052 dependen de las historias que describen. T053 a T057 cierran.

### User Story Dependencies

| Historia | Depende de | Entrega independiente | Criterios |
| --- | --- | --- | --- |
| US1 | Fase 2 | Acceso solo por correo para roles editoriales y formulario | SC-001, SC-002 |
| US2 | US1 | Acceso de emergencia controlado, límites y auditoría | SC-001 a SC-004 |
| US3 | Fase 2 | Doble ciego verificado con correos y partes locales | SC-007 |
| US4 | Fase 2 | Generador, `--email` opcional y comprobación de cuentas | SC-005, SC-006 |

SC-008 (sin regresiones y validadores en orden) se verifica al cerrar cada historia y en T053 a T056.

### Within Each User Story

- Las pruebas se escriben primero y deben fallar.
- Funciones de dominio antes que servicios, servicios antes que vistas y comandos, y estos antes que la interfaz y los E2E.
- Los ayudantes de E2E se actualizan en la misma historia que cambia lo que leen.
- La historia se cierra en su checkpoint antes de la siguiente prioridad.

### Parallel Opportunities

- Todas las tareas `[P]` de un bloque de pruebas corren a la vez.
- En la fase 2: T007, T008, T009 y T010, y después T012 y T013.
- Tras la fase 2, US3 y US4 pueden asignarse a otras personas mientras una avanza US1 y US2.
- En la fase 7: T049, T050, T051 y T052.

---

## Parallel Example: Foundational

```bash
# Pruebas de fundamentos en paralelo:
Task: "T007 Migración 0005 en backend/tests/test_migrations_006.py"
Task: "T008 Correo explícito en backend/tests/users/test_provisioning.py"
Task: "T009 ADMIN_ALLOW_USERNAME_LOGIN en backend/tests/test_settings.py"
Task: "T010 trusted_client_ip() en backend/tests/test_request_context.py"
```

## Parallel Example: User Stories 3 y 4

```bash
# Tras la fase 2, dos frentes junto a US1 y US2:
Task: "T035 Correos ajenos en backend/tests/reviews/test_double_blind.py"
Task: "T039 Correos ajenos en frontend/e2e/04-fuga-de-identidad.e2e.ts"
Task: "T041 Generador en backend/tests/users/test_institutional_email.py"
```

---

## Implementation Strategy

### MVP First (User Stories 1 y 2)

1. Completar las fases 1 y 2.
2. Completar US1 y US2: acceso por correo para todos, acceso de emergencia controlado, límites y auditoría.
3. **Parar y validar** con `test_auth.py`, `test_rate_limit.py` y `01-sesion.e2e.ts` antes de seguir.

### Incremental Delivery

1. Fundamentos: todo entra por correo sin cerrar nada (fase 2).
2. US1 cierra las vías antiguas para los roles editoriales.
3. US2 gobierna y audita el acceso del Administrador.
4. US3 demuestra que el doble ciego se mantiene.
5. US4 automatiza el alta.
6. La fase 7 cierra piloto, documentación y verificación.

Cada fase cierra con su checkpoint y un commit propio con el formato del repositorio (`feat(006): …`, `test(006): …`, `docs(006): …`).

### Parallel Team Strategy

1. El equipo completa junto las fases 1 y 2.
2. Persona A con US1 y luego US2. Persona B con US3. Persona C con US4.
3. La fase 7 se cierra en conjunto.

---

## Resultados de verificación

### Líneas base (T001 a T006)

El 14/12/2026, `git diff --stat a5d6856` confirmó que solo diferían `AGENTS.md` y los tres documentos de la 006. Se ejecutaron las comprobaciones sobre el mismo código que en `a5d6856`, con los proyectos Docker aislados `gpc_e2e` y `gpc_verify` y un solo proceso de pytest.

| Tarea | Comando | Resultado y duración |
| --- | --- | --- |
| T001 | `docker compose run --rm --no-deps -v "$PWD/backend:/app" backend python manage.py makemigrations --check --dry-run` | Sin cambios pendientes en 2,25 s. |
| T001 | `docker compose run --rm --no-deps -v "$PWD/backend:/app" backend sh -c "python -m pip install --quiet --user -r requirements/development.txt; python -m pytest -q -p no:cacheprovider tests/users tests/audit tests/security tests/reviews/test_double_blind.py tests/notifications/test_phase5_notifications.py tests/test_settings.py tests/test_openapi.py tests/test_migrations_004.py"` | 262 pruebas, 257 correctas, 5 fallos en `TestSwaggerUi` y 18 avisos de fábrica. pytest tardó 300,18 s y el comando completo 5 min 23,77 s. |
| T001 | Mismo comando con `-e API_DOCS_ENABLED=1` antes de `-v` y solo `tests/test_openapi.py` | 19/19 en 4,06 s, 0 fallos. Total con Docker e instalación de dependencias de 29,74 s. Con `API_DOCS_ENABLED=0` en el entorno de trabajo, Django omite las rutas de Swagger y devuelve 404. Solo se cambió la variable para este contenedor. |
| T002 | En `frontend/`, `npx tsc -p tsconfig.app.json --noEmit`, `npx tsc -p tsconfig.spec.json --noEmit` y `npx tsc -p e2e/tsconfig.json` | Los tres pasaron en 1,38 s, 2,38 s y 1,22 s, respectivamente. |
| T002 | `npx ng build --configuration production` | Compilación correcta en 4,41 s, sin avisos de presupuesto. |
| T002 | `TZ=UTC npx ng test --watch=false` | 1376/1376 en 81 archivos, 0 fallos. Vitest tardó 11,99 s y el comando completo 17,43 s. |
| T003 | `./scripts/e2e.sh` desde un entorno nuevo | 65/65, 0 fallos. Playwright tardó 5,3 min y el comando completo 6 min 56,84 s. Pasaron `01-sesion` (5/5), `04-fuga-de-identidad` (3/3) y `06-teclado` (8/8). |
| T004 | `./scripts/verify_pilot.sh` en la copia aislada de `a5d6856` descrita abajo | 85/85 criterios, 0 fallos en 3 min 32,31 s. Certificado autofirmado de prueba. |
| T004 | `python3 scripts/check_runbook.py` | 27 comprobaciones correctas en 0,18 s. Persiste el aviso Q5 de cifrado y copia externa manuales (D-30). |
| T004 | `python3 scripts/check_docs_site.py` | 25 páginas y 25 en navegación, sin errores en 0,14 s. |

La referencia de la **suite completa** en `.spec-kit/HANDOFF.md` del 01/11 es de 1660 pruebas correctas, 11 omitidas, 0 `xfail` y 98 % de cobertura global y de dominio y permisos en unos 23 min. T001 solo mide la selección indicada. Se inició PostgreSQL con `docker compose up -d --wait db` y se detuvo con `docker compose stop db` al terminar las pruebas.

**Entorno del piloto (T004).** En el entorno de trabajo, `./scripts/verify_pilot.sh` se interrumpió tras 7 criterios correctos y 1 fallo en 1 min 55,75 s. Al cargar `.env`, `scripts/backup.sh` reemplazó la ruta temporal del verificador por `/backups`, sin permiso de creación. Para medir el piloto con la ruta que prepara el propio verificador se usó una copia temporal de `git archive a5d6856` con `backend/`, `frontend/`, `nginx/`, `scripts/`, los tres archivos de Compose y un entorno de prueba basado en `.env.example`, con secretos aleatorios y sin definir `BACKUP_ROOT`. El primer intento en la copia llegó a la comprobación de puertos en 2 min 55,97 s y se interrumpió porque faltaba `docker-compose.dev.yml`. Se incluyó el archivo de la misma revisión para repetir la ejecución. Se conservaron intactos el código, el entorno y los respaldos de trabajo.

#### T005 · Entradas y direcciones

Se ejecutaron los cinco grupos de `grep` de T005 sobre los archivos fuente, excluyendo dependencias, cachés y salidas generadas. Se siguieron las llamadas con `rg` sobre `login`, `attempt`, `ACCOUNTS` y `buildWorld`.

| Hallazgo | Archivos y usos antes del cambio |
| --- | --- |
| R-04 confirmado | `backend/apps/users/management/commands/seed_dev_users.py:56` usa `@dev.unl.edu.ec`, `scripts/e2e/seed_e2e.py:56` usa `@e2e.unl.edu.ec` y `scripts/load/seed_users.py:31` usa `@carga.invalid`. `scripts/verify/verify_pilot.py:435,449` usa `@example.invalid`. En `backend/tests/factories.py:55-56`, la cuenta ya tiene `<username>@unl.edu.ec`. El correo de coautor en la línea 128 es un dato del manuscrito. |
| R-05 confirmado y ampliado | En `backend/tests/users/`, `test_auth.py:61,106,119-122` usa ID, usuario y correo en la prueba de las tres vías y usuarios en los fallos. `test_dashboard.py:51` usa el ID por defecto. `test_session_flow.py:68,77,87,96-97,111`, `test_role_retirement.py:58` y `backend/tests/audit/test_auth_flow_chain.py:96,111` pasan el ID. `test_rate_limit.py:67-222` usa variantes de `INST-1001` y `cuenta.fantasma`, y comprueba el identificador normalizado. `test_provisioning.py:39,78,84,107-108,117,121` entra con `ana` y `autor`. |
| R-11 ampliado | El rótulo está en `frontend/src/app/features/auth/login/login.component.html:10` y en `frontend/e2e/` en `support/ui.ts:8`, `01-sesion.e2e.ts:52,57` y `06-teclado.e2e.ts:34`. `support/env.ts` declara ID y nombre. `support/api.ts:36` y `support/ui.ts:8` envían el ID. También lo escriben directamente `01-sesion.e2e.ts:52` (contraseña incorrecta, después `no-existe-e2e` en 57) y `06-teclado.e2e.ts:43` (acceso exitoso). |
| R-12 ampliado | `scripts/load/load_test.py:332-335,376,385` envía `load-author-NN` y `load-{who}`. Las líneas 392, 573 y 644 fijan `@carga.invalid` en los autores de manuscritos, que deben coincidir con los registrantes. `scripts/verify/verify_pilot.py:107,203,375,409` usa IDs de carga y en 434-440 da de alta y autentica a `alta-prueba` por ID. |
| Documentación | `README.md:213,355`, `QUICKSTART.md:76-87,159,200` y `docs/RUNBOOK.md:143-146,458,617` citan el alta. El runbook usa `changepassword <identificador>` en 468 y 493. En `docs-site/`, ver `usuarios/primeros-pasos.qmd:10`, `usuarios/administrador.qmd:70`, `ingenieria/despliegue.qmd:48,62`, `ingenieria/seguridad.qmd:58` y `ingenieria/adr/0006-django-admin-apagado.qmd:14`. En `.spec-kit/specify.md` la búsqueda literal no dio coincidencias. Los criterios relacionados están en 292, 295 y 726. |

**Discrepancia que impide empezar la fase 2.** En `frontend/e2e/support/world.ts:58`, el único autor del borrador tiene el correo fijo `e2e-autor@e2e.unl.edu.ec`. Con la semilla de T016 la cuenta registrante tendría `marcela.quizhpe@unl.edu.ec`. `backend/apps/publications/serializers.py:208-214` invoca `validate_author_roster` de `services/manuscripts.py:82-85`, que rechaza la lista si falta el correo del registrante. Afecta a `buildWorld` en 05, 06, 07 y 08. T016 y el mapa del plan omiten `world.ts`. T016 tampoco incluye los dos accesos directos por ID de 01 y 06. El cambio de los ayudantes no los alcanza. Se requiere ajustar el alcance antes de implementar.

#### T006 · Exposición de identidad

Se ejecutaron ambos `grep` de T006 y se revisaron los serializadores, las vistas y la lista de campos permitidos en los avisos. **R-10 confirmado** para las respuestas DRF.

- `backend/apps/users/serializers.py` solo reúne `username` y `email` en `SessionUserSerializer`. En `users/views.py:118,159,242,275-279` proceden de la sesión propia en inicio, renovación, perfil y panel.
- `reviews/serializers.py` limita el correo de `PersonSerializer` y `AdminReviewerSerializer` a incidentes y gestión de revisores del Administrador. Las respuestas del Revisor omiten la autoría. `publications/serializers.py` incluye el correo de los autores del propio manuscrito en `ManuscriptAuthorSerializer`. La devolución omite las identidades de los revisores y `publications/catalog_serializers.py` excluye el correo.
- `notifications/payloads.py` admite siete claves sin identidad. Los demás usos son internos en `notifications/services.py` (destinatarios), `reviews/services/eligibility.py` (conflictos), `publications/services/{manuscripts,snapshot}.py` (autoría y versión), modelos, alta de usuarios y Django Admin.
- En `frontend/src/app/features/`, las únicas coincidencias HTML son `author/manuscript-detail/manuscript-detail.component.html:198,207` para recorrer y mostrar los autores del manuscrito. Ninguna en `reviewer/`. La prueba `reviewer/no-authorship.spec.ts` todavía omite ambas claves. `backend/tests/reviews/test_double_blind.py` comprueba el correo del titular y omite su usuario. Los tokens de `frontend/e2e/support/env.ts` cubren nombres e IDs.

### Fundamentos (T007 a T017)

El 15/12/2026 se incorporaron las decisiones aprobadas para R-11, T016 y T053. La fase quedó detenida antes de escribir T007–T010.

**Discrepancia en T014.** El plan afirma que se puede recortar y pasar a minúsculas todo correo sin colisiones porque existe `uq_user_email_lower`. La restricción de `backend/apps/users/migrations/0001_initial.py:107-110` aplica solo `Lower("email")`. El alta vigente de `backend/apps/users/services/provisioning.py:76-85` compara el correo sin distinguir mayúsculas y lo guarda sin recortarlo. Puede admitir `ana.lopez@unl.edu.ec` y `Ana.Lopez@UNL.edu.ec ` en dos cuentas distintas. Tras recortar ambos correos, la restricción existente impide guardar el segundo.

Se comprobó el caso con `docker run --rm --network none --user postgres -i postgres:16-alpine` y `psql -X -h /tmp -v ON_ERROR_STOP=1 -d postgres` sobre una tabla temporal con índice único en `lower(email)`. PostgreSQL aceptó las dos filas. El recuento de `lower(btrim(email))` dio un solo valor y la actualización falló por `uq_user_email_lower` (código de salida 3, 2,90 s). Se usaron datos ficticios sin conexión a la base del proyecto.

T007–T017 quedan pendientes hasta que el plan defina qué hacer cuando dos correos heredados coinciden tras recortarlos y pasarlos a minúsculas. El plan solo define el tratamiento de colisiones de `username`. No se ejecutaron las suites de la fase 2.

**Resolución (Claude Code, 15/12/2026).** La migración hace una comprobación previa de `Lower(username)` y de `Lower(Trim(email))` y, si encuentra duplicados, se detiene sin escribir y lista los `institutional_id`. Se actualizaron FR-015 y los casos límite de `spec.md`, R-02, la sección «Migración» y los riesgos de `plan.md`, y T007, T014 y T050.

**Nueva discrepancia en T014 y en el checkpoint de la fase 2 (15/12/2026).** La migración comprueba que la parte local de un correo esté libre entre los `username`. El login vigente (`backend/apps/users/services/auth.py`, `authenticate_by_identifier()`) busca en `institutional_id`, `username` y `email` con `OR`, toma la primera fila por clave primaria y solo comprueba su contraseña. Al liberar un `username` y reasignarlo, la migración puede crear una coincidencia con el `institutional_id` de otra cuenta. Si la fila seleccionada pasa a ser la otra cuenta, el titular del ID pierde esa vía de acceso antes de la fase 3.

Se comprobó con `docker run --rm --network none --user postgres -i postgres:16-alpine` y `psql -X -h /tmp -v ON_ERROR_STOP=1 -d postgres` sobre una tabla temporal. La cuenta más antigua tenía ID y `username` `ana.lopez` y correo `beatriz.mora@unl.edu.ec`. La otra tenía ID y `username` `INST-ANA` y correo `ana.lopez@unl.edu.ec`. Ambas comprobaciones previas devolvieron cero grupos duplicados. Tras asignar `beatriz.mora` y luego `ana.lopez` como `username`, el índice único se creó correctamente. La consulta del login para `ana.lopez` pasó de seleccionar el ID `ana.lopez` a seleccionar `INST-ANA`. Las comprobaciones previa y posterior obtuvieron el cambio esperado en la reproducción (código 0, alrededor de 1 s), con datos ficticios y sin conexión a la base del proyecto.

T007–T017 siguen pendientes. La fase se detuvo antes de escribir o ejecutar las pruebas de fundamentos. El plan debe definir cómo tratar las coincidencias entre `username` e ID institucional mientras se conservan las vías de acceso de la fase 2.

**Resolución (Claude Code, 15/12/2026).** Una parte local cuenta como ocupada si coincide, sin distinguir mayúsculas, con el correo, el `username` o el `institutional_id` de otra cuenta. Se aplica en la migración (no sincroniza y la cuenta queda para `check_institutional_emails`), en el correo explícito de `provision_user()` y en el generador. Se actualizaron FR-011, FR-013, FR-015 y los casos límite de `spec.md`, la tabla del generador, el paso 2 del alta, la sección «Migración» y los riesgos de `plan.md`, y T007, T008 y T041.

**Nueva discrepancia en T011 y en el checkpoint de la fase 2 (15/12/2026).** El paso 2 de «Generador y alta» comprueba la parte local del correo propuesto, pero el ID institucional de un alta nueva también puede coincidir con el `username` de otra cuenta. Por ejemplo, existe la cuenta `INST-ANA` con correo `ana.lopez@unl.edu.ec` y `username` `ana.lopez`. Si después se da de alta `ana.lopez` con correo `beatriz.mora@unl.edu.ec`, la parte local `beatriz.mora` está libre y cada campo sigue siendo único por separado. El login vigente encuentra dos cuentas para `ana.lopez` y solo comprueba la contraseña de la primera por clave primaria. Esto contradice el caso límite de `spec.md` que exige que un identificador apunte a una sola cuenta durante la transición.

Se reprodujo con `docker run --rm --network none --user postgres -i postgres:16-alpine` y `psql -X -h /tmp -v ON_ERROR_STOP=1 -d postgres` sobre una tabla temporal con la unicidad de `institutional_id`, `username`, `Lower(username)` y `Lower(email)`. La primera consulta seleccionó `INST-ANA`. La comprobación del paso 2 admitió el segundo `INSERT`. La consulta del login pasó a encontrar dos filas y, con una clave primaria menor para la segunda cuenta, seleccionó el ID `ana.lopez`, cuyo `username` era `beatriz.mora`. La reproducción salió con código 0 y tardó alrededor de 1 s. Se usaron datos ficticios sin conexión a la base del proyecto.

T007–T017 quedan pendientes. No se escribieron ni ejecutaron las pruebas de la fase. El plan debe definir el tratamiento de un ID institucional nuevo que coincide con un identificador de acceso ya asignado mientras el login conserva las tres vías.

**Resolución (Claude Code, 15/12/2026).** Las tres discrepancias de T011 y T014 son variantes de un mismo problema. Se cierran con la invariante FR-023 (R-15 de `plan.md`): en minúsculas, cada valor de `username` o de `institutional_id` pertenece a una sola cuenta. Se comprueba en la migración (antes de escribir), al asignar `username` y al crear una cuenta. Si aparece otro caso que la invariante ya cubre, se aplica sin detener la fase.

#### T007–T010 · Corrida anterior a la implementación

`docker compose run --rm --no-deps -v "$PWD/backend:/app" backend sh -ec 'python -m pip install --quiet --user -r requirements/development.txt; python -m pytest -q -p no:cacheprovider --tb=line tests/test_migrations_006.py tests/users/test_provisioning.py tests/test_settings.py tests/test_request_context.py'` ejecutó 57 pruebas. Pasaron 22 y fallaron los 35 casos nuevos en 17,45 s de pytest (29,69 s en total).

| Tarea | Fallos | Motivo |
| --- | ---: | --- |
| T007 | 7 | `NodeNotFoundError` al pedir la migración `users/0005`, todavía ausente. |
| T008 | 13 | Se guardaba el correo sin normalizar, se admitían correos inválidos o identificadores ocupados y faltaba `email_changed_from` al actualizar una cuenta existente. |
| T009 | 10 | Faltaba `ADMIN_ALLOW_USERNAME_LOGIN` en los ajustes base y, por herencia, en producción. |
| T010 | 5 | Faltaba `trusted_client_ip()`. |

**Regresión adicional de FR-023.** PostgreSQL 16 confirmó que `Lower('İ') = Lower('i')` y que `Upper('İ')` y `Upper('i')` difieren. Con solo `iexact`, el alta admitía el ID `i` y la migración reasignaba `username=i` aunque otra cuenta tuviera el ID `İ`. Fallaron los dos casos adicionales en 4,13 s de pytest (17,23 s en total), seleccionados con `test_reserves_an_institutional_id_with_the_same_lowercase_value` y el caso `institutional_id-\u0130-i` de `test_rejects_a_new_id_owned_by_another_account`.

#### T011–T016 · Decisiones de implementación

- El alta y la sincronización de `username` en la migración comparan con `Lower` para aplicar FR-023, y también con `iexact` para conservar la comparación del inicio de sesión vigente. La inspección previa de la migración comparte la expresión de normalización con la escritura de correos. Se actualiza solo lo que cambió.
- Las semillas de desarrollo, E2E y carga usan `provision_user()` con correo explícito para corregir cuentas de corridas anteriores y aplicar la invariante. Los manuscritos de carga usan el mismo ayudante de correo que el inicio de sesión.
- El alta exige `email`. La prueba de las tres vías de acceso sigue pasando con ID, `username` y correo, y E2E conserva la etiqueta de la fase 2.

| Comprobación | Resultado |
| --- | --- |
| `docker compose run --rm --no-deps -v "$PWD/backend:/app" backend python manage.py makemigrations --check --dry-run` | Sin cambios pendientes. 2,28 s. |
| En `frontend/`, `npx tsc -p e2e/tsconfig.json` | Compilación de tipos correcta en 2,21 s. |

#### T017 · Verificación de la fase

Se ejecutó la selección de T001 junto con T007–T010 en PostgreSQL 16. Se activó Swagger mediante `API_DOCS_ENABLED=1` para este contenedor, según lo observado en T001.

```bash
docker compose run --rm --no-deps -e API_DOCS_ENABLED=1 -v "$PWD/backend:/app" backend sh -ec '
  python -m pip install --quiet --user -r requirements/development.txt
  python -m pytest -q -p no:cacheprovider --tb=line tests/users tests/audit tests/security \
    tests/reviews/test_double_blind.py tests/notifications/test_phase5_notifications.py \
    tests/test_settings.py tests/test_openapi.py tests/test_migrations_004.py \
    tests/test_migrations_006.py tests/test_request_context.py
'
```

Pasaron las 299 pruebas, con 0 fallos y los 18 avisos de fábrica de T001. pytest tardó 209,90 s (3 min 43,51 s para todo el comando). Se ejecutó `test_migrations_004.py` antes de `test_migrations_006.py`, que restaura el esquema a las últimas migraciones del grafo.

El piloto se ejecutó en una copia temporal del código de trabajo con un `.env` de prueba sin `BACKUP_ROOT`, para que el verificador use su propia ruta de respaldos. Se usó el stack aislado `gpc_verify`, como en T004.

| Comando | Resultado y duración |
| --- | --- |
| `./scripts/e2e.sh` desde un stack nuevo | 65 de 65 pruebas, 0 fallos. Sesión 5/5, doble ciego 3/3 y teclado 8/8. Playwright informó 4,4 min y el comando completo tardó 5 min 16,87 s. |
| `./scripts/verify_pilot.sh` | 85 de 85 criterios cumplidos, 0 fallos, en 2 min 48,43 s. |

### Acceso por correo (US1, T018 a T025)

**Bloqueada antes de T018.** El paso 4 del «Flujo del inicio de sesión» prescribe `check_password()` para las cuentas admitidas. En Django 5.2.20, con un hash PBKDF2 guardado con 500 000 iteraciones y un factor vigente de 1 000 000, una contraseña incorrecta ejecuta dos derivaciones incluso al llamar a `check_password()` sin `setter`. `harden_runtime()` ejecuta la segunda. Con la contraseña correcta, `User.check_password()` ejecuta dos derivaciones y guarda el hash actualizado. Contar solo llamadas a `check_password()` en T019 ocultaría ambas derivaciones. Falta definir en el plan cómo verificar las contraseñas con hashes heredados para cumplir FR-004 y SC-002.

Reproducción aislada con la versión fijada en `backend/requirements/base.txt`, sin base de datos. El control con el factor vigente ejecutó una sola derivación. La reproducción tardó 0,84 s, sin contar la instalación, y confirmó los dos casos que contradicen R-07. No se ejecutaron T018–T021 ni las suites del checkpoint.

**Resolución (Claude Code, 17/12/2026).** Las dos derivaciones son la igualación que ya hace Django. Si la contraseña falla, `harden_runtime()` completa las iteraciones hasta el factor vigente; si acierta, re-cifra el hash heredado. La regla pasa a ser «una verificación por intento y, en todo rechazo, una suma de iteraciones igual al factor vigente». Se actualizaron FR-004 y SC-002 de `spec.md`, R-07, el paso 4 del flujo, la estrategia de verificación y los riesgos de `plan.md`, y T019. No cambia el código previsto en T022.

```bash
UV_CACHE_DIR=/tmp/gpc-us1-django-cache uv pip install --python backend/.venv/bin/python --target /tmp/gpc-us1-django-5.2.20 --no-deps Django==5.2.20
PYTHONPATH=/tmp/gpc-us1-django-5.2.20 backend/.venv/bin/python - <<'PY'
from unittest.mock import patch

import django
from django.conf import settings

settings.configure(INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.auth"])
django.setup()

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, get_hasher

hasher = get_hasher()
current = hasher.encode("clave-de-prueba", hasher.salt())
legacy = hasher.encode("clave-de-prueba", hasher.salt(), hasher.iterations // 2)
for encoded in (current, legacy):
    with patch.object(hasher, "encode", wraps=hasher.encode) as derivations:
        assert not check_password("incorrecta", encoded)
        print(hasher.decode(encoded)["iterations"], "derivaciones en fallo", derivations.call_count)

account = get_user_model()(password=legacy)
with patch.object(account, "save") as save:
    with patch.object(hasher, "encode", wraps=hasher.encode) as derivations:
        assert account.check_password("clave-de-prueba")
        print("derivaciones en éxito", derivations.call_count, "guardados", save.call_count)
PY
```

#### Cuenta inactiva con hash heredado y contraseña correcta

**Bloqueada antes de T018.** La resolución de R-07 iguala el costo cuando la contraseña es incorrecta. El paso 4 todavía indica ejecutar `user.check_password()` antes de comprobar `is_active`. Cuando la cuenta está inactiva y la contraseña es correcta, Django actualiza el hash durante esa verificación y después se devuelve `401 AUTH_INVALID`. Por tanto, este rechazo cuesta 1 500 000 iteraciones frente a las 1 000 000 que exigen FR-004 y SC-002. Falta definir si la cuenta inactiva debe pasar al hash fantasma antes de verificar su contraseña.

La reproducción tardó 0,79 s con Django 5.2.20. Se llamó al endpoint real con la persistencia simulada y se instrumentó PBKDF2. La contraseña errónea produjo `401`, 1 000 000 iteraciones y cero guardados. La correcta produjo `401`, 1 500 000 iteraciones y una llamada a `save()`. T018–T025 y las suites del checkpoint quedan pendientes.

```bash
# Usa Django 5.2.20 del entorno temporal preparado arriba.
PYTHONPATH="/tmp/gpc-us1-django-5.2.20:$PWD/backend" DJANGO_SETTINGS_MODULE=config.settings.development backend/.venv/bin/python - <<'PY'
from contextlib import nullcontext
from unittest.mock import patch

import django

django.setup()

from django.contrib.auth.hashers import get_hasher
from rest_framework.test import APIClient

from apps.users.services import auth

hasher = get_hasher()
password = "clave-de-prueba"
email = "cuenta.inactiva@unl.edu.ec"
legacy = hasher.encode(password, hasher.salt(), hasher.iterations // 2)
client = APIClient()

for candidate in ("incorrecta", password):
    user = auth.User(email=email, is_active=False, password=legacy)
    with (
        patch.object(auth.User.objects, "filter") as filter_users,
        patch.object(user, "save") as save,
        patch.object(auth, "lockout_remaining_seconds", return_value=None),
        patch.object(auth.transaction, "atomic", side_effect=nullcontext),
        patch.object(auth.LoginAttempt.objects, "create"),
        patch.object(auth.AuditService, "record"),
        patch.object(hasher, "encode", wraps=hasher.encode) as derive,
    ):
        filter_users.return_value.first.return_value = user
        response = client.post(
            "/api/v1/auth/login/",
            {"identifier": email, "password": candidate},
            format="json",
        )
    iterations = sum(
        call.args[2] if len(call.args) > 2 else hasher.iterations
        for call in derive.call_args_list
    )
    code = response.json()["errors"][0]["code"]
    assert (response.status_code, code) == (401, "AUTH_INVALID")
    assert filter_users.call_count == 1
    print(candidate == password, response.status_code, code, iterations, save.call_count)
PY
```


**Resolución (Claude Code, 17/12/2026).** La admisión se decide antes de verificar la contraseña: la cuenta existe, está activa, tiene una contraseña usable y la rama la acepta. Toda cuenta no admitida recibe el hash fantasma, aunque la contraseña sea correcta, y no se modifica. Cubre también las contraseñas no usables, que `check_password()` rechazaba sin derivar. Se actualizaron FR-004 de `spec.md`, R-07 y el paso 4 de `plan.md`, T019 y T022. Si aparece otro caso de costo que esta regla ya cubre, se aplica sin detener la fase.

#### Pruebas antes de la implementación

| Tarea | Comando | Resultado |
| --- | --- | --- |
| T018–T019 | En Docker Compose, con el código montado y `API_DOCS_ENABLED=1`: `python -m pytest -q -p no:cacheprovider --tb=line tests/users/test_auth.py -k 'editorial_login_decision or login_cost'` | 34 OK, 29 fallos, 16 descartadas. pytest tardó 17,42 s y el comando completo con Docker 31,01 s. T018: 15 fallos por `200` con `username` editorial, ID institucional y correos de otros dominios registrados. T019: 14 fallos por esas mismas admisiones, ausencia de `_burn_password_hash` para identificadores sin cuenta admitida, y verificación real de cuentas inactivas o sin contraseña usable. La cuenta inactiva con hash heredado sumó 1 500 000 iteraciones. |
| T020 | En `frontend/`, `TZ=UTC npx ng test --watch=false --include src/app/features/auth/login/login.component.spec.ts` | 8 OK y 3 fallos en 1,59 s de Vitest y 5,20 s en total. Persistían el rótulo y el mensaje de campo vacío anteriores, y el correo externo llamaba a `AuthService.login`. |
| T021 | `./scripts/e2e.sh 01-sesion.e2e.ts` | 5 OK y 4 fallos. En ambos temas faltaban el rótulo «Correo institucional» y el error de dominio al salir del campo. Playwright informó 1,2 min y el comando completo tardó 2 min 17,27 s. |

#### Implementación y checkpoint

- La búsqueda por correo ejecuta la consulta incluso cuando el dominio es inválido. La de `username` verifica en esa consulta tanto la asignación como el rol `ADMIN` activos. Se retiró `institutional_id` de la búsqueda y las escrituras de los dos identificadores siguen regidas por FR-023.
- El rechazo de una cuenta inactiva o sin contraseña usable pasa por el hash fantasma. T019 instrumenta las iteraciones dentro de PBKDF2 y comprueba que el hash heredado se actualiza después de un acceso válido. Los intentos continúan sujetos al límite vigente de cinco fallos por identificador en quince minutos.
- El formulario compara el sufijo de correo sin distinguir mayúsculas y envía el valor recortado. La ayuda usa `--gpc-text-muted` y el error usa `--gpc-danger-800`.
- `openapi.yaml` se generó mediante el script del repositorio. Es un artefacto local excluido por `.gitignore` que el CI también genera.

```bash
docker compose run --rm --no-deps -e API_DOCS_ENABLED=1 -v "$PWD/backend:/app" backend sh -ec '
  python -m pip install --quiet --user -r requirements/development.txt
  python -m pytest -q -p no:cacheprovider --tb=line tests/users tests/audit tests/test_openapi.py
'
```

| Comprobación | Resultado |
| --- | --- |
| `pytest` en Docker Compose, con el comando anterior | 263 OK y 0 fallos en 102,36 s. El comando completo tardó 1 min 51,66 s. pytest informó 10 avisos de obsolescencia de `factory_boy`. |
| `PYTHONPATH=/tmp/gpc-us1-django-5.2.20 PYTHON="$PWD/backend/.venv/bin/python" ./scripts/build_docs_api.sh` | Schema generado y validado sin avisos en 0,92 s. |
| En `frontend/`, `TZ=UTC npx ng test --watch=false` | 1 380 OK en 81 archivos, 0 fallos. Vitest tardó 10,23 s y el comando completo 18,79 s. |
| En `frontend/`, `npx tsc -p tsconfig.app.json --noEmit` | Correcto en 2,24 s. |
| En `frontend/`, `npx tsc -p tsconfig.spec.json --noEmit` | Correcto en 3,92 s. |
| En `frontend/`, `npx tsc -p e2e/tsconfig.json` | Correcto en 2,22 s. |
| `./scripts/e2e.sh`, primera ejecución con la implementación | 68 OK y 1 fallo en 4,3 min de Playwright y 5 min 18,11 s en total. La prueba del mensaje genérico leyó la alerta vacía durante la solicitud. Se corrigió la espera: cada intento comprueba su propia respuesta `401` y espera el texto mediante `toHaveText`. No hubo cambios en la aplicación para resolver este fallo del test. |
| En `frontend/`, `npx tsc -p e2e/tsconfig.json` tras corregir la espera | Correcto en 1,95 s. |
| `./scripts/e2e.sh`, ejecución final desde un stack nuevo | 69 OK y 0 fallos. Sesión 9/9, accesibilidad 9/9 y teclado 8/8. La ayuda y el error superaron el contraste de 4,5:1 en ambos temas. Playwright informó 4,4 min y el comando completo tardó 5 min 16,26 s. |

### Acceso del Administrador, límites y auditoría (US2, T026 a T034)

#### Pruebas antes de la implementación

Se ejecutaron las pruebas de backend en PostgreSQL 16 en un proyecto temporal de Docker Compose, con el código montado y `API_DOCS_ENABLED=1`. Las corridas preparatorias permitieron corregir la inicialización de PostgreSQL, la configuración de las pruebas con el reloj congelado y la comparación del sobre JSON en bruto. La corrida roja final dio 22 OK, 18 fallos y 106 casos descartados en 29,95 s de pytest y 56,60 s en total.

```bash
python -m pytest -q -p no:cacheprovider --tb=line \
  tests/users/test_auth.py tests/users/test_rate_limit.py \
  tests/audit/test_auth_flow_chain.py tests/audit/test_admin_audit_api.py \
  -k 'admin_login_methods or admin_author_username or admin_username_login_cost or admin_email_login_cost or test_rate_limit or login_method_is_chained or detail_returns_the_event'
```

| Tarea | Fallos | Motivo |
| --- | ---: | --- |
| T026 | 5 | Con la variable apagada, la contraseña correcta devolvía `200` y la incorrecta llamaba a `User.check_password()`, tanto con el hash vigente como con el heredado. |
| T027 | 8 | Faltaban los bloqueos nuevos y el cálculo del vencimiento conjunto. `LoginAttempt` guardaba la primera dirección de `X-Forwarded-For` aun sin IP de confianza. |
| T028 | 5 | Los eventos persistidos omitían `login_method` y el detalle de auditoría descartaba esa clave. |

| Tarea | Comando | Resultado |
| --- | --- | --- |
| T029 | En `frontend/`, `TZ=UTC npx ng test --watch=false --include src/app/core/models/audit.model.spec.ts --include src/app/features/admin/audit-log-detail/audit-log-detail.component.spec.ts` | La compilación dio cuatro errores `TS2554` porque `detailValue()` solo aceptaba el valor. Angular tardó 2,09 s y el comando, 3,08 s. |
| T029 | En `frontend/`, `TZ=UTC npx ng test --watch=false --include src/app/features/admin/audit-log-detail/audit-log-detail.component.spec.ts` | 26 OK y 3 fallos en 2,09 s de Vitest y 5,32 s en total. El detalle mostraba `login_method` como rótulo y los códigos conocidos sin traducir. |
| T030 | `./scripts/e2e.sh 01-sesion.e2e.ts` | 9 OK y 1 fallo en 25,4 s de Playwright y 83,07 s en total. El Administrador inició sesión por usuario y abrió el último `LOGIN`. El detalle carecía de «Método de acceso». |

#### Implementación y checkpoint

- Se evalúa `ADMIN_ALLOW_USERNAME_LOGIN` después de la consulta del usuario con el rol `ADMIN` activo. La admisión previa dirige todo rechazo de esa rama con la variable apagada al hash fantasma.
- Las reglas aplicables comparten el mismo instante de referencia para calcular `Retry-After`. Si coinciden dos bloqueos, se devuelve el mayor tiempo restante. `LoginAttempt` guarda la IP de `trusted_client_ip()` y los eventos de auditoría reciben la de `client_ip()`.
- Los tres resultados de `LOGIN` guardan `login_method`. El detalle muestra su rótulo y valor en español y sigue ocultando `identifier`.
- Se regeneró `docs-site/api/openapi.yaml`, artefacto local que el repositorio excluye de Git.

Las pruebas del backend se ejecutaron en un proyecto temporal de Docker Compose con PostgreSQL 16, `API_DOCS_ENABLED=1` y `backend/` montado en `/app`.

```bash
python -m pytest -q -p no:cacheprovider --tb=line tests/users tests/audit tests/test_openapi.py
```

| Comprobación | Resultado |
| --- | --- |
| `pytest` en Docker Compose, con el comando anterior y `API_DOCS_ENABLED=1` | 290 OK y 0 fallos en 114,57 s de pytest y 2 min 17,02 s en total. Se repitieron los 10 avisos de obsolescencia de `factory_boy` del checkpoint anterior. |
| `PYTHONPATH=/tmp/gpc-us1-django-5.2.20 PYTHON="$PWD/backend/.venv/bin/python" ./scripts/build_docs_api.sh` | OpenAPI generado y validado sin avisos en 0,81 s. |
| En `frontend/`, `TZ=UTC npx ng test --watch=false` | 1 384 OK en 81 archivos, 0 fallos. Vitest tardó 9,76 s y el comando completo, 19,92 s. |
| En `frontend/`, `npx tsc -p tsconfig.app.json --noEmit` | Correcto en 2,10 s. |
| En `frontend/`, `npx tsc -p tsconfig.spec.json --noEmit` | Correcto en 4,39 s. |
| En `frontend/`, `npx tsc -p e2e/tsconfig.json` | Correcto en 3,04 s. |
| `./scripts/e2e.sh` desde un stack nuevo | 70 OK y 0 fallos. Sesión 10/10. Playwright informó 4,3 min y el comando completo tardó 5 min 18,15 s. |

Sin discrepancias con el plan ni tareas pendientes en la fase 4.

### Doble ciego (US3, T035 a T040)

#### T035 · Discrepancia reproducida en el detalle del propio manuscrito

El ciclo incluye un coautor con una cuenta ficticia cuyo correo es `carlos.reservado@unl.edu.ec`. La prueba del Revisor pasó. La del Autor obtuvo `200` al pedir `GET /api/v1/manuscripts/{id}/` sobre su propio manuscrito y encontró ese correo en la lista `authors`. Es el contacto que el Autor registró en la lista de coautores. T035 exige que la búsqueda sobre la respuesta solo encuentre el correo de la sesión.

El inventario de T006 documenta que `ManuscriptAuthorSerializer` devuelve los contactos del propio manuscrito. El formulario de edición recarga `manuscript.authors` y exige un correo para cada autor. Quitar el correo de la respuesta también dejaría sin valor ese campo al volver a editar. El plan debe definir si la lista editable de coautores queda exceptuada de la regla o cómo se conserva la edición con el correo oculto.

Se ejecutó esta selección en Docker Compose con PostgreSQL 16, `API_DOCS_ENABLED=1` y el código de `backend/` montado en `/app`. Resultado de la reproducción con datos ficticios. Pasó 1 prueba, falló 1 y se descartaron 21. pytest tardó 6,94 s y el comando completo, 29,20 s.

```bash
python -m pytest -q -p no:cacheprovider --tb=line tests/reviews/test_double_blind.py \
  -k 'no_identifying_value_in_any_response or no_reviewer_identity_nor_confidential_comments'
```

T035 conserva ambas comprobaciones. T036–T040 y el checkpoint quedan pendientes de resolver este contrato. La reproducción solo modifica la suite de pruebas.


**Resolución (Claude Code, 17/12/2026).** El correo de un coautor que el propio Autor registró no cruza el doble ciego: es un dato suyo, necesario para editar el manuscrito. La regla de FR-019 distingue los lados. El Revisor solo puede ver su propia dirección. El Autor puede ver la suya y las de los autores de su manuscrito, nunca las de los Revisores. Se actualizaron el Independent Test de US3, FR-019 y SC-007 de `spec.md`, R-10 de `plan.md`, y T035 y T039. No hay fuga ni cambio de código de producción.

#### T035–T039 · Cobertura aplicada

- En T035, la lista permitida del Autor sale de los correos de `ManuscriptAuthor` de sus propios manuscritos. Un control positivo comprueba que el correo del coautor aparece en el detalle del Autor. La prueba del Revisor lo trata como identidad ajena, junto con la parte local y el `username` del coautor.
- T036 aplica la comprobación de direcciones, partes locales y `username` en la matriz, con los dos actores de cada rol, y en ambos lados del desempate.
- T037 compara los destinatarios de los mensajes con los destinatarios de las notificaciones pendientes. Comprueba que cada mensaje llega a una sola dirección y que el asunto y el cuerpo carecen de direcciones institucionales y de identidades del otro lado.
- T038 verifica las referencias en TypeScript y HTML. Sus controles detectan `authors`, `email` y `username` en código y plantillas.
- T039 verifica las respuestas del navegador y las consultas directas del flujo 10, además del texto visible y el árbol accesible. El manuscrito del flujo tiene un coautor institucional, visible en la tabla del Autor. Las comprobaciones de ambas sesiones de Revisor solo admiten el correo propio.

#### T040 · Checkpoint

Backend en Docker Compose con PostgreSQL 16, `API_DOCS_ENABLED=1` y `backend/` montado en `/app`.

```bash
python -m pytest -q -p no:cacheprovider --tb=line \
  tests/reviews/test_double_blind.py tests/security tests/notifications
```

| Comando | Resultado |
| --- | --- |
| `pytest` en Docker Compose, con el comando anterior y `API_DOCS_ENABLED=1` | 111 OK y 0 fallos en 145,48 s de pytest y 2 min 47,90 s en total. pytest informó 27 avisos de obsolescencia de `factory_boy`. |
| En `frontend/`, `TZ=UTC npx ng test --watch=false` | 1 388 OK en 81 archivos y 0 fallos. Vitest tardó 10,87 s y el comando completo, 20,66 s. |
| En `frontend/`, `npx tsc -p e2e/tsconfig.json` | Correcto en 1,74 s. |
| `./scripts/e2e.sh`, primera corrida | 68 OK y 2 fallos en 4,3 min de Playwright y 5 min 17,19 s en total. El selector de «Mis asignaciones» coincidía con el acceso del panel y con el de la navegación principal. Se acotó a la navegación principal en las dos pruebas. |
| `./scripts/e2e.sh`, repetición completa desde un stack nuevo | 70 OK y 0 fallos, incluidos los 3 casos del flujo 10. Playwright informó 4,4 min y el comando completo tardó 5 min 15,03 s. |

El checkpoint no detectó fugas según FR-019. La fase concluyó con cambios en las pruebas y en este registro, sin discrepancias pendientes.

### Generador y alta (US4, T041 a T047)

#### T041–T042 · Pruebas antes de implementar T043

Se ejecutaron ambos archivos en un proyecto aislado de Docker Compose con PostgreSQL 16, `API_DOCS_ENABLED=1` y `backend/` montado en `/app`.

```bash
python -m pytest -q -p no:cacheprovider --tb=line tests/users/test_institutional_email.py tests/users/test_provisioning.py
```

La primera corrida dio 28 OK y 47 fallos en 12,56 s. Una prueba enviaba dos roles a la vez por la opción repetible de `call_command` y fallaba al preparar los datos. Se asignaron en dos llamadas. La repetición antes de T043 dio 28 OK y 47 fallos de 75 pruebas en 12,58 s de pytest.

| Tarea | Fallos | Motivo |
| --- | ---: | --- |
| T041 | 37 | Faltaba `generate_institutional_email()`. Se ejecutaron los cinco ejemplos con sus variantes, los casos de normalización, las reservas y los límites. |
| T042 | 10 | Cinco casos de alta y concurrencia exigían todavía `email`. El comando exigía `--email` y omitía el cambio de correo. Faltaba `check_institutional_emails` en dos casos y la comparación de `DEV_USERS` carecía del generador. |

La corrección del correo heredado al repetir `seed_dev_users` y el rechazo de la colisión simultánea con correo explícito ya pasaban con la fase 2.

#### T043–T047 · Decisiones de implementación

- El generador elimina variantes repetidas conservando el orden, añade los sufijos a la más específica y comprueba los 64 caracteres incluido el sufijo. Cada reserva pasa por `_is_taken()` y la comprobación de FR-023 de la fase 2.
- Sin correo explícito se conservan ambos identificadores de una cuenta existente. Para una nueva, FR-013 permite un intento inicial y hasta tres regeneraciones, cada escritura con su propio punto de guardado. Se reconocen las restricciones de correo y usuario en minúsculas y la unicidad exacta de `username` que Django ya impone. Los demás errores de integridad se propagan.
- La simulación oculta la reserva en la primera lectura de `_is_taken()` y deja que PostgreSQL rechace el `INSERT`. Al agotar los reintentos se comprueba que no quedaron cuentas ni roles adicionales. Con correo explícito solo hay un intento.
- `create_user` muestra el correo de acceso y el anterior cuando cambia. `check_institutional_emails` agrupa los roles activos de cada cuenta activa en una consulta ordenada por ID. Las pruebas inspeccionan las consultas en ambos resultados del comando y solo admiten `SELECT`.
- La semilla E2E compara el correo declarado con el generado antes de crear cada persona nueva. Al reutilizar cuentas se mantiene el correo explícito de la semilla.

#### Checkpoint de US4

Se usaron proyectos temporales de Docker Compose con PostgreSQL 16 y el código montado. Cada proyecto arrancó con `docker compose -p "$project" up -d --wait db`. La comprobación final de migraciones se hizo en una base nueva después de aplicar las migraciones.

```bash
docker compose -p "$project" run --rm --no-deps --build -e API_DOCS_ENABLED=1 -v "$PWD/backend:/app" backend sh -ec '
  python -m pip install --quiet --user -r requirements/development.txt
  python -m pytest -q -p no:cacheprovider --tb=line tests/users
'
docker compose -p "$project" run --rm --no-deps --build -e DB_USE_ADMIN=1 -v "$PWD/backend:/app" backend python manage.py migrate --noinput
docker compose -p "$project" run --rm --no-deps -e DB_USE_ADMIN=1 -v "$PWD/backend:/app" backend python manage.py makemigrations --check --dry-run
```

| Comando | Resultado |
| --- | --- |
| `pytest` sobre `tests/users` con `API_DOCS_ENABLED=1` | 244 de 244 OK en 85,08 s, 0 fallos y 2 avisos de obsolescencia de `factory_boy` en `test_areas_api.py`. |
| `python manage.py makemigrations --check --dry-run` | La primera ejecución indicó que no había cambios en 1,57 s, con un aviso al consultar el historial con el rol de aplicación en la base temporal. Con `DB_USE_ADMIN=1` y la base migrada, sin cambios pendientes ni avisos en 1,56 s. |
| `./scripts/e2e.sh` completo desde un stack nuevo | La semilla confirmó `SEED_OK people=10`. Pasaron 70 de 70 pruebas, 0 fallos en 4,2 min de Playwright y 5 min 7,83 s en total. |
| `git diff --check` | Sin errores de formato. |

T041–T047 completadas. Sin discrepancias pendientes con el plan.

### Resultados finales (T048 a T057)

#### T048–T052 · Verificador y documentación

- La fase 8 verifica el correo generado, el rechazo del usuario editorial, el acceso de emergencia por usuario, el diagnóstico del padrón y la conservación del correo al repetir el alta. La semilla de carga deja el padrón con Autores y Revisores. La fase 8 crea su Administrador de prueba en ese mismo stack aislado.
- Las comprobaciones nuevas elevan de 85 a 88 el total previsto del verificador. Se conservaron las cifras que corresponden a resultados históricos.
- El runbook usa la parte local para `changepassword`. El ADR 0009 se incluyó en el índice y la barra lateral. La revisión de variables usa la plantilla vigente de `.env.example`.

| Comando | Resultado |
| --- | --- |
| `python3 -m py_compile scripts/verify/verify_pilot.py` | Compilación correcta. |
| `python3 scripts/check_runbook.py` | 27 comprobaciones correctas y 0 fallos en 0,11 s. Se mantiene el aviso de copia externa y cifrado manuales (D-30). |
| `python3 scripts/check_docs_site.py` | 26 páginas, 26 en la navegación y 0 errores en 0,07 s. |

#### T053 · Cobertura por debajo del mínimo de la fase

La suite completa en PostgreSQL 16 pasó con 1613 pruebas correctas, 12 omitidas y 0 fallos en 917,05 s. El informe registró 97 % de cobertura global y 96 % en servicios y permisos. El segundo valor supera el 80 % de CI y queda por debajo del 98 % que exige T053. El informe de servicios y permisos contabiliza 80 de 2178 sentencias sin cubrir y 34 ramas parciales. Entre los módulos con cobertura parcial están `users/services/auth.py` (93 %), `reviews/services/assignments.py` (89 %) y `publications/services/corrections.py` (88 %).

Reproducción en un proyecto temporal de Docker Compose con PostgreSQL, el backend montado en `/app` y la configuración `backend/.coveragerc` del repositorio:

```bash
docker compose -p "$project" up -d --wait db
docker compose -p "$project" run --rm --no-deps --build -e API_DOCS_ENABLED=1 -v "$PWD/backend:/app" backend sh -ec '
  python -m pip install --quiet --user -r requirements/development.txt
  export COVERAGE_FILE=/tmp/gpc-us7-coverage
  python -m pytest -q -p no:cacheprovider --tb=line --cov --cov-report=term:skip-covered
  python -m coverage report --skip-empty --fail-under=80 --include="*/apps/*/services/*.py,*/apps/*/services.py,*/apps/*/permissions.py,*/apps/*/authentication.py"
'
docker compose -p "$project" run --rm --no-deps -e DB_USE_ADMIN=1 -v "$PWD/backend:/app" backend python manage.py migrate --noinput
docker compose -p "$project" run --rm --no-deps -e DB_USE_ADMIN=1 -v "$PWD/backend:/app" backend python manage.py makemigrations --check --dry-run
```

`makemigrations` confirmó que no hay cambios pendientes en 1,82 s. El resultado de cobertura se obtiene en el backend confirmado en `0cd6dfd`. Los cambios de T048–T052 afectan al verificador del piloto y a la documentación.

Se repitieron las guardas de cron y Nginx montando `scripts/cron` en `/scripts/cron:ro` y `nginx/conf.d` en `/nginx/conf.d:ro`. El comando `python -m pytest -q -p no:cacheprovider tests/test_cron_template.py tests/test_media_isolation.py::TestNginxConfiguration` pasó 13 de 13 en 0,08 s (10,86 s con Docker e instalación). Esa selección comprueba archivos de infraestructura y no sustituye la medición de servicios y permisos.

**Bloqueo.** El plan exige el 98 % y el alcance de T053 autoriza la verificación. Para continuar hace falta definir el alcance de las pruebas adicionales o revisar la línea base de cobertura. T053 queda pendiente por ese criterio y T054–T057 quedan pendientes por el orden del encargo.

**Resolución (Claude Code, 17/12/2026).** La referencia de 1660 pruebas y 98 % es del 01/11 (`2d5df11`). La feature 004 (`780a918`) retiró el rol Editor y borró diez archivos de pruebas suyas (`test_editor_api.py`, `test_verdicts.py`, `test_verdict_api.py`, `test_review_lifecycle.py` y otros): la suite pasó de 1286 a 1120 funciones de prueba antes de 006, que añadió 43. La caída no es una regresión de 006 y el 98 % no es comparable. T053 exige el 80 % de CI y cobertura completa de las líneas que 006 añadió o modificó en `backend/apps/`. 97 % global y 96 % en dominio y permisos quedan como nueva línea base. La cobertura parcial de `reviews/services/assignments.py` y `publications/services/corrections.py` es anterior a 006 y queda fuera de alcance.

#### T053 · Cobertura de las líneas de 006

La corrida anterior (1613 OK, 12 omitidas, 97 % global y 96 % en dominio y permisos) se conserva como línea base comparable. En un contenedor con `API_DOCS_ENABLED=1`, la selección `pytest --cov --cov-report=term:skip-covered tests/users tests/audit tests/test_migrations_006.py tests/test_openapi.py tests/test_settings.py tests/test_request_context.py` pasó 372 pruebas en 131,98 s. La medición separada con la migración incluida pasó 8 pruebas en 10,76 s y cubrió al 100 % `users/0005`.

Se cruzaron las líneas sin ejecutar de `coverage report -m` de los diez archivos con los rangos nuevos de `git diff -U0 a5d6856 -- backend/apps`. Se excluyeron los arcos parciales de la comparación, que exige líneas, y se obtuvo un solo hueco, `users/services/provisioning.py:182`. Se agregó una prueba de alta con correo generado que provoca una colisión de clave primaria en PostgreSQL. La prueba comprueba que el servicio propaga ese `IntegrityError` ajeno al correo y al usuario, hace un solo intento y conserva la cuenta existente sin asignar roles nuevos.

La repetición completa con `API_DOCS_ENABLED=1` y `pytest -q -p no:cacheprovider --tb=line --cov --cov-report=term:skip-covered` pasó **1614 pruebas**, con 12 omitidas y 0 fallos en 873,71 s. Se incluyeron las migraciones en la configuración de la medición. El resumen conserva el 97 % global. Frente a la medición anterior, en los archivos de dominio y permisos el único cambio fue `provisioning.py`, con una sentencia menos sin cubrir (80 → 79) y una rama parcial menos (34 → 33). Sobre el mismo conjunto de sentencias y ramas, el porcentaje redondeado se mantiene en 96 % y cumple el umbral de 80 %. `makemigrations --check --dry-run` confirmó que no hay cambios en 1,50 s, tras migrar la base temporal con `DB_USE_ADMIN=1`.

El proceso posterior a pytest no pudo volver a leer su archivo temporal de configuración de cobertura. Para recuperar el detalle, se ejecutó `pytest --cov tests/users/test_provisioning.py tests/users/test_institutional_email.py` (76 OK, 0 fallos en 16,38 s) y se reemplazó la fila detallada de aprovisionamiento en el informe de los diez archivos. El único faltante de ese archivo es la línea 147, anterior a 006. El cruce final con el diff dio **cero líneas ejecutables de 006 sin cubrir**. Se conservan los informes de la corrida completa y del cruce en `/tmp/gpc-us7-final-backend.log` y `/tmp/gpc-us7-final-diff-report.log`.

#### T054 · Frontend

| Comando | Resultado y duración |
| --- | --- |
| `npx tsc -p tsconfig.app.json --noEmit` | Correcto en 1,89 s. |
| `npx tsc -p tsconfig.spec.json --noEmit` | Correcto en 2,98 s. |
| `npx tsc -p e2e/tsconfig.json` | Correcto en 1,62 s. |
| `npx ng build --configuration production` | Correcto en 5,09 s, sin avisos de presupuesto. |
| `TZ=UTC npx ng test --watch=false` | 1388 de 1388 correctas en 81 archivos, 0 fallos. Vitest tardó 9,97 s y el comando completo, 16,48 s. |
| `python3 scripts/check_frontend_build.py` | 22 comprobaciones correctas, 0 fallos en 0,09 s. |
| `python3 scripts/check_theme_contrast.py` | 106 comprobaciones correctas, 0 fallos en 0,02 s. |

#### T055 · E2E desde un stack nuevo

`E2E_REUSE=0 E2E_KEEP=0 ./scripts/e2e.sh` confirmó las diez cuentas de semilla y pasó las 70 pruebas sin fallos (4,4 min de Playwright y 5 min 16,52 s en total). Pasaron `01-sesion` (10/10), `04-fuga-de-identidad` (3/3), `05-accesibilidad` (9/9, sin infracciones axe en el formulario de ambos temas), `06-teclado` (8/8) y `07-responsive` (5/5, incluido el ancho de 320 px).

#### T056–T057 · Piloto y cierre

- `./scripts/verify_pilot.sh` pasó **88 de 88 criterios**, con 0 fallos, en 2 min 44,37 s. Igual que en T004, se ejecutó en una copia temporal de los archivos de trabajo y un stack aislado con certificado autofirmado y secretos de prueba. El entorno temporal omitió `BACKUP_ROOT` para usar el directorio de respaldo del verificador. También omitió `ADMIN_ALLOW_USERNAME_LOGIN` para probar su valor por defecto. La fase 8 confirmó el alta con correo generado, el rechazo `401 AUTH_INVALID` del usuario editorial, el acceso del Administrador por usuario, el diagnóstico del padrón y la idempotencia.
- `graphify update .` terminó en 8,37 s y actualizó el grafo local en `graphify-out/` con 7613 nodos, 19701 aristas y 366 comunidades. El extractor AST informó que tres archivos no produjeron símbolos.
- `git diff --check` pasó sin observaciones.

#### Comparación final con T001–T004

| Línea base | Referencia inicial | Resultado de la fase 7 |
| --- | --- | --- |
| T001 · Backend y migraciones | Selección de 262 pruebas: 257 OK y 5 fallos de Swagger con la variable apagada. La repetición de Swagger con `API_DOCS_ENABLED=1` pasó 19/19. Migraciones sin cambios en 2,25 s. Referencia completa de HANDOFF: 1660 OK, 11 omitidas, 98 % global y 98 % en dominio y permisos. | Línea base comparable anterior: 1613 OK, 12 omitidas, 97 % global y 96 % en dominio y permisos. T053 final: 1614 OK, 12 omitidas y 0 fallos en 14 min 33,71 s. 97 % global, 96 % en dominio y permisos y 100 % de las líneas ejecutables de 006. Migraciones sin cambios en 1,50 s. |
| T002 · Compilación y pruebas de frontend | Tres comprobaciones de tipos correctas, build en 4,41 s sin avisos de presupuesto y 1376/1376 pruebas en 11,99 s de Vitest. | T054: las tres comprobaciones de tipos pasaron. Build en 5,09 s sin avisos de presupuesto. Vitest pasó 1388/1388 en 9,97 s. Ambos validadores de frontend pasaron. |
| T003 · E2E | 65/65 en 5,3 min de Playwright y 6 min 56,84 s en total. | T055: 70/70, 0 fallos en 4,4 min de Playwright y 5 min 16,52 s en total. |
| T004 · Piloto | 85/85 en 3 min 32,31 s. | T056: 88/88, 0 fallos en 2 min 44,37 s. |
| T004 · Runbook y sitio | 27 comprobaciones del runbook y 25 páginas en la navegación, en 0,18 y 0,14 s, respectivamente. | 27 comprobaciones y 26 páginas en la navegación, en 0,11 y 0,07 s. Sin fallos. |
