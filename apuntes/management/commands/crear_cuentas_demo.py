from os import environ

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from apuntes.models import correo_en_uso


class Command(BaseCommand):
    help = "Crea las cuentas locales de demostración sin modificar las existentes."

    def handle(self, *args, **options):
        if environ.get("CREAR_CUENTAS_DEMO") != "true":
            raise CommandError("Activa temporalmente CREAR_CUENTAS_DEMO=true.")

        modelo_usuario = get_user_model()
        cuentas = (
            ("demo_ana", "Ana", "ana@example.com", "DEMO_ANA_PASSWORD"),
            ("demo_berta", "Berta", "berta@example.com", "DEMO_BERTA_PASSWORD"),
        )
        pendientes = []
        try:
            with transaction.atomic():
                for nombre_usuario, nombre, correo, variable in cuentas:
                    coincidencias = modelo_usuario.objects.filter(
                        username__iexact=nombre_usuario
                    )
                    existente = coincidencias.filter(
                        username=nombre_usuario
                    ).first()
                    otras_cuentas = coincidencias.exclude(
                        pk=existente.pk if existente else None
                    )
                    if otras_cuentas.exists() or correo_en_uso(
                        correo, existente.pk if existente else None
                    ):
                        raise CommandError(
                            f"Colisión de nombre o correo para {nombre_usuario}."
                        )
                    if existente:
                        if (
                            existente.email.strip().lower() != correo
                            or not existente.is_active
                            or existente.is_staff
                            or existente.is_superuser
                            or existente.groups.exists()
                            or existente.user_permissions.exists()
                            or SocialAccount.objects.filter(
                                user=existente
                            ).exists()
                        ):
                            raise CommandError(
                                f"La cuenta {nombre_usuario} ya existe con "
                                "datos, privilegios o vínculos incompatibles."
                            )
                        continue

                    clave = environ.get(variable, "")
                    if not clave.strip():
                        raise CommandError(f"Configura temporalmente {variable}.")
                    usuario = modelo_usuario(
                        username=nombre_usuario, first_name=nombre, email=correo
                    )
                    try:
                        validate_password(clave, usuario)
                    except ValidationError:
                        raise CommandError(
                            f"{variable} incumple los validadores de Django."
                        ) from None
                    pendientes.append((usuario, clave))

                for usuario, clave in pendientes:
                    modelo_usuario.objects.create_user(
                        username=usuario.username,
                        first_name=usuario.first_name,
                        email=usuario.email,
                        password=clave,
                    )
        except IntegrityError:
            raise CommandError(
                "Conflicto al crear las cuentas. No se guardaron cambios."
            ) from None

        self.stdout.write(f"Cuentas de demostración creadas: {len(pendientes)}.")
