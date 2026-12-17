# Implementation Plan: Autenticación por correo institucional con acceso dual controlado del Administrador

**Branch** `006-institutional-email-auth` (referencia; se integra en `dev/jostin-setup`) | **Date** 2026-12-14 | **Spec** [spec.md](spec.md)

**Input** `specs/006-institutional-email-auth/spec.md`

## Summary

Hacer del correo institucional `@unl.edu.ec` el identificador de acceso de todas las cuentas y dejar al Administrador una vía de emergencia controlada:

- El **inicio de sesión** clasifica el identificador por su forma. Con `@`, busca la cuenta por correo y solo la acepta en el dominio `unl.edu.ec`. Sin `@`, la busca por `username` con el rol `ADMIN` activo en la misma consulta y solo la acepta si `ADMIN_ALLOW_USERNAME_LOGIN` es verdadera. El ID institucional deja de ser identificador de acceso. Toda rama rechazada responde el mismo `401`, con una sola consulta, una sola verificación de contraseña y el costo de una derivación al factor vigente.
- Los **límites de intentos** conservan el vigente para correos y agregan dos más estrictos para identificadores sin `@`: por identificador y por IP de confianza (`X-Real-IP` de Nginx).
- La **auditoría** guarda `login_method` en cada evento `LOGIN`, y el Administrador lo ve rotulado en el detalle.
- El **alta de cuentas** genera el correo con `generate_institutional_email()` cuando no se indica, valida el explícito y sincroniza `username` con la parte local. Una migración normaliza los datos heredados y agrega la unicidad sin distinguir mayúsculas de `username`. La de `email` ya existe.
- El **frontend** solo cambia el formulario de inicio de sesión y el rótulo del método en la auditoría.
- **Semillas, scripts, E2E y documentación** pasan a correos `@unl.edu.ec`, y las pruebas del doble ciego buscan correos y partes locales ajenos.

Todo se verifica con pytest, Vitest, Playwright, `verify_pilot.sh` y los validadores de documentación.

## Technical Context

| Aspecto | Contexto del repositorio |
| --- | --- |
| Lenguaje y versiones | Python 3.12 con Django 5.2.20, DRF 3.18.3, SimpleJWT 5.5.1 y drf-spectacular 0.30.0. TypeScript 6.0 y Angular 22.2 standalone con señales. |
| Dependencias | Sin dependencias nuevas. La normalización usa `unicodedata` de la biblioteca estándar. |
| Almacenamiento | PostgreSQL 16. Una migración de `users` (`0005`): datos, una restricción única y un índice. |
| Pruebas | pytest en el contenedor (línea base del 01/11: 1660 OK y 11 omitidas, cobertura del 98 %). Vitest 5 con jsdom (81 archivos y 1376 pruebas al cerrar 005). Playwright 1.64.1 en el stack aislado de `scripts/e2e.sh` (65 pruebas al cerrar 005). `scripts/verify_pilot.sh` (85 criterios). |
| Plataforma | Docker Compose. Nginx fija `X-Real-IP $remote_addr` y agrega `X-Forwarded-For`. El backend no publica puertos en producción. |
| Tipo de proyecto | Aplicación web. Cambia sobre todo `backend/apps/users/`; en `frontend/` solo el inicio de sesión y una etiqueta de la auditoría, más los E2E, `scripts/` y la documentación. |
| Rendimiento | Hasher por defecto (PBKDF2). Una consulta indexada por intento para buscar la cuenta y hasta dos para los límites. |
| Restricciones | Respuesta genérica sin enumeración. Doble ciego. Contrato JSON universal. Sin Django Admin en producción (D-31). Sin cambios en tokens, cookie, rotación, ventana de inactividad ni rutas. |
| Escala | 2 métodos de acceso, 3 límites, 4 variantes más el sufijo en el generador, 1 migración, 2 comandos de gestión tocados y 1 nuevo, 4 semillas o scripts y 13 archivos de documentación. |

Referencias: [servicio de autenticación](../../backend/apps/users/services/auth.py) · [aprovisionamiento](../../backend/apps/users/services/provisioning.py) · [modelos](../../backend/apps/users/models.py) · [lista blanca de auditoría](../../backend/apps/audit/serializers.py) · [inicio de sesión](../../frontend/src/app/features/auth/login/) · [Nginx](../../nginx/conf.d/default.conf).

## Constitution Check

*Control previo a la fase 0 y reevaluación tras el diseño de la fase 1. Resultado: sin violaciones.*

