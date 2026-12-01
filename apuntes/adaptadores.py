from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialApp
from allauth.socialaccount.providers.base import AuthProcess
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect

from .models import correo_en_uso


class AdaptadorGoogle(DefaultSocialAccountAdapter):
    def list_apps(self, request, provider=None, client_id=None):
        aplicaciones = super().list_apps(request, provider, client_id)
        return [
            aplicacion for aplicacion in aplicaciones
            if aplicacion.provider != "google" or aplicacion.pk is None
        ]

    def get_app(self, request, provider, client_id=None):
        try:
            return super().get_app(request, provider, client_id)
        except SocialApp.DoesNotExist:
            if request is None or provider != "google":
                raise
            self._rechazar(
                request, "El acceso con Google no está configurado."
            )

    def pre_social_login(self, request, sociallogin):
        correo = next(
            (
                direccion.email.strip().lower()
                for direccion in sociallogin.email_addresses
                if direccion.primary and direccion.verified
            ),
            "",
        )
        usuario = sociallogin.user
        proceso = sociallogin.state.get("process", AuthProcess.LOGIN)
        if (
            proceso != AuthProcess.LOGIN
            or not correo
            or not usuario.is_active
            or correo_en_uso(correo, usuario.pk)
        ):
            self._rechazar(request)
        if not sociallogin.is_existing:
            usuario.email = correo

    def save_user(self, request, sociallogin, form=None):
        try:
            with transaction.atomic():
                usuario = sociallogin.user
                if correo_en_uso(usuario.email):
                    self._rechazar(request)
                return super().save_user(request, sociallogin, form)
        except IntegrityError:
            self._rechazar(request)

    def on_authentication_error(
        self, request, provider, error=None, exception=None, extra_context=None
    ):
        self._rechazar(request)

    def _rechazar(self, request, mensaje=None):
        if mensaje is None:
            mensaje = "No se pudo iniciar sesión con Google."
        messages.error(request, mensaje)
        raise ImmediateHttpResponse(redirect("inicio_sesion"))
