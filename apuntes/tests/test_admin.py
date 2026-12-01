from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class PruebasCorreoEnAdmin(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.admin = usuarios.create_superuser("administrador")
        cls.ana = usuarios.create_user("ana", email="ana@example.com")
        cls.berta = usuarios.create_user("berta", email="berta@example.com")

    def setUp(self):
        self.client.force_login(self.admin)
        self.alta = reverse("admin:auth_user_add")
        self.cambio = reverse("admin:auth_user_change", args=[self.berta.pk])

    def _alta(self, correo):
        return self.client.post(self.alta, {
            "username": "nueva", "email": correo, "usable_password": "false",
        })

    def _edicion(self, correo):
        return self.client.post(self.cambio, {
            "username": self.berta.username,
            "first_name": "Berta",
            "email": correo,
            "is_active": "on",
            "date_joined_0": "2026-01-01",
            "date_joined_1": "12:00:00",
        })

    def test_alta_rechaza_duplicado_con_espacios_y_mayusculas(self):
        respuesta = self._alta("  ANA@EXAMPLE.COM  ")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["adminform"].form.errors)
        usuarios = get_user_model().objects.filter(username="nueva")
        self.assertFalse(usuarios.exists())

    def test_alta_normaliza_correo_nuevo(self):
        respuesta = self._alta("  NUEVA@EXAMPLE.COM  ")
        self.assertEqual(respuesta.status_code, 302)
        usuario = get_user_model().objects.get(username="nueva")
        self.assertEqual(usuario.email, "nueva@example.com")

    def test_edicion_rechaza_correo_de_otra_cuenta_y_excluye_la_propia(self):
        respuesta = self._edicion("  ANA@EXAMPLE.COM  ")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["adminform"].form.errors)
        self.berta.refresh_from_db()
        self.assertEqual(self.berta.email, "berta@example.com")
        respuesta = self._edicion("  BERTA@EXAMPLE.COM  ")
        self.assertEqual(respuesta.status_code, 302)
        self.berta.refresh_from_db()
        self.assertEqual(self.berta.email, "berta@example.com")
        self.assertEqual(self.berta.first_name, "Berta")

    def test_edicion_conserva_correo_historico_no_editado(self):
        correo = "  Berta@Example.com  "
        self.berta.email = correo
        self.berta.save(update_fields=["email"])
        respuesta = self._edicion(correo.strip())
        self.assertEqual(respuesta.status_code, 302)
        self.berta.refresh_from_db()
        self.assertEqual(self.berta.email, correo)

    def test_alta_rechaza_correo_alternativo_de_otra_cuenta(self):
        EmailAddress.objects.create(
            user=self.ana, email="alterna@example.com", verified=True
        )
        respuesta = self._alta("ALTERNA@EXAMPLE.COM")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["adminform"].form.errors)

    def test_alta_permite_cuentas_locales_sin_correo(self):
        respuesta = self._alta("")
        self.assertEqual(respuesta.status_code, 302)
        usuario = get_user_model().objects.get(username="nueva")
        self.assertEqual(usuario.email, "")