| Principio | Resultado |
| --- | --- |
| Arquitectura y Docker | Cumple. Cambios en `backend/`, `frontend/` y `scripts/`. La variable nueva entra por `.env` como las vigentes. |
| Stack restrictivo | Cumple. Django, DRF, PostgreSQL y Angular, sin librerías nuevas. |
| Idioma | Cumple. Identificadores en inglés (`generate_institutional_email`, `login_method`, `ADMIN_ALLOW_USERNAME_LOGIN`, `check_institutional_emails`). Mensajes, comentarios, documentación y commits en español. |
| SOLID, KISS, DRY y YAGNI | Cumple. La clasificación del identificador vive en un solo lugar del servicio. El dominio y su validación son una constante y una función compartidas por el alta y el acceso. El generador es una función de dominio sin efectos. Fuera de alcance: varios dominios, límites configurables y SSO. |
| Documentación | Cumple en diseño. README, QUICKSTART, runbook, sitio de documentación con un ADR nuevo y `.spec-kit/specify.md`. |
| Semántica visual | Cumple. El formulario conserva los tokens de `005` y sus botones. El error de dominio usa el tono de error vigente. |
| Doble ciego | Cumple y se refuerza. `username` pasa a ser dato de identidad: las pruebas de no fuga lo buscan junto al correo y a cualquier dirección `@unl.edu.ec` ajena. |
| Solo PDF, versionado e integridad | No aplica. Las cuentas nunca se borran: la migración solo normaliza y sincroniza. |

[Constitución](../../.spec-kit/constitution.md).

## Project Structure

### Documentation (this feature)

```text
specs/006-institutional-email-auth/
├── spec.md
├── plan.md
└── tasks.md
```

No se generan `research.md`, `data-model.md`, `contracts/` ni `quickstart.md`. El cambio de datos es una sola migración y el contrato del endpoint conserva su forma: ambos quedan descritos en la fase 1 de este plan, las decisiones en la fase 0 y los escenarios de verificación en `tasks.md`.

### Source Code (repository root)

```text
backend/
├── config/
│   ├── settings/base.py                         # ADMIN_ALLOW_USERNAME_LOGIN
│   └── request_context.py                       # trusted_client_ip()
├── apps/users/
│   ├── models.py                                # uq_user_username_lower, idx_login_ip_time
│   ├── migrations/0005_institutional_email_login.py   # nueva
│   ├── serializers.py                           # help_text de identifier
│   ├── views.py                                 # descripción OpenAPI y IP de confianza
│   ├── services/auth.py                         # clasificación, límites y login_method
│   ├── services/provisioning.py                 # dominio, normalización y generador
│   └── management/commands/
│       ├── create_user.py                       # --email opcional
│       ├── seed_dev_users.py                    # correos generados
│       └── check_institutional_emails.py        # nuevo
├── apps/audit/serializers.py                    # login_method en la lista blanca
└── tests/
    ├── test_migrations_006.py                   # nueva
    ├── test_settings.py
    ├── users/{test_auth,test_rate_limit,test_provisioning,test_session_flow,
    │          test_dashboard,test_role_retirement,test_institutional_email}.py
    ├── audit/test_auth_flow_chain.py
    ├── reviews/test_double_blind.py
    └── security/test_access_matrix.py
frontend/
├── src/app/
│   ├── features/auth/login/login.component.{html,ts,scss,spec.ts}
│   ├── core/models/audit.model.ts               # etiqueta y valores de login_method
│   ├── features/admin/audit-log-detail/*        # valor rotulado
│   └── features/reviewer/no-authorship.spec.ts  # username y email prohibidos
└── e2e/
    ├── support/{env,api,ui}.ts                  # cuentas por correo y rótulo nuevo
    ├── 01-sesion.e2e.ts · 04-fuga-de-identidad.e2e.ts · 06-teclado.e2e.ts
scripts/
├── e2e/seed_e2e.py · load/{seed_users,load_test}.py · verify/verify_pilot.py
.env.example · README.md · QUICKSTART.md · docs/RUNBOOK.md · .spec-kit/specify.md
docs-site/
├── usuarios/{primeros-pasos,administrador}.qmd
├── ingenieria/{seguridad,despliegue,pruebas}.qmd
├── ingenieria/adr/{index,0009-acceso-por-correo-institucional}.qmd · _quarto.yml
└── api/openapi.yaml                             # regenerado
```

**Structure Decision**. Se conserva la organización vigente. El dominio institucional, su validación y el generador viven en `services/provisioning.py`, donde la petición sitúa el generador, porque son reglas del alta. `services/auth.py` importa de ahí `is_institutional_email()` para no repetir el patrón. La IP de confianza es un ayudante de `config/request_context.py`, junto a `client_ip()`, que conserva su papel informativo en la auditoría. La verificación de cuentas es un comando de gestión, como el resto de la operación sin Django Admin (D-31).

## Fase 0 — Hallazgos y decisiones

Cada hallazgo se verificó en el repositorio en `HEAD` (`a5d6856`).

