
from django.urls import path

from boards.views.board_views import (
    create_board,
    delete_board,
    list_boards,
    retrieve_board,
    update_board,
)

app_name = "boards"

urlpatterns = [
    # List and create
    path(
        "",
        list_boards,
        name="board-list",
    ),
    path(
        "create/",
        create_board,
        name="board-create",
    ),

    # Retrieve, update, and delete
    path(
        "<int:board_id>/",
        retrieve_board,
        name="board-detail",
    ),
    path(
        "<int:board_id>/update/",
        update_board,
        name="board-update",
    ),
    path(
        "<int:board_id>/delete/",
        delete_board,
        name="board-delete",
    ),
]
