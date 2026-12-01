from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone
from guardian.core import ObjectPermissionChecker
from guardian.models import GroupObjectPermission, UserObjectPermission
from guardian.shortcuts import assign_perm
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apuntes.models import Apunte


class PruebasApuntesCompartidos(APITestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.dueno = usuarios.create_user("ana", email="ana@example.com")
        cls.destinatario = usuarios.create_user(
            "berta", email="berta@example.com"
        )
        cls.ajeno = usuarios.create_user("carlos", email="carlos@example.com")

    def setUp(self):
        self.lista = reverse("apunte-list")
        self.cliente_dueno = self._cliente(self.dueno)
        self.cliente_destinatario = self._cliente(self.destinatario)
        self.cliente_ajeno = self._cliente(self.ajeno)
        self.apunte = self._crear_apunte(self.cliente_dueno)

    def _cliente(self, usuario):
        cliente = APIClient()
        cliente.credentials(
            HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(usuario)}"
        )
        return cliente

    def _crear_apunte(self, cliente, **cambios):
        datos = {
            "titulo": "Resumen de matrices",
            "asignatura": "Álgebra",
            "contenido": "Determinantes.",
            **cambios,
        }
        respuesta = cliente.post(self.lista, datos, format="json")
        self.assertEqual(respuesta.status_code, 201)
        return Apunte.objects.get(pk=respuesta.json()["id"])

    def _ruta(self, accion, apunte=None):
        objeto = self.apunte if apunte is None else apunte
        return reverse(f"apunte-{accion}", args=[objeto.pk])

    def _compartir(self, usuario, apunte=None):
        respuesta = self.cliente_dueno.post(
            self._ruta("compartir", apunte),
            {"correo": usuario.email},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def _permisos(self, usuario):
        return set(
            ObjectPermissionChecker(usuario).get_user_perms(self.apunte)
        )

    def test_privacidad_y_lectura_individual_al_compartir(self):
        detalle = self._ruta("detail")
        for cliente in (self.cliente_destinatario, self.cliente_ajeno):
            self.assertEqual(cliente.get(detalle).status_code, 404)
            respuesta = cliente.get(self.lista, {"tipo": "compartidos"})
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.json(), [])

        self._compartir(self.destinatario)
        self.assertEqual(self._permisos(self.destinatario), {"view_apunte"})
        respuesta = self.cliente_destinatario.get(detalle)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["contenido"], self.apunte.contenido)
        self.assertFalse(respuesta.json()["es_propietario"])
        self.assertEqual(self.cliente_ajeno.get(detalle).status_code, 404)
        respuesta = self.cliente_ajeno.get(self.lista, {"tipo": "compartidos"})
        self.assertEqual(respuesta.json(), [])

    def test_filtros_predeterminado_busqueda_y_orden_en_compartidos(self):
        segundo = self._crear_apunte(
            self.cliente_dueno, titulo="Vectores", asignatura="Matrices"
        )
        tercero = self._crear_apunte(
            self.cliente_dueno, titulo="Historia", asignatura="Sociales"
        )
        propio = self._crear_apunte(self.cliente_destinatario)
        for apunte in (self.apunte, segundo, tercero):
            self._compartir(self.destinatario, apunte)

        Apunte.objects.filter(pk__in=(segundo.pk, tercero.pk)).update(
            fecha_modificacion=timezone.now() + timedelta(seconds=1)
        )
        for parametros in ({}, {"tipo": "propios"}):
            respuesta = self.cliente_destinatario.get(self.lista, parametros)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(
                [item["id"] for item in respuesta.json()], [propio.pk]
            )

        respuesta = self.cliente_destinatario.get(
            self.lista, {"tipo": "compartidos"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [item["id"] for item in respuesta.json()],
            [segundo.pk, tercero.pk, self.apunte.pk],
        )
        respuesta = self.cliente_destinatario.get(
            self.lista, {"tipo": "compartidos", "search": " MATRICES "}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [item["id"] for item in respuesta.json()],
            [segundo.pk, self.apunte.pk],
        )

    def test_normaliza_correo_y_no_duplica_el_permiso(self):
        self.destinatario.email = " Berta@example.com "
        self.destinatario.save(update_fields=["email"])
        for correo in ("  BERTA@EXAMPLE.COM ", "berta@example.com"):
            respuesta = self.cliente_dueno.post(
                self._ruta("compartir"), {"correo": correo}, format="json"
            )
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta["Content-Type"], "application/json")
            self.assertEqual(respuesta.json(), {"correo": "Berta@example.com"})
        permisos = UserObjectPermission.objects.filter(
            user=self.destinatario,
            object_pk=str(self.apunte.pk),
            permission__content_type=ContentType.objects.get_for_model(Apunte),
        )
        self.assertEqual(permisos.count(), 1)
        self.assertEqual(self._permisos(self.destinatario), {"view_apunte"})

    def test_rechaza_compartir_con_el_propio_dueno(self):
        permisos = self._permisos(self.dueno)
        respuesta = self.cliente_dueno.post(
            self._ruta("compartir"),
            {"correo": self.dueno.email},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("contigo mismo", respuesta.json()["correo"])
        self.assertEqual(self._permisos(self.dueno), permisos)
        self.assertEqual(
            self.cliente_dueno.get(self._ruta("compartidos")).json(), []
        )

    def test_correo_inexistente_inactivo_o_ambiguo_da_el_mismo_error(self):
        self.ajeno.is_active = False
        self.ajeno.save(update_fields=["is_active"])
        ruta = self._ruta("compartir")
        esperado = {"correo": "No se pudo identificar un destinatario válido."}
        correos = ("nadie@example.com", self.ajeno.email, "ber@example.com")
        for correo in correos:
            respuesta = self.cliente_dueno.post(
                ruta, {"correo": correo}, format="json"
            )
            self.assertEqual(respuesta.status_code, 400)
            self.assertEqual(respuesta.json(), esperado)

        self.ajeno.email = self.destinatario.email.upper()
        self.ajeno.save(update_fields=["email"])
        respuesta = self.cliente_dueno.post(
            ruta, {"correo": self.destinatario.email}, format="json"
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.json(), esperado)
        self.assertEqual(self._permisos(self.destinatario), set())
        self.assertEqual(self._permisos(self.ajeno), set())

    def test_compartir_y_revocar_validan_el_cuerpo_json(self):
        for accion in ("compartir", "revocar"):
            for datos in ({}, {"correo": "   "}, {"correo": "sin-arroba"}):
                with self.subTest(accion=accion, datos=datos):
                    respuesta = self.cliente_dueno.post(
                        self._ruta(accion), datos, format="json"
                    )
                    self.assertEqual(respuesta.status_code, 400)
                    self.assertIn("correo", respuesta.json())

    def test_solo_dueno_puede_editar_eliminar_y_gestionar_accesos(self):
        self._compartir(self.destinatario)
        for cliente, codigo in (
            (self.cliente_destinatario, 403),
            (self.cliente_ajeno, 404),
        ):
            for metodo, accion in (
                ("put", "detail"),
                ("patch", "detail"),
                ("delete", "detail"),
                ("post", "compartir"),
                ("get", "compartidos"),
                ("post", "revocar"),
            ):
                with self.subTest(metodo=metodo, accion=accion, codigo=codigo):
                    respuesta = getattr(cliente, metodo)(self._ruta(accion))
                    self.assertEqual(respuesta.status_code, codigo)
                    self.assertEqual(set(respuesta.json()), {"detail"})
        self.apunte.refresh_from_db()
        self.assertEqual(self.apunte.titulo, "Resumen de matrices")
        self.assertEqual(self._permisos(self.ajeno), set())
        self.assertEqual(self._permisos(self.destinatario), {"view_apunte"})

    def test_dueno_lista_solo_destinatarios_con_permiso_directo(self):
        grupo = Group.objects.create(name="grupo")
        self.ajeno.groups.add(grupo)
        assign_perm("view_apunte", grupo, self.apunte)
        assign_perm("change_apunte", self.ajeno, self.apunte)
        destino = self.destinatario
        self._compartir(destino)
        listados = self.cliente_dueno.get(self._ruta("compartidos"))
        self.assertEqual(listados.status_code, 200)
        self.assertEqual(listados["Content-Type"], "application/json")
        self.assertEqual(listados.json(), [destino.email])

        self._compartir(self.ajeno)
        listados = self.cliente_dueno.get(self._ruta("compartidos"))
        self.assertEqual(listados.json(), [destino.email, self.ajeno.email])

    def test_revocacion_con_mismo_jwt_conserva_otros_accesos(self):
        self._compartir(self.destinatario)
        self._compartir(self.ajeno)
        assign_perm("change_apunte", self.destinatario, self.apunte)
        permisos_dueno = self._permisos(self.dueno)
        detalle = self._ruta("detail")
        cliente = self.cliente_destinatario
        self.assertEqual(cliente.get(detalle).status_code, 200)
        respuesta = self.cliente_dueno.post(
            self._ruta("revocar"),
            {"correo": f"  {self.destinatario.email.upper()}  "},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"correo": self.destinatario.email})
        self.assertEqual(cliente.get(detalle).status_code, 404)
        respuesta = cliente.get(self.lista, {"tipo": "compartidos"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), [])
        self.assertEqual(self.cliente_ajeno.get(detalle).status_code, 200)
        self.assertEqual(self._permisos(self.dueno), permisos_dueno)
        self.assertEqual(self._permisos(self.ajeno), {"view_apunte"})
        self.assertEqual(self._permisos(self.destinatario), {"change_apunte"})

    def test_revoca_a_destinatario_inactivo_aunque_otro_tenga_el_correo(self):
        self._compartir(self.destinatario)
        self.destinatario.is_active = False
        self.destinatario.save(update_fields=["is_active"])
        self.ajeno.email = self.destinatario.email
        self.ajeno.save(update_fields=["email"])
        detalle = self._ruta("detail")
        respuesta = self.cliente_destinatario.get(detalle)
        self.assertEqual(respuesta.status_code, 401)
        listados = self.cliente_dueno.get(self._ruta("compartidos"))
        self.assertEqual(listados.json(), [self.destinatario.email])
        ruta = self._ruta("revocar")
        datos = {"correo": self.destinatario.email}
        respuesta = self.cliente_dueno.post(ruta, datos, format="json")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self._permisos(self.destinatario), set())
        repetido = self.cliente_dueno.post(ruta, datos, format="json")
        self.assertEqual(repetido.status_code, 400)

    def test_revocar_un_correo_ambiguo_entre_destinatarios_es_seguro(self):
        self._compartir(self.destinatario)
        self._compartir(self.ajeno)
        self.ajeno.email = self.destinatario.email.upper()
        self.ajeno.save(update_fields=["email"])
        respuesta = self.cliente_dueno.post(
            self._ruta("revocar"),
            {"correo": self.destinatario.email},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(self._permisos(self.destinatario), {"view_apunte"})
        self.assertEqual(self._permisos(self.ajeno), {"view_apunte"})

    def test_acciones_exigen_jwt_valido_de_una_cuenta_activa(self):
        caducado = AccessToken.for_user(self.dueno)
        caducado.set_exp(lifetime=-timedelta(minutes=1))
        inactivo = AccessToken.for_user(self.destinatario)
        self.destinatario.is_active = False
        self.destinatario.save(update_fields=["is_active"])
        for token in (None, "invalido", caducado, inactivo):
            cliente = APIClient()
            if token is not None:
                cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            for metodo, accion in (
                ("post", "compartir"),
                ("get", "compartidos"),
                ("post", "revocar"),
            ):
                with self.subTest(metodo=metodo, accion=accion):
                    respuesta = getattr(cliente, metodo)(self._ruta(accion))
                    self.assertEqual(respuesta.status_code, 401)

    def test_privilegios_adicionales_no_amplian_el_acceso(self):
        grupo = Group.objects.create(name="grupo")
        self.ajeno.groups.add(grupo)
        self._compartir(self.destinatario)
        for codigo in ("view_apunte", "change_apunte", "delete_apunte"):
            assign_perm(codigo, grupo, self.apunte)
            self.ajeno.user_permissions.add(
                Permission.objects.get(
                    content_type__app_label="apuntes", codename=codigo
                )
            )
        for codigo in ("change_apunte", "delete_apunte"):
            assign_perm(codigo, self.destinatario, self.apunte)
        detalle = self._ruta("detail")
        self.assertEqual(self.cliente_ajeno.get(detalle).status_code, 404)
        for usuario in (self.ajeno, self.destinatario):
            usuario.is_superuser = True
            usuario.save(update_fields=["is_superuser"])
        self.assertEqual(self.cliente_ajeno.get(detalle).status_code, 404)
        respuesta = self.cliente_ajeno.get(self.lista, {"tipo": "compartidos"})
        self.assertEqual(respuesta.json(), [])
        cliente = self.cliente_destinatario
        self.assertEqual(cliente.get(detalle).status_code, 200)
        for metodo in ("put", "patch", "delete"):
            respuesta = getattr(cliente, metodo)(detalle)
            self.assertEqual(respuesta.status_code, 403)

    def test_eliminar_un_apunte_compartido_limpia_sus_permisos(self):
        self._compartir(self.destinatario)
        self._compartir(self.ajeno)
        grupo = Group.objects.create(name="grupo")
        assign_perm("view_apunte", grupo, self.apunte)
        detalle = self._ruta("detail")
        self.assertEqual(self.cliente_dueno.delete(detalle).status_code, 204)
        for modelo in (UserObjectPermission, GroupObjectPermission):
            permisos = modelo.objects.filter(
                content_type=ContentType.objects.get_for_model(Apunte),
                object_pk=str(self.apunte.pk),
            )
            self.assertFalse(permisos.exists())
        respuesta = self.cliente_destinatario.get(detalle)
        self.assertEqual(respuesta.status_code, 404)
        respuesta = self.cliente_destinatario.get(
            self.lista, {"tipo": "compartidos"}
        )
        self.assertEqual(respuesta.json(), [])
