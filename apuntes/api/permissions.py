from guardian.core import ObjectPermissionChecker
from rest_framework.permissions import BasePermission


class PermisoApunte(BasePermission):
    permisos = {
        "PUT": "change_apunte",
        "PATCH": "change_apunte",
        "DELETE": "delete_apunte",
    }

    def has_object_permission(self, request, view, apunte):
        es_propietario = apunte.propietario_id == request.user.pk
        if view.action != "retrieve" and not es_propietario:
            return False

        permiso = self.permisos.get(request.method, "view_apunte")
        # Solo cuentan los permisos asignados directamente sobre el apunte.
        verificador = ObjectPermissionChecker(request.user)
        return permiso in verificador.get_user_perms(apunte)
