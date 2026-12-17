"""Servicio de acceso institucional y sesiones.

Admite correo institucional y reserva el acceso por usuario al Administrador.
Cada validación hace una consulta de cuenta y una verificación de contraseña.
Los fallos de credenciales comparten ``AUTH_INVALID`` y el mensaje genérico.

Emite y rota los tokens de sesión, relee los roles activos de PostgreSQL y
comprueba el bloqueo temporal antes de validar credenciales. Audita el intento,
la IP informativa, el resultado y el método. Si la auditoría falla, cancela la
operación con ``503``.
"""

from __future__ import annotations

from collections import namedtuple
from datetime import datetime, timedelta, timezone as datetime_timezone

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import AuditLog
from apps.audit.services import AuditService, AuditUnavailable
from apps.users.models import (
    RevocationReason,
    Role,
    User,
    UserRole,
    LoginAttempt,
    RefreshToken as RefreshTokenRecord,
)
from apps.users.services.provisioning import is_institutional_email
from config.exceptions import DomainError, ErrorCode

#: Respuesta única ante credenciales inválidas, cuenta inexistente o cuenta
#: deshabilitada (plan §6.1). Nunca se revela la causa exacta.
GENERIC_AUTH_MESSAGE = "Credenciales institucionales inválidas."

LOGIN_METHOD_EMAIL = "institutional_email"
LOGIN_METHOD_USERNAME = "username_breakglass"

#: Respuesta del bloqueo por intentos excedidos (plan §6.1, TSK-20).
LOCKED_MESSAGE = "Demasiados intentos fallidos. Intente de nuevo en unos minutos."

#: Respuesta cuando la auditoría no puede escribirse: la acción se revierte
#: y se falla cerrado con 503 (plan §6.5).
AUDIT_UNAVAILABLE_MESSAGE = (
    "No se pudo registrar la auditoría de la operación; la acción fue cancelada."
)

#: Límites de intentos por forma del identificador.
LOCKOUT_MAX_FAILURES = 5
LOCKOUT_WINDOW = timedelta(minutes=15)
USERNAME_LOCKOUT_MAX_FAILURES = 3
USERNAME_LOCKOUT_WINDOW = timedelta(minutes=30)
USERNAME_IP_MAX_FAILURES = 10
USERNAME_IP_WINDOW = timedelta(minutes=30)

#: Sesión emitida: tokens y registro de dominio del refresh.
IssuedSession = namedtuple("IssuedSession", ("access", "refresh", "record", "roles"))


def _auth_error() -> DomainError:
    """The generic authentication error; the endpoint never says more."""
    return DomainError(GENERIC_AUTH_MESSAGE, code=ErrorCode.AUTH_INVALID)


class _RefreshRejected(Exception):
    """Internal control flow: a refresh token was rejected.

    Carries the security side effects that must survive even though the
    validation transaction rolls back: revoking the presented record and
    the replacement chain it spawned (reuse detection).
    """

    def __init__(
        self,
        *,
        chain: list[RefreshTokenRecord] = (),
        revoke_record: RefreshTokenRecord | None = None,
        reason: str | None = None,
    ) -> None:
        super().__init__("refresh rejected")
        self.chain = list(chain)
        self.revoke_record = revoke_record
        self.reason = reason


def active_role_codes(user: User) -> list[str]:
    """Active role codes, always read from PostgreSQL (never from the JWT)."""
    return list(
        UserRole.objects.filter(user=user, is_active=True, role__is_active=True)
        .order_by("role_id")
        .values_list("role__code", flat=True)
    )


def login_method_of(identifier: str) -> str:
    """Clasifica el identificador por la presencia de una arroba."""
    return LOGIN_METHOD_EMAIL if "@" in identifier else LOGIN_METHOD_USERNAME


def _burn_password_hash(password: str) -> None:
    """Iguala el costo de los rechazos de credenciales sin modificar la cuenta."""
    make_password(password)


def authenticate_by_identifier(identifier: str, password: str) -> User | None:
    """Verifica las credenciales del identificador ya normalizado."""
    if login_method_of(identifier) == LOGIN_METHOD_EMAIL:
        user = User.objects.filter(email__iexact=identifier).first()
        method_allowed = is_institutional_email(identifier)
    else:
        user = User.objects.filter(
            username__iexact=identifier,
            role_assignments__is_active=True,
            role_assignments__role__code=Role.Code.ADMIN,
            role_assignments__role__is_active=True,
        ).distinct().first()
        method_allowed = settings.ADMIN_ALLOW_USERNAME_LOGIN

    if not method_allowed or user is None or not user.is_active or not user.has_usable_password():
        _burn_password_hash(password)
        return None
    return user if user.check_password(password) else None


