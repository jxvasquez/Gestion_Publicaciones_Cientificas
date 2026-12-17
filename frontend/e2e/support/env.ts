/** Cuentas que siembra `scripts/e2e/seed_e2e.py` (misma lista, misma contraseña de la corrida). */
export type Who =
  | 'authorReviewer'
  | 'author'
  | 'reviewer1'
  | 'reviewer2'
  | 'reviewer3'
  | 'reviewer4'
  | 'reviewer5'
  | 'reviewer6'
  | 'reviewerLaw'
  | 'admin';

export const PASSWORD = process.env['E2E_PASSWORD'] ?? '';

export const ACCOUNTS: Record<Who, { id: string; name: string; email: string }> = {
  authorReviewer: {
    id: 'e2e-dual',
    email: 'elena.cabrera@unl.edu.ec',
    name: 'Elena Cabrera Rojas',
  },
  author: { id: 'e2e-autor', email: 'marcela.quizhpe@unl.edu.ec', name: 'Marcela Quizhpe Ordóñez' },
  reviewer1: {
    id: 'e2e-rev-1',
    email: 'rodrigo.valarezo@unl.edu.ec',
    name: 'Rodrigo Valarezo Cueva',
  },
  reviewer2: {
    id: 'e2e-rev-2',
    email: 'patricia.jaramillo@unl.edu.ec',
    name: 'Patricia Jaramillo Soto',
  },
  reviewer3: {
    id: 'e2e-rev-3',
    email: 'gonzalo.armijos@unl.edu.ec',
    name: 'Gonzalo Armijos Pineda',
  },
  reviewer4: { id: 'e2e-rev-4', email: 'lucia.ochoa@unl.edu.ec', name: 'Lucía Ochoa Berrezueta' },
  reviewer5: { id: 'e2e-rev-5', email: 'fabian.granda@unl.edu.ec', name: 'Fabián Granda Loaiza' },
  reviewer6: { id: 'e2e-rev-6', email: 'veronica.tapia@unl.edu.ec', name: 'Verónica Tapia Ludeña' },
  reviewerLaw: {
    id: 'e2e-rev-derecho',
    email: 'julian.espinosa@unl.edu.ec',
    name: 'Julián Espinosa Vivanco',
  },
  admin: { id: 'e2e-admin', email: 'adriana.paredes@unl.edu.ec', name: 'Adriana Paredes León' },
};

/** Los seis revisores de Ingeniería en Computación: cada manuscrito de esa carrera recibe a dos. */
export const COMPUTING_POOL = [
  'reviewer1',
  'reviewer2',
  'reviewer3',
  'reviewer4',
  'reviewer5',
  'reviewer6',
] as const satisfies readonly Who[];

/** Quienes pueden revisar un manuscrito de Derecho: exactamente estas dos cuentas. */
export const LAW_POOL = ['reviewerLaw', 'authorReviewer'] as const satisfies readonly Who[];

function identityTokens(who: Who): string[] {
  const { id, name, email } = ACCOUNTS[who];
  return [...name.split(' '), id, email, email.split('@')[0]];
}

/** Fragmentos de identidad que no deben cruzar el doble ciego. */
export const AUTHOR_TOKENS = identityTokens('author');

export function otherReviewerTokens(own?: Who): string[] {
  return [...COMPUTING_POOL, ...LAW_POOL].filter((who) => who !== own).flatMap(identityTokens);
}

export const REVIEWER_TOKENS = [...otherReviewerTokens(), 'e2e-rev-'];

export function foreignInstitutionalEmails(
  text: string,
  own: string,
  authorEmails: readonly string[] = [],
): string[] {
  const allowed = new Set([own, ...authorEmails].map((email) => email.toLowerCase()));
  const found =
    text.toLowerCase().match(/[a-z0-9._-]+@unl\.edu\.ec(?![a-z0-9_-]|\.[a-z0-9])/g) ?? [];
  return [...new Set(found)].filter((email) => !allowed.has(email));
}

/** Carreras del catálogo sembrado (código y nombre visible). */
export const COMPUTING = { code: 'ingenieria-en-computacion', name: 'Ingeniería en Computación' };
export const LAW = { code: 'derecho', name: 'Derecho' };

if (!PASSWORD) {
  throw new Error('Falta E2E_PASSWORD: ejecute las pruebas con scripts/e2e.sh.');
}

/** Sufijo único por corrida para que los títulos no choquen con datos previos. */
export const RUN = Date.now().toString(36);
