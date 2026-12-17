import { expect, test } from '@playwright/test';

import { read } from './support/contrast';
import { ACCOUNTS, PASSWORD } from './support/env';
import { filterAudit, loginUi, logoutUi } from './support/ui';

/** Flujo 1: login de una persona con dos roles; el panel muestra ambas secciones a la vez. */
test.describe('Flujo 1 — sesión y panel multirrol', () => {
  test('una persona Autor y Revisor ve las dos secciones sin elegir rol', async ({ page }) => {
    await loginUi(page, 'authorReviewer');

    const nav = page.getByRole('navigation', { name: 'Navegación principal' });
    await expect(nav.getByRole('link', { name: 'Mis manuscritos' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Mis asignaciones' })).toBeVisible();
    // Sin rol de Administrador esos módulos no aparecen, y el rol Editor ya no existe.
    for (const hidden of ['Incidentes', 'Revisores', 'Carreras', 'Auditoría', 'Nuevos envíos']) {
      await expect(nav.getByRole('link', { name: hidden })).toHaveCount(0);
    }

    const dashboard = page.getByRole('region', { name: 'Panel unificado' });
    await expect(dashboard.getByRole('heading', { name: 'Autor' })).toBeVisible();
    await expect(dashboard.getByRole('heading', { name: 'Revisor' })).toBeVisible();
    await expect(dashboard.getByRole('heading', { name: 'Editor' })).toHaveCount(0);
    await expect(dashboard.getByRole('heading', { name: 'Administrador' })).toHaveCount(0);

    // No existe selector ni conmutador de rol.
    await expect(page.getByRole('button', { name: /cambiar de rol|seleccionar rol/i })).toHaveCount(
      0,
    );

    await logoutUi(page);
  });

  test('el Administrador ve incidentes, revisores, carreras y auditoría, y ningún módulo del Editor', async ({
    page,
  }) => {
    await loginUi(page, 'admin');
    const nav = page.getByRole('navigation', { name: 'Navegación principal' });
    for (const link of ['Incidentes', 'Revisores', 'Carreras', 'Auditoría']) {
      await expect(nav.getByRole('link', { name: link })).toBeVisible();
    }
    await expect(nav.getByText('Editor')).toHaveCount(0);
    for (const gone of ['/app/editor/submissions', '/app/editor/incidents']) {
      await page.goto(gone);
      await expect(page.getByRole('heading', { name: /Acceso denegado|no encontrada|No encontrado/i }).first()).toBeVisible();
    }
  });

  test('el acceso de emergencia del Administrador aparece en la auditoría', async ({ page }) => {
    const username = ACCOUNTS.admin.email.split('@')[0];
    await page.goto('/login');
    await page.getByLabel('Correo institucional').fill(username);
    await page.getByLabel('Contraseña').fill(PASSWORD);
    await page.getByRole('button', { name: 'Ingresar' }).click();
    await expect(page).toHaveURL(/\/app\/dashboard$/);

    await page.getByRole('navigation', { name: 'Navegación principal' })
      .getByRole('link', { name: 'Auditoría' }).click();
    await filterAudit(page, 'LOGIN', '');
    await expect(page).toHaveURL(/[?&]action=LOGIN(?:&|$)/);
    await page.getByRole('link', { name: 'Ver detalle del evento LOGIN' }).first().click();

    const details = page.locator('dl[aria-label="Datos del evento"]');
    await expect(details.getByText('Método de acceso', { exact: true })).toBeVisible();
    await expect(details.getByText('Usuario (acceso de emergencia)', { exact: true })).toBeVisible();
    await expect(details).not.toContainText(username);
  });

  for (const scheme of ['light', 'dark'] as const) {
    test(`el Autor entra con el correo en mayúsculas (${scheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto('/login');
      await expect(page.locator('html')).toHaveAttribute('data-theme', scheme);

      const identifier = page.getByLabel('Correo institucional');
      await expect(identifier).toHaveAttribute('inputmode', 'email');
      await expect(identifier).toHaveAccessibleDescription('nombre.apellido@unl.edu.ec');
      expect((await read(page.locator('#identifier-hint'))).text).toBeGreaterThanOrEqual(4.5);
      await identifier.fill(ACCOUNTS.author.email.toUpperCase());
      await page.getByLabel('Contraseña').fill(PASSWORD);
      await page.getByRole('button', { name: 'Ingresar' }).click();
      await expect(page).toHaveURL(/\/app\/dashboard$/);
    });

    test(`un correo de otro dominio se rechaza en el formulario (${scheme})`, async ({ page }) => {
      const loginRequests: string[] = [];
      page.on('request', (request) => {
        if (request.url().endsWith('/api/v1/auth/login/')) {
          loginRequests.push(request.url());
        }
      });

      await page.emulateMedia({ colorScheme: scheme });
      await page.goto('/login');
      const identifier = page.getByLabel('Correo institucional');
      await identifier.fill('ana@gmail.com');
      await page.getByLabel('Contraseña').fill(PASSWORD);
      const domainError = page.getByText('Use su correo institucional (@unl.edu.ec).', { exact: true });
      await expect(domainError).toBeVisible();
      expect((await read(domainError)).text).toBeGreaterThanOrEqual(4.5);
      await page.getByRole('button', { name: 'Ingresar' }).click();
      await expect(domainError).toBeVisible();
      expect(loginRequests).toHaveLength(0);
    });
  }

  test('una contraseña errónea da un mensaje genérico que no revela si la cuenta existe', async ({
    page,
  }) => {
    await page.goto('/login');
    const identifier = page.getByLabel('Correo institucional');
    const error = page.locator('.login__error--global');
    for (const [rejected, password] of [
      [ACCOUNTS.author.email, `${PASSWORD}-mal`],
      ['no-existe-e2e@unl.edu.ec', PASSWORD],
      [ACCOUNTS.author.email.split('@')[0], PASSWORD],
    ]) {
      await identifier.fill(rejected);
      await page.getByLabel('Contraseña').fill(password);
      const login = page.waitForResponse(
        (response) =>
          response.url().endsWith('/api/v1/auth/login/') &&
          response.request().method() === 'POST' &&
          response.request().postDataJSON().identifier === rejected,
      );
      await page.getByRole('button', { name: 'Ingresar' }).click();
      expect((await login).status()).toBe(401);
      await expect(error).toHaveText('Credenciales institucionales inválidas.');
      await expect(page).toHaveURL(/\/login$/);
    }
  });

  test('una ruta de otro módulo da acceso denegado y sin sesión se pide iniciar sesión', async ({
    page,
  }) => {
    await page.goto('/app/admin/audit');
    await expect(page).toHaveURL(/\/login/);

    await loginUi(page, 'author');
    await page.goto('/app/admin/audit');
    await expect(page.getByRole('heading', { name: 'Acceso denegado' })).toBeVisible();
  });

  test('el Django Admin no existe: responde 404 y no cae en la aplicación', async ({
    page,
    request,
  }) => {
    for (const path of ['/admin', '/admin/', '/admin/login/', '/static/admin/css/base.css']) {
      const response = await request.get(path);
      expect(response.status(), path).toBe(404);
      expect(await response.text(), path).not.toContain('<app-root');
    }
    // En el navegador tampoco aparece: ni formulario de Django ni la SPA en esa ruta.
    const navigation = await page.goto('/admin/');
    expect(navigation?.status()).toBe(404);
  });
});
