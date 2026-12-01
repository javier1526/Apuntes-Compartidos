from django.urls import path
from rest_framework.renderers import JSONRenderer
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from .views import ApunteViewSet, token_desde_sesion

router = DefaultRouter()
router.include_root_view = False
router.register("apuntes", ApunteViewSet, basename="apunte")

urlpatterns = [
    path("auth/sesion/", token_desde_sesion, name="token_desde_sesion"),
    path(
        "token/",
        TokenObtainPairView.as_view(renderer_classes=(JSONRenderer,)),
        name="token_obtain_pair",
    ),
    path(
        "token/refresh/",
        TokenRefreshView.as_view(renderer_classes=(JSONRenderer,)),
        name="token_refresh",
    ),
    *router.urls,
]
