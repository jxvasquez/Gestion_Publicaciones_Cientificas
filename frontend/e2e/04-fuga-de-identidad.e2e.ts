import { type APIResponse, expect, type Page, type Response, test } from '@playwright/test';

import { Api, loginAll, payload, type Scenario, sendVersion } from './support/api';
import {
  ACCOUNTS,
  AUTHOR_TOKENS,
  foreignInstitutionalEmails,
  LAW,
  LAW_POOL,
  otherReviewerTokens,
  REVIEWER_TOKENS,
  RUN,
  type Who,
} from './support/env';
import { loginUi, visibleText } from './support/ui';

const COAUTHOR = {
  full_name: 'Inés Coautora del Estudio',
  email: 'ines.coautora@unl.edu.ec',
  affiliation: 'Universidad Nacional de Loja',
  is_corresponding: false,
};

function assertBlind(text: string, who: Who, source: string): void {
  const authorEmails = who === 'author' ? [COAUTHOR.email] : [];
  const tokens =
    who === 'author'
      ? REVIEWER_TOKENS
      : [
          ...AUTHOR_TOKENS,
          COAUTHOR.full_name,
          COAUTHOR.email.split('@')[0],
          ...otherReviewerTokens(who),
        ];
  expect(foreignInstitutionalEmails(text, ACCOUNTS[who].email, authorEmails), source).toEqual([]);
  const normalized = text.toLowerCase();
  for (const token of tokens) {
    expect(normalized, `${source}: ${token}`).not.toContain(token.toLowerCase());
  }
}

async function assertBlindResponse(response: Response | APIResponse, who: Who): Promise<void> {
  const headers = response.headers();
  const pdf = headers['content-type']?.includes('application/pdf');
  const body = [204, 304].includes(response.status())
    ? ''
    : (await response.body()).toString(pdf ? 'latin1' : 'utf8');
  assertBlind(body + JSON.stringify(headers), who, response.url());
}

function captureEditorialResponses(page: Page, who: Who): () => Promise<void> {
  const checks: Promise<void>[] = [];
  page.on('response', (response) => {
    if (new URL(response.url()).pathname.startsWith('/api/v1/')) {
      const check = assertBlindResponse(response, who);
      checks.push(check);
      void check.catch(() => {}); // El error se comprueba al esperar la lista de respuestas.
    }
  });
  return async () => {
    expect(checks.length).toBeGreaterThan(0);
    await Promise.all(checks);
  };
}

async function assertBlindView(page: Page, who: Who): Promise<void> {
  assertBlind(await visibleText(page), who, page.url());
  assertBlind(await page.locator('body').ariaSnapshot(), who, `Árbol accesible de ${page.url()}`);
}

/**
 * Flujo 10: aislamiento del doble ciego con varios revisores y una cuenta Autor–Revisor.
 * Un manuscrito de Derecho tiene exactamente dos candidatos (el revisor de Derecho y la cuenta
 * Autor–Revisor), así que ambos lo reciben. Uno reporta una posible fuga de identidad; el
 * reporte llega solo al Administrador, que pide una versión anonimizada. El Autor nunca llega a
 * conocer a ningún revisor (ni que existió un reporte), en pantalla, árbol accesible ni respuestas.
 */
