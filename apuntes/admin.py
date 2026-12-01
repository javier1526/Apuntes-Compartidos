from allauth.socialaccount.models import SocialApp
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import correo_en_uso


class CorreoUnicoEnAdmin:
    def clean_email(self):
        correo = self.cleaned_data["email"].strip().lower()
        if correo_en_uso(correo, self.instance.pk):
            raise ValidationError("Este correo ya está registrado.")
        return correo


class FormularioAltaUsuario(CorreoUnicoEnAdmin, AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        fields = (*AdminUserCreationForm.Meta.fields, "email")


class FormularioEdicionUsuario(CorreoUnicoEnAdmin, UserChangeForm):
    def save(self, commit=True):
        correo_original = self.initial.get("email", "")
        correo_enviado = self.data.get(self.add_prefix("email"))
        if (
            correo_enviado is not None
            and correo_enviado.strip() == correo_original.strip()
        ):
            self.instance.email = correo_original
        return super().save(commit=commit)


class AdministracionUsuarios(UserAdmin):
    form = FormularioEdicionUsuario
    add_form = FormularioAltaUsuario
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": (
            "username", "email", "usable_password", "password1", "password2",
        )}),
    )


admin.site.unregister(User)
admin.site.register(User, AdministracionUsuarios)
admin.site.unregister(SocialApp)
