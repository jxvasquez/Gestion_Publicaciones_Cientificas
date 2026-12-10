import { DatePipe } from '@angular/common';
import { Component, input, output } from '@angular/core';

export interface ManuscriptCardData {
  id: string;
  code: string;
  title: string;
  statusLabel: string;
  statusTone: 'neutral' | 'info' | 'success' | 'warning' | 'danger';
  versionLabel: string;
  roundLabel: string;
  updatedAt: string;
  pendingAction: string;
  isActive: boolean;
  canEdit: boolean;
}

/**
 * Tarjeta presentacional de manuscrito (dumb). Usada en vista móvil.
 * No accede a servicios ni router; emite acciones.
 */
@Component({
  selector: 'app-ui-manuscript-card',
  imports: [DatePipe],
  template: `
    <article class="card" [attr.aria-labelledby]="'ms-title-' + item().id">
      <header class="card__header">
        <p class="card__code">{{ item().code }}</p>
        <div class="card__badges">
          <span class="badge" [class]="'badge badge--' + item().statusTone">{{ item().statusLabel }}</span>
          @if (!item().isActive) {
            <span class="badge badge--neutral">Dado de baja</span>
          }
        </div>
      </header>
      <h3 class="card__title" [id]="'ms-title-' + item().id">{{ item().title || 'Sin título' }}</h3>
      <dl class="card__meta">
        <div><dt>Versión</dt><dd>{{ item().versionLabel }}</dd></div>
        <div><dt>Ronda</dt><dd>{{ item().roundLabel }}</dd></div>
        <div><dt>Actualizado</dt><dd>{{ item().updatedAt | date: 'dd/MM/yyyy HH:mm' : '-0500' }}</dd></div>
      </dl>
      <p class="card__pending"><span class="card__label">Acción pendiente:</span> {{ item().pendingAction }}</p>
      <footer class="card__actions">
        <button type="button" class="btn btn--ghost" (click)="view.emit(item().id)">
          Ver detalle <span class="visually-hidden">de {{ item().code }}</span>
        </button>
        @if (item().canEdit) {
          <button type="button" class="btn btn--primary" (click)="edit.emit(item().id)">
            Editar <span class="visually-hidden">{{ item().code }}</span>
          </button>
        }
      </footer>
    </article>
  `,
  styles: `
    .card {
      display: flex;
      flex-direction: column;
      gap: var(--space-3);
      padding: var(--space-4);
      background: var(--color-surface-alt);
      border: var(--border-width) solid var(--color-border-subtle);
      border-radius: var(--radius-md);
      box-shadow: var(--shadow-sm);
    }
    .card__header {
      display: flex;
      justify-content: space-between;
      gap: var(--space-3);
      align-items: flex-start;
      flex-wrap: wrap;
    }
    .card__code {
      margin: 0;
      font-weight: var(--font-weight-semibold);
      color: var(--color-primary-700);
    }
    .card__badges { display: flex; gap: var(--space-2); flex-wrap: wrap; }
    .card__title {
      margin: 0;
      font-size: var(--font-size-md);
      line-height: var(--line-height-tight);
      color: var(--color-text);
      overflow-wrap: anywhere;
    }
    .card__meta {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: var(--space-2);
      margin: 0;
    }
    .card__meta dt {
      font-size: var(--font-size-xs);
      color: var(--color-text-muted);
    }
    .card__meta dd {
      margin: 0;
      font-size: var(--font-size-sm);
      color: var(--color-text);
    }
    .card__pending { margin: 0; font-size: var(--font-size-sm); }
    .card__label { font-weight: var(--font-weight-semibold); }
    .card__actions { display: flex; gap: var(--space-2); flex-wrap: wrap; }
    @media (max-width: 30rem) {
      .card__meta { grid-template-columns: 1fr; }
    }
  `,
})
export class UiManuscriptCardComponent {
  readonly item = input.required<ManuscriptCardData>();
  readonly view = output<string>();
  readonly edit = output<string>();
}