- **R-01. Acceso vigente.** `authenticate_by_identifier()` busca con `institutional_id__iexact | username__iexact | email__iexact` y cualquier rol entra por cualquiera de los tres. Una cuenta inexistente cuesta un `set_password()` fantasma. **Decisión**: dos ramas por la forma del identificador, sin ID institucional (FR-001), y la misma respuesta genérica.
- **R-02. Unicidad del correo.** `uq_user_email_lower` (`UniqueConstraint(Lower("email"))`) existe desde `0001_initial`: el requisito de unicidad sin distinguir mayúsculas ya se cumple y no se duplica. No recorta espacios, y el alta vigente guarda el correo sin recortarlo: dos cuentas pueden tener `ana.lopez@unl.edu.ec` y `Ana.Lopez@UNL.edu.ec ` y chocar al normalizarlas (comprobado en PostgreSQL 16 durante T014, ver «Resultados de verificación» de `tasks.md`). `username` solo tiene el `unique` de `AbstractUser`, que distingue mayúsculas. **Decisión**: la migración `0005` agrega `uq_user_username_lower`, normaliza los correos y sincroniza `username`. Antes de escribir detecta los correos que coinciden tras recortarlos y pasarlos a minúsculas y, si los hay, se detiene sin cambiar nada y lista sus `institutional_id`, igual que con los `username` duplicados. Elegir automáticamente qué cuenta conserva el correo sería una decisión de negocio oculta en una migración. No se agrega una restricción de dominio en la base, porque bloquearía la migración con cuentas heredadas: el dominio se exige en el servicio y `check_institutional_emails` lista las excepciones.
- **R-03. Alta vigente.** `provision_user()` exige `email`, fija `username = institutional_id`, no cambia el correo de una cuenta existente y rechaza un correo ajeno con `email__iexact`. **Decisión**: `email` opcional, generado o explícito validado; `username` como parte local; el correo explícito actualiza el de una cuenta existente (FR-013). Esto también permite corregir cuentas heredadas sin `shell -c`.
- **R-04. Correos de las semillas.** `seed_dev_users` usa `@dev.unl.edu.ec`, `seed_e2e.py` `@e2e.unl.edu.ec`, `load/seed_users.py` `@carga.invalid` y `verify_pilot.py` `@example.invalid`. Todos dejarían de poder entrar. `tests/factories.py` ya usa `username@unl.edu.ec` con `username` igual a la parte local. **Decisión**: todos pasan a `@unl.edu.ec`. Las semillas de personas (desarrollo y E2E) declaran el correo que produce el generador y lo pasan explícito, así corrigen cuentas heredadas y la tabla de cuentas de la documentación no depende del estado de la base.
- **R-05. Pruebas que inician sesión sin correo.** Por ID institucional o `username`: `tests/users/test_auth.py` (`login_client("INST-1001")` y `test_identifier_accepts_institutional_id_username_and_email`), `test_dashboard.py`, `test_session_flow.py`, `test_role_retirement.py`, `test_rate_limit.py` (`"inst-1001"`), `test_provisioning.py` (`"ana"`) y `tests/audit/test_auth_flow_chain.py`. **Decisión**: un ayudante común inicia sesión con `user.email`; la prueba que hoy acepta los tres identificadores se reescribe con la tabla de decisión.
- **R-06. Auditoría.** `_audit_login()` y `login()` guardan `{"identifier": …}` en `details`. `DETAILS_ALLOWLIST` lo deja fuera de la vista del Administrador, junto a IP y agente. **Decisión**: agregar `login_method`, un código sin datos personales, a `details` y a la lista blanca. El identificador sigue guardado y oculto.
- **R-07. Costo constante.** El hasher por defecto es PBKDF2, y `check_password()` sobre una cuenta real puede re-cifrar y guardar si el hasher cambió. **Decisión**: una sola consulta por intento en todas las ramas, incluida la de correo de otro dominio y la de la variable apagada, y verificación real solo cuando la rama admite la cuenta. En las demás, el hash fantasma. Así ninguna rama rechazada toca la cuenta ni cuesta distinto. Se prueba contando llamadas al hasher y consultas, no con relojes. **Corrección (17/12/2026, T019)**: con un hash heredado de menos iteraciones, `check_password()` ejecuta dos llamadas al hasher. Si la contraseña falla, `harden_runtime()` completa solo las iteraciones que faltan hasta el factor vigente. Si acierta, re-cifra y guarda. «Una derivación» se reemplaza por «una verificación por intento y, en todo rechazo, la suma de iteraciones igual al factor vigente». Así se mide el costo real y se aprovecha la igualación que Django ya hace. El re-cifrado tras un acierto se acepta, porque solo ocurre con la contraseña correcta. **Corrección (17/12/2026, T019)**: comprobar `is_active` después de `check_password()` re-cifraba y guardaba el hash heredado de una cuenta inactiva cuando la contraseña era correcta (1,5 millones de iteraciones y un `save()`). Una contraseña no usable responde sin derivar. **Decisión**: decidir la admisión (activa, con contraseña usable y aceptada por la rama) antes de verificar y dar el hash fantasma a toda cuenta no admitida. Se supone el `PASSWORD_HASHERS` por defecto, que el repositorio no cambia en producción: un algoritmo de hash distinto del preferido no se iguala y queda fuera de alcance.
- **R-08. IP del cliente.** `client_ip()` toma la primera entrada de `X-Forwarded-For`, que el cliente controla, y lo documenta como dato informativo. Nginx sobrescribe `X-Real-IP` con `$remote_addr` y el backend no es accesible sin Nginx (`verify_pilot`, fase de puertos). **Decisión**: `trusted_client_ip()` usa `X-Real-IP` o, sin él, `REMOTE_ADDR`. `LoginAttempt.ip_address` pasa a guardar esa IP, la que necesita el límite. La auditoría sigue con `client_ip()`.
- **R-09. Consulta del límite por IP.** `LoginAttempt` solo tiene el índice `(identifier, -attempted_at)`. **Decisión**: índice `idx_login_ip_time` sobre `(ip_address, -attempted_at)` en la misma migración.
- **R-10. Doble ciego.** `SessionUserSerializer`, el único que expone `username` y `email`, solo responde sobre la propia cuenta. `test_double_blind.py::test_no_identifying_value_in_any_response` ya busca `owner.email` e `institutional_id`, pero no `owner.username`. En E2E, `AUTHOR_TOKENS` y `REVIEWER_TOKENS` incluyen nombres e ID, no correos ni partes locales. `no-authorship.spec.ts` no prohíbe `email` ni `username` en el módulo del Revisor. **Decisión**: ampliar las tres pruebas, con una expresión que encuentre cualquier dirección `@unl. Del lado del Revisor solo se admite la dirección de la sesión. Del lado del Autor se admiten la de la sesión y las de los autores que él registró en su manuscrito: son datos que él mismo escribió, que el formulario de edición necesita y que nunca cruzan al Revisor (corrección del 17/12/2026, T035).edu.ec` y solo admita la de la sesión.
- **R-11. Selectores y llamadas del E2E.** `support/ui.ts:8`, `01-sesion.e2e.ts:52,57` y `06-teclado.e2e.ts:34` buscan la etiqueta «Identificador institucional». `support/api.ts:36` envía `ACCOUNTS[who].id`. **Decisión**: `ACCOUNTS` agrega `email` y todas las entradas usan el correo y la etiqueta nueva. Además, `support/world.ts:58` fija `e2e-autor@e2e.unl.edu.ec` como autor del borrador y `01-sesion.e2e.ts:52` y `06-teclado.e2e.ts:43` escriben `ACCOUNTS.author.id`: pasan a `ACCOUNTS.author.email` en T016.
- **R-12. Scripts y validadores.** `load_test.py` inicia sesión con `load-author-NN` y `load-{who}`, que también usa `verify_pilot.py` (líneas 107, 203, 375 y 409). La fase 8 de `verify_pilot.py` crea `alta-prueba` con `@example.invalid` y entra por ID. `check_runbook.py` exige que toda variable citada en el runbook exista en `.env.example`. `changepassword` usa `USERNAME_FIELD`, que ahora es la parte local. **Decisión**: un ayudante de correo en `load_test.py`, criterios nuevos en la fase 8, la variable en `.env.example` y el runbook con `changepassword <usuario>`.
- **R-13. Conflictos de interés por correo.** La elegibilidad excluye al registrante y a los autores por cuenta y por correo (`test_eligibility.py`). Un correo generado que no sea el buzón real no coincidiría con el que escriben los autores en el manuscrito. **Decisión**: documentar en el runbook que el alta de personas reales usa `--email` cuando se conoce el buzón. El generador queda como valor por defecto.
- **R-14. Normalización sin dependencias.** `unicodedata.normalize("NFKD")` y descartar las marcas combinantes cubren tildes, diéresis y `ñ`. **Decisión**: biblioteca estándar, sin `unidecode`. Lo que no quede en `a`–`z` se descarta y un campo vacío falla (FR-012).
- **R-15. Identificadores sin `@` entre cuentas.** `institutional_id` es `unique` distinguiendo mayúsculas y `username` igual, y ninguna restricción impide que el valor de uno sea el del otro en cuentas distintas. Mientras el login vigente busque con `OR` y tome la primera fila, un mismo valor apuntaría a dos cuentas. Durante T011 y T014 aparecieron tres variantes del caso (reasignar un `username`, crear un ID igual a un `username` ajeno e IDs que solo difieren en mayúsculas). **Decisión**: una sola invariante (FR-023), comprobada en el servicio y en la migración. No se expresa como restricción de la base porque abarca dos columnas. El alta es un comando de soporte sin concurrencia real, y la ventana de carrera se acepta y queda documentada.