test.describe('Flujo 10 — fuga de identidad y aislamiento del doble ciego', () => {
  let scenario: Scenario;
  let author: Api;

  test.beforeAll(async () => {
    author = await Api.login('author');
    const title = `Anonimización de manuscritos ${RUN}`;
    const created = await author.post('manuscripts/', {
      title,
      abstract: 'Resumen del estudio de campo sobre cultivos de altura.',
      keywords: ['clima', 'cultivos'],
      areas: [LAW.code],
      language: 'es',
      authors: [
        {
          full_name: ACCOUNTS.author.name,
          email: ACCOUNTS.author.email,
          affiliation: 'Universidad Nacional de Loja',
          is_corresponding: true,
        },
        COAUTHOR,
      ],
    });
    expect(created.status(), await created.text()).toBe(201);
    await assertBlindResponse(created, 'author');
    const { id, code } = await payload(created);
    await sendVersion(author, id, title);
    scenario = { id, code, title };
  });

  test.afterAll(async () => {
    await author.dispose();
  });

  test('la cuenta Autor–Revisor revisa lo ajeno y no ve la identidad del Autor', async ({
    page,
  }) => {
    const pool = await loginAll(LAW_POOL);
    for (const reviewer of pool) {
      const assignments = await reviewer.get('reviewer/assignments/?page_size=100');
      expect(assignments.status()).toBe(200);
      await assertBlindResponse(assignments, reviewer.who);
      const row = (await payload(assignments)).results.find(
        (assignment: { manuscript_code: string; status: string }) =>
          assignment.manuscript_code === scenario.code && assignment.status === 'ACTIVE',
      );
      expect(row, `asignación activa de ${reviewer.who}`).toBeTruthy();
      const base = `reviewer/assignments/${row.id}/`;
      for (const path of [
        base,
        `${base}document/`,
        `${base}evaluation/`,
        'reviewer/standing/',
        'notifications/',
        'auth/me/',
      ]) {
        const response = await reviewer.get(path);
        expect(response.status(), path).toBe(200);
        await assertBlindResponse(response, reviewer.who);
        if (path === 'auth/me/') {
          expect((await payload(response)).user.email).toBe(ACCOUNTS[reviewer.who].email);
        }
      }
    }
    await Promise.all(pool.map((api) => api.dispose()));

    const assertResponses = captureEditorialResponses(page, 'authorReviewer');
    await loginUi(page, 'authorReviewer');
    await page
      .getByRole('navigation', { name: 'Navegación principal' })
      .getByRole('link', { name: 'Mis asignaciones', exact: true })
      .click();
    const assignment = page.getByRole('link', { name: scenario.code, exact: true });
    await expect(assignment).toBeVisible();
    await assertBlindView(page, 'authorReviewer');
    await assignment.click();
    await expect(page.getByRole('heading', { level: 1, name: scenario.title })).toBeVisible();
    await expect(page.locator('.data')).toContainText(LAW.name);
    await page.locator('summary').filter({ hasText: 'Mi cuenta' }).click();
    await expect(page.getByText(ACCOUNTS.authorReviewer.name, { exact: true })).toBeVisible();
    await assertBlindView(page, 'authorReviewer');
    await assertResponses();
  });

  test('el reporte llega solo al Administrador y el Autor recibe una nueva ronda sin saber del Revisor', async ({
    browser,
  }) => {
    // 1. El revisor de Derecho reporta una posible fuga de identidad.
    const reviewerPage = await (await browser.newContext()).newPage();
    const assertReviewerResponses = captureEditorialResponses(reviewerPage, 'reviewerLaw');
    await loginUi(reviewerPage, 'reviewerLaw');
    await reviewerPage
      .getByRole('navigation', { name: 'Navegación principal' })
      .getByRole('link', { name: 'Mis asignaciones', exact: true })
      .click();
    const assignment = reviewerPage.getByRole('link', { name: scenario.code, exact: true });
    await expect(assignment).toBeVisible();
    await assertBlindView(reviewerPage, 'reviewerLaw');
    await assignment.click();
    await reviewerPage
      .getByRole('button', { name: 'Reportar posible fuga de identidad' })
      .click();
    const dialog = reviewerPage.getByRole('dialog');
    await dialog.getByRole('radio', { name: /Posible fuga de identidad/ }).check();
    await dialog
      .getByLabel(/Descripción/)
      .fill('El texto del PDF menciona la afiliación de los autores.');
    await dialog.getByRole('button', { name: 'Enviar reporte confidencial' }).click();
    await expect(
      reviewerPage.getByText(/reporte.*(enviado|registrado)|enviado.*reporte/i).first(),
    ).toBeVisible();
    await assertBlindView(reviewerPage, 'reviewerLaw');
    await assertReviewerResponses();

    // 2. El Administrador lo ve, con quién reportó, y solicita una versión anonimizada.
    const adminPage = await (await browser.newContext()).newPage();
    await loginUi(adminPage, 'admin');
    await adminPage.goto('/app/admin/incidents');
    const incident = adminPage.locator('li.incident').filter({ hasText: scenario.code });
    await expect(incident).toContainText(ACCOUNTS.reviewerLaw.name);
    await incident
      .getByRole('button', {
        name: new RegExp(`Solicitar versión anonimizada del reporte de ${scenario.code}`),
      })
      .click();
    await adminPage
      .getByRole('dialog')
      .getByRole('button', { name: 'Solicitar versión anonimizada' })
      .click();
    await expect(adminPage.getByText(/Versión anonimizada solicitada|ronda/i).first()).toBeVisible();
    // El reporte resuelto queda en «Resueltos» con quién lo resolvió.
    await adminPage.getByRole('link', { name: 'Resueltos' }).click();
    await expect(
      adminPage.locator('li.incident').filter({ hasText: scenario.code }),
    ).toContainText(ACCOUNTS.admin.name);

    // 3. El Autor ve una nueva ronda de cambios y nada que identifique a ningún revisor.
    const authorPage = await (await browser.newContext()).newPage();
    const assertAuthorResponses = captureEditorialResponses(authorPage, 'author');
    await loginUi(authorPage, 'author');
    await authorPage.goto(`/app/author/manuscripts/${scenario.id}`);
    await expect(authorPage.getByText('Cambios solicitados').first()).toBeVisible();
    await expect(authorPage.getByRole('cell', { name: COAUTHOR.email })).toBeVisible();
    await assertBlindView(authorPage, 'author');
    expect((await visibleText(authorPage)).toLowerCase()).not.toMatch(/fuga|reporte|incidente/);
    await authorPage.getByRole('link', { name: 'Historial de versiones' }).click();
    await expect(authorPage).toHaveURL(/\/history$/);
    await expect(authorPage.locator('.history-subject')).toContainText(scenario.code);
    await assertBlindView(authorPage, 'author');

    // Las respuestas de la API que usa el Autor tampoco traen identidades.
    for (const path of [
      `manuscripts/${scenario.id}/`,
      `manuscripts/${scenario.id}/history/`,
      'notifications/',
    ]) {
      const response = await author.get(path);
      expect(response.status(), path).toBe(200);
      await assertBlindResponse(response, 'author');
    }
    // La cuenta del Autor es compartida: se revisan solo los avisos de ESTE manuscrito.
    const notices = authorPage.locator('app-notification-item').filter({ hasText: scenario.code });
    await authorPage
      .getByRole('navigation', { name: 'Navegación principal' })
      .getByRole('link', { name: 'Notificaciones', exact: true })
      .click();
    await expect(notices.first()).toBeVisible();
    await assertBlindView(authorPage, 'author');
    for (const text of await notices.allInnerTexts()) {
      expect(text.toLowerCase()).not.toMatch(/fuga|reporte|incidente/);
    }
    await assertAuthorResponses();

    for (const page of [reviewerPage, adminPage, authorPage]) {
      await page.context().close();
    }
  });

  test('ningún revisor ve las evaluaciones ni la identidad de otro', async () => {
    for (const account of LAW_POOL) {
      const reviewer = await Api.login(account);
      const response = await reviewer.get('reviewer/assignments/?page_size=100');
      expect(response.status()).toBe(200);
      await assertBlindResponse(response, reviewer.who);
      await reviewer.dispose();
    }
  });
});
