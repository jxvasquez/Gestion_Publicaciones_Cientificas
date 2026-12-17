"""Detecta cuentas activas que requieren corregir el correo o el usuario."""

from django.contrib.postgres.aggregates import ArrayAgg
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User
from apps.users.services.provisioning import INSTITUTIONAL_EMAIL_DOMAIN, is_institutional_email


class Command(BaseCommand):
    help = "Lista las cuentas con roles activos cuyo correo o usuario requiere corrección, sin modificarlas."

    def handle(self, *args, **options) -> None:
        accounts = (
            User.objects.filter(
                is_active=True, role_assignments__is_active=True, role_assignments__role__is_active=True,
            )
            .values("institutional_id", "email", "username")
            .annotate(roles=ArrayAgg("role_assignments__role__code", order_by="role_assignments__role__code"))
            .order_by("institutional_id")
        )
        problems = 0
        for account in accounts:
            email = account["email"]
            if not is_institutional_email(email):
                reason = f"correo fuera de @{INSTITUTIONAL_EMAIL_DOMAIN}"
            elif account["username"] != email.split("@", 1)[0]:
                reason = "usuario distinto de la parte local"
            else:
                continue
            problems += 1
            self.stderr.write(f"{account['institutional_id']} · {', '.join(account['roles'])} · {reason}")
        if problems:
            raise CommandError(f"Cuentas que requieren corrección: {problems}.")
        self.stdout.write(self.style.SUCCESS("Correos institucionales verificados sin discrepancias."))
