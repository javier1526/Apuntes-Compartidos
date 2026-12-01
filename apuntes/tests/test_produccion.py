from io import StringIO
from os import environ
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase


class PruebasConfiguracionProduccion(SimpleTestCase):
    url_postgresql = "postgresql://prueba@postgres.example.invalid/apuntes"

    def cargar_configuracion(self, **entorno):
        archivo = Path(__file__).resolve().parents[2] / "config/settings.py"
        entorno = {"DJANGO_SECRET_KEY": "clave-ficticia", **entorno}
        with (
            patch.dict(environ, entorno, clear=True),
            patch("dotenv.load_dotenv"),
        ):
            return run_path(str(archivo))

    def test_local_usa_sqlite_y_permite_http(self):
        configuracion = self.cargar_configuracion(DJANGO_DEBUG="True")
        base = configuracion["DATABASES"]["default"]
        self.assertEqual(base["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(base["NAME"].name, "db.sqlite3")
        self.assertFalse(configuracion.get("SECURE_SSL_REDIRECT", False))
        self.assertFalse(configuracion.get("SESSION_COOKIE_SECURE", False))
        self.assertEqual(
            configuracion["STORAGES"]["staticfiles"]["BACKEND"],
            "django.contrib.staticfiles.storage.StaticFilesStorage",
        )

    def test_postgresql_configura_conexiones_y_tls(self):
        configuracion = self.cargar_configuracion(
            DATABASE_URL=self.url_postgresql + "?sslmode=disable",
            DJANGO_ALLOWED_HOSTS="apuntes.example.invalid",
        )
        base = configuracion["DATABASES"]["default"]
        self.assertEqual(base["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(base["HOST"], "postgres.example.invalid")
        self.assertEqual(base["NAME"], "apuntes")
        self.assertEqual(base["CONN_MAX_AGE"], 60)
        self.assertTrue(base["CONN_HEALTH_CHECKS"])
        self.assertEqual(base["OPTIONS"]["sslmode"], "require")

    def test_produccion_exige_postgresql(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "DATABASE_URL"):
            self.cargar_configuracion(DJANGO_DEBUG="False")
        with self.assertRaisesMessage(ImproperlyConfigured, "PostgreSQL"):
            self.cargar_configuracion(DATABASE_URL="sqlite:///prueba.sqlite3")

    def test_render_fuerza_https_y_anade_el_dominio(self):
        configuracion = self.cargar_configuracion(
            RENDER="true",
            RENDER_EXTERNAL_HOSTNAME="render.example.invalid",
            DATABASE_URL=self.url_postgresql,
            DJANGO_DEBUG="True",
            DJANGO_ALLOWED_HOSTS="apuntes.example.invalid",
            DJANGO_CSRF_TRUSTED_ORIGINS="https://apuntes.example.invalid",
        )
        self.assertFalse(configuracion["DEBUG"])
        self.assertEqual(
            configuracion["ALLOWED_HOSTS"],
            ["apuntes.example.invalid", "render.example.invalid"],
        )
        self.assertEqual(
            configuracion["CSRF_TRUSTED_ORIGINS"],
            ["https://apuntes.example.invalid", "https://render.example.invalid"],
        )
        self.assertEqual(
            configuracion["SECURE_PROXY_SSL_HEADER"],
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )
        self.assertTrue(configuracion["SECURE_SSL_REDIRECT"])
        self.assertTrue(configuracion["SESSION_COOKIE_SECURE"])
        self.assertTrue(configuracion["CSRF_COOKIE_SECURE"])
        self.assertEqual(configuracion["SECURE_HSTS_SECONDS"], 86400)
        self.assertEqual(
            configuracion["MIDDLEWARE"][1],
            "whitenoise.middleware.WhiteNoiseMiddleware",
        )
        self.assertEqual(
            configuracion["STORAGES"]["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedManifestStaticFilesStorage",
        )

    def test_produccion_rechaza_origenes_y_hosts_inseguros(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "ALLOWED_HOSTS"):
            self.cargar_configuracion(
                DATABASE_URL=self.url_postgresql, DJANGO_ALLOWED_HOSTS="*"
            )
        with self.assertRaisesMessage(ImproperlyConfigured, "TRUSTED_ORIGINS"):
            self.cargar_configuracion(
                DATABASE_URL=self.url_postgresql,
                DJANGO_ALLOWED_HOSTS="apuntes.example.invalid",
                DJANGO_CSRF_TRUSTED_ORIGINS="http://apuntes.example.invalid",
            )


class PruebasCuentasDemostracion(TestCase):
    entorno = {
        "CREAR_CUENTAS_DEMO": "true",
        "DEMO_ANA_PASSWORD": "Solo-prueba-kQ9MX5v_Fm",
        "DEMO_BERTA_PASSWORD": "Solo-prueba-pC6YG8t_Zw",
    }

    def ejecutar_comando(self, **variables):
        salida = StringIO()
        with patch.dict(environ, {**self.entorno, **variables}, clear=True):
            call_command("crear_cuentas_demo", stdout=salida)
        return salida.getvalue()

    def test_crea_dos_usuarios_activos_sin_privilegios_con_hash(self):
        salida = self.ejecutar_comando()
        for nombre, variable in (("ana", "ANA"), ("berta", "BERTA")):
            usuario = get_user_model().objects.get(username=f"demo_{nombre}")
            clave = self.entorno[f"DEMO_{variable}_PASSWORD"]
            self.assertEqual(usuario.email, f"{nombre}@example.com")
            self.assertTrue(usuario.check_password(clave))
            self.assertNotEqual(usuario.password, clave)
            self.assertNotIn(clave, salida)
            self.assertTrue(usuario.is_active)
            self.assertFalse(usuario.is_staff)
            self.assertFalse(usuario.is_superuser)
            self.assertFalse(usuario.groups.exists())
            self.assertFalse(usuario.user_permissions.exists())

    def test_es_idempotente_y_no_cambia_claves_existentes(self):
        self.ejecutar_comando()
        usuarios = get_user_model().objects.filter(username__startswith="demo_")
        hashes = dict(usuarios.values_list("username", "password"))
        self.assertIn(
            "creadas: 0",
            self.ejecutar_comando(DEMO_ANA_PASSWORD="otra-clave-de-prueba"),
        )
        self.assertEqual(dict(usuarios.values_list("username", "password")), hashes)

    def test_colision_en_username_de_segunda_cuenta_no_crea_la_primera(self):
        modelo_usuario = get_user_model()
        modelo_usuario.objects.create_user(
            username="DEMO_BERTA", email="otra@example.com"
        )
        with self.assertRaisesMessage(CommandError, "Colisión"):
            self.ejecutar_comando()
        self.assertFalse(modelo_usuario.objects.filter(username="demo_ana").exists())

    def test_no_duplica_correos_de_usuarios_o_allauth(self):
        modelo_usuario = get_user_model()
        usuario = modelo_usuario.objects.create_user(
            username="otra", email="  BERTA@EXAMPLE.COM  "
        )
        with self.assertRaisesMessage(CommandError, "Colisión"):
            self.ejecutar_comando()
        usuario.email = ""
        usuario.save(update_fields=["email"])
        EmailAddress.objects.create(user=usuario, email="berta@example.com")
        with self.assertRaisesMessage(CommandError, "Colisión"):
            self.ejecutar_comando()
        self.assertFalse(
            modelo_usuario.objects.filter(username__startswith="demo_").exists()
        )

    def test_rechaza_cuenta_existente_con_privilegios_y_la_conserva(self):
        usuario = get_user_model().objects.create_user(
            username="demo_ana", email="ana@example.com", is_staff=True
        )
        with self.assertRaisesMessage(CommandError, "privilegios"):
            self.ejecutar_comando()
        usuario.refresh_from_db()
        self.assertTrue(usuario.is_staff)

    def test_exige_activacion_y_claves_antes_de_crear(self):
        with self.assertRaisesMessage(CommandError, "CREAR_CUENTAS_DEMO"):
            self.ejecutar_comando(CREAR_CUENTAS_DEMO="")
        with self.assertRaisesMessage(CommandError, "DEMO_BERTA_PASSWORD"):
            self.ejecutar_comando(DEMO_BERTA_PASSWORD="")
        self.assertFalse(
            get_user_model().objects.filter(username__startswith="demo_").exists()
        )
