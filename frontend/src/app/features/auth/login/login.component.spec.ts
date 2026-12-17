import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { provideRouter } from '@angular/router';

import { AuthService } from '../../../core/auth/auth.service';
import { AuthStore } from '../../../core/auth/auth.store';
import { API_BASE_URL } from '../../../core/http/api-base-url.token';
import { LoginComponent } from './login.component';
import { errorEnvelope } from '../../../core/testing/api-envelope.fixtures';

const SESSION = {
  access: 'access-1',
  user: {
    id: 'uuid-1',
    institutional_id: 'INST-0001',
    username: 'a.lopez',
    email: 'a.lopez@unl.edu.ec',
    first_name: 'Ana',
    last_name: 'López',
    full_name: 'Ana López',
  },
  roles: ['AUTHOR'],
};

const envelope = (code: string, message: string) => errorEnvelope(code, message, {}, 'rid-1');

describe('LoginComponent', () => {
  let httpMock: HttpTestingController;
  let store: AuthStore;

  const render = async () => {
    const fixture = TestBed.createComponent(LoginComponent);
    await fixture.whenStable();
    return fixture;
  };

  const fillAndSubmit = async (
    fixture: { componentInstance: LoginComponent; nativeElement: HTMLElement },
    identifier = SESSION.user.email,
    password = 'institucional-123',
  ) => {
    const component = fixture.componentInstance;
    component.form.controls.identifier.setValue(identifier);
    component.form.controls.password.setValue(password);
    component.submit();
    await Promise.resolve();
  };

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'login', component: LoginComponent },
          { path: 'app/dashboard', children: [] },
          { path: 'app/author/manuscripts', children: [] },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: '/api/v1/' },
      ],
    });
    httpMock = TestBed.inject(HttpTestingController);
    store = TestBed.inject(AuthStore);
  });

  it('muestra un error genérico del envelope ante credenciales inválidas', async () => {
    const fixture = await render();
    await fillAndSubmit(fixture, SESSION.user.email, 'contrasena-mala');
    const element = fixture.nativeElement as HTMLElement;

    httpMock
      .expectOne('/api/v1/auth/login/')
      .flush(envelope('AUTH_INVALID', 'Credenciales institucionales inválidas.'), {
        status: 401,
        statusText: 'Unauthorized',
      });
    await fixture.whenStable();

    const globalError = element.querySelector('.login__error--global');
    expect(globalError?.textContent).toContain('Credenciales institucionales inválidas.');
    // El mensaje no revela si la cuenta existe: mismo texto para
    // cualquier causa.
    expect(globalError?.textContent).not.toContain('no existe');
    expect(store.isAuthenticated()).toBe(false);
  });

  it('un login válido abre la sesión y lleva al panel unificado', async () => {
    const fixture = await render();

    await fillAndSubmit(fixture);
    httpMock.expectOne('/api/v1/auth/login/').flush(SESSION);
    await fixture.whenStable();

    expect(store.isAuthenticated()).toBe(true);
    expect(TestBed.inject(Router).url).toBe('/app/dashboard');
  });

  it('respeta returnUrl cuando es una ruta interna segura', async () => {
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/login?returnUrl=%2Fapp%2Fauthor%2Fmanuscripts');
    const fixture = await render();

    await fillAndSubmit(fixture);
    httpMock.expectOne('/api/v1/auth/login/').flush(SESSION);
    await fixture.whenStable();

    expect(router.url).toBe('/app/author/manuscripts');
  });

  it('ignora returnUrl externos y lleva al panel', async () => {
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/login?returnUrl=https%3A%2F%2Fevil.example');
    const fixture = await render();

    await fillAndSubmit(fixture);
    httpMock.expectOne('/api/v1/auth/login/').flush(SESSION);
    await fixture.whenStable();

    expect(router.url).toBe('/app/dashboard');
  });

  it('el bloqueo temporal (429) muestra la espera del Retry-After', async () => {
    const fixture = await render();
    await fillAndSubmit(fixture);
    const element = fixture.nativeElement as HTMLElement;

    httpMock
      .expectOne('/api/v1/auth/login/')
      .flush(envelope('AUTH_LOCKED', 'Demasiados intentos fallidos. Intente de nuevo en unos minutos.'), {
        status: 429,
        statusText: 'Too Many Requests',
      });
    await fixture.whenStable();

    const globalError = element.querySelector('.login__error--global');
    expect(globalError?.textContent).toContain('Demasiados intentos fallidos');
  });

  it('asocia el rótulo y la ayuda de correo institucional con el campo', async () => {
    const fixture = await render();
    const element = fixture.nativeElement as HTMLElement;
    const input = element.querySelector<HTMLInputElement>('#identifier');

    expect(input?.labels?.[0].textContent?.trim()).toBe('Correo institucional');
    expect(input?.getAttribute('type')).toBe('text');
    expect(input?.getAttribute('inputmode')).toBe('email');
    expect(input?.getAttribute('autocomplete')).toBe('username');
    expect(input?.getAttribute('autocapitalize')).toBe('none');
    expect(input?.getAttribute('spellcheck')).toBe('false');
    expect(input?.getAttribute('aria-describedby')?.split(' ')).toContain('identifier-hint');
    expect(element.querySelector('#identifier-hint')?.textContent).toContain(
      'nombre.apellido@unl.edu.ec',
    );
  });

  it('pide el correo institucional cuando falta', async () => {
    const fixture = await render();
    const component = fixture.componentInstance;
    const element = fixture.nativeElement as HTMLElement;

    component.submit();
    await fixture.whenStable();

    expect(component.errorMessage()).toBe('');
    expect(element.querySelector('#identifier-error')?.textContent?.trim()).toBe(
      'Escriba su correo institucional.',
    );
    httpMock.verify(); // sin ninguna petición
  });

  it('muestra un error para otro dominio sin llamar al servicio de acceso', async () => {
    const fixture = await render();
    const login = vi.spyOn(TestBed.inject(AuthService), 'login');
    const element = fixture.nativeElement as HTMLElement;

    await fillAndSubmit(fixture, 'ana@gmail.com');
    await fixture.whenStable();

    expect(login).not.toHaveBeenCalled();
    expect(element.querySelector('#identifier-error')?.textContent?.trim()).toBe(
      'Use su correo institucional (@unl.edu.ec).',
    );
    expect(element.querySelector('#identifier')?.getAttribute('aria-describedby')?.split(' '))
      .toEqual(['identifier-hint', 'identifier-error']);
    httpMock.verify();
  });

  it.each(['ANA.LOPEZ@UNL.EDU.EC', 'adriana.paredes'])('envía %s recortado', async (identifier) => {
    const fixture = await render();

    await fillAndSubmit(fixture, `  ${identifier}  `);

    const request = httpMock.expectOne('/api/v1/auth/login/');
    expect(request.request.body.identifier).toBe(identifier);
    request.flush(SESSION);
    await fixture.whenStable();
  });

  it('no existe ninguna pantalla de selección de rol', async () => {
    const fixture = await render();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('select')).toBeNull();
    expect(element.textContent).not.toContain('Seleccione rol');
  });
});
