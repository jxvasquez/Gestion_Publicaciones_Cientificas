import { DatePipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, ParamMap, Router, RouterLink } from '@angular/router';
import { BehaviorSubject, catchError, combineLatest, map, of, switchMap, tap } from 'rxjs';

import { ApiError, toApiError } from '../../../core/models/api-error.model';
import {
  MANUSCRIPT_STATUSES,
  Manuscript,
  ManuscriptListParams,
  ManuscriptStatus,
  isEditable,
  nextAction,
} from '../../../core/models/manuscript.model';
import { Paginated } from '../../../core/models/paginated.model';
import { PaginationComponent } from '../../../shared/components/pagination.component';
import { RoundCounterComponent } from '../../../shared/components/round-counter.component';
import { STATUS_LABELS, StatusBadgeComponent } from '../../../shared/components/status-badge.component';
import { UiManuscriptCardComponent, ManuscriptCardData } from '../../../shared/ui/manuscript-card/ui-manuscript-card.component';
import { UiStateBlockComponent } from '../../../shared/ui/state-block/ui-state-block.component';
import { AuthorManuscriptService } from '../services/author-manuscript.service';

/** Tamaño de página del listado (la API admite hasta 100). */
export const PAGE_SIZE = 20;

/** Fechas y horas se muestran en la zona institucional (UTC-5, sin horario de verano). */
const INSTITUTIONAL_OFFSET = '-0500';

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Listado propio de manuscritos del Autor (HU-06).
 * Estados UI: carga, vacío, éxito, error. Desktop: tabla; móvil: tarjetas.
 */
