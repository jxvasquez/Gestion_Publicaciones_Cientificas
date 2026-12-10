import { Routes } from '@angular/router';

import { unsavedChangesGuard } from '../../core/auth/unsaved-changes.guard';

export const AUTHOR_ROUTES: Routes = [
  {
    path: '',
    title: 'Mis manuscritos',
    loadComponent: () =>
      import('./manuscript-list/manuscript-list.component').then((m) => m.ManuscriptListComponent),
  },
  {
    path: 'new',
    title: 'Nuevo manuscrito',
    canDeactivate: [unsavedChangesGuard],
    loadComponent: () =>
      import('./manuscript-form/manuscript-form.component').then((m) => m.ManuscriptFormComponent),
  },
  {
    path: ':id',
    title: 'Detalle del manuscrito',
    loadComponent: () =>
      import('./manuscript-detail/manuscript-detail.component').then(
        (m) => m.ManuscriptDetailComponent,
      ),
  },
  {
    path: ':id/edit',
    title: 'Editar manuscrito',
    canDeactivate: [unsavedChangesGuard],
    loadComponent: () =>
      import('./manuscript-form/manuscript-form.component').then((m) => m.ManuscriptFormComponent),
  },
  {
    path: ':id/history',
    title: 'Historial de versiones',
    loadComponent: () =>
      import('./version-history/version-history.component').then((m) => m.VersionHistoryComponent),
  },
];
