from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apuntes.models import Apunte


class PruebasInterfazApuntes(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.ana = usuarios.create_user("ana", first_name="Ana")
        otro = usuarios.create_user("otro")
        cls.ajeno = Apunte.objects.create(
            titulo="Título privado", asignatura="Álgebra",
            contenido="<script>dato_privado()</script>", propietario=otro,
        )

    def test_raiz_sin_sesion_redirige_al_inicio_de_sesion(self):
        respuesta = self.client.get("/")
        self.assertRedirects(respuesta, reverse("inicio_sesion"))

    def test_raiz_con_sesion_redirige_a_mis_apuntes(self):
        self.client.force_login(self.ana)
        respuesta = self.client.get("/")
        self.assertRedirects(respuesta, reverse("panel_autenticacion"))

    def test_todas_las_pantallas_de_apuntes_exigen_sesion(self):
        rutas = (
            reverse("panel_autenticacion"),
            reverse("apuntes_compartidos"),
            reverse("nuevo_apunte"),
            reverse("detalle_apunte", args=[self.ajeno.pk]),
            reverse("editar_apunte", args=[self.ajeno.pk]),
        )
        inicio = reverse("inicio_sesion")
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                respuesta = self.client.get(ruta)
                self.assertRedirects(respuesta, f"{inicio}?next={ruta}")

    def test_navegacion_selecciona_tipo_y_busca_en_la_api(self):
        self.client.force_login(self.ana)
        propios = reverse("panel_autenticacion")
        compartidos = reverse("apuntes_compartidos")
        nuevo = reverse("nuevo_apunte")
        for ruta, tipo in ((propios, "propios"), (compartidos, "compartidos")):
            with self.subTest(tipo=tipo):
                respuesta = self.client.get(ruta)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, f'href="{propios}"')
                self.assertContains(respuesta, f'href="{compartidos}"')
                self.assertContains(respuesta, f'data-tipo="{tipo}"')
                self.assertContains(respuesta, 'name="search"')
                self.assertContains(respuesta, 'id="skeleton"')
                self.assertContains(respuesta, 'data-bs-toggle="offcanvas"')
                if tipo == "propios":
                    self.assertContains(respuesta, f'href="{nuevo}"')
                else:
                    self.assertNotContains(respuesta, f'href="{nuevo}"')

    def test_plantillas_de_detalle_y_edicion_no_consultan_apuntes(self):
        self.client.force_login(self.ana)
        for nombre in ("detalle_apunte", "editar_apunte"):
            with self.subTest(nombre=nombre):
                ruta = reverse(nombre, args=[self.ajeno.pk])
                with CaptureQueriesContext(connection) as consultas:
                    respuesta = self.client.get(ruta)
                self.assertEqual(respuesta.status_code, 200)
                self.assertFalse(any(
                    "apuntes_apunte" in consulta["sql"]
                    for consulta in consultas
                ))
                self.assertNotContains(respuesta, self.ajeno.titulo)
                self.assertNotContains(respuesta, self.ajeno.contenido)
                self.assertContains(respuesta, 'data-api="/api/apuntes/"')
                self.assertContains(
                    respuesta, 'data-puente="/api/auth/sesion/"'
                )

    def test_formulario_reutiliza_campos_y_no_recibe_post_en_la_web(self):
        self.client.force_login(self.ana)
        nuevo = reverse("nuevo_apunte")
        editar = reverse("editar_apunte", args=[self.ajeno.pk])
        pantallas = ((nuevo, "Nuevo apunte"), (editar, "Editar apunte"))
        for ruta, titulo in pantallas:
            respuesta = self.client.get(ruta)
            self.assertContains(respuesta, f"<h1>{titulo}</h1>", html=True)
            for campo in ("titulo", "asignatura", "contenido"):
                self.assertContains(respuesta, f'name="{campo}"')
            respuesta = self.client.post(ruta, {"titulo": "Cambio"})
            self.assertEqual(respuesta.status_code, 405)
        self.ajeno.refresh_from_db()
        self.assertEqual(self.ajeno.titulo, "Título privado")

    def test_acciones_del_dueno_ocultas_hasta_autorizar_detalle(self):
        self.client.force_login(self.ana)
        ruta = reverse("detalle_apunte", args=[self.ajeno.pk])
        respuesta = self.client.get(ruta, {"origen": "compartidos"})
        self.assertContains(respuesta, 'data-tipo="compartidos"')
        self.assertContains(respuesta, 'class="lectura-acciones" hidden')
        self.assertContains(respuesta, 'id="modal-eliminar"')
        self.assertContains(respuesta, 'id="modal-accesos"')