@Component({
  selector: 'app-manuscript-list',
  imports: [
    ReactiveFormsModule,
    RouterLink,
    DatePipe,
    StatusBadgeComponent,
    RoundCounterComponent,
    PaginationComponent,
    UiStateBlockComponent,
    UiManuscriptCardComponent,
  ],
  template: `
    <section aria-labelledby="manuscript-list-title" class="page">
      <header class="list-header">
        <div>
          <p class="eyebrow">Flujo del autor</p>
          <h1 id="manuscript-list-title">
            {{ archivedView() ? 'Manuscritos archivados' : 'Mis manuscritos' }}
          </h1>
          <p class="page-lead">Consulte el estado de sus envíos y continúe la acción pendiente.</p>
        </div>
        <a class="btn btn--primary" routerLink="/app/author/manuscripts/new">Nuevo manuscrito</a>
      </header>

      <form class="filters" [formGroup]="filters" (ngSubmit)="applyFilters()" aria-label="Filtros del listado">
        <div class="filters__field">
          <label for="filter-status">Estado</label>
          <select id="filter-status" formControlName="status">
            <option value="">Todos</option>
            @for (status of statuses; track status) {
              <option [value]="status">{{ label(status) }}</option>
            }
          </select>
        </div>
        <div class="filters__field">
          <label for="filter-from">Desde</label>
          <input id="filter-from" type="date" formControlName="date_from" />
        </div>
        <div class="filters__field">
          <label for="filter-to">Hasta</label>
          <input id="filter-to" type="date" formControlName="date_to" />
        </div>
        <div class="filters__field filters__field--check">
          <input id="filter-archived" type="checkbox" formControlName="archived" />
          <label for="filter-archived">Ver archivados (dados de baja)</label>
        </div>
        <div class="filters__actions">
          <button type="submit" class="btn btn--primary">Aplicar filtros</button>
          <button type="button" class="btn btn--ghost" (click)="clearFilters()">Limpiar filtros</button>
        </div>
        @if (filters.errors?.['dateRange']) {
          <p class="filters__error" role="alert" id="date-range-error">
            La fecha «Desde» no puede ser posterior a «Hasta».
          </p>
        }
      </form>

      @switch (viewState()) {
        @case ('loading') {
          <app-ui-state-block kind="loading" message="Cargando manuscritos…" />
        }
        @case ('error') {
          <app-ui-state-block
            kind="error"
            title="No se pudo cargar el listado"
            [message]="error()?.userMessage ?? 'Ocurrió un error al cargar los manuscritos.'"
            actionLabel="Reintentar"
            (action)="reload()"
          />
        }
        @default {
          @if (rows().length === 0) {
            @if (hasFilters()) {
              <app-ui-state-block
                kind="empty"
                message="Ningún manuscrito coincide con los filtros aplicados."
                actionLabel="Limpiar filtros"
                (action)="clearFilters()"
              />
            } @else if (archivedView()) {
              <app-ui-state-block kind="empty" message="No tiene manuscritos archivados." />
            } @else {
              <app-ui-state-block
                kind="empty"
                title="Todavía no hay manuscritos"
                message="Aún no ha registrado manuscritos. Cree el primero para iniciar el flujo editorial."
                actionLabel="Registrar mi primer manuscrito"
                (action)="createFirst()"
              />
            }
          } @else {
            <p class="results-meta" role="status" aria-live="polite">
              {{ total() }} {{ total() === 1 ? 'manuscrito' : 'manuscritos' }}.
            </p>

            <div class="table-wrap desktop-only">
              <table class="manuscripts">
                <caption class="visually-hidden">Listado de manuscritos propios</caption>
                <thead>
                  <tr>
                    <th scope="col">Código</th>
                    <th scope="col">Título</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Versión</th>
                    <th scope="col">Ronda</th>
                    <th scope="col">Actualizado</th>
                    <th scope="col">Acción pendiente</th>
                    <th scope="col"><span class="visually-hidden">Acciones</span></th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of rows(); track row.id) {
                    <tr>
                      <td>
                        <a [routerLink]="['/app/author/manuscripts', row.id]">{{ row.code }}</a>
                      </td>
                      <td class="manuscripts__title">{{ row.title || 'Sin título' }}</td>
                      <td>
                        <div class="status-cell">
                          <app-status-badge [status]="row.status" />
                          @if (!row.is_active) {
                            <app-status-badge status="WITHDRAWN" />
                          }
                        </div>
                      </td>
                      <td>{{ row.current_version > 0 ? 'v' + row.current_version : '—' }}</td>
                      <td><app-round-counter [round]="row.current_round" /></td>
                      <td>{{ row.updated_at | date: 'dd/MM/yyyy HH:mm' : offset }}</td>
                      <td>{{ pending(row) }}</td>
                      <td class="manuscripts__actions">
                        <a class="link-action" [routerLink]="['/app/author/manuscripts', row.id]">Ver detalle</a>
                        @if (canEdit(row)) {
                          <a class="link-action" [routerLink]="['/app/author/manuscripts', row.id, 'edit']">Editar</a>
                        }
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>

            <div class="cards mobile-only" aria-label="Listado de manuscritos">
              @for (row of rows(); track row.id) {
                <app-ui-manuscript-card
                  [item]="toCard(row)"
                  (view)="openDetail($event)"
                  (edit)="openEdit($event)"
                />
              }
            </div>

            <app-pagination
              [page]="currentPage()"
              [pageSize]="pageSize"
              [totalItems]="total()"
              (pageChange)="goToPage($event)"
            />
          }
        }
      }
    </section>
  `,
  styles: `
    .page { display: flex; flex-direction: column; gap: var(--space-4); }
    .list-header {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      justify-content: space-between;
      gap: var(--space-4);
    }
    .eyebrow {
      margin: 0 0 var(--space-1);
      color: var(--color-primary-700);
      font-size: var(--font-size-sm);
      font-weight: var(--font-weight-semibold);
      text-transform: uppercase;
      letter-spacing: 0.02em;
    }
    h1 { margin: 0; font-size: var(--font-size-2xl); line-height: var(--line-height-tight); }
    .page-lead { margin: var(--space-2) 0 0; color: var(--color-text-muted); max-width: 60ch; }
    .filters {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      gap: var(--space-3) var(--space-4);
      padding: var(--space-4);
      background: var(--color-surface-alt);
      border: var(--border-width) solid var(--color-border-subtle);
      border-radius: var(--radius-md);
    }
    .filters__field {
      display: flex;
      flex-direction: column;
      gap: var(--space-1);
      font-size: var(--font-size-sm);
      min-width: 10rem;
    }
    .filters__field--check {
      flex-direction: row;
      align-items: center;
      gap: var(--space-2);
      min-width: auto;
      padding-bottom: var(--space-2);
    }
    .filters__field label { font-weight: var(--font-weight-semibold); }
    .filters__field select,
    .filters__field input[type='date'] {
      padding: var(--space-2) var(--space-3);
      border: var(--border-width) solid var(--color-border);
      border-radius: var(--radius-md);
      font: inherit;
      color: var(--color-text);
      background: var(--color-surface-alt);
      min-height: 2.75rem;
    }
    .filters__actions { display: flex; gap: var(--space-2); flex-wrap: wrap; }
    .filters__error {
      flex-basis: 100%;
      margin: 0;
      color: var(--color-danger-700);
      font-size: var(--font-size-sm);
      font-weight: var(--font-weight-semibold);
    }
    .results-meta { margin: 0; color: var(--color-text-muted); font-size: var(--font-size-sm); }
    .table-wrap { overflow-x: auto; }
    .manuscripts {
      width: 100%;
      border-collapse: collapse;
      background: var(--color-surface-alt);
      border: var(--border-width) solid var(--color-border-subtle);
    }
    .manuscripts th,
    .manuscripts td {
      padding: var(--space-3);
      border-bottom: var(--border-width) solid var(--color-border-subtle);
      text-align: left;
      vertical-align: middle;
    }
    .manuscripts th {
      background: var(--color-primary-50);
      font-size: var(--font-size-sm);
      color: var(--color-primary-900);
    }
    .manuscripts__title { max-width: 22rem; overflow-wrap: anywhere; }
    .manuscripts__actions { display: flex; gap: var(--space-3); white-space: nowrap; }
    .status-cell { display: flex; gap: var(--space-2); flex-wrap: wrap; }
    .link-action { font-weight: var(--font-weight-semibold); }
    .cards { display: grid; gap: var(--space-3); }
    .mobile-only { display: none; }
    @media (max-width: 48rem) {
      .desktop-only { display: none; }
      .mobile-only { display: grid; }
      .filters__field { min-width: 100%; }
      .filters__actions { width: 100%; }
      .filters__actions .btn { flex: 1; justify-content: center; }
    }
  `,
})
export class ManuscriptListComponent {
  private readonly service = inject(AuthorManuscriptService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly formBuilder = inject(NonNullableFormBuilder);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly pageSize = PAGE_SIZE;
  protected readonly offset = INSTITUTIONAL_OFFSET;
  protected readonly statuses = MANUSCRIPT_STATUSES;

  readonly filters = this.formBuilder.group(
    {
      status: [''],
      date_from: [''],
      date_to: [''],
      archived: [false],
    },
    {
      validators: (group) => {
        const from = group.get('date_from')?.value as string;
        const to = group.get('date_to')?.value as string;
        return from && to && from > to ? { dateRange: true } : null;
      },
    },
  );

  protected readonly viewState = signal<'loading' | 'ready' | 'error'>('loading');
  protected readonly result = signal<Paginated<Manuscript> | null>(null);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly currentPage = signal(1);
  protected readonly archivedView = signal(false);
  protected readonly hasFilters = signal(false);

  private readonly retry$ = new BehaviorSubject<void>(undefined);

  constructor() {
    combineLatest([this.route.queryParamMap, this.retry$])
      .pipe(
        map(([params]) => params),
        tap((params) => this.syncFromUrl(params)),
        switchMap((params) =>
          this.service.list(toListParams(params)).pipe(
            map((page) => ({ page, error: null as ApiError | null })),
            catchError((error: unknown) => of({ page: null, error: toApiError(error) })),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(({ page, error }) => {
        this.result.set(page);
        this.error.set(error);
        this.viewState.set(error ? 'error' : 'ready');
      });
  }

  protected rows(): Manuscript[] {
    return this.result()?.results ?? [];
  }

  protected total(): number {
    return this.result()?.count ?? 0;
  }

  protected pending(manuscript: Manuscript): string {
    return manuscript.is_active ? nextAction(manuscript).short : 'Sin acción (dado de baja)';
  }

  protected canEdit(manuscript: Manuscript): boolean {
    return isEditable(manuscript);
  }

  protected label(status: ManuscriptStatus): string {
    return STATUS_LABELS[status] ?? status;
  }

  protected toCard(row: Manuscript): ManuscriptCardData {
    const toneMap: Record<string, ManuscriptCardData['statusTone']> = {
      DRAFT: 'neutral',
      SUBMITTED: 'info',
      UNDER_REVIEW: 'info',
      REQUIRES_CORRECTIONS: 'warning',
      ACCEPTED: 'success',
      REJECTED: 'danger',
    };
    return {
      id: row.id,
      code: row.code,
      title: row.title,
      statusLabel: this.label(row.status),
      statusTone: toneMap[row.status] ?? 'neutral',
      versionLabel: row.current_version > 0 ? `v${row.current_version}` : '—',
      roundLabel: row.current_round > 0 ? `Ronda ${row.current_round}` : '—',
      updatedAt: row.updated_at,
      pendingAction: this.pending(row),
      isActive: row.is_active,
      canEdit: this.canEdit(row),
    };
  }

  protected applyFilters(): void {
    if (this.filters.invalid) {
      this.filters.markAllAsTouched();
      return;
    }
    const value = this.filters.getRawValue();
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: {
        status: value.status || null,
        date_from: value.date_from || null,
        date_to: value.date_to || null,
        archived: value.archived ? 'true' : null,
        page: null,
      },
    });
  }

  protected clearFilters(): void {
    this.filters.reset({ status: '', date_from: '', date_to: '', archived: false });
    void this.router.navigate([], { relativeTo: this.route, queryParams: {} });
  }

  protected goToPage(page: number): void {
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { page: page > 1 ? page : null },
      queryParamsHandling: 'merge',
    });
  }

