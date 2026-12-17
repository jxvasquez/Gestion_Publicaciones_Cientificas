"""Alta de cuentas sin Django Admin: servicio y comandos (D-31)."""

from __future__ import annotations

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.users.management.commands.seed_dev_users import DEV_USERS
from apps.users.models import ReviewerProfile, Role, User, UserRole
from apps.users.services import provisioning
from apps.users.services.provisioning import ProvisioningError, provision_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def roles(db) -> None:
    call_command("seed_roles", verbosity=0)


def create(**overrides) -> str:
    out = StringIO()
    options = {"first_name": "Ana", "last_name": "Autora", "email": "ana@unl.edu.ec", "roles": ["AUTHOR"], **overrides}
    call_command("create_user", options.pop("identifier", "ana"), stdout=out, **options)
    return out.getvalue()


def login(identifier: str, password: str):
    return APIClient().post("/api/v1/auth/login/", {"identifier": identifier, "password": password}, format="json")


class TestProvisionUser:
    def test_generated_email_does_not_retry_an_unrelated_integrity_error(self):
        existing = User.objects.create(
            institutional_id="INST-1", username="otra", email="otra@unl.edu.ec",
        )
        create_account = User.objects.create

        def insert_with_existing_primary_key(**fields):
            return create_account(id=existing.pk, **fields)

        with patch.object(User.objects, "create", side_effect=insert_with_existing_primary_key) as insert:
            with pytest.raises(IntegrityError, match="users_user_pkey"):
                provision_user(
                    institutional_id="INST-2", first_name="Ana", last_name="López", roles=["AUTHOR"],
                )

        assert insert.call_count == 1
        assert list(User.objects.values_list("pk", flat=True)) == [existing.pk]
        assert not UserRole.objects.exists()

    def test_omitting_email_generates_only_for_a_new_account(self):
        options = {
            "institutional_id": "INST-1", "first_name": "Jostin Xavier",
            "last_name": "Vásquez Castillo", "roles": ["AUTHOR"],
        }
        created = provision_user(**options)
        created.user.refresh_from_db()
        assert created.created and created.email_changed_from is None
        assert (created.user.email, created.user.username) == ("jostin.vasquez@unl.edu.ec", "jostin.vasquez")

        repeated = provision_user(**{**options, "first_name": "Otro"})
        repeated.user.refresh_from_db()
        assert not repeated.created and repeated.user.pk == created.user.pk
        assert repeated.email_changed_from is None
        assert (repeated.user.email, repeated.user.username) == (created.user.email, created.user.username)

    @pytest.mark.parametrize(("username", "email"), [
        ("otra", "ana.lopez@unl.edu.ec"),
        ("ANA.LOPEZ", "otra@unl.edu.ec"),
        ("ana.lopez", "otra@unl.edu.ec"),
    ])
    def test_concurrent_insert_retries_with_the_next_variant(self, username, email):
        User.objects.create(institutional_id="INST-1", username=username, email=email)
        # Solo la primera lectura desconoce la reserva. El INSERT choca en PostgreSQL.
        is_taken = provisioning._is_taken
        with patch.object(provisioning, "_is_taken") as check:
            def stale_once(local_part, **kwargs):
                return check.call_count > 1 and is_taken(local_part, **kwargs)

            check.side_effect = stale_once
            result = provision_user(
                institutional_id="INST-2", first_name="Ana María", last_name="López", roles=["AUTHOR"],
            )

        assert (result.user.email, result.user.username) == ("ana.m.lopez@unl.edu.ec", "ana.m.lopez")
        assert User.objects.count() == 2
        assert UserRole.objects.get().user == result.user

    @pytest.mark.parametrize(("options", "attempts"), [({}, 4), ({"email": "ana.lopez@unl.edu.ec"}, 1)])
    def test_concurrent_insert_retries_at_most_three_times_only_for_generated_email(self, options, attempts):
        User.objects.create(institutional_id="INST-1", username="otra", email="ana.lopez@unl.edu.ec")
        with patch.object(provisioning, "_is_taken", return_value=False) as check:
            with pytest.raises(ProvisioningError, match="ya pertenece"):
                provision_user(
                    institutional_id="INST-2", first_name="Ana", last_name="López", roles=["AUTHOR"], **options,
                )
        assert check.call_count == attempts
        assert User.objects.count() == 1
        assert not UserRole.objects.exists()

    def test_creates_the_account_with_a_generated_password_that_logs_in(self) -> None:
        result = provision_user(institutional_id="ana", first_name="Ana", last_name="Autora",
                                email="ana@unl.edu.ec", roles=["author"])

        assert result.created and result.password and result.roles_added == ("AUTHOR",)
        assert login(result.user.email, result.password).status_code == 200

    @pytest.mark.parametrize("local_part", ["ana.lopez", "a" * 64])
    def test_explicit_email_is_normalized_and_supplies_the_username(self, local_part):
        result = provision_user(
            institutional_id="INST-ANA", first_name="Ana", last_name="López",
            email=f" {local_part.upper()}@UNL.EDU.EC ", roles=["AUTHOR"],
        )

        result.user.refresh_from_db()
        assert result.user.email == f"{local_part}@unl.edu.ec"
        assert result.user.username == local_part
        assert result.email_changed_from is None

    @pytest.mark.parametrize("email", [
        "ana@gmail.com", "ana@dev.unl.edu.ec", "ana@unl.edu.ec.com",
        "ana..lopez@unl.edu.ec", f"{'a' * 65}@unl.edu.ec",
    ])
    def test_rejects_invalid_explicit_emails_without_creating_a_user(self, email):
        with pytest.raises(ProvisioningError):
            provision_user(
                institutional_id="INST-ANA", first_name="Ana", last_name="López",
                email=email, roles=["AUTHOR"],
            )

        assert not User.objects.exists()
        assert not UserRole.objects.exists()

    @pytest.mark.parametrize(("field", "value"), [
        ("email", "ANA.LOPEZ@unl.edu.ec"),
        ("username", "ANA.LOPEZ"),
        ("institutional_id", "ANA.LOPEZ"),
    ])
    def test_rejects_explicit_email_when_the_address_or_local_part_is_taken(self, field, value):
        data = {"institutional_id": "INST-OTRA", "username": "otra", "email": "otra@unl.edu.ec"}
        data[field] = value
        other = User.objects.create(**data, is_active=False)

        with pytest.raises(ProvisioningError, match="ya pertenece"):
            provision_user(
                institutional_id="INST-ANA", first_name="Ana", last_name="López",
                email=" ana.lopez@unl.edu.ec ", roles=["AUTHOR"],
            )

        assert list(User.objects.values_list("pk", flat=True)) == [other.pk]
        assert not UserRole.objects.exists()

    @pytest.mark.parametrize(("field", "existing", "proposed"), [
        ("username", "ANA.LOPEZ", "ana.lopez"),
        ("institutional_id", "ANA.LOPEZ", "ana.lopez"),
        ("institutional_id", "İ", "i"),
    ])
    def test_rejects_a_new_id_owned_by_another_account(self, field, existing, proposed):
        data = {"institutional_id": "INST-ANA", "username": "anterior", "email": "ana.lopez@unl.edu.ec"}
        data[field] = existing
        ana = User.objects.create(**data)

        with pytest.raises(ProvisioningError):
            provision_user(
                institutional_id=proposed, first_name="Beatriz", last_name="Mora",
                email="beatriz.mora@unl.edu.ec", roles=["AUTHOR"],
            )

        assert list(User.objects.values_list("pk", flat=True)) == [ana.pk]
        assert not UserRole.objects.exists()

    def test_updates_existing_email_and_username_then_leaves_them_unchanged(self):
        previous_email = "ana@dev.unl.edu.ec"
        ana = User.objects.create(
            institutional_id="INST-ANA", username="INST-ANA", email=previous_email,
        )
        options = {
            "institutional_id": ana.institutional_id, "first_name": "Ana", "last_name": "López",
            "email": " ANA.LOPEZ@UNL.EDU.EC ", "roles": ["AUTHOR"],
        }

        updated = provision_user(**options)

        ana.refresh_from_db()
        assert not updated.created and updated.user.pk == ana.pk
        assert updated.email_changed_from == previous_email
        assert (ana.email, ana.username) == ("ana.lopez@unl.edu.ec", "ana.lopez")

        repeated = provision_user(**options)

        ana.refresh_from_db()
        assert not repeated.created and repeated.roles_added == ()
        assert repeated.email_changed_from is None and repeated.password is None
        assert (ana.email, ana.username) == ("ana.lopez@unl.edu.ec", "ana.lopez")

    def test_a_reviewer_gets_a_profile_with_the_areas(self) -> None:
        result = provision_user(institutional_id="rosa", first_name="Rosa", last_name="R",
                                email="rosa@unl.edu.ec", roles=["REVIEWER"], areas=["Derecho"])

        profile = ReviewerProfile.objects.get(user=result.user)
        assert [a.code for a in profile.areas.all()] == ["derecho"] and profile.is_available
        assert profile.ranking_score == 100

    @pytest.mark.parametrize("bad", [["JEFE"], []])
    def test_rejects_unknown_or_missing_roles(self, bad) -> None:
        with pytest.raises(ProvisioningError):
            provision_user(institutional_id="x", first_name="X", last_name="X", email="x@unl.edu.ec", roles=bad)
        assert not User.objects.exists()

    def test_rejects_an_email_that_belongs_to_someone_else(self) -> None:
        provision_user(institutional_id="ana", first_name="Ana", last_name="A", email="ana@unl.edu.ec", roles=["AUTHOR"])

        with pytest.raises(ProvisioningError, match="ya pertenece"):
            provision_user(institutional_id="otra", first_name="O", last_name="O",
                           email="ANA@unl.edu.ec", roles=["AUTHOR"])

    def test_fails_clearly_when_the_roles_were_never_seeded(self) -> None:
        from apps.users.models import Role

        UserRole.objects.all().delete()
        Role.objects.all().delete()
        with pytest.raises(ProvisioningError, match="seed_roles"):
            provision_user(institutional_id="x", first_name="X", last_name="X", email="x@unl.edu.ec", roles=["AUTHOR"])


