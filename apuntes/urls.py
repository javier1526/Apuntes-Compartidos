from allauth.socialaccount.providers.google.views import oauth2_callback
from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import (
    InicioSesion,
    detalle_apunte,
    formulario_apunte,
    iniciar_google,
    inicio,
    listar_apuntes,
)

urlpatterns = [
    path("", inicio, name="inicio"),
    path("iniciar-sesion/", InicioSesion.as_view(), name="inicio_sesion"),
    path("cuenta/", listar_apuntes, name="panel_autenticacion"),
    path(
        "compartidos/", listar_apuntes, {"tipo": "compartidos"},
        name="apuntes_compartidos",
    ),
    path("apuntes/nuevo/", formulario_apunte, name="nuevo_apunte"),
    path("apuntes/<int:apunte_id>/", detalle_apunte, name="detalle_apunte"),
    path(
        "apuntes/<int:apunte_id>/editar/", formulario_apunte,
        name="editar_apunte",
    ),
    path("cerrar-sesion/", LogoutView.as_view(), name="cerrar_sesion"),
    path("accounts/google/login/", iniciar_google, name="google_login"),
    path(
        "accounts/google/login/callback/",
        oauth2_callback,
        name="google_callback",
    ),
]
