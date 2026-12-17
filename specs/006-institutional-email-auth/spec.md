# Feature Specification: Autenticación por correo institucional con acceso dual controlado del Administrador

**Feature Branch**: `006-institutional-email-auth` (nombre de referencia; el trabajo se integra en `dev/jostin-setup`)

**Created**: 2026-12-14

**Status**: Draft

**Input**: Los roles editoriales (`AUTHOR` y `REVIEWER`) inician sesión exclusivamente con su correo institucional `@unl.edu.ec`. El `ADMIN` puede entrar con su correo o con su `username`, según la variable `ADMIN_ALLOW_USERNAME_LOGIN` (por defecto `True`). Cualquier otro intento recibe el mismo `401` genérico, con el mismo costo de respuesta y sin enumerar cuentas. La auditoría registra si el Administrador entró por `institutional_email` o por `username_breakglass`, y los identificadores sin `@` tienen límites de intentos más estrictos. Un generador determinista crea el correo `nombre1.apellido1@unl.edu.ec` y resuelve las colisiones de forma progresiva. `user.username` se sincroniza con la parte local del correo. `create_user` deja de exigir `--email`. Se actualizan el formulario de inicio de sesión, las semillas, los scripts de verificación y la documentación. Se comprueba que ningún correo `@unl.edu.ec` cruce el doble ciego. Reutiliza la autenticación de `001-institutional-auth`, el alta sin Django Admin de D-31 y el formulario con tema claro y oscuro de `005-ui-theme-polish`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Iniciar sesión con mi correo institucional (Priority: P1)

Como Autor o Revisor, quiero iniciar sesión con mi correo institucional `@unl.edu.ec` y mi contraseña, para entrar con el mismo dato que uso en la universidad, sin recordar un identificador interno.

**Why this priority**: Es el núcleo de la funcionalidad y la vía de acceso de casi todas las cuentas. Las demás historias la extienden o la verifican.

**Independent Test**: Con una cuenta `AUTHOR`, una `REVIEWER` y una multirrol `AUTHOR`–`REVIEWER`, intentar el acceso con el correo (en mayúsculas, minúsculas y con espacios en los extremos), con el `username`, con el ID institucional y con un correo de otro dominio. Comparar estado, cuerpo, cabeceras y registro de cada respuesta. Repetirlo desde el formulario en tema claro y oscuro.

**Acceptance Scenarios**:

1. **Given** una cuenta `AUTHOR` activa con correo `marcela.quizhpe@unl.edu.ec`, **When** la persona escribe `  Marcela.Quizhpe@UNL.edu.ec ` y su contraseña, **Then** el sistema abre la sesión y la dirige a su panel unificado, igual que hoy.
2. **Given** la misma cuenta, **When** escribe su `username` (`marcela.quizhpe`) o su ID institucional con la contraseña correcta, **Then** el sistema responde `401` con el código `AUTH_INVALID` y el mensaje «Credenciales institucionales inválidas.», con el mismo cuerpo y las mismas cabeceras que una contraseña errónea. El intento cuenta para el límite y se audita como fallo.
3. **Given** una cuenta `REVIEWER` o multirrol `AUTHOR`–`REVIEWER`, **When** intenta entrar con algo distinto de su correo `@unl.edu.ec`, **Then** recibe la misma respuesta genérica del escenario 2.
4. **Given** un correo de otro dominio (`@gmail.com`, `@dev.unl.edu.ec`, `@unl.edu.ec.com`), **When** se envía con cualquier contraseña, **Then** el sistema responde con el mismo `401` genérico, exista o no una cuenta con ese correo.
5. **Given** la pantalla de inicio de sesión, **When** la persona la abre en tema claro u oscuro, **Then** el primer campo se rotula «Correo institucional», es `type="text"` con `inputmode="email"` y `autocomplete="username"`, muestra el ejemplo «nombre.apellido@unl.edu.ec» como ayuda asociada y cumple el contraste y el foco de `005`.
6. **Given** el formulario, **When** la persona escribe un valor con `@` de otro dominio y sale del campo o intenta ingresar, **Then** ve junto al campo «Use su correo institucional (@unl.edu.ec).» y no se envía la solicitud. Un valor sin `@` sí se envía, porque puede ser el `username` de un Administrador.

### User Story 2 - Entrar como Administrador por correo o por usuario, con control y auditoría (Priority: P1)

Como Administrador, quiero entrar con mi correo institucional o, si es necesario, con mi `username`, y que ese acceso quede auditado y protegido con límites más estrictos, para no perder el control del sistema si el correo falla y sin abrir una puerta débil.

