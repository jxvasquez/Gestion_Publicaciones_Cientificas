"""Tests for the login attempt limit and login audit (TSK-20).

Covers the acceptance criteria:

1. The sixth attempt inside the fifteen-minute window answers ``429``
   with ``Retry-After`` and does not reveal whether the account exists.
2. The block expires by itself once the window has passed.
3. The audit keeps the attempted identifier, the IP and the result of
   success, failure and block — never the password.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.db.utils import IntegrityError
from django.test import override_settings
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.users.models import LoginAttempt
from apps.users.models import RefreshToken as RefreshTokenRecord
from apps.users.models import Role, User, UserRole
from apps.users.services import auth
from apps.users.services.auth import (
    GENERIC_AUTH_MESSAGE,
    LOCKED_MESSAGE,
    LOCKOUT_WINDOW,
)

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/login/"
CORRECT_PASSWORD = "institucional-123"
WRONG_PASSWORD = "secreto-equivocado-XYZ"


def make_user(**overrides):
    """Create an institutional account with defaults."""
    payload = {
        "institutional_id": "INST-1001",
        "username": "a.lopez",
        "email": "a.lopez@unl.edu.ec",
        "first_name": "Ana",
        "last_name": "López",
    }
    payload.update(overrides)
    return User.objects.create_user(password=CORRECT_PASSWORD, **payload)


def attempt(client, identifier, password, **extra):
    """One login request through the real endpoint."""
    return client.post(
        LOGIN_URL,
        {"identifier": identifier, "password": password},
        format="json",
        **extra,
    )


def give_admin_role(user):
    call_command("seed_roles", verbosity=0)
    UserRole.objects.create(user=user, role=Role.objects.get(code=Role.Code.ADMIN))


def assert_locked(response, remaining):
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "AUTH_LOCKED"
    assert response.headers["Retry-After"] == str(remaining)


@pytest.fixture
def clock():
    with freeze_time("2026-12-17 12:00:00") as frozen:
        yield frozen


class TestLoginRateLimit:
    def test_five_failures_answer_401_then_the_sixth_answers_429(self) -> None:
        user = make_user()
        client = APIClient()

        for _ in range(5):
            response = attempt(client, user.email, WRONG_PASSWORD)
            assert response.status_code == 401
            assert response.json()["error"]["message"] == GENERIC_AUTH_MESSAGE

        # Sexto intento dentro de la ventana: bloqueado con 429.
        sixth = attempt(client, user.email, CORRECT_PASSWORD)
        assert sixth.status_code == 429
        error = sixth.json()["error"]
        assert error["code"] == "AUTH_LOCKED"
        assert error["message"] == LOCKED_MESSAGE
        retry_after = int(sixth.headers["Retry-After"])
        assert 0 < retry_after <= int(LOCKOUT_WINDOW.total_seconds())

    def test_blocked_identifier_does_not_reveal_whether_the_account_exists(self) -> None:
        # Cuenta real bloqueada: 429 incluso con la contraseña CORRECTA,
        # porque el bloqueo se comprueba antes de validar credenciales.
        user = make_user()
        client = APIClient()
        for _ in range(5):
            attempt(client, user.email, WRONG_PASSWORD)
        real = attempt(client, user.email, CORRECT_PASSWORD)
        assert real.status_code == 429

        # Identificador inexistente golpeado igual: misma respuesta.
        ghost_client = APIClient()
        for _ in range(5):
            attempt(ghost_client, "cuenta.fantasma@unl.edu.ec", WRONG_PASSWORD)
        ghost = attempt(ghost_client, "cuenta.fantasma@unl.edu.ec", CORRECT_PASSWORD)
        assert ghost.status_code == 429
        assert ghost.json()["error"]["code"] == real.json()["error"]["code"]
        assert ghost.json()["error"]["message"] == real.json()["error"]["message"]

    def test_the_lock_expires_by_itself_when_the_window_passes(self, clock) -> None:
        user = make_user()
        client = APIClient()
        for _ in range(5):
            attempt(client, user.email, WRONG_PASSWORD)

        clock.tick(timedelta(minutes=14, seconds=59))
        assert_locked(attempt(client, user.email, CORRECT_PASSWORD), 1)
        clock.tick(timedelta(seconds=2))
        response = attempt(client, user.email, CORRECT_PASSWORD)
        assert response.status_code == 200
        assert response.json()["user"]["id"] == str(user.id)

    def test_blocked_attempts_do_not_extend_the_lock(self) -> None:
        user = make_user()
        client = APIClient()
        for _ in range(5):
            attempt(client, user.email, WRONG_PASSWORD)
        for _ in range(3):
            assert attempt(client, user.email, CORRECT_PASSWORD).status_code == 429

        # Los intentos rechazados por el bloqueo no cuentan como fallos
        # nuevos: el candado caduca exactamente con la ventana.
        assert LoginAttempt.objects.count() == 5

    def test_the_limit_counts_identifiers_case_insensitively(self) -> None:
        user = make_user()
        client = APIClient()
        statuses = []
        for identifier in (user.email.upper(), user.email, user.email.upper()):
            statuses.append(attempt(client, identifier, WRONG_PASSWORD).status_code)
        for identifier in (user.email, user.email.upper(), user.email):
            statuses.append(attempt(client, identifier, WRONG_PASSWORD).status_code)

        assert statuses == [401, 401, 401, 401, 401, 429]


class TestUsernameRateLimit:
    @pytest.fixture(autouse=True)
    def enable_emergency_access(self, settings):
        settings.ADMIN_ALLOW_USERNAME_LOGIN = True
        settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

    @pytest.mark.parametrize("known_account", [True, False])
    def test_username_locks_on_fourth_attempt_and_expires(self, known_account, clock) -> None:
        user = make_user()
        give_admin_role(user)
        username = user.username if known_account else "cuenta.fantasma"
        client = APIClient()

        for identifier in (username, f" {username.upper()} ", username):
            assert attempt(client, identifier, WRONG_PASSWORD).status_code == 401

        clock.tick(timedelta(minutes=1))
        with patch.object(auth, "authenticate_by_identifier", wraps=auth.authenticate_by_identifier) as check:
            assert_locked(attempt(client, username, CORRECT_PASSWORD), 29 * 60)
            clock.tick(timedelta(minutes=28, seconds=59))
            assert_locked(attempt(client, username, CORRECT_PASSWORD), 1)
        check.assert_not_called()
        assert LoginAttempt.objects.filter(identifier=username, successful=False).count() == 3

        clock.tick(timedelta(seconds=2))
        response = attempt(client, username, CORRECT_PASSWORD)
        assert response.status_code == (200 if known_account else 401)

    def test_username_ip_uses_trusted_address_and_counts_only_usernames(self, clock) -> None:
        user = make_user()
        give_admin_role(user)
        client = APIClient()
        source_ip = "192.0.2.1"
        other_ip = "192.0.2.2"

        for _ in range(4):
            assert attempt(
                client, user.email, WRONG_PASSWORD, HTTP_X_REAL_IP=source_ip,
            ).status_code == 401
        for index in range(10):
            assert attempt(
                client, f"desconocido-{index}", WRONG_PASSWORD,
                HTTP_X_REAL_IP=source_ip, HTTP_X_FORWARDED_FOR=f"203.0.113.{index + 1}",
            ).status_code == 401

        clock.tick(timedelta(minutes=1))
        assert_locked(attempt(
            client, user.username, CORRECT_PASSWORD,
            HTTP_X_REAL_IP=source_ip, HTTP_X_FORWARDED_FOR=other_ip,
        ), 29 * 60)
        assert attempt(
            client, user.username, CORRECT_PASSWORD,
            HTTP_X_REAL_IP=other_ip, HTTP_X_FORWARDED_FOR=source_ip,
        ).status_code == 200
        assert attempt(
            client, user.email, CORRECT_PASSWORD, HTTP_X_REAL_IP=source_ip,
        ).status_code == 200

        clock.tick(timedelta(minutes=28, seconds=59))
        assert_locked(attempt(
            client, user.username, CORRECT_PASSWORD, HTTP_X_REAL_IP=source_ip,
        ), 1)
        assert LoginAttempt.objects.filter(
            ip_address=source_ip, successful=False,
        ).exclude(identifier__contains="@").count() == 10
        clock.tick(timedelta(seconds=2))
        assert attempt(
            client, user.username, CORRECT_PASSWORD, HTTP_X_REAL_IP=source_ip,
        ).status_code == 200

    @pytest.mark.parametrize("identifier_offset,remaining", [(-1, 28 * 60), (1, 29 * 60)])
    def test_uses_the_later_expiration_when_both_rules_apply(
        self, identifier_offset, remaining, clock
    ) -> None:
        source_ip = "192.0.2.1"
        client = APIClient()
        start = timezone.now()
        for index in range(10):
            assert attempt(
                client, f"desconocido-{index}", WRONG_PASSWORD, HTTP_X_REAL_IP=source_ip,
            ).status_code == 401
        clock.move_to(start + timedelta(minutes=identifier_offset))
        for _ in range(3):
            assert attempt(
                client, "otro-usuario", WRONG_PASSWORD, HTTP_X_REAL_IP="192.0.2.2",
            ).status_code == 401
        clock.move_to(start + timedelta(minutes=2))
        assert_locked(attempt(
            client, "otro-usuario", CORRECT_PASSWORD, HTTP_X_REAL_IP=source_ip,
        ), remaining)

    @freeze_time("2026-12-17 12:00:00")
    def test_ip_rule_requires_a_trusted_address(self) -> None:
        client = APIClient()
        for index in range(11):
            assert attempt(
                client, f"desconocido-{index}", WRONG_PASSWORD,
                REMOTE_ADDR="", HTTP_X_FORWARDED_FOR="203.0.113.9",
            ).status_code == 401
        assert LoginAttempt.objects.filter(ip_address__isnull=True).count() == 11


class TestLoginAudit:
    @override_settings(
        ADMIN_ALLOW_USERNAME_LOGIN=True,
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    )
    @pytest.mark.parametrize("field,method,max_failures", [
        ("email", "institutional_email", 5),
        ("username", "username_breakglass", 3),
    ])
    def test_success_failure_and_block_are_audited_with_ip_and_result(
        self, field, method, max_failures
    ) -> None:
        user = make_user()
        give_admin_role(user)
        identifier = getattr(user, field)
        client = APIClient()
        extra = {
            "HTTP_X_FORWARDED_FOR": "192.0.2.9",
            "HTTP_X_REAL_IP": "192.0.2.10",
            "HTTP_USER_AGENT": "pytest-agent",
        }

        assert attempt(client, identifier, CORRECT_PASSWORD, **extra).status_code == 200
        for _ in range(max_failures):
            assert attempt(client, identifier, WRONG_PASSWORD, **extra).status_code == 401

        successes = AuditLog.objects.filter(
            action="LOGIN", result=AuditLog.Result.SUCCESS
        )
        failures = AuditLog.objects.filter(
            action="LOGIN", result=AuditLog.Result.FAILURE
        )
        denials = AuditLog.objects.filter(
            action="LOGIN", result=AuditLog.Result.DENIED
        )

        assert successes.count() == 1
        assert successes.first().actor_id == user.id
        assert failures.count() == max_failures
        for entry in [successes.get(), *failures]:
            assert entry.details == {"identifier": identifier, "login_method": method}

        blocked = attempt(client, identifier, CORRECT_PASSWORD, **extra)
        assert blocked.status_code == 429
        assert denials.count() == 1
        assert "Límite de intentos" in denials.first().reason
        assert denials.get().details == {
            "identifier": identifier, "login_method": method,
            "retry_after": int(blocked.headers["Retry-After"]),
        }

        for entry in AuditLog.objects.filter(action="LOGIN"):
            assert entry.ip_address == "192.0.2.9"
            assert entry.user_agent == "pytest-agent"
            assert entry.request_id

    def test_attempts_and_audit_never_store_the_password(self) -> None:
        user = make_user()
        client = APIClient()
        attempt(client, user.email, WRONG_PASSWORD)
        attempt(client, user.email, CORRECT_PASSWORD)

        assert LoginAttempt.objects.count() == 2
        for row in LoginAttempt.objects.all():
            values = [
                str(getattr(row, field.name) or "")
                for field in LoginAttempt._meta.fields
            ]
            for value in values:
                assert CORRECT_PASSWORD not in value
                assert WRONG_PASSWORD not in value

        for entry in AuditLog.objects.all():
            blob = str(entry.details) + (entry.reason or "") + (entry.user_agent or "")
            assert CORRECT_PASSWORD not in blob
            assert WRONG_PASSWORD not in blob

    @pytest.mark.parametrize("real_ip", ["192.0.2.1", ""])
    def test_attempt_registry_keeps_identifier_result_and_trusted_ip(self, real_ip) -> None:
        user = make_user()
        client = APIClient()
        attempt(
            client, user.email.upper(), WRONG_PASSWORD,
            HTTP_X_FORWARDED_FOR="203.0.113.5", HTTP_X_REAL_IP=real_ip,
            REMOTE_ADDR="192.0.2.2",
        )
        attempt(client, user.email, CORRECT_PASSWORD)

        failed, ok = LoginAttempt.objects.order_by("id")
        assert failed.identifier == user.email  # clave normalizada
        assert failed.successful is False
        assert failed.ip_address == (real_ip or "192.0.2.2")
        assert ok.successful is True

    def test_audit_unavailable_answers_503_and_issues_no_session(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        user = make_user()

        def broken_save(*args, **kwargs):
            raise IntegrityError("simulated audit write failure")

        monkeypatch.setattr(AuditLog, "save", broken_save)

        client = APIClient()
        response = attempt(client, user.email, CORRECT_PASSWORD)

        assert response.status_code == 503
        assert response.json()["error"]["code"] == "AUDIT_UNAVAILABLE"
        # Falla cerrado: la transacción se revierte por completo.
        assert RefreshTokenRecord.objects.count() == 0
        assert LoginAttempt.objects.count() == 0
