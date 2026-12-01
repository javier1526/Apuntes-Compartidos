from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import MaxLengthValidator
from django.db import models
from django.db.models.functions import Trim


def filtrar_por_correo(registros, correo):
    return registros.alias(correo_normalizado=Trim("email")).filter(
        correo_normalizado__iexact=correo.strip()
    )


def correo_en_uso(correo, usuario_id=None):
    if not correo:
        return False
    usuarios = get_user_model().objects.exclude(pk=usuario_id)
    direcciones = EmailAddress.objects.exclude(user_id=usuario_id)
    return (
        filtrar_por_correo(usuarios, correo).exists()
        or filtrar_por_correo(direcciones, correo).exists()
    )


class Apunte(models.Model):
    titulo = models.CharField(max_length=150)
    asignatura = models.CharField(max_length=100)
    contenido = models.TextField(validators=[MaxLengthValidator(20_000)])
    propietario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-fecha_modificacion", "id")
