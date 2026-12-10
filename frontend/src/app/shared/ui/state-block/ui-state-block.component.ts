import { Component, input, output } from '@angular/core';

export type UiStateKind = 'loading' | 'empty' | 'error' | 'success' | 'info';

/**
 * Bloque de estado reutilizable (dumb). No accede a servicios.
 * Cubre: carga, vacío, éxito, error e informativo.
 */
@Component({
  selector: 'app-ui-state-block',
  template: `
    <div
      class="state"
      [class.state--loading]="kind() === 'loading'"
      [class.state--empty]="kind() === 'empty'"
      [class.state--error]="kind() === 'error'"
      [class.state--success]="kind() === 'success'"
      [class.state--info]="kind() === 'info'"
      [attr.role]="role()"
      [attr.aria-live]="ariaLive()"
      [attr.aria-busy]="kind() === 'loading' ? 'true' : null"
    >
      @if (kind() === 'loading') {
        <span class="state__spinner" aria-hidden="true"></span>
      }
      <div class="state__body">
        @if (title()) {
          <p class="state__title">{{ title() }}</p>
        }
        <p class="state__message">{{ message() }}</p>
        @if (actionLabel()) {
          <button type="button" class="btn btn--primary state__action" (click)="action.emit()">
            {{ actionLabel() }}
          </button>
        }
      </div>
    </div>
  `,
  styles: `
    .state {
      display: flex;
      align-items: flex-start;
      gap: var(--space-4);
      padding: var(--space-5);
      border: var(--border-width) solid var(--color-border-subtle);
      border-radius: var(--radius-md);
      background: var(--color-surface-alt);
      color: var(--color-text);
    }
    .state__body {
      display: flex;
      flex-direction: column;
      gap: var(--space-2);
    }
    .state__title {
      margin: 0;
      font-weight: var(--font-weight-semibold);
      color: var(--color-text);
    }
    .state__message {
      margin: 0;
    }
    .state__action {
      align-self: flex-start;
      margin-top: var(--space-2);
    }
    .state--loading,
    .state--empty,
    .state--info {
      border-style: dashed;
      align-items: center;
    }
    .state--success {
      background: var(--color-success-100);
      border-color: var(--color-success-700);
      border-style: solid;
    }
    .state--error {
      background: var(--color-danger-100);
      border-color: var(--color-danger-700);
      border-style: solid;
    }
    .state--error .state__message,
    .state--error .state__title {
      color: #8f1d18;
    }
    .state__spinner {
      width: 2rem;
      height: 2rem;
      flex: 0 0 auto;
      border: 3px solid var(--color-primary-100);
      border-top-color: var(--color-primary-700);
      border-radius: 50%;
      animation: state-spin 900ms linear infinite;
    }
    @keyframes state-spin {
      to {
        transform: rotate(360deg);
      }
    }
    @media (prefers-reduced-motion: reduce) {
      .state__spinner {
        animation-duration: 3s;
      }
    }
  `,
})
export class UiStateBlockComponent {
  readonly kind = input<UiStateKind>('info');
  readonly title = input<string | null>(null);
  readonly message = input.required<string>();
  readonly actionLabel = input<string | null>(null);
  readonly action = output<void>();

  protected role(): 'status' | 'alert' {
    return this.kind() === 'error' ? 'alert' : 'status';
  }

  protected ariaLive(): 'polite' | 'assertive' {
    return this.kind() === 'error' ? 'assertive' : 'polite';
  }
}