**Why this priority**: Conserva el acceso de emergencia de quien opera el piloto. Sin control ni auditoría sería una vía de ataque, así que se entrega junto a US1.

**Independent Test**: Con una cuenta `ADMIN`, entrar por correo y por `username` con `ADMIN_ALLOW_USERNAME_LOGIN` en `True` y en `False`, retirar su rol y repetir, provocar fallos sin `@` por identificador y por IP y revisar el detalle de cada evento en la auditoría del Administrador.

**Acceptance Scenarios**:

1. **Given** una cuenta `ADMIN` activa, **When** entra con su correo `@unl.edu.ec`, **Then** se abre la sesión y la auditoría registra el inicio de sesión con el método `institutional_email`.
2. **Given** `ADMIN_ALLOW_USERNAME_LOGIN=True`, **When** el Administrador entra con su `username` y la contraseña correcta, **Then** se abre la sesión y la auditoría registra el método `username_breakglass`.
3. **Given** `ADMIN_ALLOW_USERNAME_LOGIN=False`, **When** el Administrador entra con su `username`, **Then** recibe el `401` genérico y el acceso por correo sigue funcionando.
4. **Given** una cuenta a la que se le retiró el rol `ADMIN`, **When** entra con su `username`, **Then** recibe el `401` genérico, porque el rol se relee de PostgreSQL en cada intento.
5. **Given** tres intentos fallidos sin `@` para el mismo identificador en 30 minutos, **When** llega el cuarto, **Then** el sistema responde `429` con `AUTH_LOCKED` y `Retry-After`, antes de validar la contraseña, exista o no la cuenta.
6. **Given** diez intentos fallidos sin `@` desde la misma IP en 30 minutos, con identificadores distintos, **When** llega otro intento sin `@` desde esa IP, **Then** responde `429` con `Retry-After`. Los intentos por correo desde esa IP siguen con su límite vigente de cinco fallos en quince minutos por identificador.
7. **Given** un evento de inicio de sesión, **When** el Administrador abre su detalle en `/app/admin/audit/:id`, **Then** ve «Método de acceso: Correo institucional» o «Método de acceso: Usuario (acceso de emergencia)», sin contraseña, IP ni identificador escrito.

### User Story 3 - Conservar el doble ciego con correos institucionales (Priority: P1)

Como Autor o Revisor, quiero que mi correo institucional y su parte local nunca lleguen al otro lado del doble ciego, para que el anonimato no dependa de que nadie mire un campo de correo.

**Why this priority**: La constitución hace del doble ciego una regla inquebrantable. Al igualar `username` con la parte local del correo, el `username` pasa a ser un dato de identidad y hay que verificarlo de nuevo.

**Independent Test**: Recorrer como Revisor la lista y el detalle de sus asignaciones, el documento, la evaluación, sus avisos y su desempeño, y como Autor el detalle, la devolución y los avisos de su manuscrito. Buscar en cada respuesta, en el texto visible y en el árbol accesible direcciones `@unl.edu.ec` y partes locales que no estén permitidas a ese lado del doble ciego (FR-019).

**Acceptance Scenarios**:

1. **Given** un Revisor con una asignación, **When** consulta cualquiera de sus vistas o endpoints, **Then** ninguna respuesta, texto visible ni nombre accesible contiene el correo `@unl.edu.ec` del Autor, de los coautores con correo institucional ni de otros revisores, ni sus partes locales.
2. **Given** un Autor con un manuscrito evaluado, en desempate o con una corrección de veredicto, **When** consulta el detalle, la devolución y sus avisos, **Then** no aparece el correo ni la parte local de ningún Revisor.
3. **Given** una cuenta Autor–Revisor que revisa un manuscrito ajeno, **When** usa la vista de Revisor, **Then** solo puede aparecer su propio correo en su sesión («Mi cuenta» y `/auth/me/`), nunca el de la otra parte.
4. **Given** los correos de aviso que envía `send_pending_notifications`, **When** se construyen para el Autor o el Revisor, **Then** no contienen direcciones ni partes locales de la otra parte: la única dirección de cada mensaje es la de su destinatario.

### User Story 4 - Dar de alta cuentas con su correo institucional generado (Priority: P2)

Como persona de soporte, quiero que `create_user` genere el correo institucional a partir de nombres y apellidos, y resuelva las colisiones sin intervención, para dar de alta cuentas coherentes y sin repetir direcciones.

