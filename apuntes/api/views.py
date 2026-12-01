from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from guardian.models import GroupObjectPermission, UserObjectPermission
from guardian.shortcuts import (
    assign_perm,
    get_objects_for_user,
    get_users_with_perms,
    remove_perm,
)
from django.views.decorators.cache import never_cache
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    action,
    api_view,
    authentication_classes,
    permission_classes,
    renderer_classes,
)
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken

from apuntes.models import Apunte, filtrar_por_correo

from .permissions import PermisoApunte
from .serializers import ApunteSerializer, CorreoDestinatarioSerializer


class ApunteViewSet(ModelViewSet):
    serializer_class = ApunteSerializer
    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated, PermisoApunte)
    renderer_classes = (JSONRenderer,)

    error_destinatario = "No se pudo identificar un destinatario válido."

    def get_queryset(self):
        usuario = self.request.user
        apuntes = get_objects_for_user(
            usuario,
            "apuntes.view_apunte",
            klass=Apunte,
            accept_global_perms=False,
            with_superuser=False,
            use_groups=False,
        )
        if self.action in ("compartir", "revocar", "destroy"):
            return apuntes.select_for_update()
        if self.action != "list":
            return apuntes

        tipo = self.request.query_params.get("tipo", "propios")
        if tipo == "propios":
            apuntes = apuntes.filter(propietario=usuario)
        elif tipo == "compartidos":
            apuntes = apuntes.exclude(propietario=usuario)
        else:
            raise ValidationError({"tipo": "Usa «propios» o «compartidos»."})

        busqueda = self.request.query_params.get("search", "").strip()
        if busqueda:
            apuntes = apuntes.filter(
                Q(titulo__icontains=busqueda)
                | Q(asignatura__icontains=busqueda)
            )
        return apuntes

    @transaction.atomic
    def perform_create(self, serializer):
        usuario = self.request.user
        apunte = serializer.save(propietario=usuario)
        for permiso in ("view_apunte", "change_apunte", "delete_apunte"):
            assign_perm(permiso, usuario, apunte)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        # Comparte el bloqueo del apunte con las operaciones de acceso.
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, apunte):
        # Guardian usa referencias genéricas que no se borran en cascada.
        referencia = {
            "content_type": ContentType.objects.get_for_model(apunte),
            "object_pk": str(apunte.pk),
        }
        UserObjectPermission.objects.filter(**referencia).delete()
        GroupObjectPermission.objects.filter(**referencia).delete()
        apunte.delete()

    def _destinatarios(self, apunte):
        return get_users_with_perms(
            apunte,
            with_group_users=False,
            with_superusers=False,
            only_with_perms_in=["view_apunte"],
        ).exclude(pk=apunte.propietario_id)

    def _buscar_destinatario(self, usuarios):
        serializer = self.get_serializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        correo = serializer.validated_data["correo"]
        coincidencias = list(
            filtrar_por_correo(usuarios, correo).order_by("pk")[:2]
        )
        if len(coincidencias) != 1:
            raise ValidationError({"correo": self.error_destinatario})
        return coincidencias[0]

    @action(
        detail=True,
        methods=["post"],
        serializer_class=CorreoDestinatarioSerializer,
    )
    @transaction.atomic
    def compartir(self, request, *args, **kwargs):
        apunte = self.get_object()
        usuarios = get_user_model().objects.all()
        destinatario = self._buscar_destinatario(usuarios)
        if not destinatario.is_active:
            raise ValidationError({"correo": self.error_destinatario})
        if destinatario.pk == apunte.propietario_id:
            raise ValidationError(
                {"correo": "No puedes compartir un apunte contigo mismo."}
            )

        assign_perm("view_apunte", destinatario, apunte)
        return Response({"correo": destinatario.email.strip()})

    @action(detail=True, methods=["get"])
    def compartidos(self, request, *args, **kwargs):
        apunte = self.get_object()
        correos = (
            self._destinatarios(apunte)
            .order_by("email", "pk")
            .values_list("email", flat=True)
        )
        return Response([correo.strip() for correo in correos])

    @action(
        detail=True,
        methods=["post"],
        serializer_class=CorreoDestinatarioSerializer,
    )
    @transaction.atomic
    def revocar(self, request, *args, **kwargs):
        apunte = self.get_object()
        destinatario = self._buscar_destinatario(self._destinatarios(apunte))
        remove_perm("view_apunte", destinatario, apunte)
        return Response({"correo": destinatario.email.strip()})


@never_cache
@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
@renderer_classes([JSONRenderer])
def token_desde_sesion(request):
    return Response({"access": str(AccessToken.for_user(request.user))})
