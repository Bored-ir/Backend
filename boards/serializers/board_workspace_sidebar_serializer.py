
from rest_framework import serializers

from boards.models import Board


class BoardWorkspaceSidebarSerializer(serializers.ModelSerializer):
    class Meta:
        model = Board
        fields = "__all__"