# ---------------------------------------------------------------------------
# Límite de intentos y auditoría de login (TSK-20, plan sections 6.1 and 6.5)
# ---------------------------------------------------------------------------


def normalize_identifier(identifier: str) -> str:
    """Normaliza el correo o usuario para la búsqueda y el límite de intentos."""
    return identifier.strip().lower()


def _rule_remaining_seconds(
    attempts: QuerySet[LoginAttempt], now: datetime, window: timedelta, max_failures: int
) -> int:
    """Calcula el bloqueo a partir del más antiguo de los últimos fallos contados."""
    counted_at = list(
        attempts.filter(attempted_at__gte=now - window)
        .order_by("-attempted_at")
        .values_list("attempted_at", flat=True)[:max_failures]
    )
    if len(counted_at) < max_failures:
        return 0
    return max(int((counted_at[-1] + window - now).total_seconds()), 1)


def lockout_remaining_seconds(
    identifier: str, *, method: str, ip_address: str | None
) -> int | None:
    """Devuelve el mayor bloqueo vigente según la forma del identificador."""
    now = timezone.now()
    failures = LoginAttempt.objects.filter(successful=False)
    by_identifier = failures.filter(identifier=identifier)
    if method == LOGIN_METHOD_EMAIL:
        return _rule_remaining_seconds(
            by_identifier, now, LOCKOUT_WINDOW, LOCKOUT_MAX_FAILURES
        ) or None

    identifier_remaining = _rule_remaining_seconds(
        by_identifier, now, USERNAME_LOCKOUT_WINDOW, USERNAME_LOCKOUT_MAX_FAILURES
    )
    ip_remaining = 0
    if ip_address is not None:
        by_ip = failures.filter(ip_address=ip_address).exclude(identifier__contains="@")
        ip_remaining = _rule_remaining_seconds(
            by_ip, now, USERNAME_IP_WINDOW, USERNAME_IP_MAX_FAILURES
        )
    return max(identifier_remaining, ip_remaining) or None


def _audit_login(
    *,
    result: str,
    reason: str | None = None,
    actor: User | None = None,
    details: dict,
    ip_address: str | None,
    user_agent: str | None,
    request_id: str | None,
) -> None:
    """Append one login-flow audit event; fail closed with ``503``."""
    try:
        with transaction.atomic():
            AuditService.record(
                action="LOGIN",
                entity_type="SESSION",
                result=result,
                actor=actor,
                reason=reason,
                request_id=request_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details=details,
            )
    except AuditUnavailable as exc:
        raise DomainError(
            AUDIT_UNAVAILABLE_MESSAGE, code=ErrorCode.AUDIT_UNAVAILABLE
        ) from exc


