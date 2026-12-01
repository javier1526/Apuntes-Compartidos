from rest_framework import serializers

from apuntes.models import Apunte


class ApunteSerializer(serializers.ModelSerializer):
    es_propietario = serializers.SerializerMethodField()

    class Meta:
        model = Apunte
        fields = (
            "id",
            "titulo",
            "asignatura",
            "contenido",
            "propietario",
            "fecha_creacion",
            "fecha_modificacion",
            "es_propietario",
        )
        read_only_fields = (
            "id", "propietario", "fecha_creacion", "fecha_modificacion"
        )
        extra_kwargs = {"contenido": {"trim_whitespace": False}}

    def validate_contenido(self, contenido):
        if not contenido.strip():
            raise serializers.ValidationError(
                "El contenido no puede estar vacío."
            )
        return contenido

    def get_es_propietario(self, apunte):
        return apunte.propietario_id == self.context["request"].user.pk


class CorreoDestinatarioSerializer(serializers.Serializer):
    correo = serializers.EmailField(max_length=254)