## Fase 1 — Diseño

### Flujo del inicio de sesión

`login(identifier, password, *, ip_address, limiter_ip, user_agent, request_id)` en `services/auth.py`:

1. **Normalizar y clasificar.** `normalize_identifier()` recorta y pasa a minúsculas, como hoy. `login_method_of(identifier)` devuelve `LOGIN_METHOD_EMAIL = "institutional_email"` si contiene `@` y `LOGIN_METHOD_USERNAME = "username_breakglass"` si no. `details = {"identifier": identifier, "login_method": method}`.
2. **Límite.** `lockout_remaining_seconds(identifier, method=method, ip_address=limiter_ip)` evalúa las reglas de la forma (tabla siguiente) y devuelve el mayor tiempo restante. Si hay bloqueo: auditoría `DENIED` con `retry_after` y `429`, como hoy.
3. **Cuenta candidata, con una sola consulta.**
   - Correo: `User.objects.filter(email__iexact=identifier).first()`. Se admite solo si `is_institutional_email(identifier)`.
   - `username`: `User.objects.filter(username__iexact=identifier, role_assignments__is_active=True, role_assignments__role__code=Role.Code.ADMIN, role_assignments__role__is_active=True).distinct().first()`. Se admite solo si `settings.ADMIN_ALLOW_USERNAME_LOGIN`.