**Why this priority**: Simplifica el alta y garantiza correos únicos y predecibles. El acceso de US1 funciona sin esta historia mientras el correo se escriba a mano.

**Independent Test**: Con la base vacía y luego con colisiones preparadas, dar de alta con `create_user` sin `--email` a personas con tildes, eñes, partículas, un solo nombre o un solo apellido. Repetir con `--email` explícito y correo de otro dominio. Ejecutar `seed_dev_users` dos veces y `check_institutional_emails`.

**Acceptance Scenarios**:

1. **Given** ninguna cuenta con esa dirección, **When** se ejecuta `create_user 1105XXXXXX --first-name "Jostin Xavier" --last-name "Vásquez Castillo" --role AUTHOR` sin `--email`, **Then** se crea la cuenta con el correo `jostin.vasquez@unl.edu.ec`, el `username` `jostin.vasquez`, y la salida indica que se inicia sesión con ese correo.
2. **Given** que `jostin.vasquez@unl.edu.ec` ya existe, **When** se da de alta otra persona con los mismos nombres y apellidos, **Then** recibe `jostin.x.vasquez@unl.edu.ec`. Con esa también tomada, `jostin.vasquez.c@unl.edu.ec`; después `jostin.x.vasquez.c@unl.edu.ec` y, si persiste la colisión, `jostin.x.vasquez.c2@unl.edu.ec`, `jostin.x.vasquez.c3@unl.edu.ec` y así sucesivamente.
3. **Given** una persona con un solo nombre y un solo apellido cuya dirección base está tomada, **When** se da de alta, **Then** se omiten las variantes que necesitan iniciales y recibe `nombre.apellido2@unl.edu.ec`.
4. **Given** `--email Ana.Lopez@UNL.EDU.EC`, **When** se crea la cuenta, **Then** se guarda `ana.lopez@unl.edu.ec` con `username` `ana.lopez`. Un correo de otro dominio o ya usado por otra cuenta se rechaza con un error claro y no crea nada.
5. **Given** una cuenta existente, **When** se repite `create_user` sin `--email`, **Then** conserva su correo y su `username`. Con un `--email` distinto, ambos se actualizan, si la nueva dirección está libre, y la salida muestra el cambio.
6. **Given** un entorno de desarrollo, **When** se ejecuta `seed_dev_users` dos veces, **Then** las siete cuentas tienen el correo `@unl.edu.ec` que produce el generador sobre una base vacía, la tabla impresa muestra el correo con el que se entra, una cuenta heredada con `@dev.unl.edu.ec` pasa al correo nuevo y la segunda ejecución no crea cuentas ni sufijos.
7. **Given** cuentas heredadas con correo en mayúsculas o `username` igual a su ID institucional, **When** se aplica la migración, **Then** los correos quedan en minúsculas y el `username` de las cuentas con correo `@unl.edu.ec` pasa a ser su parte local. `check_institutional_emails` lista las cuentas activas que aún no pueden entrar por correo y sale con código distinto de cero mientras existan.

### Edge Cases

