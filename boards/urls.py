
from django.urls import path

from boards.views.board_dashboard_view import board_dashboard_api
from boards.views.board_views import (
    create_board,
    delete_board,
    list_boards,
    retrieve_board,
    update_board,
)
from boards.views.board_workspace_sidebar_view import (
    board_workspace_sidebar_api,
)
from boards.views.invitation_views import (
    accept_invitation,
    accept_invite_link,
    create_invite_link,
    invite_by_phone,
    list_notifications,
    mark_notification_read,
    reject_invitation,
)
from boards.views.workspace_view import workspace_list_api


app_name = "boards"

urlpatterns = [
    # Notifications
    path(
        "notifications/",
        list_notifications,
        name="notification-list",
    ),
    path(
        "notifications/<int:notification_id>/read/",
        mark_notification_read,
        name="notification-read",
    ),

    # Invitations
    path(
        "invitations/<int:invitation_id>/accept/",
        accept_invitation,
        name="invitation-accept",
    ),
    path(
        "invitations/<int:invitation_id>/reject/",
        reject_invitation,
        name="invitation-reject",
    ),
    path(
        "invite-links/<str:token>/accept/",
        accept_invite_link,
        name="invite-link-accept",
    ),
    path(
        "<int:board_id>/invitations/",
        invite_by_phone,
        name="board-invitation-create",
    ),
    path(
        "<int:board_id>/invite-link/",
        create_invite_link,
        name="board-invite-link-create",
    ),

    # Board collection and creation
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
    path(
        "dashboard/",
        board_dashboard_api,
        name="board-dashboard",
    ),

    # Workspace endpoints
    path(
        "workspaces/",
        workspace_list_api,
        name="workspace-list-api",
    ),
    path(
        "workspaces/<int:workspace_id>/sidebar/",
        board_workspace_sidebar_api,
        name="board-workspace-sidebar",
    ),

    # Board update and deletion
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

    # Board detail (keep the generic route last)
    path(
        "<int:board_id>/",
        retrieve_board,
        name="board-detail",
    ),
]