4. **Contraseña, con una sola verificación.** La admisión se decide **antes** de verificar la contraseña: la cuenta existe, `is_active` es verdadero, `has_usable_password()` es verdadero y la rama la acepta. Si no se admite (inexistente, inactiva, sin contraseña usable, de otro dominio, sin rol `ADMIN` o con la variable apagada): `_burn_password_hash(password)` (el `make_password()` fantasma de hoy, al factor vigente) y `None`. Si la admite: `user.check_password()`. `is_active` ya no se comprueba después, porque la admisión lo excluye antes. Así ninguna cuenta rechazada se re-cifra ni se guarda, y una contraseña no usable no responde sin derivar. Con un hash heredado de menos iteraciones, un fallo dispara `harden_runtime()`, que completa las iteraciones hasta el factor vigente: el costo total del rechazo es igual al del hash fantasma. Un acierto con hash heredado lo re-cifra y lo guarda: es el mecanismo de actualización de Django y solo ocurre con la contraseña correcta (R-07).
5. **Registro.** `LoginAttempt(identifier, ip_address=limiter_ip, successful)` y auditoría `SUCCESS` o `FAILURE` con `details` en la misma transacción. Si la auditoría falla, `503` como hoy.

`LoginView` pasa `ip_address=client_ip(request)` para la auditoría y `limiter_ip=trusted_client_ip(request)` para el límite.

### Límites de intentos

| Regla | Aplica a | Cuenta | Máximo | Ventana | Constante |
| --- | --- | --- | --- | --- | --- |
| Vigente | Identificadores con `@` | Fallos del mismo identificador | 5 | 15 min | `LOCKOUT_MAX_FAILURES`, `LOCKOUT_WINDOW` |
| Nueva | Identificadores sin `@` | Fallos del mismo identificador | 3 | 30 min | `USERNAME_LOCKOUT_MAX_FAILURES`, `USERNAME_LOCKOUT_WINDOW` |
| Nueva | Identificadores sin `@` | Fallos sin `@` desde la misma IP de confianza | 10 | 30 min | `USERNAME_IP_MAX_FAILURES`, `USERNAME_IP_WINDOW` |

Cada regla reutiliza el cálculo vigente: toma los últimos `máximo` fallos de su consulta dentro de la ventana y, si están completos, el tiempo restante es la antigüedad del más viejo hasta salir de la ventana. Los intentos bloqueados no se registran como fallos. Sin IP de confianza, la regla por IP no aplica. Ninguna regla consulta cuentas.

### Generador y alta

`services/provisioning.py`:

| Elemento | Definición |
| --- | --- |
| `INSTITUTIONAL_EMAIL_DOMAIN` | `"unl.edu.ec"` |
| `INSTITUTIONAL_EMAIL_PATTERN` | `^[a-z0-9]+(?:[._-][a-z0-9]+)*@unl\.edu\.ec$`, con parte local de hasta `MAX_LOCAL_PART = 64` |
| `is_institutional_email(value)` | Verdadero si el valor ya normalizado cumple el patrón y el largo |
| `normalize_institutional_email(value)` | Recorta, pasa a minúsculas y valida; lanza `ProvisioningError` si no cumple |
| `NAME_PARTICLES` | `de`, `del`, `la`, `las`, `los`, `da`, `das`, `do`, `dos`, `di`, `du`, `van`, `von`, `der`, `den` |
| `NAME_CONJUNCTIONS` | `y`, `e` |
| `_name_components(text)` | Palabras normalizadas (FR-008), conjunciones descartadas y partículas unidas a la siguiente; cada componente es `(value, initial)` |
| `_email_candidates(first, last)` | Las variantes de FR-010 que permiten los componentes, sin repetir y en orden |
| `_identifier_owner_conflict(value, *, exclude_pk=None)` | Otra cuenta con `username__iexact=value` o `institutional_id__iexact=value`: la comprobación de la invariante FR-023 |
| `_is_taken(local_part, *, exclude_pk=None)` | Otra cuenta con `email__iexact=f"{local_part}@unl.edu.ec"`, o `_identifier_owner_conflict(local_part, exclude_pk=...)` |
| `generate_institutional_email(first_names, last_names)` | Primera variante libre; si no hay, la última más el sufijo `2, 3, …`; `ProvisioningError` según FR-012 |

