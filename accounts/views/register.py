from rest_framework.generics import CreateAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import OpenApiResponse, extend_schema
from accounts.serializers.register import RegisterSerializer
from accounts.serializers.api_responses import RegisterResponseSerializer

class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    
    @extend_schema(
        tags=["Auth"],
        summary="Register a user",
        description="Creates an account after validating the phone number, registration OTP, and matching password fields.",
        request=RegisterSerializer,
        responses={
            201: RegisterResponseSerializer,
            400: OpenApiResponse(description="Phone, OTP, or password data is invalid."),
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self.perform_create(serializer)
        return Response(
            {
                "id": user.id,
                "phone_number": user.phone_number,
                "display_name": user.display_name,
                "message": "User registered successfully"
            },
            status=status.HTTP_201_CREATED
        )
    
    def perform_create(self, serializer):
        return serializer.save()
