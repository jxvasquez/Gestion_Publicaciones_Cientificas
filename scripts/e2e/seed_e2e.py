"""Siembra las cuentas del E2E (TSK-91, spec 004).

Se ejecuta DENTRO del contenedor del backend del stack aislado «gpc_e2e»:

    docker compose -p gpc_e2e ... exec -T -e E2E_PASSWORD backend python manage.py shell < scripts/e2e/seed_e2e.py

La contraseña (E2E_PASSWORD) se genera en cada corrida y no se guarda. Es idempotente.
Las personas tienen nombres reconocibles para comprobar que ninguna identidad cruza
el doble ciego (el Autor nunca ve al Revisor ni al revés).

Diseño (sin rol Editor; la asignación es automática por carrera):

* Seis revisores de «Ingeniería en Computación»: cualquier manuscrito de esa carrera recibe
  a dos de ellos y hay cupo (5 activas por revisor) para todas las pruebas de la corrida.
* Un revisor de «Derecho» y una cuenta Autor–Revisor también de «Derecho»: un manuscrito
  de Derecho tiene exactamente esos dos candidatos, así que sus asignaciones son
  deterministas, y la cuenta Autor–Revisor nunca revisa lo suyo (Computación).
* Un Autor y un Administrador.
"""

import os

from django.core.management import call_command

from apps.users.models import AcademicArea, ReviewerProfile, User
from apps.users.services.provisioning import generate_institutional_email, provision_user

PASSWORD = os.environ["E2E_PASSWORD"]
call_command("seed_roles", verbosity=0)

COMPUTING = AcademicArea.objects.get_or_create(
    code="ingenieria-en-computacion", defaults={"name": "Ingeniería en Computación"}
)[0]
LAW = AcademicArea.objects.get_or_create(code="derecho", defaults={"name": "Derecho"})[0]

# (identificador, nombre, apellidos, correo, roles, carrera del revisor)
PEOPLE = [
    ("e2e-dual", "Elena", "Cabrera Rojas", "elena.cabrera@unl.edu.ec", ["AUTHOR", "REVIEWER"], LAW),
    ("e2e-autor", "Marcela", "Quizhpe Ordóñez", "marcela.quizhpe@unl.edu.ec", ["AUTHOR"], None),
    ("e2e-rev-1", "Rodrigo", "Valarezo Cueva", "rodrigo.valarezo@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-2", "Patricia", "Jaramillo Soto", "patricia.jaramillo@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-3", "Gonzalo", "Armijos Pineda", "gonzalo.armijos@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-4", "Lucía", "Ochoa Berrezueta", "lucia.ochoa@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-5", "Fabián", "Granda Loaiza", "fabian.granda@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-6", "Verónica", "Tapia Ludeña", "veronica.tapia@unl.edu.ec", ["REVIEWER"], COMPUTING),
    ("e2e-rev-derecho", "Julián", "Espinosa Vivanco", "julian.espinosa@unl.edu.ec", ["REVIEWER"], LAW),
    ("e2e-admin", "Adriana", "Paredes León", "adriana.paredes@unl.edu.ec", ["ADMIN"], None),
]

for identifier, first_name, last_name, email, roles, area in PEOPLE:
    if not User.objects.filter(institutional_id=identifier).exists():
        generated = generate_institutional_email(first_name, last_name)
        if generated != email:
            raise ValueError(
                f"Correo de {first_name} {last_name}: la semilla declara {email} y se generó {generated}."
            )
    user = provision_user(
        institutional_id=identifier,
        first_name=first_name,
        last_name=last_name,
        email=email,
        roles=roles,
        password=PASSWORD,
    ).user
    if "REVIEWER" in roles:
        profile, _ = ReviewerProfile.objects.update_or_create(user=user, defaults={"is_available": True})
        profile.areas.set([area])
print(f"SEED_OK people={len(PEOPLE)}")
