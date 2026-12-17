"""Tests for the institutional JWT authentication (TSK-19).

Covers the acceptance criteria:

1. Invalid credentials, an inactive account and a nonexistent account all
   answer with the same generic message.
2. The refresh token rotates on every use and the logout revokes the
   current one; reusing a consumed token is rejected together with its
   replacement chain.
3. Roles and account status are re-read from PostgreSQL on every request;
   the ``roles`` claim of the JWT never authorizes by itself.
"""

from __future__ import annotations

import base64
import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher, make_password
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.users.models import LoginAttempt
from apps.users.models import RefreshToken as RefreshTokenRecord
from apps.users.models import RevocationReason, Role, User, UserRole
from apps.users.services import auth
from apps.users.services.auth import GENERIC_AUTH_MESSAGE

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/login/"
REFRESH_URL = "/api/v1/auth/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
ME_URL = "/api/v1/auth/me/"
PASSWORD = "institucional-123"
WRONG_PASSWORD = "contrasena-equivocada"
COOKIE = settings.REFRESH_COOKIE_NAME
FOREIGN_EMAILS = ("a.lopez@gmail.com", "a.lopez@dev.unl.edu.ec", "a.lopez@unl.edu.ec.com")
DECISION_CASES = (
    pytest.param("A.LOPEZ@UNL.EDU.EC", PASSWORD, 200, id="correo-mayusculas"),
    pytest.param("  a.lopez@unl.edu.ec  ", PASSWORD, 200, id="correo-con-espacios"),
    pytest.param("a.lopez@unl.edu.ec", WRONG_PASSWORD, 401, id="contrasena-incorrecta"),
    pytest.param("a.lopez", PASSWORD, 401, id="usuario-editorial"),
    pytest.param("INST-1001", PASSWORD, 401, id="id-institucional"),
    pytest.param("no.existe@unl.edu.ec", PASSWORD, 401, id="correo-inexistente"),
    pytest.param("no.existe", PASSWORD, 401, id="usuario-inexistente"),
    *(pytest.param(email, PASSWORD, 401, id=email) for email in FOREIGN_EMAILS),
    pytest.param("@", PASSWORD, 401, id="solo-arroba"),
    pytest.param("@unl.edu.ec", PASSWORD, 401, id="sin-parte-local"),
    pytest.param("ana@", PASSWORD, 401, id="sin-dominio"),
    pytest.param("ana@@unl.edu.ec", PASSWORD, 401, id="dos-arrobas"),
)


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
    return User.objects.create_user(password=PASSWORD, **payload)


def assign_roles(user: User, *codes: str) -> User:
    """Seed the role catalog and assign active roles."""
    call_command("seed_roles", verbosity=0)
    for code in codes:
        UserRole.objects.create(user=user, role=Role.objects.get(code=code))
    return user


def login_attempt(client, identifier: str, password: str = PASSWORD):
    return client.post(
        LOGIN_URL, {"identifier": identifier, "password": password}, format="json"
    )


def login_client(identifier: str, password: str = PASSWORD):
    """Log in through the real endpoint and return the authenticated client."""
    client = APIClient()
    response = login_attempt(client, identifier, password)
    assert response.status_code == 200
    return client, response


def assert_generic_rejection(response, reference):
    assert response.status_code == reference.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID"
    assert response.json()["error"]["message"] == GENERIC_AUTH_MESSAGE

    body = json.loads(response.content)
    reference_body = json.loads(reference.content)
    assert body["meta"].pop("request_id") == response["X-Request-ID"]
    assert reference_body["meta"].pop("request_id") == reference["X-Request-ID"]
    assert body == reference_body
    assert {
        name: value for name, value in response.items() if name.lower() != "x-request-id"
    } == {
        name: value for name, value in reference.items() if name.lower() != "x-request-id"
    }


def decode_payload(token: str) -> dict:
    """Decode the payload of a JWT without verifying the signature."""
    segment = token.split(".")[1]
    padded = segment + "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


class LegacyPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    iterations = PBKDF2PasswordHasher.iterations // 2


def measure_login(user, identifier, password, expected_status, *, real_check):
    encode = PBKDF2PasswordHasher.encode
    check_password = User.check_password
    burn_hash = getattr(auth, "_burn_password_hash", make_password)
    costs = []
    queries_before_hash = []

    def account_selects(queries):
        return [
            query for query in queries
            if query["sql"].startswith("SELECT ") and 'FROM "users_user"' in query["sql"]
        ]

    def record_encode(hasher, raw_password, salt, iterations=None):
        queries_before_hash.append(len(account_selects(queries.captured_queries)))
        costs.append(iterations if iterations is not None else hasher.iterations)
        return encode(hasher, raw_password, salt, iterations)

    stored_password = user.password
    with (
        CaptureQueriesContext(connection) as queries,
        patch.object(User, "check_password", autospec=True, wraps=check_password,
                     side_effect=check_password) as check,
        patch.object(auth, "_burn_password_hash", create=True, wraps=burn_hash) as burn,
        patch.object(PBKDF2PasswordHasher, "encode", record_encode),
    ):
        response = login_attempt(APIClient(), identifier, password)

    assert len(account_selects(queries.captured_queries)) == 1
    assert queries_before_hash and queries_before_hash[0] == 1
    assert response.status_code == expected_status
    if expected_status == 401:
        assert response.json()["error"]["code"] == "AUTH_INVALID"
        assert sum(costs) == PBKDF2PasswordHasher.iterations
        user.refresh_from_db()
        assert user.password == stored_password

    assert (check.call_count, burn.call_count) == ((1, 0) if real_check else (0, 1))