  protected reload(): void {
    this.viewState.set('loading');
    this.retry$.next();
  }

  protected createFirst(): void {
    void this.router.navigate(['/app/author/manuscripts/new']);
  }

  protected openDetail(id: string): void {
    void this.router.navigate(['/app/author/manuscripts', id]);
  }

  protected openEdit(id: string): void {
    void this.router.navigate(['/app/author/manuscripts', id, 'edit']);
  }

  private syncFromUrl(params: ParamMap): void {
    const status = parseStatus(params.get('status'));
    const dateFrom = parseDate(params.get('date_from'));
    const dateTo = parseDate(params.get('date_to'));
    const archived = params.get('archived') === 'true';
    const page = parsePage(params.get('page'));

    this.currentPage.set(page);
    this.archivedView.set(archived);
    this.hasFilters.set(!!(status || dateFrom || dateTo || archived));
    this.viewState.set('loading');
    this.error.set(null);

    this.filters.setValue(
      { status: status ?? '', date_from: dateFrom ?? '', date_to: dateTo ?? '', archived },
      { emitEvent: false },
    );
  }
}

function parseStatus(value: string | null): ManuscriptStatus | null {
  return MANUSCRIPT_STATUSES.includes(value as ManuscriptStatus)
    ? (value as ManuscriptStatus)
    : null;
}

function parseDate(value: string | null): string | null {
  return value && ISO_DATE.test(value) ? value : null;
}

function parsePage(value: string | null): number {
  const page = Number(value);
  return Number.isInteger(page) && page > 0 ? page : 1;
}

/** Parámetros limpios que se envían a la API (solo valores válidos). */
export function toListParams(params: ParamMap): ManuscriptListParams {
  const status = parseStatus(params.get('status'));
  const dateFrom = parseDate(params.get('date_from'));
  const dateTo = parseDate(params.get('date_to'));
  const archived = params.get('archived') === 'true';
  const page = parsePage(params.get('page'));

  const rangeOk = !(dateFrom && dateTo && dateFrom > dateTo);
  return {
    status: status ?? undefined,
    date_from: rangeOk ? (dateFrom ?? undefined) : undefined,
    date_to: rangeOk ? (dateTo ?? undefined) : undefined,
    archived: archived || undefined,
    page: page > 1 ? page : undefined,
    page_size: PAGE_SIZE,
  };
}
