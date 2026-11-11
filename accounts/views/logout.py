from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.utils import OpenApiResponse, extend_schema
from accounts.serializers.logout import LogoutSerializer
from accounts.serializers.api_responses import MessageResponseSerializer


class LogoutView(GenericAPIView):
    serializer_class = LogoutSerializer
    permission_classes = [IsAuthenticated]
    @extend_schema(
        tags=["Auth"],
        summary="Log out",
        description="Blacklists the supplied refresh JWT. Authentication is required.",
        request=LogoutSerializer,
        responses={
            200: MessageResponseSerializer,
            400: OpenApiResponse(description="Refresh token is invalid or expired."),
            401: OpenApiResponse(description="Authentication required."),
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {"message": "Logout successful."},
            status=status.HTTP_200_OK
        )