- **Mayúsculas y espacios**. El identificador se recorta y se compara sin distinguir mayúsculas. `ANA.LOPEZ@UNL.EDU.EC` y ` ana.lopez@unl.edu.ec ` son la misma cuenta y cuentan para el mismo límite.
- **Identificadores anómalos**. Un valor vacío responde `400` como hoy. `@`, `@unl.edu.ec`, `ana@`, dos `@` o un dominio con prefijo o sufijo (`x.unl.edu.ec`, `unl.edu.ec.org`) responden el `401` genérico sin consultar cuentas por correo.
- **Cuenta inactiva**. Por correo o por `username`, una cuenta con `is_active=False` recibe el `401` genérico, igual que hoy.
- **Variable con valor inválido**. `ADMIN_ALLOW_USERNAME_LOGIN` usa `env_bool`: cualquier valor definido distinto de `1`, `true`, `yes` u `on` equivale a `False`. Un error de escritura deja el sistema en el estado endurecido, no en el permisivo.
- **Administrador sin correo institucional**. Puede entrar por `username` mientras la variable lo permita. `check_institutional_emails` lo lista para corregirlo.
- **Correos heredados que solo difieren en espacios o mayúsculas**. `uq_user_email_lower` compara `Lower(email)` sin recortar, así que `ana.lopez@unl.edu.ec` y `Ana.Lopez@UNL.edu.ec ` pueden convivir hoy. La migración no elige cuál conserva el correo: se detiene, lista ambas cuentas y se corrige una a mano antes de repetirla.
- **Cuentas heredadas fuera del dominio**. Un Autor o Revisor con correo de otro dominio no puede entrar desde el despliegue de esta funcionalidad. Se corrige con `create_user <id> --email <correo>@unl.edu.ec`.
- **Nombres con tildes, eñe, diéresis, apóstrofo o guion**. Se normalizan a ASCII sin signos: «Núñez» da `nunez`, «Güiracocha» da `guiracocha`, «O'Neil» da `oneil` y «Pérez-Ruiz» da `perezruiz`.
- **Partículas y conjunciones**. «de», «del», «la», «las», «los», «da», «das», «do», «dos», «di», «du», «van», «von», «der» y «den» se unen a la palabra siguiente: «de la Torre» da `delatorre` y su inicial es `t`. «y» y «e» entre apellidos se descartan: «Autora y Revisora» da los apellidos `autora` y `revisora`. Una partícula al final, sin palabra siguiente, cuenta como palabra propia.
- **Más de dos nombres o apellidos**. Solo cuentan el primero y el segundo componente de cada campo.
- **Nombres vacíos tras normalizar**. Si nombres o apellidos no conservan ninguna letra (solo símbolos o caracteres no latinos), el generador no inventa un correo: el alta falla y pide `--email`.
- **Parte local demasiado larga**. Si la variante elegida supera 64 caracteres, el alta falla y pide `--email`.
- **Colisión con un `username` o un ID institucional ajeno**. Una dirección cuya parte local ya es el `username` o el `institutional_id` de otra cuenta, sin distinguir mayúsculas, cuenta como ocupada, aunque el correo de esa cuenta sea distinto. Así ningún identificador de acceso, vigente o heredado, puede apuntar a dos cuentas, tampoco durante la transición.
- **Cuentas inactivas**. Sus correos y `username` siguen ocupados: nunca se reasignan.
- **Altas simultáneas**. Si dos altas eligen la misma dirección a la vez, la restricción única de la base rechaza una y el servicio vuelve a generar, hasta tres veces, antes de informar el error.
- **Correo generado distinto del buzón real**. El generador propone una dirección por convención. Si el buzón real de la persona es otro, el alta debe usar `--email`, porque los avisos y la exclusión de conflictos de interés comparan correos.
- **Autores del manuscrito**. Los correos de autores y coautores que el Autor escribe en el manuscrito no son cuentas y pueden ser de cualquier dominio. Esta funcionalidad no los cambia.

## Requirements *(mandatory)*

### Functional Requirements

#### Inicio de sesión

- **FR-001**. El sistema DEBE clasificar el identificador recibido, tras recortarlo y pasarlo a minúsculas, por su forma: con `@` es un correo y sin `@` es un `username`. El ID institucional (`institutional_id`) DEBE dejar de aceptarse como identificador de acceso.
- **FR-002**. Un correo DEBE aceptarse solo si su dominio es exactamente `unl.edu.ec` y su parte local no está vacía. Se compara sin distinguir mayúsculas con `User.email`. Es la única vía de acceso para `AUTHOR` y `REVIEWER`, también cuando la cuenta tiene varios roles.
- **FR-003**. Un `username` DEBE aceptarse solo si `ADMIN_ALLOW_USERNAME_LOGIN` es verdadera y la cuenta, activa, tiene el rol `ADMIN` activo según PostgreSQL en ese momento. En cualquier otro caso el intento es un fallo de credenciales.
- **FR-004**. Toda falla de credenciales DEBE responder igual: `401`, código `AUTH_INVALID`, mensaje «Credenciales institucionales inválidas.», mismo sobre JSON y mismas cabeceras, sea la cuenta inexistente, inactiva, sin rol `ADMIN`, de otro dominio, con `username` no permitido o con contraseña errónea. Cada intento DEBE hacer una sola consulta de cuenta y una sola verificación de contraseña: `check_password()` sobre la cuenta admitida o el hash fantasma en cualquier otra rama. Una cuenta solo se admite, antes de verificar la contraseña, si existe, está activa, tiene una contraseña usable y su rama la acepta. Una cuenta inactiva o sin contraseña usable recibe el hash fantasma, aunque la contraseña enviada sea la correcta, y nunca se modifica. Todo intento rechazado DEBE costar en total el equivalente a una derivación con el factor vigente del hasher, también con hashes heredados de un factor menor (Django completa las iteraciones con `harden_runtime()`), de modo que el costo no dependa de la rama. Solo un acceso con la contraseña correcta puede costar más, porque re-cifra un hash heredado con el factor vigente, y eso no revela nada a quien no conoce la contraseña.
- **FR-005**. `ADMIN_ALLOW_USERNAME_LOGIN` DEBE leerse del entorno con `env_bool`, valer `True` si no está definida y poder fijarse en `False` en cualquier despliegue, incluido producción. DEBE documentarse en `.env.example`.
- **FR-006**. El sistema DEBE mantener el límite vigente para correos (cinco fallos por identificador en quince minutos) y aplicar a los identificadores sin `@` dos límites más estrictos: tres fallos por identificador en 30 minutos y diez fallos desde la misma IP, sumando todos los identificadores sin `@`, en 30 minutos. Al superarlos responde `429` con `AUTH_LOCKED` y `Retry-After`. El bloqueo se comprueba antes de validar credenciales, depende solo de la forma del identificador y de los fallos registrados, no revela si la cuenta existe y no se prolonga con los intentos ya bloqueados.
- **FR-007**. Cada evento de auditoría `LOGIN` (éxito, fallo y bloqueo) DEBE guardar en `details` el método `login_method`: `institutional_email` si el identificador tiene `@` y `username_breakglass` si no lo tiene. Se conservan el identificador intentado, la IP y el resultado, nunca la contraseña. `login_method` DEBE agregarse a la lista blanca de `details` que ve el Administrador. El identificador escrito sigue fuera de ella.

