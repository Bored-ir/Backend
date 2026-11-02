
from django.urls import path

from boards.views.board_dashboard_view import (
    board_dashboard_api
)
from boards.views.board_views import (
    create_board,
    delete_board,
    list_boards,
    retrieve_board,
    update_board,
)
from boards.views.invitation_views import (
    accept_invitation, accept_invite_link, create_invite_link,
    invite_by_phone, list_notifications, mark_notification_read,
    reject_invitation,
)
from boards.views.workspace_view import(
    workspace_list_api
)
app_name = "boards"

urlpatterns = [
    path("notifications/", list_notifications, name="notification-list"),
    path("notifications/<int:notification_id>/read/", mark_notification_read, name="notification-read"),
    path("invitations/<int:invitation_id>/accept/", accept_invitation, name="invitation-accept"),
    path("invitations/<int:invitation_id>/reject/", reject_invitation, name="invitation-reject"),
    path("invite-links/<str:token>/accept/", accept_invite_link, name="invite-link-accept"),
    path("<int:board_id>/invitations/", invite_by_phone, name="board-invitation-create"),
    path("<int:board_id>/invite-link/", create_invite_link, name="board-invite-link-create"),
    # List and create
    path(
        "",
        list_boards,
        name="board-list",
    ),
    path(
        "dashboard/",
        board_dashboard_api,
        name="board-dashboard",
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
    path(
        "workspaces/",
        workspace_list_api,
        name="workspace-list-api",
    ),
]