class TestCreateUserCommand:
    def test_reports_the_generated_login_email(self):
        out = StringIO()
        call_command(
            "create_user", "INST-1", "--first-name", "Jostin Xavier", "--last-name", "Vásquez Castillo",
            "--role", "AUTHOR", stdout=out,
        )
        assert "Cuenta creada: INST-1 · inicia sesión con jostin.vasquez@unl.edu.ec" in out.getvalue()

    def test_reports_the_previous_and_current_login_email(self):
        create()
        text = create(email="Ana.Lopez@UNL.EDU.EC")
        assert "Correo actualizado: ana@unl.edu.ec → ana.lopez@unl.edu.ec" in text
        assert "inicia sesión con ana.lopez@unl.edu.ec" in text

    def test_prints_the_generated_password_once_and_it_works(self) -> None:
        text = create()

        assert "Cuenta creada: ana" in text and "Contraseña inicial" in text
        password = text.rsplit(": ", 1)[1].strip()
        assert login(User.objects.get(institutional_id="ana").email, password).status_code == 200

    def test_with_an_explicit_password_it_does_not_print_it(self) -> None:
        text = create(password="una-clave-larga-123")

        assert "Contraseña inicial" not in text
        assert login(User.objects.get(institutional_id="ana").email, "una-clave-larga-123").status_code == 200

    def test_reports_a_domain_error_as_a_command_error(self) -> None:
        with pytest.raises(CommandError, match="Roles no válidos"):
            create(roles=["JEFE"])