class TestLogin:
    def test_login_returns_access_user_roles_and_sets_refresh_cookie(self) -> None:
        user = assign_roles(make_user(), "AUTHOR", "REVIEWER")
        client, response = login_client(user.email)
        body = response.json()

        assert body["access"]
        assert body["user"]["id"] == str(user.id)
        assert body["user"]["institutional_id"] == "INST-1001"
        assert body["user"]["full_name"] == "Ana López"
        assert body["roles"] == ["AUTHOR", "REVIEWER"]

        cookie = response.cookies[COOKIE]
        assert cookie["httponly"] is True
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == settings.REFRESH_COOKIE_PATH
        if settings.COOKIE_SECURE:
            assert cookie["secure"] is True

        assert (
            RefreshTokenRecord.objects.filter(
                user=user, revoked_at__isnull=True
            ).count()
            == 1
        )

    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
    @pytest.mark.parametrize("roles", [("AUTHOR",), ("REVIEWER",), ("AUTHOR", "REVIEWER")])
    @pytest.mark.parametrize("identifier,password,expected_status", DECISION_CASES)
    def test_editorial_login_decision(self, roles, identifier, password, expected_status) -> None:
        email = identifier if identifier in FOREIGN_EMAILS else "a.lopez@unl.edu.ec"
        user = assign_roles(make_user(email=email), *roles)
        response = login_attempt(APIClient(), identifier, password)
        assert response.status_code == expected_status
        if expected_status == 200:
            assert response.json()["user"]["id"] == str(user.id)
            return

        normalized = identifier.strip().lower()
        assert not LoginAttempt.objects.get(identifier=normalized).successful
        event = AuditLog.objects.get(action="LOGIN", request_id=response["X-Request-ID"])
        assert event.result == AuditLog.Result.FAILURE
        assert event.details["identifier"] == normalized

        reference = login_attempt(APIClient(), "a.lopez@unl.edu.ec", WRONG_PASSWORD)
        assert_generic_rejection(response, reference)

    @pytest.mark.parametrize("identifier,password,expected_status", DECISION_CASES)
    def test_login_cost_by_identifier(self, identifier, password, expected_status) -> None:
        email = identifier if identifier in FOREIGN_EMAILS else "a.lopez@unl.edu.ec"
        user = assign_roles(make_user(email=email), "AUTHOR")
        real_check = expected_status == 200 or password == WRONG_PASSWORD
        measure_login(user, identifier, password, expected_status, real_check=real_check)

    @pytest.mark.parametrize("is_active,password,expected_status", [
        (True, WRONG_PASSWORD, 401),
        (True, PASSWORD, 200),
        (False, PASSWORD, 401),
    ])
    def test_login_cost_with_legacy_password(self, is_active, password, expected_status) -> None:
        user = assign_roles(make_user(is_active=is_active), "AUTHOR")
        legacy_password = make_password(PASSWORD, hasher=LegacyPBKDF2PasswordHasher())
        user.password = legacy_password
        user.save(update_fields=["password"])

        measure_login(user, user.email, password, expected_status, real_check=is_active)

        if expected_status == 200:
            user.refresh_from_db()
            assert user.password != legacy_password
            assert PBKDF2PasswordHasher().decode(user.password)["iterations"] == (
                PBKDF2PasswordHasher.iterations
            )

    def test_login_cost_with_unusable_password(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        user.set_unusable_password()
        user.save(update_fields=["password"])

        measure_login(user, user.email, PASSWORD, 401, real_check=False)

    @pytest.mark.parametrize("allowed", [True, False])
    def test_admin_login_methods_follow_setting(self, allowed) -> None:
        user = assign_roles(make_user(), "ADMIN")
        with override_settings(ADMIN_ALLOW_USERNAME_LOGIN=allowed):
            _, email_response = login_client(user.email)
            assert email_response.json()["roles"] == ["ADMIN"]

            response = login_attempt(APIClient(), f"  {user.username.upper()}  ")
            if allowed:
                assert response.status_code == 200
                assert response.json()["user"]["id"] == str(user.id)
            else:
                reference = login_attempt(APIClient(), user.email, WRONG_PASSWORD)
                assert_generic_rejection(response, reference)

    @override_settings(ADMIN_ALLOW_USERNAME_LOGIN=True)
    @pytest.mark.parametrize("retired", ["assignment", "role"])
    def test_admin_author_username_login_rereads_active_roles(self, retired) -> None:
        user = assign_roles(make_user(), "ADMIN", "AUTHOR")
        _, response = login_client(user.username)
        assert set(response.json()["roles"]) == {"ADMIN", "AUTHOR"}
        if retired == "assignment":
            UserRole.objects.filter(user=user, role__code="ADMIN").update(
                is_active=False, revoked_at=timezone.now()
            )
        else:
            Role.objects.filter(code="ADMIN").update(is_active=False)
        response = login_attempt(APIClient(), user.username)
        reference = login_attempt(APIClient(), user.email, WRONG_PASSWORD)
        assert_generic_rejection(response, reference)

    @pytest.mark.parametrize("allowed,active,role_state,password,expected_status", [
        (True, True, "active", PASSWORD, 200),
        (True, True, "active", WRONG_PASSWORD, 401),
        (True, False, "active", PASSWORD, 401),
        (True, True, "assignment_retired", PASSWORD, 401),
        (True, True, "role_inactive", PASSWORD, 401),
        (False, True, "active", PASSWORD, 401),
        (False, True, "active", WRONG_PASSWORD, 401),
    ])
    @pytest.mark.parametrize("legacy", [False, True])
    def test_admin_username_login_cost(
        self, allowed, active, role_state, password, expected_status, legacy
    ) -> None:
        user = assign_roles(make_user(is_active=active), "ADMIN", "AUTHOR")
        if role_state == "assignment_retired":
            UserRole.objects.filter(user=user, role__code="ADMIN").update(
                is_active=False, revoked_at=timezone.now()
            )
        if role_state == "role_inactive":
            Role.objects.filter(code="ADMIN").update(is_active=False)
        if legacy:
            user.password = make_password(PASSWORD, hasher=LegacyPBKDF2PasswordHasher())
            user.save(update_fields=["password"])

        with override_settings(ADMIN_ALLOW_USERNAME_LOGIN=allowed):
            measure_login(
                user, user.username.upper(), password, expected_status,
                real_check=allowed and active and role_state == "active",
            )

    @pytest.mark.parametrize("allowed", [True, False])
    def test_admin_email_login_cost(self, allowed) -> None:
        user = assign_roles(make_user(), "ADMIN")
        with override_settings(ADMIN_ALLOW_USERNAME_LOGIN=allowed):
            measure_login(user, user.email, PASSWORD, 200, real_check=True)

    def test_invalid_inactive_and_unknown_answer_the_same_generic_message(self) -> None:
        active = make_user()
        inactive = make_user(
            username="b.martinez",
            institutional_id="INST-1002",
            email="b.martinez@unl.edu.ec",
            is_active=False,
        )

        cases = (
            (active.email, "contrasena-equivocada"),  # contraseña incorrecta
            (inactive.email, PASSWORD),  # cuenta inactiva
            ("no.existe@unl.edu.ec", PASSWORD),  # cuenta inexistente
        )
        messages = set()
        for identifier, password in cases:
            client = APIClient()
            response = client.post(
                LOGIN_URL,
                {"identifier": identifier, "password": password},
                format="json",
            )
            assert response.status_code == 401
            error = response.json()["error"]
            assert error["code"] == "AUTH_INVALID"
            assert error["request_id"]
            messages.add(error["message"])
        assert messages == {GENERIC_AUTH_MESSAGE}

    def test_login_without_payload_answers_400_envelope(self) -> None:
        client = APIClient()
        response = client.post(LOGIN_URL, {}, format="json")

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


class TestRefresh:
    def test_refresh_rotates_the_token_on_every_use(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, _ = login_client(user.email)
        first_token = client.cookies[COOKIE].value

        response = client.post(REFRESH_URL, format="json")
        assert response.status_code == 200
        assert response.json()["access"]

        second_token = client.cookies[COOKIE].value
        assert second_token != first_token

        # Tras la rotación queda exactamente un refresh vigente.
        assert (
            RefreshTokenRecord.objects.filter(
                user=user, revoked_at__isnull=True
            ).count()
            == 1
        )

        # El token rotado quedó revocado: reutilizarlo se rechaza.
        client.cookies[COOKIE] = first_token
        reused = client.post(REFRESH_URL, format="json")
        assert reused.status_code == 401
        assert reused.json()["error"]["code"] == "AUTH_INVALID"

        # La reutilización también revoca el reemplazo vigente (detección
        # de cadena): no queda ningún refresh vivo para esta sesión.
        assert (
            RefreshTokenRecord.objects.filter(
                user=user, revoked_at__isnull=True
            ).count()
            == 0
        )

    def test_reusing_a_rotated_token_revokes_its_replacement(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, _ = login_client(user.email)
        old_token = client.cookies[COOKIE].value

        client.post(REFRESH_URL, format="json")
        replacement = client.cookies[COOKIE].value

        # Reutilización del token consumido: 401 y el reemplazo muere con él.
        client.cookies[COOKIE] = old_token
        assert client.post(REFRESH_URL, format="json").status_code == 401

        client.cookies[COOKIE] = replacement
        assert client.post(REFRESH_URL, format="json").status_code == 401
        assert (
            RefreshTokenRecord.objects.filter(
                revoked_reason=RevocationReason.REUSE
            ).count()
            == 1
        )

    def test_refresh_without_cookie_answers_401(self) -> None:
        client = APIClient()
        response = client.post(REFRESH_URL, format="json")

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"

    def test_refresh_rejects_tokens_past_the_idle_window(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, _ = login_client(user.email)

        record = RefreshTokenRecord.objects.get(revoked_at__isnull=True)
        idle = timedelta(minutes=settings.SESSION_IDLE_MINUTES)
        record.issued_at = timezone.now() - idle - timedelta(minutes=1)
        record.save(update_fields=["issued_at"])

        response = client.post(REFRESH_URL, format="json")
        assert response.status_code == 401
        record.refresh_from_db()
        assert record.revoked_reason == RevocationReason.IDLE_TIMEOUT

    def test_refresh_rejects_a_disabled_account_even_with_valid_cookie(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, _ = login_client(user.email)

        user.is_active = False
        user.save(update_fields=["is_active"])

        response = client.post(REFRESH_URL, format="json")
        assert response.status_code == 401
        assert response.json()["error"]["message"] == GENERIC_AUTH_MESSAGE
        record = RefreshTokenRecord.objects.get(revoked_at__isnull=False)
        assert record.revoked_reason == RevocationReason.ACCOUNT_DISABLED

    def test_refresh_returns_roles_reread_from_the_database(self) -> None:
        user = assign_roles(make_user(), "AUTHOR", "REVIEWER")
        client, _ = login_client(user.email)

        UserRole.objects.filter(user=user, role__code="AUTHOR").update(
            is_active=False, revoked_at=timezone.now()
        )

        response = client.post(REFRESH_URL, format="json")
        assert response.status_code == 200
        assert response.json()["roles"] == ["REVIEWER"]


class TestLogout:
    def test_logout_revokes_the_current_refresh_and_clears_the_cookie(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, login_response = login_client(user.email)
        access = login_response.json()["access"]
        live_token = client.cookies[COOKIE].value

        response = client.post(LOGOUT_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        assert response.status_code == 204
        assert response.cookies[COOKIE].value == ""

        jti = decode_payload(live_token)["jti"]
        record = RefreshTokenRecord.objects.get(jti=jti)
        assert record.revoked_reason == RevocationReason.LOGOUT

        # El token revocado ya no refresca.
        client.cookies[COOKIE] = live_token
        assert client.post(REFRESH_URL, format="json").status_code == 401

    def test_logout_requires_authentication(self) -> None:
        assign_roles(make_user(), "AUTHOR")
        client = APIClient()
        response = client.post(LOGOUT_URL, format="json")

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"

    def test_logout_is_idempotent_and_keeps_the_first_reason(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, login_response = login_client(user.email)
        access = login_response.json()["access"]

        first = client.post(LOGOUT_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        second = client.post(LOGOUT_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        assert first.status_code == 204
        assert second.status_code == 204

        record = RefreshTokenRecord.objects.get()
        assert record.revoked_reason == RevocationReason.LOGOUT


class TestMe:

    def test_me_rereads_roles_from_the_database_not_from_the_claim(self) -> None:
        user = assign_roles(make_user(), "AUTHOR", "REVIEWER")
        client, login_response = login_client(user.email)
        access = login_response.json()["access"]

        # El claim del token aún dice ["AUTHOR", "REVIEWER"]...
        assert decode_payload(access)["roles"] == ["AUTHOR", "REVIEWER"]

        UserRole.objects.filter(user=user, is_active=True).update(
            is_active=False, revoked_at=timezone.now()
        )

        # ...pero /me/ lee PostgreSQL: el rol retirado ya no aparece.
        response = client.get(ME_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        assert response.status_code == 200
        body = response.json()
        assert body["roles"] == []
        assert body["navigation"] == []

    def test_me_rejects_a_session_whose_account_was_disabled(self) -> None:
        user = assign_roles(make_user(), "AUTHOR")
        client, login_response = login_client(user.email)
        access = login_response.json()["access"]

        user.is_active = False
        user.save(update_fields=["is_active"])

        response = client.get(ME_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"

    def test_me_without_token_answers_401(self) -> None:
        client = APIClient()
        response = client.get(ME_URL)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"

    def test_me_with_a_tampered_token_answers_the_generic_401(self) -> None:
        assign_roles(make_user(), "AUTHOR")
        client = APIClient()
        response = client.get(ME_URL, HTTP_AUTHORIZATION="Bearer no-es-un-jwt")

        assert response.status_code == 401
        error = response.json()["error"]
        assert error["code"] == "AUTH_INVALID"
        assert error["message"] == GENERIC_AUTH_MESSAGE
        assert error["details"] == {}
