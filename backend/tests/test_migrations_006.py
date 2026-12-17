"""Migración del acceso institucional sobre cuentas heredadas."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Q
from django.utils import timezone

pytestmark = pytest.mark.django_db(transaction=True)

OLD = [("users", "0004_academic_area_ranking")]
NEW = [("users", "0005_institutional_email_login")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps.get_model("users", "User")


@pytest.fixture
def old_user():
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        yield migrate(OLD)
    finally:
        migrate(latest)


def test_normalizes_emails_and_synchronizes_only_the_institutional_username(old_user):
    ana = old_user.objects.create(
        institutional_id="INST-ANA", username="INST-ANA", email="Ana.Lopez@UNL.edu.ec "
    )
    other = old_user.objects.create(
        institutional_id="INST-OTRA", username="otra", email="Otra@Example.org "
    )

    User = migrate(NEW)

    ana, other = User.objects.get(pk=ana.pk), User.objects.get(pk=other.pk)
    assert (ana.email, ana.username) == ("ana.lopez@unl.edu.ec", "ana.lopez")
    assert (other.email, other.username) == ("otra@example.org", "otra")

    with pytest.raises(IntegrityError, match="uq_user_username_lower"), transaction.atomic():
        User.objects.create(
            institutional_id="INST-NUEVA", username="ANA.LOPEZ", email="nueva@unl.edu.ec"
        )
    with connection.cursor() as cursor:
        indexes = connection.introspection.get_constraints(cursor, "users_login_attempt")
    index = indexes["idx_login_ip_time"]
    assert index["index"] and index["columns"] == ["ip_address", "attempted_at"]
    assert index["orders"] == ["ASC", "DESC"]


def test_synchronizes_in_date_order_and_leaves_occupied_usernames_alone(old_user):
    now = timezone.now()
    later = old_user.objects.create(
        institutional_id="INST-TRES", username="actual", email="ocupado@unl.edu.ec",
        date_joined=now,
    )
    earlier = old_user.objects.create(
        institutional_id="INST-DOS", username="anterior", email="liberado@unl.edu.ec",
        date_joined=now - timedelta(days=1),
    )
    oldest = old_user.objects.create(
        institutional_id="INST-UNO", username="liberado", email="libre@unl.edu.ec",
        date_joined=now - timedelta(days=2),
    )
    old_user.objects.create(
        institutional_id="INST-CUATRO", username="OCUPADO", email="externo@example.org"
    )

    User = migrate(NEW)

    assert User.objects.get(pk=oldest.pk).username == "libre"
    assert User.objects.get(pk=earlier.pk).username == "liberado"
    assert User.objects.get(pk=later.pk).username == "actual"


def test_does_not_reassign_a_username_that_remains_another_accounts_id(old_user):
    first = old_user.objects.create(
        institutional_id="ana.lopez", username="ana.lopez", email="beatriz.mora@unl.edu.ec",
        date_joined=timezone.now() - timedelta(days=1),
    )
    second = old_user.objects.create(
        institutional_id="INST-ANA", username="INST-ANA", email="ana.lopez@unl.edu.ec"
    )

    User = migrate(NEW)

    assert User.objects.get(pk=first.pk).username == "beatriz.mora"
    assert User.objects.get(pk=second.pk).username == "INST-ANA"
    matches = User.objects.filter(
        Q(username__iexact="ana.lopez") | Q(institutional_id__iexact="ana.lopez")
    )
    assert list(matches.values_list("pk", flat=True)) == [first.pk]


def test_reserves_an_institutional_id_with_the_same_lowercase_value(old_user):
    old_user.objects.create(
        institutional_id="İ", username="primera", email="primera@unl.edu.ec"
    )
    other = old_user.objects.create(
        institutional_id="INST-OTRA", username="otra", email="i@unl.edu.ec"
    )

    User = migrate(NEW)

    assert User.objects.get(pk=other.pk).username == "otra"


@pytest.mark.parametrize(
    ("first", "second", "conflict"),
    [
        (("INST-1", "Ana.Lopez", "Uno@unl.edu.ec "), ("INST-2", "ana.lopez", "dos@unl.edu.ec"), "ana.lopez"),
        (("ANA.LOPEZ", "anterior", "Uno@unl.edu.ec "), ("INST-ANA", "ana.lopez", "dos@unl.edu.ec"), "ana.lopez"),
        (("ANA.LOPEZ", "anterior", "Uno@unl.edu.ec "), ("ana.lopez", "actual", "dos@unl.edu.ec"), "ana.lopez"),
        (("INST-1", "anterior", "ana.lopez@unl.edu.ec"), ("INST-2", "actual", "Ana.Lopez@UNL.edu.ec "), "ana.lopez@unl.edu.ec"),
    ],
    ids=["username", "id-username", "id", "email"],
)
def test_rejects_legacy_collisions_before_writing(old_user, first, second, conflict):
    # Los datos incompatibles se revierten antes de que la base vuelva al esquema más reciente.
    with transaction.atomic():
        for institutional_id, username, email in (first, second):
            old_user.objects.create(institutional_id=institutional_id, username=username, email=email)

        with pytest.raises(RuntimeError) as error:
            migrate(NEW)

        assert all(value in str(error.value) for value in (conflict, first[0], second[0]))
        assert set(old_user.objects.values_list("institutional_id", "username", "email")) == {
            first, second
        }
        transaction.set_rollback(True)