class TestCheckInstitutionalEmails:
    def test_ignores_inactive_accounts_and_accounts_without_active_roles(self):
        create()
        for identifier in ("inactive", "none", "revoked", "retired"):
            user = User.objects.create(
                institutional_id=identifier, username=identifier, email=f"{identifier}@dev.unl.edu.ec",
                is_active=identifier != "inactive",
            )
            if identifier != "none":
                code = "REVIEWER" if identifier == "retired" else "AUTHOR"
                UserRole.objects.create(user=user, role=Role.objects.get(code=code), is_active=identifier != "revoked")
        Role.objects.filter(code="REVIEWER").update(is_active=False)

        with CaptureQueriesContext(connection) as queries:
            call_command("check_institutional_emails", stdout=StringIO(), stderr=StringIO())
        assert all(query["sql"].startswith("SELECT") for query in queries)

    def test_lists_active_accounts_in_order_with_roles_and_reason_without_writing(self):
        create(identifier="ID-2")
        create(identifier="ID-2", roles=["REVIEWER"])
        create(identifier="ID-1", roles=["ADMIN"], email="admin@unl.edu.ec")
        User.objects.filter(institutional_id="ID-2").update(email="ana@dev.unl.edu.ec")
        User.objects.filter(institutional_id="ID-1").update(username="anterior")
        out = StringIO()

        with CaptureQueriesContext(connection) as queries, pytest.raises(CommandError) as error:
            call_command("check_institutional_emails", stdout=out, stderr=out)

        assert error.value.returncode == 1
        assert all(query["sql"].startswith("SELECT") for query in queries)
        admin, author = out.getvalue().splitlines()
        assert "ID-1" in admin and "ADMIN" in admin and "usuario distinto de la parte local" in admin
        assert "ID-2" in author and "AUTHOR" in author and "REVIEWER" in author
        assert "correo fuera de @unl.edu.ec" in author


