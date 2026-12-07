from rest_framework import serializers

from .models import BrokerConnection


class BrokerConnectionSerializer(serializers.ModelSerializer):

    class Meta:

        model = BrokerConnection

        fields = "__all__"

        read_only_fields = (
            "id",
            "user",
            "connected",
            "created_at",
            "updated_at",
        )