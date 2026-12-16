"""Normaliza los correos y sincroniza los usuarios que tienen la parte local libre."""

from collections import defaultdict

from django.db import migrations, models
from django.db.models import Q, Value
from django.db.models.functions import Lower, Trim


def forward(apps, schema_editor):
    User = apps.get_model("users", "User")
    users = User.objects.using(schema_editor.connection.alias)
    normalized_email = Lower(Trim("email"))
    identifiers = defaultdict(set)
    emails = defaultdict(set)
    entries = users.annotate(
        normalized_id=Lower("institutional_id"),
        normalized_username=Lower("username"),
        normalized_email=normalized_email,
    ).values_list("institutional_id", "normalized_id", "normalized_username", "normalized_email")
    for institutional_id, id_key, username_key, email_key in entries.iterator():
        identifiers[id_key].add(institutional_id)
        identifiers[username_key].add(institutional_id)
        emails[email_key].add(institutional_id)

    conflicts = []
    for label, owners_by_value in (("Identificador", identifiers), ("Correo", emails)):
        for value, owners in sorted(owners_by_value.items()):
            if len(owners) > 1:
                conflicts.append(f"{label} «{value}» en {', '.join(sorted(owners))}")
    if conflicts:
        raise RuntimeError(
            "Corrija estas cuentas antes de repetir la migración:\n" + "\n".join(conflicts)
        )

    users.exclude(email=normalized_email).update(email=normalized_email)
    institutional_users = users.filter(email__endswith="@unl.edu.ec").order_by("date_joined", "id")
    for user in institutional_users.only("email", "username").iterator():
        local_part = user.email.split("@", 1)[0]
        if user.username == local_part:
            continue
        key = Lower(Value(local_part))
        occupied = (
            users.exclude(pk=user.pk)
            .alias(username_key=Lower("username"), id_key=Lower("institutional_id"))
            .filter(
                Q(username_key=key)
                | Q(id_key=key)
                | Q(username__iexact=local_part)
                | Q(institutional_id__iexact=local_part)
            )
            .exists()
        )
        if not occupied:
            user.username = local_part
            user.save(update_fields=["username"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0004_academic_area_ranking"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(Lower("username"), name="uq_user_username_lower"),
        ),
        migrations.AddIndex(
            model_name="loginattempt",
            index=models.Index(fields=("ip_address", "-attempted_at"), name="idx_login_ip_time"),
        ),
    ]