#### Generador del correo institucional y alta de cuentas

- **FR-008**. `generate_institutional_email(first_names: str, last_names: str) -> str`, en `backend/apps/users/services/provisioning.py`, DEBE normalizar cada campo a ASCII en minúsculas: descomponer con NFKD, quitar los signos diacríticos (la `ñ` queda `n`), conservar solo letras `a`–`z` dentro de cada palabra y separar las palabras por espacios en blanco.
- **FR-009**. Cada campo DEBE dividirse en componentes: las partículas de la lista de casos límite se unen a la palabra siguiente, las conjunciones «y» y «e» se descartan y el resto de palabras son componentes propios. El valor de un componente es la concatenación de sus palabras normalizadas y su inicial es la primera letra de su palabra principal (la que no es partícula). Del campo de nombres se usan `nombre1` y, si existe, la inicial de `nombre2`. Del campo de apellidos, `apellido1` y, si existe, la inicial de `apellido2`.
- **FR-010**. El generador DEBE probar, en este orden, las variantes que permiten los datos: (1) `nombre1.apellido1`, (2) `nombre1.<inicial_nombre2>.apellido1`, (3) `nombre1.apellido1.<inicial_apellido2>` y (4) `nombre1.<inicial_nombre2>.apellido1.<inicial_apellido2>`, todas con `@unl.edu.ec`. Devuelve la primera libre. Si todas están ocupadas, agrega un sufijo numérico desde `2` (`…c2`, `…c3`) a la última variante disponible, que es la más específica, hasta encontrar una libre.
- **FR-011**. Una variante DEBE considerarse ocupada si su correo coincide sin distinguir mayúsculas con el `email` de cualquier cuenta, activa o no, o si su parte local coincide sin distinguir mayúsculas con el `username` o con el `institutional_id` de cualquier otra cuenta. Con los mismos datos y el mismo estado de la base, el resultado DEBE ser siempre el mismo.
- **FR-012**. Si un campo queda sin componentes tras normalizar o la parte local elegida supera 64 caracteres, el generador DEBE lanzar `ProvisioningError` con un mensaje que pida `--email`.
- **FR-013**. `provision_user` DEBE aceptar `email` opcional. Sin `email`, una cuenta nueva recibe el correo generado y una existente conserva el suyo. Con `email`, la dirección se recorta, se pasa a minúsculas y DEBE cumplir `^[a-z0-9]+([._-][a-z0-9]+)*@unl\.edu\.ec$` con parte local de hasta 64 caracteres. Si la dirección pertenece a otra cuenta o su parte local es el `username` o el `institutional_id` de otra cuenta, falla. En una cuenta existente con otro correo, lo actualiza. En todos los casos, `username` DEBE ser la parte local del correo. Una cuenta nueva DEBE rechazarse si su `institutional_id` coincide sin distinguir mayúsculas con el `username` o el `institutional_id` de otra cuenta. Si una alta simultánea toma la dirección generada, DEBE regenerarla hasta tres veces.
- **FR-014**. `create_user` DEBE aceptar `--email` como opcional y mostrar en su salida el correo con el que la cuenta inicia sesión y, si cambió, el anterior.
- **FR-015**. Una migración de `users` DEBE: normalizar a minúsculas y sin espacios todos los correos; asignar como `username` la parte local de cada cuenta con correo `@unl.edu.ec`, si ninguna otra cuenta la usa como `username` ni como `institutional_id`; agregar la restricción única `uq_user_username_lower` sobre `Lower("username")` y el índice `idx_login_ip_time` sobre `LoginAttempt(ip_address, -attempted_at)`. DEBE conservar `uq_user_email_lower`, que existe desde `0001_initial` y ya cumple la unicidad del correo sin distinguir mayúsculas. Antes de escribir nada, DEBE detenerse con un mensaje que identifique las cuentas por su ID institucional si dos cuentas tienen el mismo correo tras recortarlo y pasarlo a minúsculas, o si se incumple la invariante de identificadores sin `@` (FR-023). En ese caso no cambia ningún dato.
- **FR-016**. Un comando de solo lectura, `check_institutional_emails`, DEBE listar las cuentas activas con algún rol activo cuyo correo no sea `@unl.edu.ec` o cuyo `username` no sea su parte local, y salir con código 1 si hay alguna.