`provision_user(..., email: str | None = None, ...)`:

1. Valida roles y carreras como hoy. Si la cuenta `institutional_id` no existe, comprueba `_identifier_owner_conflict(institutional_id)` y, si hay conflicto, falla antes de escribir (FR-023).
2. Si `email` llega, lo normaliza y valida. Si `_is_taken(local_part, exclude_pk=<cuenta actual>)` es verdadero (otra cuenta con ese correo, o con `username` o `institutional_id` igual a su parte local), falla.
3. Dentro de la transacción: si la cuenta no existe, usa el correo explícito o el generado. Si existe y llegó un correo distinto, lo actualiza. En ambos casos, `username = local_part`.
4. Un `IntegrityError` de `uq_user_email_lower` o de `uq_user_username_lower` en una cuenta nueva con correo generado repite el paso 3 hasta tres veces, cada una en un punto de guardado propio. Con correo explícito informa el error.
5. `Provisioned` agrega `email_changed_from: str | None`.

`create_user`: `--email` con `default=None` y ayuda «Correo @unl.edu.ec; si se omite, se genera desde nombres y apellidos». La salida: «Cuenta creada: <id> · inicia sesión con <correo>» y, si cambió, «Correo actualizado: <antes> → <después>».

`check_institutional_emails`: recorre las cuentas activas con algún `UserRole` activo, ordenadas por `institutional_id`, e imprime ID, roles y motivo («correo fuera de @unl.edu.ec» o «usuario distinto de la parte local»). Sale con 0 si no hay ninguna y con 1 si hay alguna. No escribe nada.

### Migración `users/0005_institutional_email_login`

1. `RunPython(forward, migrations.RunPython.noop)`, con los modelos históricos:
   - **Comprobación previa, sin escribir nada**: construye el mapa de cada valor en minúsculas de `username` y de `institutional_id` al conjunto de cuentas que lo usan, y agrupa por `Lower(Trim(email))`. Si un valor del mapa pertenece a más de una cuenta (invariante FR-023) o un grupo de correo tiene más de una cuenta, lanza un error que lista, por valor, los `institutional_id` implicados y pide corregirlos antes de repetir la migración.
   - Recorta y pasa a minúsculas todos los correos. Tras la comprobación previa ya no puede chocar con `uq_user_email_lower`.
   - En orden de `date_joined` e `id`, para cada cuenta con correo `@unl.edu.ec` y `username` distinto de su parte local: asigna la parte local si ninguna otra cuenta la usa, sin distinguir mayúsculas, como `username` ni como `institutional_id`. Si está ocupada, la deja como está para que la liste `check_institutional_emails`. Comparar también con los `institutional_id` evita que, mientras el login vigente busque por ID, `username` o correo con `OR`, un `username` reasignado haga que el ID de otra cuenta apunte a una cuenta distinta (comprobado en PostgreSQL 16 durante T014).
2. `AddConstraint(UniqueConstraint(Lower("username"), name="uq_user_username_lower"))`.
3. `AddIndex(Index(fields=("ip_address", "-attempted_at"), name="idx_login_ip_time"))`.

Hacia atrás, quita el índice y la restricción y no restaura datos: los correos en minúsculas y los `username` sincronizados son válidos en el esquema anterior. `models.py` declara la restricción y el índice nuevos para que `makemigrations --check` quede limpio.

### Contrato de la API

`POST /api/v1/auth/login/` conserva la ruta, el cuerpo `{identifier, password}`, la respuesta `200` y los errores `400`, `401`, `429` y `503`. Cambian el `help_text` de `identifier` («Correo institucional @unl.edu.ec. El Administrador también puede usar su usuario si el despliegue lo permite.») y la descripción de la operación, que menciona los límites por forma del identificador. `docs-site/api/openapi.yaml` se regenera con `scripts/build_docs_api.sh`.

### Mapa de cambios del backend

