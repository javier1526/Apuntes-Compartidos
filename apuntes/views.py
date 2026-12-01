from allauth.socialaccount.providers.google.views import oauth2_login
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST


class InicioSesion(LoginView):
    template_name = "autenticacion/inicio_sesion.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["google_configurado"] = bool(
            settings.SOCIALACCOUNT_PROVIDERS["google"].get("APPS")
        )
        return contexto


@never_cache
def inicio(request):
    destino = (
        settings.LOGIN_REDIRECT_URL
        if request.user.is_authenticated
        else settings.LOGIN_URL
    )
    return redirect(destino)


@require_POST
@csrf_protect
def iniciar_google(request):
    # El proveedor permite ampliar el flujo con parámetros de la URL.
    if request.GET or set(request.POST) - {"csrfmiddlewaretoken"}:
        return HttpResponseBadRequest(
            "Parámetros de inicio de sesión inválidos."
        )
    return oauth2_login(request)


@never_cache
@login_required
@require_GET
def listar_apuntes(request, tipo="propios"):
    titulo = "Mis apuntes" if tipo == "propios" else "Compartidos conmigo"
    contexto = {"tipo": tipo, "titulo": titulo}
    return render(request, "apuntes/listado.html", contexto)


@never_cache
@login_required
@require_GET
def detalle_apunte(request, apunte_id):
    return render(request, "apuntes/detalle.html", {
        "apunte_id": apunte_id,
        "tipo": (
            "compartidos" if request.GET.get("origen") == "compartidos"
            else "propios"
        ),
    })


@never_cache
@login_required
@require_GET
def formulario_apunte(request, apunte_id=None):
    return render(
        request, "apuntes/formulario.html", {"apunte_id": apunte_id}
    )
