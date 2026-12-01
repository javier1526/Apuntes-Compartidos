from allauth.socialaccount.providers import registry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from guardian.backends import ObjectPermissionBackend
from guardian.shortcuts import assign_perm
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import IsAuthenticated
from rest_framework.settings import api_settings
from rest_framework.test import APIRequestFactory
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)


class PruebasJWT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.credenciales = {
            "username": "estudiante",
            "password": "solo-pruebas",
        }
        cls.usuario = get_user_model().objects.create_user(**cls.credenciales)

    def obtener_tokens(self):
        serializer = TokenObtainPairSerializer(data=self.credenciales)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def autenticar(self, token):
        solicitud = APIRequestFactory().get(
            "/", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        return JWTAuthentication().authenticate(solicitud)

    def test_autenticacion_privada_por_defecto(self):
        self.assertEqual(
            api_settings.DEFAULT_AUTHENTICATION_CLASSES, [JWTAuthentication]
        )
        self.assertEqual(
            api_settings.DEFAULT_PERMISSION_CLASSES, [IsAuthenticated]
        )
        solicitud = APIRequestFactory().get("/")
        self.assertIsNone(JWTAuthentication().authenticate(solicitud))

    def test_emision_y_renovacion_de_token(self):
        tokens = self.obtener_tokens()
        usuario, _ = self.autenticar(tokens["access"])
        self.assertEqual(usuario, self.usuario)

        renovacion = TokenRefreshSerializer(
            data={"refresh": tokens["refresh"]}
        )
        renovacion.is_valid(raise_exception=True)
        usuario, _ = self.autenticar(renovacion.validated_data["access"])
        self.assertEqual(usuario, self.usuario)

    def test_rechaza_token_invalido(self):
        with self.assertRaises(InvalidToken):
            self.autenticar("invalido")

    def test_rechaza_cuenta_inactiva(self):
        tokens = self.obtener_tokens()
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])

        with self.assertRaises(AuthenticationFailed):
            self.obtener_tokens()
        with self.assertRaises(AuthenticationFailed):
            self.autenticar(tokens["access"])
        with self.assertRaises(AuthenticationFailed):
            renovacion = TokenRefreshSerializer(
                data={"refresh": tokens["refresh"]}
            )
            renovacion.is_valid(raise_exception=True)


class PruebasConfiguracion(TestCase):
    def test_guardian_concede_permiso_solo_al_usuario_elegido(self):
        usuario = get_user_model().objects.create_user(username="autorizado")
        otro = get_user_model().objects.create_user(username="ajeno")
        grupo = Group.objects.create(name="grupo de prueba")

        assign_perm("auth.view_group", usuario, grupo)
        backend = ObjectPermissionBackend()
        self.assertTrue(backend.has_perm(usuario, "auth.view_group", grupo))
        self.assertFalse(backend.has_perm(otro, "auth.view_group", grupo))

    def test_proveedor_google_registrado(self):
        proveedor = registry.get_class("google")
        self.assertIsNotNone(proveedor)
        self.assertEqual(proveedor.id, "google")

    def test_login_de_administracion_disponible(self):
        respuesta = self.client.get(reverse("admin:login"))
        self.assertEqual(respuesta.status_code, 200)
