# AGENTS.md — Guía para agentes de implementación (Codex)

Este repositorio se trabaja con **Spec-Driven Development**. Claude Code planifica, decide y revisa. Tú (Codex) **implementas** lo que indica el encargo de cada fase, y nada más.

## Fuentes de verdad (léelas antes de tocar código)

1. `.spec-kit/constitution.md`: reglas inquebrantables del proyecto.
2. `specs/<feature>/spec.md`: qué se construye (FR, SC, casos límite).
3. `specs/<feature>/plan.md`: cómo se construye (hallazgos R-xx, diseño y mapa de cambios por archivo).
4. `specs/<feature>/tasks.md`: qué tareas haces y en qué orden.
5. `.spec-kit/HANDOFF.md`: estado del proyecto, comandos y trampas ya conocidas.

Si el código contradice al plan, o el plan no alcanza para decidir, **detente y describe la discrepancia**. No improvises diseño: las decisiones se toman con Claude Code y primero se actualiza `plan.md`.

## Reglas de trabajo

- **Una fase por encargo.** Implementa solo las tareas `Txxx` del encargo, en el orden de `tasks.md`.
- **Pruebas primero.** Las pruebas de cada historia se escriben antes y deben fallar. Anota en `tasks.md` que fallaron y por qué.
- **Alcance cerrado.** Toca solo los archivos que nombra la tarea. Si necesitas otro, detente y explica por qué. Nada de refactors oportunistas ni "mejoras" no pedidas (YAGNI).
- **Sin commits ni push.** Deja los cambios sin confirmar para que se revisen. Los mensajes de commit van sin tildes, cortos y claros.
- **Registra lo que hiciste.** Marca `[x]` cada tarea terminada y escribe en «Resultados de verificación» de `tasks.md` los comandos, el número de pruebas, la duración y las decisiones menores que tomaste.
- **No borres archivos** ni reescribas historial de git.

## Constitución, en corto

- Backend: Django + DRF. Frontend: Angular. Base de datos: PostgreSQL. Todo en Docker Compose. Sin librerías nuevas salvo que el plan lo diga.
- **Código en inglés**: clases, variables, endpoints y claves. **Comentarios, documentación, textos de interfaz y commits en español.**
- SOLID, KISS, DRY y YAGNI.
- **Doble ciego estricto**: si el JWT es de un Revisor, ninguna respuesta incluye nombres, correos, `username` ni filiación del Autor, y el Autor nunca ve datos de los Revisores.
- Solo PDF. Las versiones nunca se sobrescriben. Los manuscritos no se borran: baja lógica con `is_active = False`.
- Los errores usan el sobre JSON universal. Las fallas de credenciales siempre responden el mismo mensaje genérico.
- Los colores del frontend salen de los tokens `--gpc-*`, nunca de literales.

## Comandos

```bash
# Backend: pruebas con el código montado (acota a la carpeta afectada; la suite completa tarda ~42 min)
docker compose run --rm --no-deps -v "$PWD/backend:/app" backend sh -c \
  "python -m pip install --quiet --user -r requirements/development.txt; python -m pytest -q -p no:cacheprovider tests/users"

# Backend: migraciones pendientes
docker compose run --rm --no-deps -v "$PWD/backend:/app" backend python manage.py makemigrations --check --dry-run

# Frontend (desde frontend/)
npx tsc -p tsconfig.app.json --noEmit && npx tsc -p tsconfig.spec.json --noEmit && npx tsc -p e2e/tsconfig.json
TZ=UTC npx ng test --watch=false
npx ng build --configuration production

# E2E y verificación (desde la raíz)
./scripts/e2e.sh                 # -g "Flujo 9" para uno; E2E_KEEP=1 y luego E2E_REUSE=1 para iterar
./scripts/verify_pilot.sh
python3 scripts/check_frontend_build.py
python3 scripts/check_runbook.py
python3 scripts/check_docs_site.py
```

## Trampas conocidas

- `docker compose run` usa el código de la **imagen**: monta siempre `-v "$PWD/backend:/app"`, también para `makemigrations`.
- **No lances dos `pytest` a la vez**: comparten la base `test_gpc`.
- `docker compose exec backend …` corre con ajustes de **producción** (sin `/admin/`). Para las cuentas de prueba: `seed_dev_users` con `-e ALLOW_DEV_USERS=1`, pasado por `exec -e` y nunca en `.env`.
- Los nombres de índices y restricciones tienen como máximo 30 caracteres.
- `Now()` en PostgreSQL es `STATEMENT_TIMESTAMP()`: para probar bordes de tiempo se congela el reloj.
- Las fábricas cifran contraseñas con PBKDF2 (lento): en pruebas con muchas filas, usa `MD5PasswordHasher`.
- En Angular, `http.expectOne('/url')` compara también los query params: usa `expectOne((r) => r.url === '/url')`.
- Un componente que dispara una petición al crearse rompe los specs que montan las rutas reales: dale un stub o responde la petición.
- En diálogos con `[ngModel]`, espera `fixture.whenStable()` antes de afirmar.
- **No ejecutes `prettier --write` sobre carpetas ni con globs.** Formatea solo los archivos que tocaste y que ya estaban limpios.
- En E2E, al añadir una pantalla, agrégala a `screens()` de `frontend/e2e/support/world.ts`. Usa la navegación interna en vez de recargas completas (la cookie rota en cada recarga).
- `rm -rf` con `$(…)` está bloqueado: obtén primero la ruta y bórrala de forma literal.

## Formato de entrega al terminar un encargo

1. Tareas completadas (IDs) y las que quedaron pendientes, con el motivo.
2. Archivos tocados.
3. Resultado de las pruebas: comando, número de pruebas, OK, fallos y duración.
4. Discrepancias con el plan y dudas abiertas.
5. Mensaje de commit sugerido: en español **sin tildes**, corto y claro, con el formato `tipo(feature): descripcion` (por ejemplo, `feat(006): aceptar solo correo institucional en el login` o `test(006): cubrir limites de intentos sin arroba`).
