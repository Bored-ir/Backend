from django.urls import reverse
from rest_framework.test import APIClient


def test_openapi_schema_documents_jwt_for_protected_endpoints():
    response = APIClient().get(reverse("schema"), {"format": "json"})

    assert response.status_code == 200
    schema = response.json()
    assert schema["components"]["securitySchemes"]["jwtAuth"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
    }
    operation = schema["paths"]["/api/boards/{board_id}/activities/"]["get"]
    assert {"jwtAuth": []} in operation["security"]
