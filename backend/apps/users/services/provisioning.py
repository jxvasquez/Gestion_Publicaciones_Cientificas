"""Alta de cuentas institucionales y de sus roles, sin Django Admin (D-31).

Es la única vía de provisión en producción (el Admin no se monta ahí) y la comparten el
comando de soporte ``create_user`` y el de pruebas ``seed_dev_users``. Genera o valida el correo
institucional y sincroniza su parte local con el usuario. Cada identificador
institucional y cada usuario pertenecen a una sola cuenta, sin distinguir mayúsculas.
Repetir el alta conserva la cuenta y sus roles y permite actualizar el correo o la contraseña.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import count

from django.db import IntegrityError, transaction
from django.db.models import Q, Value
from django.db.models.functions import Lower

from apps.users.models import AcademicArea, ReviewerProfile, Role, User, UserRole

INSTITUTIONAL_EMAIL_DOMAIN = "unl.edu.ec"
INSTITUTIONAL_EMAIL_PATTERN = re.compile(
    rf"^[a-z0-9]+(?:[._-][a-z0-9]+)*@{re.escape(INSTITUTIONAL_EMAIL_DOMAIN)}$"
)
MAX_LOCAL_PART = 64
MAX_EMAIL_RETRIES = 3
NAME_PARTICLES = {
    "de", "del", "la", "las", "los", "da", "das", "do", "dos", "di", "du", "van", "von", "der", "den",
}
NAME_CONJUNCTIONS = {"y", "e"}


class ProvisioningError(ValueError):
    """Datos de alta inválidos (rol desconocido, correo repetido, roles sin sembrar…)."""


def is_institutional_email(value: str) -> bool:
    """Comprueba el formato y la longitud de un correo ya normalizado."""
    return bool(INSTITUTIONAL_EMAIL_PATTERN.fullmatch(value)) and value.index("@") <= MAX_LOCAL_PART


def normalize_institutional_email(value: str) -> str:
    """Recorta y pasa a minúsculas el correo institucional explícito."""
    email = value.strip().lower()
    if not is_institutional_email(email):
        raise ProvisioningError(f"Indique un correo válido de @{INSTITUTIONAL_EMAIL_DOMAIN}.")
    return email


@dataclass(frozen=True)
class Provisioned:
    user: User
    created: bool
    #: La contraseña, solo si se fijó o generó en esta llamada (única vez que se conoce).
    password: str | None
    roles_added: tuple[str, ...]
    email_changed_from: str | None


def _identifier_owner_conflict(value: str, *, exclude_pk=None) -> bool:
    # La comparación en minúsculas aplica FR-023. iexact conserva la comparación del acceso vigente.
    key = Lower(Value(value))
    return (
        User.objects.exclude(pk=exclude_pk)
        .alias(username_key=Lower("username"), id_key=Lower("institutional_id"))
        .filter(
            Q(username_key=key)
            | Q(id_key=key)
            | Q(username__iexact=value)
            | Q(institutional_id__iexact=value)
        )
        .exists()
    )


def _is_taken(local_part: str, *, exclude_pk=None) -> bool:
    email = f"{local_part}@{INSTITUTIONAL_EMAIL_DOMAIN}"
    return (
        User.objects.filter(email__iexact=email).exclude(pk=exclude_pk).exists()
        or _identifier_owner_conflict(local_part, exclude_pk=exclude_pk)
    )


def _name_components(text: str) -> list[tuple[str, str]]:
    """Une las partículas y toma la inicial de la palabra principal."""
    components = []
    particles = []
    for word in unicodedata.normalize("NFKD", text).lower().split():
        word = re.sub("[^a-z]", "", word)
        if not word or word in NAME_CONJUNCTIONS:
            continue
        if word in NAME_PARTICLES:
            particles.append(word)
            continue
        components.append(("".join(particles) + word, word[0]))
        particles.clear()
    # Sin una palabra posterior, la última partícula cuenta como palabra propia.
    if particles:
        components.append(("".join(particles), particles[-1][0]))
    return components


def _email_candidates(first: list[tuple[str, str]], last: list[tuple[str, str]]) -> Iterator[str]:
    """Prueba las iniciales en orden y numera solo la variante más específica."""
    name, surname = first[0][0], last[0][0]
    variants = [f"{name}.{surname}"]
    if len(first) > 1:
        variants.append(f"{name}.{first[1][1]}.{surname}")
    if len(last) > 1:
        variants.append(f"{name}.{surname}.{last[1][1]}")
        if len(first) > 1:
            variants.append(f"{name}.{first[1][1]}.{surname}.{last[1][1]}")
    yield from dict.fromkeys(variants)
    for suffix in count(2):
        yield f"{variants[-1]}{suffix}"


def generate_institutional_email(first_names: str, last_names: str) -> str:
    """Devuelve el primer correo libre sin reservarlo ni modificar cuentas."""
    first = _name_components(first_names)
    last = _name_components(last_names)
    if not first or not last:
        raise ProvisioningError("Faltan letras en nombres o apellidos. Indique el correo con --email.")
    for local_part in _email_candidates(first, last):
        if len(local_part) > MAX_LOCAL_PART:
            raise ProvisioningError(
                f"La parte local supera {MAX_LOCAL_PART} caracteres. Indique el correo con --email."
            )
        if not _is_taken(local_part):
            return f"{local_part}@{INSTITUTIONAL_EMAIL_DOMAIN}"


def _resolve_areas(areas: Iterable[str]) -> list[AcademicArea]:
    """Carreras activas del catálogo por nombre o código; una desconocida es un error."""
    rows = []
    for value in dict.fromkeys(item.strip() for item in areas if item.strip()):
        area = (
            AcademicArea.objects.filter(is_active=True)
            .filter(Q(code__iexact=value) | Q(name__iexact=value))
            .first()
        )
        if area is None:
            raise ProvisioningError(f"La carrera «{value}» no existe o está inactiva.")
        rows.append(area)
    return rows


def _save_account(
    user: User | None, *, institutional_id: str, first_name: str, last_name: str, email: str | None,
) -> User:
    """Aísla cada intento de escritura para poder regenerar tras una colisión."""
    if email is None and user is not None:
        return user
    for attempt in range(MAX_EMAIL_RETRIES + 1):
        address = (
            normalize_institutional_email(email) if email is not None
            else generate_institutional_email(first_name, last_name)
        )
        local_part = address.split("@", 1)[0]
        taken_message = f"El correo {address} o su parte local ya pertenece a otra cuenta."
        if email is not None and _is_taken(local_part, exclude_pk=user.pk if user else None):
            raise ProvisioningError(taken_message)
        try:
            with transaction.atomic():
                if user is None:
                    return User.objects.create(
                        institutional_id=institutional_id, username=local_part, email=address,
                        first_name=first_name, last_name=last_name,
                    )
                if user.email != address or user.username != local_part:
                    user.email = address
                    user.username = local_part
                    user.save(update_fields=["email", "username"])
                return user
        except IntegrityError as error:
            constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
            if constraint not in {"uq_user_email_lower", "uq_user_username_lower", "users_user_username_key"}:
                raise
            if email is not None or attempt == MAX_EMAIL_RETRIES:
                raise ProvisioningError(taken_message) from error


def provision_user(
    *,
    institutional_id: str,
    first_name: str,
    last_name: str,
    email: str | None = None,
    roles: Iterable[str],
    password: str | None = None,
    areas: Iterable[str] = (),
) -> Provisioned:
    """Crea (o completa) la cuenta ``institutional_id`` con los roles indicados.

    * Cuenta nueva sin ``password``: se genera una aleatoria y se devuelve.
    * Cuenta existente sin ``password``: se conserva la que tiene.
    * Sin ``email`` se genera solo para una cuenta nueva. La existente conserva correo y usuario.
    * El correo explícito se normaliza y su parte local se guarda como ``username``.
    * ``REVIEWER`` crea además su perfil: ``areas`` son nombres o códigos de carreras activas
      del catálogo y una desconocida falla.
    """
    wanted = tuple(dict.fromkeys(role.upper() for role in roles))
    area_rows = _resolve_areas(areas)
    valid = {code for code, _ in Role.Code.choices}
    unknown = [code for code in wanted if code not in valid]
    if unknown or not wanted:
        raise ProvisioningError(
            f"Roles no válidos: {', '.join(unknown) or '(ninguno)'}. Use: {', '.join(sorted(valid))}."
        )
    catalog = {role.code: role for role in Role.objects.filter(code__in=wanted)}
    if len(catalog) != len(wanted):
        raise ProvisioningError("Faltan los roles en la base: ejecute antes `manage.py seed_roles`.")
    with transaction.atomic():
        user = User.objects.select_for_update().filter(institutional_id=institutional_id).first()
        created = user is None
        if created and _identifier_owner_conflict(institutional_id):
            raise ProvisioningError(f"El identificador {institutional_id} ya pertenece a otra cuenta.")

        previous_email = user.email if user else None
        user = _save_account(
            user, institutional_id=institutional_id, first_name=first_name, last_name=last_name, email=email,
        )
        email_changed_from = previous_email if user.email != previous_email else None

        secret = password if password is not None else (secrets.token_urlsafe(12) if created else None)
        if secret is not None:
            user.set_password(secret)
            user.save(update_fields=["password"])

        added = []
        for code in wanted:
            _, new = UserRole.objects.get_or_create(user=user, role=catalog[code], is_active=True)
            if new:
                added.append(code)
        if Role.Code.REVIEWER in wanted:
            profile, _ = ReviewerProfile.objects.get_or_create(
                user=user, defaults={"is_available": True}
            )
            if area_rows:
                profile.areas.add(*area_rows)
    return Provisioned(
        user=user, created=created, password=secret, roles_added=tuple(added),
        email_changed_from=email_changed_from,
    )
