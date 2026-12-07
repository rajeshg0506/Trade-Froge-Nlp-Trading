from rest_framework import serializers
from .models import PaperPortfolio, PaperPosition


class PaperPortfolioSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaperPortfolio
        fields = "__all__"


class PaperPositionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaperPosition
        fields = "__all__"