class TestSeedDevUsers:
    def test_declared_emails_match_the_generator_on_an_empty_database(self):
        for _, first, last, email, _ in DEV_USERS:
            assert provisioning.generate_institutional_email(first, last) == email

    def test_seed_corrects_legacy_account_without_adding_suffixes(self, settings, monkeypatch):
        settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
        monkeypatch.setenv("ALLOW_DEV_USERS", "1")
        legacy = User.objects.create(institutional_id="autor", username="autor", email="autor@dev.unl.edu.ec")
        expected = {identifier: email for identifier, _, _, email, _ in DEV_USERS}
        for _ in range(2):
            out = StringIO()
            call_command("seed_dev_users", stdout=out)
            legacy.refresh_from_db()
            assert (legacy.email, legacy.username) == ("lucia.autora@unl.edu.ec", "lucia.autora")
            assert dict(User.objects.values_list("institutional_id", "email")) == expected
            assert "Correo (inicia sesión)" in out.getvalue()

    def test_refuses_to_run_without_the_guard(self, settings, monkeypatch) -> None:
        settings.DEBUG = False
        monkeypatch.delenv("ALLOW_DEV_USERS", raising=False)

        with pytest.raises(CommandError, match="ALLOW_DEV_USERS=1"):
            call_command("seed_dev_users", stdout=StringIO())
        assert not User.objects.exists()


    def test_repeating_it_resets_the_password_without_duplicating(self, monkeypatch) -> None:
        monkeypatch.setenv("ALLOW_DEV_USERS", "1")
        call_command("seed_dev_users", stdout=StringIO())
        call_command("seed_dev_users", "--password", "Otra-clave-9", stdout=StringIO())

        assert User.objects.count() == 7
        author = User.objects.get(institutional_id="autor")
        assert login(author.email, "Gpc-dev-2026").status_code == 401
        assert login(author.email, "Otra-clave-9").status_code == 200


class TestSupportOperationsDocumentedInTheRunbook:
    """Las dos órdenes de `manage.py shell -c` del runbook §11.2 hacen lo que dicen."""

    def test_deactivating_an_account_blocks_the_login(self) -> None:
        result = provision_user(institutional_id="ana", first_name="Ana", last_name="A",
                                email="ana@unl.edu.ec", roles=["AUTHOR"])
        assert login(result.user.email, result.password).status_code == 200

        User.objects.filter(institutional_id="ana").update(is_active=False)

        assert login(result.user.email, result.password).status_code == 401