| Archivo | Cambio |
| --- | --- |
| `config/settings/base.py` | `ADMIN_ALLOW_USERNAME_LOGIN = env_bool("ADMIN_ALLOW_USERNAME_LOGIN", True)`, con un comentario sobre el endurecimiento. `production.py` no la fija. |
| `config/request_context.py` | `trusted_client_ip(request)` según R-08. |
| `apps/users/models.py` | `uq_user_username_lower` en `User.Meta` e `idx_login_ip_time` en `LoginAttempt.Meta`. Docstrings actualizados. |
| `apps/users/migrations/0005_institutional_email_login.py` | Migración de la fase 1. |
| `apps/users/services/auth.py` | Constantes de método y de límites, `login_method_of()`, `authenticate_by_identifier()` por ramas, `lockout_remaining_seconds()` por reglas, `login(..., limiter_ip)` y `details` con `login_method`. Docstring del módulo actualizado. |
| `apps/users/services/provisioning.py` | Dominio, patrón, normalización, componentes, generador y `provision_user()` con `email` opcional. |
| `apps/users/serializers.py` · `views.py` | `help_text`, descripción OpenAPI e IP de confianza. |
| `apps/users/management/commands/create_user.py` | `--email` opcional y salida nueva. |
| `apps/users/management/commands/seed_dev_users.py` | `DEV_USERS` declara el correo que produce el generador para cada persona y lo pasa explícito, de modo que corrige las cuentas heredadas con `@dev.unl.edu.ec`. `test_provisioning.py` comprueba sobre una base vacía que coincide con `generate_institutional_email()`. La tabla muestra «Correo (inicia sesión)». |
| `apps/users/management/commands/check_institutional_emails.py` | Comando nuevo. |
| `apps/audit/serializers.py` | `login_method` en `DETAILS_ALLOWLIST`. |

### Mapa de cambios del frontend

| Archivo | Cambio |
| --- | --- |
| `features/auth/login/login.component.html` | Rótulo «Correo institucional», atributos de FR-017, ayuda `identifier-hint` y `aria-describedby` con la ayuda y el error. |
| `features/auth/login/login.component.ts` | Validador `institutionalDomain` que solo falla si el valor tiene `@` y no termina en `@unl.edu.ec`, sin distinguir mayúsculas. Mensajes por error. |
| `features/auth/login/login.component.scss` | Estilo de la ayuda con `--gpc-text-muted`. Sin colores literales. |
| `core/models/audit.model.ts` | `login_method: 'Método de acceso'` en `DETAIL_LABELS` y `DETAIL_VALUE_LABELS.login_method` con los dos valores. `detailValue(value, key?)` consulta ese mapa. |
| `features/admin/audit-log-detail/audit-log-detail.component.ts` | Pasa la clave a `detailValue()`. |
| `features/reviewer/no-authorship.spec.ts` | `email` y `username` en `FORBIDDEN`. |
| `e2e/support/env.ts` · `api.ts` · `ui.ts` | `ACCOUNTS[who].email`, entrada por correo, etiqueta nueva, `AUTHOR_TOKENS` y `REVIEWER_TOKENS` con correos y partes locales, y `foreignInstitutionalEmails(text, own)`. |
| `e2e/01-sesion.e2e.ts` | Rótulo, `inputmode`, error de dominio en el cliente, `username` del Autor rechazado con el mensaje genérico y entrada del Administrador por `username`. |
| `e2e/04-fuga-de-identidad.e2e.ts` | Además de los nombres, cero direcciones `@unl.edu.ec` ajenas en API, texto visible y árbol accesible. |
| `e2e/06-teclado.e2e.ts` | Etiqueta nueva. |

### Mapa de cambios de scripts y documentación

| Archivo | Cambio |
| --- | --- |
| `scripts/e2e/seed_e2e.py` | `PEOPLE` declara el correo esperado. Antes de crear una cuenta nueva, la semilla lo compara con `generate_institutional_email()` y falla si no coincide. `username` es la parte local. |
| `scripts/load/seed_users.py` · `load_test.py` | Correo `<identificador>@unl.edu.ec` y ayudante `email_of()` para todas las entradas. |
| `scripts/verify/verify_pilot.py` | Entrada por correo. La fase 8 da de alta sin `--email`, entra con el correo generado, comprueba el rechazo del `username` de un Autor y la entrada del Administrador por `username`, y ejecuta `check_institutional_emails`. |
| `.env.example` | `ADMIN_ALLOW_USERNAME_LOGIN=1` con su comentario. |
| `README.md` · `QUICKSTART.md` | Alta con correo generado, cuentas de desarrollo por correo, variable nueva y verificación. |
| `docs/RUNBOOK.md` | §4.5 primera cuenta, §11.2 alta y gestión por correo y usuario, §11.4 nueva «Acceso de emergencia del Administrador» (comprobar y endurecer), §12.11 y §13. |
| `docs-site/usuarios/primeros-pasos.qmd` · `administrador.qmd` | Acceso por correo, acceso de emergencia y bloqueo más estricto sin `@`. |
| `docs-site/ingenieria/seguridad.qmd` · `despliegue.qmd` · `pruebas.qmd` | Tabla de decisión, límites, IP de confianza, variable y pruebas nuevas. |
| `docs-site/ingenieria/adr/0009-acceso-por-correo-institucional.qmd` · `adr/index.qmd` · `_quarto.yml` | ADR nuevo y su registro en el índice y en la barra lateral. |
| `.spec-kit/specify.md` | CA-HU-01-01 y CA-HU-01-04 actualizados; CA-HU-01-09 (rol editorial con `username`) y CA-HU-01-10 (acceso de emergencia del Administrador) nuevos; CA-HU-20-08 con `login_method`. |