#### Interfaz

- **FR-017**. El formulario de inicio de sesión DEBE rotular el campo «Correo institucional», con `type="text"`, `inputmode="email"`, `autocomplete="username"`, `autocapitalize="none"` y `spellcheck="false"`, y una ayuda asociada por `aria-describedby` con el ejemplo «nombre.apellido@unl.edu.ec». Vacío, DEBE mostrar «Escriba su correo institucional.». Con `@` y otro dominio, «Use su correo institucional (@unl.edu.ec).», sin enviar la solicitud. Sin `@` lo envía. Conserva el mensaje genérico de error, el enlace al catálogo y los tokens de color de ambos temas.
- **FR-018**. El detalle de un evento de la auditoría DEBE rotular `login_method` como «Método de acceso», con los valores «Correo institucional» y «Usuario (acceso de emergencia)».

#### Doble ciego

- **FR-019**. Ninguna respuesta, plantilla, texto accesible ni correo de aviso dirigido al Revisor DEBE contener correos `@unl.edu.ec` ni partes locales del Autor, de los coautores con cuenta o de otros revisores. Lo mismo aplica a lo que recibe el Autor respecto de los revisores. El `username` DEBE tratarse como dato de identidad con las mismas reglas que el correo. Las únicas direcciones permitidas son, del lado del Revisor, la de su propia sesión y, del lado del Autor, la de su propia sesión y las de los autores que él mismo registró en su manuscrito, que necesita para editarlo y que nunca llegan al Revisor.

#### Semillas, scripts y documentación

- **FR-020**. Las cuentas que crean `seed_dev_users`, `scripts/e2e/seed_e2e.py`, `scripts/load/seed_users.py` y `scripts/verify/verify_pilot.py` DEBEN tener correo `@unl.edu.ec` e iniciar sesión con él. `seed_dev_users` y `seed_e2e.py` DEBEN declarar el correo que produce el generador para cada persona y pasarlo explícito, para corregir también cuentas heredadas, y una prueba o la propia semilla DEBE comprobar que coincide con `generate_institutional_email()`. Las pruebas de carga y de verificación DEBEN iniciar sesión por correo.
- **FR-021**. `README.md`, `QUICKSTART.md`, `docs/RUNBOOK.md`, `docs-site/` y `.spec-kit/specify.md` DEBEN describir el acceso por correo, el acceso de emergencia del Administrador, cómo endurecerlo con `ADMIN_ALLOW_USERNAME_LOGIN=False`, el alta con correo generado y `check_institutional_emails`.

#### Alcance y preservación

- **FR-022**. Se conservan el endpoint `POST /api/v1/auth/login/`, el nombre del campo `identifier`, el formato de la respuesta, la cookie de renovación, la rotación y la ventana de inactividad, la relectura de roles, el `503` si la auditoría no está disponible, los demás endpoints, los guards y las rutas de la SPA. Solo cambian los valores que se aceptan en `identifier` y la descripción del campo en OpenAPI.
- **FR-023**. **Invariante de identificadores sin `@`**: en minúsculas, cada valor de `username` o de `institutional_id` DEBE pertenecer a una sola cuenta. Una cuenta puede tener `username` igual a su propio `institutional_id`, pero ningún valor puede ser el `username` o el `institutional_id` de dos cuentas distintas. Se comprueba en la migración (FR-015), al asignar un `username` (FR-011, FR-013 y FR-015) y al crear una cuenta (FR-013). Garantiza que, mientras el login vigente busque por ID, `username` o correo, y después con el acceso de emergencia, un identificador sin `@` nunca apunte a dos cuentas.

