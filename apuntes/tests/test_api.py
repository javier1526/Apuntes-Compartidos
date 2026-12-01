from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone
from guardian.core import ObjectPermissionChecker
from guardian.models import GroupObjectPermission, UserObjectPermission
from guardian.shortcuts import assign_perm, remove_perm
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apuntes.models import Apunte


class PruebasApiApuntes(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.credenciales = {
            "username": "estudiante",
            "password": "solo-pruebas",
        }
        cls.dueno = get_user_model().objects.create_user(**cls.credenciales)
        cls.otro = get_user_model().objects.create_user(username="otro")

    def setUp(self):
        self.lista = reverse("apunte-list")
        self.datos = {
            "titulo": "Resumen de matrices",
            "asignatura": "Álgebra",
            "contenido": "  Determinante de una matriz.\n",
        }
        self.autorizar(self.client, AccessToken.for_user(self.dueno))

    def autorizar(self, cliente, access):
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def crear_apunte(self, **cambios):
        respuesta = self.client.post(
            self.lista, {**self.datos, **cambios}, format="json"
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta["Content-Type"], "application/json")
        return respuesta.json()

    def detalle(self, apunte):
        return reverse("apunte-detail", args=[apunte["id"]])

    def test_emision_renovacion_y_uso_de_jwt_por_las_rutas(self):
        cliente = APIClient()
        emision = cliente.post(
            reverse("token_obtain_pair"), self.credenciales, format="json"
        )
        self.assertEqual(emision.status_code, 200)
        self.assertEqual(emision["Content-Type"], "application/json")
        self.assertEqual(set(emision.json()), {"access", "refresh"})
        renovacion = cliente.post(
            reverse("token_refresh"),
            {"refresh": emision.json()["refresh"]},
            format="json",
        )
        self.assertEqual(renovacion.status_code, 200)
        self.assertEqual(set(renovacion.json()), {"access"})
        self.autorizar(cliente, renovacion.json()["access"])
        self.assertEqual(cliente.get(self.lista).status_code, 200)

    def test_credenciales_incorrectas_y_refresh_invalido(self):
        cliente = APIClient()
        respuesta = cliente.post(
            reverse("token_obtain_pair"),
            {**self.credenciales, "password": "incorrecta"},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 401)
        respuesta = cliente.post(
            reverse("token_refresh"), {"refresh": "invalido"}, format="json"
        )
        self.assertEqual(respuesta.status_code, 401)

    def test_operaciones_requieren_jwt_valido(self):
        apunte = self.crear_apunte()
        detalle = self.detalle(apunte)
        cliente = APIClient()
        for metodo, ruta in (
            ("get", self.lista),
            ("post", self.lista),
            ("get", detalle),
            ("put", detalle),
            ("patch", detalle),
            ("delete", detalle),
        ):
            with self.subTest(metodo=metodo, ruta=ruta):
                respuesta = getattr(cliente, metodo)(ruta)
                self.assertEqual(respuesta.status_code, 401)

        self.autorizar(cliente, "invalido")
        self.assertEqual(cliente.get(self.lista).status_code, 401)
        access = AccessToken.for_user(self.dueno)
        access.set_exp(lifetime=-timedelta(minutes=1))
        self.autorizar(cliente, access)
        self.assertEqual(cliente.get(self.lista).status_code, 401)

    def test_crud_del_propietario(self):
        apunte = self.crear_apunte()
        self.assertEqual(apunte["propietario"], self.dueno.pk)
        self.assertTrue(apunte["es_propietario"])
        self.assertEqual(apunte["contenido"], self.datos["contenido"])
        self.assertEqual(self.client.get(self.lista).json(), [apunte])
        detalle = self.detalle(apunte)
        consulta = self.client.get(detalle)
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(consulta.json(), apunte)

        reemplazo = {
            "titulo": "Vectores",
            "asignatura": "Geometría",
            "contenido": "Base",
        }
        respuesta = self.client.put(detalle, reemplazo, format="json")
        self.assertEqual(respuesta.status_code, 200)
        for campo, valor in reemplazo.items():
            self.assertEqual(respuesta.json()[campo], valor)
        respuesta = self.client.patch(
            detalle, {"titulo": "Vectores II"}, format="json"
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["titulo"], "Vectores II")
        self.assertEqual(respuesta.json()["contenido"], "Base")
        self.assertEqual(
            respuesta.json()["fecha_creacion"], apunte["fecha_creacion"]
        )

        respuesta = self.client.delete(detalle)
        self.assertEqual(respuesta.status_code, 204)
        self.assertEqual(respuesta.content, b"")
        self.assertEqual(self.client.get(detalle).status_code, 404)
        self.assertEqual(self.client.get(self.lista).json(), [])

    def test_campos_controlados_por_servidor(self):
        fecha_enviada = "2000-01-01T00:00:00Z"
        campos = {
            "id": 9999999,
            "propietario": self.otro.pk,
            "fecha_creacion": fecha_enviada,
            "fecha_modificacion": fecha_enviada,
            "es_propietario": False,
        }
        apunte = self.crear_apunte(**campos)
        self.assertNotEqual(apunte["id"], campos["id"])
        self.assertEqual(apunte["propietario"], self.dueno.pk)
        self.assertNotEqual(apunte["fecha_creacion"], fecha_enviada)
        solicitudes = (("patch", campos), ("put", {**self.datos, **campos}))
        for metodo, datos in solicitudes:
            with self.subTest(metodo=metodo):
                respuesta = getattr(self.client, metodo)(
                    self.detalle(apunte), datos, format="json"
                )
                self.assertEqual(respuesta.status_code, 200)
                resultado = respuesta.json()
                self.assertEqual(resultado["id"], apunte["id"])
                self.assertEqual(resultado["propietario"], self.dueno.pk)
                self.assertEqual(
                    resultado["fecha_creacion"], apunte["fecha_creacion"]
                )
                self.assertNotEqual(
                    resultado["fecha_modificacion"], fecha_enviada
                )
                self.assertTrue(resultado["es_propietario"])

    def test_campos_obligatorios_y_limites(self):
        respuesta = self.client.post(self.lista, {}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(set(respuesta.json()), set(self.datos))
        for campo, limite in (
            ("titulo", 150),
            ("asignatura", 100),
            ("contenido", 20_000),
        ):
            for valor in ("", " \n\t ", "x" * (limite + 1)):
                with self.subTest(campo=campo, longitud=len(valor)):
                    respuesta = self.client.post(
                        self.lista, {**self.datos, campo: valor}, format="json"
                    )
                    self.assertEqual(respuesta.status_code, 400)
                    self.assertIn(campo, respuesta.json())
        self.assertFalse(Apunte.objects.exists())
        apunte = self.crear_apunte(
            titulo="x" * 150, asignatura="x" * 100, contenido="x" * 20_000
        )
        detalle = self.detalle(apunte)
        parcial = self.client.patch(
            detalle, {"contenido": "  "}, format="json"
        )
        reemplazo = self.client.put(
            detalle, {"titulo": "Solo título"}, format="json"
        )
        self.assertEqual(parcial.status_code, 400)
        self.assertEqual(reemplazo.status_code, 400)

    def test_filtros_busqueda_y_orden(self):
        primero = self.crear_apunte()
        segundo = self.crear_apunte(titulo="Vectores", asignatura="Matrices")
        tercero = self.crear_apunte(titulo="Historia", asignatura="Sociales")
        ahora = timezone.now()
        Apunte.objects.filter(pk__in=[primero["id"], segundo["id"]]).update(
            fecha_modificacion=ahora + timedelta(seconds=1)
        )
        Apunte.objects.filter(pk=tercero["id"]).update(
            fecha_modificacion=ahora
        )

        respuesta = self.client.get(self.lista, {"tipo": "propios"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [apunte["id"] for apunte in respuesta.json()],
            [primero["id"], segundo["id"], tercero["id"]],
        )
        respuesta = self.client.get(self.lista, {"search": " MATRICES "})
        self.assertEqual(
            [apunte["id"] for apunte in respuesta.json()],
            [primero["id"], segundo["id"]],
        )
        respuesta = self.client.get(self.lista, {"search": "Determinante"})
        self.assertEqual(respuesta.json(), [])
        respuesta = self.client.get(self.lista, {"tipo": "compartidos"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), [])
        respuesta = self.client.get(self.lista, {"tipo": "todos"})
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("tipo", respuesta.json())

    def test_ignora_permisos_ajenos_sin_lectura_incluso_con_superusuario(self):
        apunte = self.crear_apunte()
        objeto = Apunte.objects.get(pk=apunte["id"])
        for permiso in ("change_apunte", "delete_apunte"):
            assign_perm(permiso, self.otro, objeto)
        cliente = APIClient()
        self.autorizar(cliente, AccessToken.for_user(self.otro))
        for superusuario in (False, True):
            self.otro.is_superuser = superusuario
            self.otro.save(update_fields=["is_superuser"])
            self.assertEqual(cliente.get(self.lista).json(), [])
            for metodo in ("get", "put", "patch", "delete"):
                with self.subTest(metodo=metodo, superusuario=superusuario):
                    respuesta = getattr(cliente, metodo)(self.detalle(apunte))
                    self.assertEqual(respuesta.status_code, 404)
                    self.assertEqual(set(respuesta.json()), {"detail"})
        self.assertTrue(Apunte.objects.filter(pk=objeto.pk).exists())

    def test_requiere_permisos_directos_del_dueno(self):
        apunte = self.crear_apunte()
        detalle = self.detalle(apunte)
        objeto = Apunte.objects.get(pk=apunte["id"])
        self.assertEqual(
            set(ObjectPermissionChecker(self.dueno).get_user_perms(objeto)),
            {"view_apunte", "change_apunte", "delete_apunte"},
        )
        grupo = Group.objects.create(name="prueba")
        self.dueno.groups.add(grupo)
        for accion in ("view", "change", "delete"):
            permiso = f"{accion}_apunte"
            remove_perm(permiso, self.dueno, objeto)
            assign_perm(permiso, grupo, objeto)
            self.dueno.user_permissions.add(
                Permission.objects.get(
                    content_type__app_label="apuntes", codename=permiso
                )
            )
        self.dueno.is_superuser = True
        self.dueno.save(update_fields=["is_superuser"])
        self.assertEqual(self.client.get(self.lista).json(), [])
        self.assertEqual(self.client.get(detalle).status_code, 404)
        assign_perm("view_apunte", self.dueno, objeto)
        self.assertEqual(self.client.get(detalle).status_code, 200)
        respuesta = self.client.patch(detalle, {}, format="json")
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.client.delete(detalle).status_code, 403)

    def test_creacion_y_permisos_se_revierten_juntos(self):
        def asignar(permiso, usuario, apunte):
            if permiso == "change_apunte":
                raise RuntimeError("Fallo de prueba al asignar un permiso")
            return assign_perm(permiso, usuario, apunte)

        with patch("apuntes.api.views.assign_perm", side_effect=asignar):
            with self.assertRaises(RuntimeError):
                self.client.post(self.lista, self.datos, format="json")
        self.assertFalse(Apunte.objects.exists())
        tipo = ContentType.objects.get_for_model(Apunte)
        permisos = UserObjectPermission.objects.filter(content_type=tipo)
        self.assertFalse(permisos.exists())

    def test_eliminar_limpia_permisos_genericos_del_objeto(self):
        apunte = self.crear_apunte()
        objeto = Apunte.objects.get(pk=apunte["id"])
        grupo = Group.objects.create(name="prueba")
        assign_perm("view_apunte", grupo, objeto)
        assign_perm("view_apunte", self.otro, objeto)
        tipo = ContentType.objects.get_for_model(objeto)
        respuesta = self.client.delete(self.detalle(apunte))
        self.assertEqual(respuesta.status_code, 204)
        for modelo in (UserObjectPermission, GroupObjectPermission):
            self.assertFalse(
                modelo.objects.filter(
                    content_type=tipo, object_pk=str(apunte["id"])
                ).exists()
            )