## Orden de implementación

1. Registrar las líneas base y los inventarios de entradas sin correo y de exposición de `username` y `email`.
2. Fundamentos: dominio y validación, correo explícito en el alta, variable, migración y entradas por correo en pruebas, semillas y scripts. Con esto todo entra por correo antes de cerrar las demás vías.
3. US1: acceso por correo para los roles editoriales y formulario.
4. US2: acceso de emergencia del Administrador, límites y auditoría.
5. US3: pruebas del doble ciego ampliadas.
6. US4: generador, `--email` opcional, `check_institutional_emails` y semillas generadas.
7. Verificación del piloto, documentación y verificación final.

## Estrategia de verificación

| Criterio | Evidencia |
| --- | --- |
| SC-001 | `tests/users/test_auth.py` parametrizado con la tabla de decisión: estado, código, sobre y cabeceras. E2E `01-sesion.e2e.ts`. |
| SC-002 | `test_auth.py`: `PBKDF2PasswordHasher.encode` envuelto para sumar el argumento `iterations` de cada llamada, conteo de verificaciones (`User.check_password` o `_burn_password_hash`) y `CaptureQueriesContext` en cada rama, con hash vigente y con hash heredado de menos iteraciones. |
| SC-003 | `tests/users/test_rate_limit.py` con el reloj congelado: tres reglas, `Retry-After`, caducidad, independencia de correos y `username`, y `X-Forwarded-For` falsificado que no evade ni provoca el bloqueo. |
| SC-004 | `test_rate_limit.py` y `tests/audit/test_auth_flow_chain.py` (`login_method` en los tres resultados, sin contraseña). `audit.model.spec.ts` y `audit-log-detail.component.spec.ts`. |
| SC-005 | `tests/users/test_institutional_email.py` con la tabla de ejemplos, los casos límite, las cinco etapas de colisión y una alta simultánea simulada. `test_provisioning.py` con el comando. |
| SC-006 | `tests/test_migrations_006.py` sobre datos heredados, al estilo de `test_migrations_004.py`, y `makemigrations --check --dry-run`. |
| SC-007 | `tests/reviews/test_double_blind.py`, `tests/security/test_access_matrix.py`, `tests/notifications/test_phase5_notifications.py`, `no-authorship.spec.ts` y `04-fuga-de-identidad.e2e.ts`. |
| SC-008 | Suite completa del backend con cobertura, `ng test`, `tsc`, build de producción, `./scripts/e2e.sh`, `./scripts/verify_pilot.sh`, `check_runbook.py`, `check_docs_site.py` y `check_frontend_build.py`. |

### Riesgos y mitigaciones

| Riesgo | Mitigación |
| --- | --- |
| Cuentas reales que dejan de entrar porque su correo no es `@unl.edu.ec` | `check_institutional_emails` antes del despliegue (runbook §11.4) y corrección con `create_user <id> --email`. El Administrador conserva el acceso por `username` mientras la variable lo permita. |
| El Administrador queda fuera al endurecer | El runbook exige que `check_institutional_emails` no liste ningún `ADMIN` y que entre por correo antes de fijar `False`. |
| Diferencias de tiempo entre ramas | Una consulta y una verificación por intento, y la suma de iteraciones de cada rechazo igual al factor vigente, también con hashes heredados (R-07). |
| Bloqueo por IP falsificada o compartida | IP de confianza de Nginx (R-08). La regla por IP solo afecta a identificadores sin `@`, que solo usan los Administradores. |
| Correo generado distinto del buzón real | `--email` explícito para personas reales (R-13). |
| Un identificador sin `@` que apunta a dos cuentas (`username` reasignado, ID nuevo igual a un `username` ajeno, ID que solo difiere en mayúsculas) | Invariante FR-023 (R-15), comprobada en la migración, al asignar `username` y al crear cuentas. |
| Colisión de `username` o de correo heredado al migrar (incluidos correos que solo difieren en espacios) | Comprobación previa en la migración: se detiene con los ID implicados antes de escribir. El runbook explica cómo corregir el correo de una de las cuentas y repetir `migrate`. |
| Selectores y entradas de las pruebas | Inventarios R-05, R-11 y R-12 y ayudantes comunes por correo. |
| Altas simultáneas con el mismo correo | Restricciones únicas en la base y hasta tres reintentos con punto de guardado. |

## Complexity Tracking

Sin violaciones de la constitución. El comando `check_institutional_emails` no estaba en la petición. Se agrega porque la transición deja cuentas heredadas sin acceso y la operación no tiene Django Admin para encontrarlas (D-31). Es de solo lectura y reutiliza el patrón de `verify_integrity`.