### Tabla de decisión del inicio de sesión

Todas las filas cuentan para el límite que corresponde a su forma y se auditan con el método indicado.

| Identificador (recortado, en minúsculas) | Cuenta encontrada | `ADMIN_ALLOW_USERNAME_LOGIN` | Resultado | `login_method` |
| --- | --- | --- | --- | --- |
| `…@unl.edu.ec` | Activa, cualquier rol, contraseña correcta | Indiferente | `200` | `institutional_email` |
| `…@unl.edu.ec` | Inexistente, inactiva o contraseña errónea | Indiferente | `401` genérico | `institutional_email` |
| Con `@` y otro dominio o mal formado | No se consulta | Indiferente | `401` genérico | `institutional_email` |
| Sin `@` | Activa, con rol `ADMIN` activo, contraseña correcta | `True` | `200` | `username_breakglass` |
| Sin `@` | Activa, con rol `ADMIN` activo | `False` | `401` genérico | `username_breakglass` |
| Sin `@` | Sin rol `ADMIN` activo (Autor, Revisor o rol retirado) | Indiferente | `401` genérico | `username_breakglass` |
| Sin `@` | Inexistente, inactiva o contraseña errónea | Indiferente | `401` genérico | `username_breakglass` |
| Sin `@` que coincide con un ID institucional y no con un `username` | Ninguna | Indiferente | `401` genérico | `username_breakglass` |

### Ejemplos del generador

| Nombres | Apellidos | Variantes en orden de prueba |
| --- | --- | --- |
| Jostin Xavier | Vásquez Castillo | `jostin.vasquez`, `jostin.x.vasquez`, `jostin.vasquez.c`, `jostin.x.vasquez.c`, `jostin.x.vasquez.c2`, … |
| María de los Ángeles | Ñáñez de la Torre | `maria.nanez`, `maria.a.nanez`, `maria.nanez.t`, `maria.a.nanez.t`, `maria.a.nanez.t2`, … |
| Elena | Autora y Revisora | `elena.autora`, `elena.autora.r`, `elena.autora.r2`, … |
| Ana | De la Cruz | `ana.delacruz`, `ana.delacruz2`, … |
| Juan José | O'Neil Müller | `juan.oneil`, `juan.j.oneil`, `juan.oneil.m`, `juan.j.oneil.m`, `juan.j.oneil.m2`, … |

Todas las variantes terminan en `@unl.edu.ec`.

### Reglas vigentes que se sustituyen

| Regla vigente | Regla de esta funcionalidad |
| --- | --- |
| `authenticate_by_identifier` acepta ID institucional, `username` o correo para cualquier rol. | Correo `@unl.edu.ec` para todos los roles y `username` solo para `ADMIN`, si la variable lo permite (FR-001 a FR-003). |
| Un único límite: cinco fallos por identificador en quince minutos. | Se conserva para correos y se agregan límites más estrictos para identificadores sin `@` (FR-006). |
| `provision_user` fija `username = institutional_id` y exige `email`. | `username` es la parte local del correo y `email` es opcional, generado o explícito (FR-013). |
| `create_user` exige `--email`. | `--email` opcional (FR-014). |
| Correos de semillas en `@dev.unl.edu.ec`, `@e2e.unl.edu.ec`, `@carga.invalid` y `@example.invalid`. | Correos `@unl.edu.ec` (FR-020). |
| El formulario pide «Identificador institucional». | El formulario pide «Correo institucional» (FR-017). |
| CA-HU-01-01 de `.spec-kit/specify.md` y la guía de primeros pasos aceptan «identificador institucional, nombre de usuario o correo». | Correo institucional y acceso de emergencia del Administrador (FR-021). |

### Key Entities