def login(
    identifier: str,
    password: str,
    *,
    ip_address: str | None = None,
    limiter_ip: str | None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> IssuedSession:
    """Comprueba el límite por forma del identificador, valida y emite la sesión.

    El bloqueo devuelve ``AUTH_LOCKED`` con ``Retry-After`` antes de validar
    credenciales. Los demás rechazos de credenciales devuelven ``AUTH_INVALID``.
    Si falla la auditoría, se revierte la operación con ``AUDIT_UNAVAILABLE``.
    """
    identifier = normalize_identifier(identifier)
    method = login_method_of(identifier)
    details = {"identifier": identifier, "login_method": method}

    # 1) Bloqueo por límite de intentos, antes de validar credenciales.
    retry_after = lockout_remaining_seconds(identifier, method=method, ip_address=limiter_ip)
    if retry_after is not None:
        _audit_login(
            result=AuditLog.Result.DENIED,
            reason="Límite de intentos de acceso excedido.",
            details={**details, "retry_after": retry_after},
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
        )
        raise DomainError(
            LOCKED_MESSAGE,
            code=ErrorCode.AUTH_LOCKED,
            headers={"Retry-After": str(retry_after)},
        )

    # 2) Validación de credenciales con respuesta genérica.
    user = authenticate_by_identifier(identifier, password)

    # 3) Intento y auditoría en la misma transacción (plan section 6.5);
    #    la contraseña jamás se persiste.
    try:
        with transaction.atomic():
            LoginAttempt.objects.create(
                identifier=identifier,
                successful=user is not None,
                ip_address=limiter_ip,
            )
            if user is None:
                AuditService.record(
                    action="LOGIN",
                    entity_type="SESSION",
                    result=AuditLog.Result.FAILURE,
                    reason=GENERIC_AUTH_MESSAGE,
                    request_id=request_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details=details,
                )
            else:
                session = issue_session(user)
                AuditService.record(
                    action="LOGIN",
                    entity_type="SESSION",
                    result=AuditLog.Result.SUCCESS,
                    actor=user,
                    request_id=request_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details=details,
                )
                return session
    except AuditUnavailable as exc:
        raise DomainError(
            AUDIT_UNAVAILABLE_MESSAGE, code=ErrorCode.AUDIT_UNAVAILABLE
        ) from exc

    raise DomainError(GENERIC_AUTH_MESSAGE, code=ErrorCode.AUTH_INVALID)


def issue_session(user: User) -> IssuedSession:
    """Issue an access + refresh pair and register the refresh for control.

    The ``roles`` claim travels in both tokens as a hint for the interface;
    authorization always re-reads PostgreSQL (plan sections 2.9 and 6.1).
    """
    roles = active_role_codes(user)
    refresh = RefreshToken.for_user(user)
    refresh["roles"] = roles
    record = RefreshTokenRecord.objects.create(
        user=user,
        jti=refresh["jti"],
        expires_at=datetime.fromtimestamp(
            refresh["exp"], tz=datetime_timezone.utc
        ),
    )
    return IssuedSession(
        access=str(refresh.access_token),
        refresh=str(refresh),
        record=record,
        roles=roles,
    )


def _decode_refresh(raw_refresh: str) -> RefreshToken:
    """Verify signature, expiry and token type of a refresh token."""
    try:
        # Verifica firma, `exp` y el claim `token_type=refresh`.
        return RefreshToken(raw_refresh)
    except Exception as exc:  # TokenError y errores de decodificación.
        raise _auth_error() from exc


def _chain_from(record: RefreshTokenRecord) -> list[RefreshTokenRecord]:
    """Walk the replacement chain spawned by a consumed token."""
    chain: list[RefreshTokenRecord] = []
    seen = {record.jti}
    current = record
    while current.replaced_by_jti and current.replaced_by_jti not in seen:
        seen.add(current.replaced_by_jti)
        descendant = RefreshTokenRecord.objects.filter(
            jti=current.replaced_by_jti
        ).first()
        if descendant is None:
            break
        chain.append(descendant)
        current = descendant
    return chain


def _rotate(raw_refresh: str) -> IssuedSession:
    """Rotate once inside a serialized transaction; raise on any rejection."""
    token = _decode_refresh(raw_refresh)
    jti = token["jti"]

    with transaction.atomic():
        # select_for_update serializa dos pestañas que refrescan a la vez.
        record = (
            RefreshTokenRecord.objects.select_for_update()
            .select_related("user")
            .filter(jti=jti)
            .first()
        )
        if record is None:
            # Firma válida pero no está en el registro: no lo emitimos
            # nosotros o ya fue depurado.
            raise _auth_error()
        if record.revoked_at is not None:
            # Reutilización de un token ya consumido: se rechaza y la
            # cadena de reemplazos muere con él.
            raise _RefreshRejected(chain=_chain_from(record))

        now = timezone.now()
        if record.expires_at <= now:
            raise _auth_error()
        if not record.user.is_active:
            # Estado de la cuenta releído de PostgreSQL en cada solicitud.
            raise _RefreshRejected(
                chain=_chain_from(record),
                revoke_record=record,
                reason=RevocationReason.ACCOUNT_DISABLED,
            )
        last_activity = record.last_used_at or record.issued_at
        idle_limit = timedelta(minutes=settings.SESSION_IDLE_MINUTES)
        if now - last_activity > idle_limit:
            # Ventana de inactividad institucional (plan §6.1).
            raise _RefreshRejected(
                chain=_chain_from(record),
                revoke_record=record,
                reason=RevocationReason.IDLE_TIMEOUT,
            )

        session = issue_session(record.user)
        record.revoke(
            reason=RevocationReason.ROTATED,
            replaced_by_jti=session.record.jti,
            last_used_at=now,
        )
        return session


def rotate(raw_refresh: str) -> IssuedSession:
    """Rotate a refresh token: single-use, DB-validated, idle-controlled."""
    try:
        return _rotate(raw_refresh)
    except _RefreshRejected as rejected:
        # Los efectos de seguridad se confirman en su propia transacción:
        # la transacción de validación se revirtió al lanzar la excepción.
        with transaction.atomic():
            if rejected.revoke_record is not None:
                rejected.revoke_record.revoke(reason=rejected.reason)
            for descendant in rejected.chain:
                descendant.revoke(reason=RevocationReason.REUSE)
        raise _auth_error() from None


def revoke_current(raw_refresh: str, *, reason: str) -> RefreshTokenRecord | None:
    """Revoke the refresh token carried by the cookie (logout).

    Returns the revoked record, or ``None`` when the cookie no longer
    carries a decodable token: there is nothing vigente to revoke and the
    cookie is cleared anyway.
    """
    try:
        token = RefreshToken(raw_refresh)
    except Exception:
        return None
    record = RefreshTokenRecord.objects.filter(jti=token["jti"]).first()
    if record is None:
        return None
    record.revoke(reason=reason)
    return record
