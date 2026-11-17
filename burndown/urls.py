from django.urls import path

from .views.burndown_views import burndown_access, burndown_board, burndown_export_csv

app_name = "burndown"

urlpatterns = [
    path("boards/<int:board_id>/", burndown_board, name="board-burndown"),
    path("boards/<int:board_id>/access/", burndown_access, name="board-burndown-access"),
    path("boards/<int:board_id>/export.csv", burndown_export_csv, name="board-burndown-export"),
]
