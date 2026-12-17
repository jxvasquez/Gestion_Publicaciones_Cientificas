"""Generación de correos institucionales y reservas de identificadores (FR-008 a FR-012)."""

import pytest

from apps.users.models import User
from apps.users.services import provisioning

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(("first", "last", "variants"), [
    ("Jostin Xavier", "Vásquez Castillo", [
        "jostin.vasquez", "jostin.x.vasquez", "jostin.vasquez.c", "jostin.x.vasquez.c",
        "jostin.x.vasquez.c2", "jostin.x.vasquez.c3",
    ]),
    ("María de los Ángeles", "Ñáñez de la Torre", [
        "maria.nanez", "maria.a.nanez", "maria.nanez.t", "maria.a.nanez.t", "maria.a.nanez.t2",
    ]),
    ("Elena", "Autora y Revisora", ["elena.autora", "elena.autora.r", "elena.autora.r2"]),
    ("Ana", "De la Cruz", ["ana.delacruz", "ana.delacruz2"]),
    ("Juan José", "O'Neil Müller", [
        "juan.oneil", "juan.j.oneil", "juan.oneil.m", "juan.j.oneil.m", "juan.j.oneil.m2",
    ]),
    ("Ana María", "López", ["ana.lopez", "ana.m.lopez", "ana.m.lopez2"]),
    ("Ana", "López", ["ana.lopez", "ana.lopez2"]),
    ("  GÜIRACOCHA\tJosé  Luis ", " PÉREZ-RUIZ e  Íñiguez Núñez ", [
        "guiracocha.perezruiz", "guiracocha.j.perezruiz", "guiracocha.perezruiz.i",
        "guiracocha.j.perezruiz.i", "guiracocha.j.perezruiz.i2",
    ]),
    ("Nu\u0301n\u0303ez", "VAN der Meer del", ["nunez.vandermeer", "nunez.vandermeer.d"]),
    ("De", "Müller", ["de.muller"]),
    ("Ana-123", "Ló!pez", ["ana.lopez"]),
])
def test_first_free_variant_in_order(first, last, variants):
    for index, local_part in enumerate(variants):
        expected = f"{local_part}@unl.edu.ec"
        assert provisioning.generate_institutional_email(first, last) == expected
        assert provisioning.generate_institutional_email(first, last) == expected
        User.objects.create(institutional_id=f"ID-{index}", username=local_part, email=expected)


@pytest.mark.parametrize("particle", [
    "de", "del", "la", "las", "los", "da", "das", "do", "dos", "di", "du", "van", "von", "der", "den",
])
def test_particle_joins_the_following_word(particle):
    email = provisioning.generate_institutional_email("Ana", f"{particle} Torre")
    assert email == f"ana.{particle}torre@unl.edu.ec"


@pytest.mark.parametrize("reserved", [
    {"email": "ANA.LOPEZ@UNL.EDU.EC"},
    {"username": "ANA.LOPEZ"},
    {"institutional_id": "ANA.LOPEZ"},
    {"email": "ana.lopez@unl.edu.ec", "is_active": False},
])
def test_other_accounts_reserve_each_identifier_independently(reserved):
    data = {"institutional_id": "ID-1", "username": "otra", "email": "otra@dev.unl.edu.ec"}
    User.objects.create(**{**data, **reserved})

    assert provisioning.generate_institutional_email("Ana", "López") == "ana.lopez2@unl.edu.ec"


@pytest.mark.parametrize(("first", "last"), [
    ("", "López"), ("Ana", "   "), ("123 !", "López"), ("Ana", "王"), ("y e", "López"),
    ("a" * 59, "López"),
])
def test_missing_components_or_oversized_local_part_require_explicit_email(first, last):
    with pytest.raises(provisioning.ProvisioningError, match="--email"):
        provisioning.generate_institutional_email(first, last)


def test_local_part_limit_includes_the_suffix():
    first = "a" * 58
    address = f"{first}.lopez@unl.edu.ec"
    assert provisioning.generate_institutional_email(first, "López") == address
    User.objects.create(institutional_id="ID-1", username="otra", email=address)

    with pytest.raises(provisioning.ProvisioningError, match="--email"):
        provisioning.generate_institutional_email(first, "López")