- **Cuenta institucional (`User`)**. Conserva `institutional_id` único como dato de la persona, pero deja de usarlo para iniciar sesión. `email` es único sin distinguir mayúsculas (`uq_user_email_lower`). `username` es la parte local del correo y es único sin distinguir mayúsculas (`uq_user_username_lower`).
- **Identificador sin `@`**. Un `username` o un `institutional_id`. Cumplen la invariante de FR-023: en minúsculas, cada valor pertenece a una sola cuenta.
- **Correo institucional**. Dirección `parte.local@unl.edu.ec` en minúsculas. Es el identificador de acceso de toda cuenta y el destino de los avisos.
- **Método de acceso**. `institutional_email` o `username_breakglass`, derivado de la forma del identificador y guardado en `details` de cada evento `LOGIN`.
- **Intento de acceso (`LoginAttempt`)**. Identificador normalizado, IP, resultado y momento. Alimenta los tres límites de FR-006.
- **Variable `ADMIN_ALLOW_USERNAME_LOGIN`**. Booleana de entorno, `True` por defecto. Habilita el acceso de emergencia por `username` del Administrador.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**. En el 100 % de los casos de la tabla de decisión, el estado, el código y el resultado coinciden con lo esperado. Las respuestas `401` de todas las filas son idénticas en estado, cuerpo y cabeceras, salvo el `request_id` del sobre y de `X-Request-ID`.
- **SC-002**. En el 100 % de las ramas de la tabla de decisión, cada intento hace una consulta de cuenta y una verificación de contraseña, y todo intento rechazado suma exactamente las iteraciones del factor vigente del hasher, también con un hash heredado de menos iteraciones. Se mide con el hasher y las consultas instrumentados en las pruebas del backend.
- **SC-003**. Los tres límites de FR-006 bloquean en el intento esperado, devuelven `Retry-After` correcto, caducan solos y no afectan a los otros: cero bloqueos de correos causados por fallos sin `@`.
- **SC-004**. El 100 % de los eventos `LOGIN` llevan `login_method` correcto, el detalle de auditoría del Administrador lo muestra rotulado y ningún evento guarda la contraseña.
- **SC-005**. El generador produce el resultado esperado en el 100 % de los casos de prueba (ejemplos del generador, casos límite de normalización y las cinco etapas de colisión), es determinista y resuelve altas simultáneas sin duplicar correos.
- **SC-006**. Tras la migración sobre datos heredados, el 100 % de los correos quedan en minúsculas, el 100 % de las cuentas con correo `@unl.edu.ec` y parte local libre tienen `username` sincronizado, las restricciones existen y `makemigrations --check` no detecta cambios pendientes.
- **SC-007**. Cero direcciones `@unl.edu.ec` y cero partes locales fuera de las permitidas por FR-019 en las respuestas, textos visibles, árboles accesibles y correos de aviso del lado opuesto del doble ciego, verificado en `backend/tests/reviews/test_double_blind.py`, `backend/tests/security/test_access_matrix.py` y `frontend/e2e/04-fuga-de-identidad.e2e.ts`.
- **SC-008**. El 100 % de las pruebas del backend, del frontend y E2E pasan, con ajustes solo de identificador de acceso y de rótulo del campo. `verify_pilot.sh` pasa con los criterios nuevos, y `check_runbook.py`, `check_docs_site.py` y `check_frontend_build.py` siguen en orden.

## Assumptions

- La constitución, la especificación funcional vigente y las funcionalidades `001-institutional-auth` a `005-ui-theme-polish` siguen siendo la referencia, salvo las reglas que sustituye esta funcionalidad. [Constitución](../../.spec-kit/constitution.md) · [Especificación funcional](../../.spec-kit/specify.md) · [001](../001-institutional-auth/spec.md) · [005](../005-ui-theme-polish/spec.md).
- El dominio institucional es fijo, `unl.edu.ec`, y vive como constante del código. Otro dominio o varios dominios quedan fuera de alcance.
- El generador aplica una convención y no consulta el directorio de la universidad. Cuando se conoce el buzón real de la persona, el alta usa `--email`.
- El sistema sigue validando contraseñas propias. La integración con un proveedor de identidad institucional (LDAP, SSO), la recuperación de contraseña por correo y la verificación del buzón quedan fuera de alcance.
- `ADMIN_ALLOW_USERNAME_LOGIN=True` por defecto mantiene el acceso del piloto mientras se corrigen las cuentas. El runbook recomienda fijarla en `False` cuando `check_institutional_emails` no liste ningún Administrador.
- Los límites nuevos son constantes del servicio, como el límite vigente. Hacerlos configurables queda fuera de alcance.
- Los correos de autores y coautores del manuscrito no son cuentas y conservan su validación actual.
- El nombre del campo `identifier` del endpoint no cambia, para no romper clientes ni pruebas de contrato. Solo cambia su descripción.
