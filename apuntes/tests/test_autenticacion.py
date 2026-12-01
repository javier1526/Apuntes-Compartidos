from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialApp, SocialToken
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from django.contrib.auth import SESSION_KEY, get_user_model
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from guardian.shortcuts import assign_perm
from rest_framework_simplejwt.tokens import AccessToken

from apuntes.models import Apunte


class PruebasSesionWeb(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.datos_acceso = {
            "username": "ana",
            "password": "clave-inventada-para-pruebas",
        }
        usuarios = get_user_model().objects
        cls.ana = usuarios.create_user(**cls.datos_acceso)
        cls.berta = usuarios.create_user(username="berta")
        cls.compartido = Apunte.objects.create(
            titulo="Matrices", asignatura="Álgebra", contenido="Determinantes",
            propietario=cls.berta,
        )
        cls.ajeno = Apunte.objects.create(
            titulo="Vectores", asignatura="Álgebra", contenido="Bases",
            propietario=cls.berta,
        )
        assign_perm("view_apunte", cls.ana, cls.compartido)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.inicio = reverse("inicio_sesion")
        self.panel = reverse("panel_autenticacion")
        self.puente = reverse("token_desde_sesion")
        self.cierre = reverse("cerrar_sesion")

    def _csrf(self):
        self.client.get(self.inicio)
        return self.client.cookies["csrftoken"].value

    def _iniciar_sesion(self, **datos):
        csrf = self._csrf()
        return self.client.post(
            self.inicio, {**self.datos_acceso, **datos}, HTTP_X_CSRFTOKEN=csrf
        )

    def _emitir(self):
        return self.client.post(self.puente, HTTP_X_CSRFTOKEN=self._csrf())

    def test_acceso_local_y_panel_con_identidad(self):
        respuesta = self._iniciar_sesion()
        self.assertRedirects(respuesta, self.panel)
        self.assertEqual(self.client.session[SESSION_KEY], str(self.ana.pk))
        panel = self.client.get(self.panel)
        self.assertContains(panel, "<strong>ana</strong>", html=True)
        self.assertContains(panel, "<h1>Mis apuntes</h1>", html=True)

    def test_credenciales_locales_incorrectas_muestran_error(self):
        respuesta = self._iniciar_sesion(password="incorrecta")
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].non_field_errors())
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_login_local_exige_csrf_y_descarta_destino_externo(self):
        respuesta = self.client.post(self.inicio, self.datos_acceso)
        self.assertEqual(respuesta.status_code, 403)
        respuesta = self._iniciar_sesion(next="https://example.com/")
        self.assertRedirects(respuesta, self.panel)

    def test_panel_protegido(self):
        respuesta = self.client.get(self.panel)
        self.assertRedirects(respuesta, f"{self.inicio}?next={self.panel}")

    def test_puente_sin_sesion_ni_con_bearer_solo(self):
        csrf = self._csrf()
        token = AccessToken.for_user(self.ana)
        for cabeceras in ({}, {"HTTP_AUTHORIZATION": f"Bearer {token}"}):
            respuesta = self.client.post(
                self.puente, HTTP_X_CSRFTOKEN=csrf, **cabeceras
            )
            self.assertEqual(respuesta.status_code, 403)

    def test_puente_con_sesion_rechaza_get_y_csrf_ausente_o_invalido(self):
        self._iniciar_sesion()
        self.assertEqual(self.client.get(self.puente).status_code, 405)
        self.assertEqual(self.client.post(self.puente).status_code, 403)
        respuesta = self.client.post(self.puente, HTTP_X_CSRFTOKEN="invalido")
        self.assertEqual(respuesta.status_code, 403)

    def test_puente_emite_solo_access_por_cinco_minutos(self):
        self._iniciar_sesion()
        respuesta = self._emitir()
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], "application/json")
        self.assertIn("no-store", respuesta["Cache-Control"])
        cuerpo = respuesta.json()
        self.assertEqual(set(cuerpo), {"access"})
        token = AccessToken(cuerpo["access"])
        self.assertEqual(token["user_id"], str(self.ana.pk))
        self.assertEqual(token["exp"] - token["iat"], 300)

    def test_el_access_del_puente_respeta_guardian(self):
        self._iniciar_sesion()
        lista = reverse("apunte-list")
        self.assertEqual(self.client.get(lista).status_code, 401)
        cliente_api = Client()
        token = self._emitir().json()["access"]
        cabeceras = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        detalle = reverse("apunte-detail", args=[self.compartido.pk])
        respuesta = cliente_api.get(detalle, **cabeceras)
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.json()["es_propietario"])
        respuesta = cliente_api.patch(
            detalle, {"titulo": "Cambio"}, content_type="application/json",
            **cabeceras,
        )
        self.assertEqual(respuesta.status_code, 403)
        ruta_ajena = reverse("apunte-detail", args=[self.ajeno.pk])
        respuesta = cliente_api.get(ruta_ajena, **cabeceras)
        self.assertEqual(respuesta.status_code, 404)
        datos = {
            "titulo": "Nuevo", "asignatura": "Álgebra", "contenido": "Bases"
        }
        respuesta = cliente_api.post(
            lista, datos, content_type="application/json", **cabeceras
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.json()["propietario"], self.ana.pk)

    def test_usuario_desactivado_pierde_acceso_via_sesion(self):
        self._iniciar_sesion()
        self.ana.is_active = False
        self.ana.save(update_fields=["is_active"])
        self.assertEqual(self._emitir().status_code, 403)
        self.assertRedirects(
            self.client.get(self.panel), f"{self.inicio}?next={self.panel}"
        )
        respuesta = self._iniciar_sesion()
        self.assertTrue(respuesta.context["form"].non_field_errors())

    def test_logout_post_csrf_invalida_sesion_y_conserva_access_emitido(self):
        self._iniciar_sesion()
        token = self._emitir().json()["access"]
        self.assertEqual(self.client.get(self.cierre).status_code, 405)
        self.assertEqual(self.client.post(self.cierre).status_code, 403)
        self.assertIn(SESSION_KEY, self.client.session)
        csrf = self._csrf()
        respuesta = self.client.post(self.cierre, HTTP_X_CSRFTOKEN=csrf)
        self.assertRedirects(respuesta, self.inicio)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(self._emitir().status_code, 403)
        self.assertEqual(self.client.get(self.panel).status_code, 302)
        respuesta = Client().get(
            reverse("apunte-list"), HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(respuesta.status_code, 200)


GOOGLE_SIMULADO = {
    "google": {
        "SCOPE": ["openid", "profile", "email"],
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [{"client_id": "cliente-ficticio", "secret": "solo-test"}],
    }
}


class PruebasGoogle(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.inicio = reverse("inicio_sesion")
        self.google = reverse("google_login")
        self.callback = reverse("google_callback")
        self.panel = reverse("panel_autenticacion")
        self.perfil = {
            "sub": "identidad-google-simulada",
            "email": "BERTA@EXAMPLE.COM",
            "email_verified": True,
            "given_name": "Berta",
            "family_name": "Prueba",
        }

    def _iniciar_google(self, ruta=None, datos=None):
        self.client.get(self.inicio)
        csrf = self.client.cookies["csrftoken"].value
        return self.client.post(
            ruta or self.google, datos or {}, HTTP_X_CSRFTOKEN=csrf
        )

    def _callback_simulado(self):
        inicio = self._iniciar_google()
        self.assertEqual(inicio.status_code, 302)
        parametros = parse_qs(urlsplit(inicio.url).query)
        with (
            patch.object(
                OAuth2Client,
                "get_access_token",
                return_value={
                    "access_token": "ficticio", "id_token": "ficticio"
                },
            ) as canje,
            patch.object(
                GoogleOAuth2Adapter,
                "_decode_id_token",
                return_value=self.perfil,
            ),
        ):
            respuesta = self.client.get(
                self.callback,
                {"state": parametros["state"][0], "code": "codigo-ficticio"},
            )
        self.assertTrue(canje.call_args.kwargs["pkce_code_verifier"])
        return respuesta

    @override_settings(SOCIALACCOUNT_PROVIDERS={"google": {}})
    def test_sin_configuracion_informa_y_no_usa_socialapp_guardada(self):
        SocialApp.objects.create(
            provider="google", name="Ejemplo", client_id="ignorado"
        )
        respuesta = self.client.get(self.inicio)
        self.assertContains(
            respuesta, "El acceso con Google no está configurado."
        )
        self.assertContains(respuesta, "disabled")
        self.assertRedirects(self._iniciar_google(), self.inicio)
        self.assertRedirects(self.client.get(self.callback), self.inicio)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_inicio_google_post_csrf_scopes_callback_y_pkce(self):
        SocialApp.objects.create(
            provider="google", name="Ejemplo", client_id="ignorado"
        )
        self.assertEqual(self.google, "/accounts/google/login/")
        self.assertEqual(self.callback, "/accounts/google/login/callback/")
        self.assertEqual(self.client.get(self.google).status_code, 405)
        self.assertEqual(self.client.post(self.google).status_code, 403)
        respuesta = self._iniciar_google()
        self.assertEqual(respuesta.status_code, 302)
        url = urlsplit(respuesta.url)
        parametros = parse_qs(url.query)
        self.assertEqual(
            (url.scheme, url.netloc), ("https", "accounts.google.com")
        )
        self.assertEqual(parametros["client_id"], ["cliente-ficticio"])
        self.assertEqual(parametros["response_type"], ["code"])
        self.assertEqual(
            parametros["redirect_uri"], [f"http://testserver{self.callback}"]
        )
        self.assertEqual(
            set(parametros["scope"][0].split()), {"openid", "profile", "email"}
        )
        self.assertEqual(parametros["code_challenge_method"], ["S256"])
        self.assertIn("state", parametros)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_no_permite_parametros_dinamicos_ni_vinculacion_manual(self):
        respuesta = self._iniciar_google(ruta=f"{self.google}?scope=extra")
        self.assertEqual(respuesta.status_code, 400)
        respuesta = self._iniciar_google(datos={"process": "connect"})
        self.assertEqual(respuesta.status_code, 400)
        for ruta in ("signup/", "password/reset/", "google/login/token/"):
            respuesta = self.client.get(f"/accounts/{ruta}")
            self.assertEqual(respuesta.status_code, 404)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_callback_rechaza_estado_incorrecto_sin_canjear_codigo(self):
        self._iniciar_google()
        with patch.object(OAuth2Client, "get_access_token") as canje:
            respuesta = self.client.get(
                self.callback, {"state": "incorrecto", "code": "ficticio"}
            )
        self.assertRedirects(respuesta, self.inicio)
        canje.assert_not_called()
        self.assertNotIn(SESSION_KEY, self.client.session)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_google_simulado_crea_y_reutiliza_una_cuenta_verificada(self):
        self.assertRedirects(self._callback_simulado(), self.panel)
        cuenta = SocialAccount.objects.get(
            provider="google", uid=self.perfil["sub"]
        )
        usuario = cuenta.user
        self.assertEqual(usuario.email, "berta@example.com")
        self.assertEqual(usuario.first_name, "Berta")
        self.assertFalse(usuario.has_usable_password())
        self.assertTrue(EmailAddress.objects.get(user=usuario).verified)
        self.assertFalse(SocialToken.objects.exists())
        self.assertEqual(self.client.session[SESSION_KEY], str(usuario.pk))
        self.client.logout()
        self.assertRedirects(self._callback_simulado(), self.panel)
        self.assertEqual(self.client.session[SESSION_KEY], str(usuario.pk))
        self.assertEqual(SocialAccount.objects.filter(user=usuario).count(), 1)
        usuarios = get_user_model().objects.filter(email=usuario.email)
        self.assertEqual(usuarios.count(), 1)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_google_simulado_rechaza_correo_no_verificado_o_invalido(self):
        self.perfil["email_verified"] = False
        self.assertRedirects(self._callback_simulado(), self.inicio)
        self.perfil.update(email="  BERTA@EXAMPLE.COM ", email_verified=True)
        self.assertRedirects(self._callback_simulado(), self.inicio)
        del self.perfil["email"]
        self.assertRedirects(self._callback_simulado(), self.inicio)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertFalse(SocialAccount.objects.exists())

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_google_simulado_rechaza_colision_y_no_vincula_cuenta_local(self):
        local = get_user_model().objects.create_user(
            "local", password="solo-pruebas"
        )
        local.email = " BERTA@example.com "
        local.save(update_fields=["email"])
        self.assertRedirects(self._callback_simulado(), self.inicio)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertFalse(SocialAccount.objects.exists())
        local.refresh_from_db()
        self.assertTrue(local.check_password("solo-pruebas"))

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_google_simulado_rechaza_cuenta_inactiva_o_no_verificada(self):
        self.assertRedirects(self._callback_simulado(), self.panel)
        usuario = SocialAccount.objects.get().user
        self.client.logout()
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        self.assertRedirects(self._callback_simulado(), self.inicio)
        usuario.is_active = True
        usuario.save(update_fields=["is_active"])
        self.perfil["email_verified"] = False
        self.assertRedirects(self._callback_simulado(), self.inicio)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(SocialAccount.objects.count(), 1)

    @override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_SIMULADO)
    def test_fallo_de_integridad_al_vincular_revierte_el_alta_google(self):
        with patch.object(
            SocialAccount, "save", side_effect=IntegrityError
        ) as guardar:
            self.assertRedirects(self._callback_simulado(), self.inicio)
        guardar.assert_called_once()
        self.assertNotIn(SESSION_KEY, self.client.session)
        usuarios = get_user_model().objects.filter(email="berta@example.com")
        self.assertFalse(usuarios.exists())
        self.assertFalse(SocialAccount.objects.exists())
