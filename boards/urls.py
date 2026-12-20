
from django.urls import path

from boards.views.board_dashboard_view import board_dashboard_api

from boards.views.board_list_view import (
    board_filter_options_api,
    board_status_api,
    board_lists_api,
    board_list_detail_api,
)

from boards.views.board_views import (
    create_board,
    delete_board,
    list_boards,
    list_board_members,
    avatar_color_palette,
    retrieve_board,
    update_board,
    update_board_visibility,
    board_background,
)

from boards.views.board_workspace_sidebar_view import (
    board_workspace_sidebar_api,
)

from boards.views.card_reminder_views import (
    card_reminder_preference,
    card_reminder_settings,
)

from boards.views.card_views import (
    board_cards,
    card_detail,
    card_comments,
    card_attachments,
    card_attachment_download,
    card_attachment_detail,
    board_card_labels,
    board_card_label_detail,
    card_checklist,
    card_checklist_detail,
    comment_detail,
    checklist_items,
    checklist_item_detail,
)

from boards.views.invitation_views import (
    accept_invitation,
    accept_invite_link,
    create_invite_link,
    invite_by_phone,
    list_notifications,
    mark_notification_read,
    reject_invitation,
    update_board_member_role,
    remove_board_member,
    leave_board,
)

from boards.views.workspace_view import (
    workspace_list_api,
    workspace_update_api,
)

from boards.views.recent_view import recent_api
from boards.views.activity_views import board_activities
from boards.views.export_views import export_board_json
from boards.views.imported_card_views import (
    board_my_role,
    import_template_csv,
    imported_cards,
    import_cards_csv,
    imported_card_detail,
    transfer_imported_cards,
)


app_name = "boards"


urlpatterns = [
    path(
        "avatar-colors/",
        avatar_color_palette,
        name="avatar-color-palette",
    ),
    path(
        "<int:board_id>/export/json/",
        export_board_json,
        name="board-export-json",
    ),

    # =====================================================
    # CSV TO CARD
    # =====================================================

    path(
        "import/template/",
        import_template_csv,
        name="import-template",
    ),

    path(
        "imported-cards/<int:imported_card_id>/",
        imported_card_detail,
        name="imported-card-detail",
    ),

    path(
        "<int:board_id>/my-role/",
        board_my_role,
        name="board-my-role",
    ),

    path(
        "<int:board_id>/imported-cards/import/",
        import_cards_csv,
        name="imported-cards-import",
    ),

    path(
        "<int:board_id>/imported-cards/transfer/",
        transfer_imported_cards,
        name="imported-cards-transfer",
    ),

    path(
        "<int:board_id>/imported-cards/",
        imported_cards,
        name="imported-cards",
    ),

    # =====================================================
    # BOARD MEMBERS
    # =====================================================

    path(
        "<int:board_id>/members/<int:member_id>/",
        remove_board_member,
        name="board-member-remove",
    ),

    path(
        "<int:board_id>/members/leave/",
        leave_board,
        name="board-member-leave",
    ),

    path(
        "<int:board_id>/members/<int:member_id>/role/",
        update_board_member_role,
        name="board-member-role-update",
    ),

    path(
        "<int:board_id>/members/",
        list_board_members,
        name="board-member-list",
    ),

    # =====================================================
    # BOARD ACTIVITIES
    # =====================================================

    path(
        "<int:board_id>/activities/",
        board_activities,
        name="board-activities",
    ),

    # =====================================================
    # BOARD CARDS
    # =====================================================

    path(
        "<int:board_id>/cards/",
        board_cards,
        name="board-cards",
    ),

    path(
        "cards/<int:card_id>/",
        card_detail,
        name="card-detail",
    ),

    # =====================================================
    # CARD LABELS
    # =====================================================

    path(
        "<int:board_id>/card-labels/",
        board_card_labels,
        name="board-card-labels",
    ),

    path(
        "<int:board_id>/card-labels/<int:label_id>/",
        board_card_label_detail,
        name="board-card-label-detail",
    ),

    # =====================================================
    # CARD ATTACHMENTS
    # =====================================================

    path(
        "cards/<int:card_id>/attachments/",
        card_attachments,
        name="card-attachments",
    ),

    path(
        "attachments/<int:attachment_id>/download/",
        card_attachment_download,
        name="card-attachment-download",
    ),

    path(
        "attachments/<int:attachment_id>/",
        card_attachment_detail,
        name="card-attachment-detail",
    ),

    # =====================================================
    # CARD COMMENTS
    # =====================================================

    path(
        "cards/<int:card_id>/comments/",
        card_comments,
        name="card-comments",
    ),

    path(
        "comments/<int:comment_id>/",
        comment_detail,
        name="comment-detail",
    ),

    # =====================================================
    # CARD CHECKLISTS
    # =====================================================

    path(
        "cards/<int:card_id>/checklists/",
        card_checklist,
        name="card-checklists",
    ),

    path(
        "checklists/<int:checklist_id>/",
        card_checklist_detail,
        name="card-checklist-detail",
    ),

    path(
        "checklists/<int:checklist_id>/items/",
        checklist_items,
        name="checklist-items",
    ),

    path(
        "checklist-items/<int:item_id>/",
        checklist_item_detail,
        name="checklist-item-detail",
    ),

    # =====================================================
    # RECENT
    # =====================================================

    path(
        "recent/",
        recent_api,
        name="recent",
    ),

    # =====================================================
    # NOTIFICATION PREFERENCES AND REMINDERS
    # =====================================================

    path(
        "notification-preferences/",
        card_reminder_preference,
        name="notification-preferences",
    ),

    path(
        "cards/<int:card_id>/reminder/",
        card_reminder_settings,
        name="card-reminder-settings",
    ),

    # =====================================================
    # NOTIFICATIONS
    # =====================================================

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

    # =====================================================
    # INVITATIONS
    # =====================================================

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

    # =====================================================
    # BOARD COLLECTION AND CREATION
    # =====================================================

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

    # =====================================================
    # BOARD FILTER OPTIONS
    # =====================================================

    path(
        "<int:board_id>/filters/",
        board_filter_options_api,
        name="board-filter-options",
    ),

    # =====================================================
    # BOARD STATUS
    # =====================================================

    path(
        "<int:board_id>/status/",
        board_status_api,
        name="board-status",
    ),

    # =====================================================
    # BOARD LISTS AND SEMANTIC SEARCH
    # =====================================================

    # GET:
    #   Normal search:
    #       /<board_id>/lists/?search=authentication
    #
    #   Semantic search:
    #       /<board_id>/lists/?search=authentication&use_embedding=true
    #
    #   Semantic search with filters:
    #       /<board_id>/lists/?search=authentication&use_embedding=true&priority=high
    #
    # POST:
    #   Create a board list.
    #
    # Semantic search is handled inside board_lists_api.
    # No separate URL is required.

    path(
        "<int:board_id>/lists/",
        board_lists_api,
        name="board-list-collection",
    ),

    # PUT / PATCH:
    #   Update a board list.
    #
    # DELETE:
    #   Delete a board list and its dependent cards.

    path(
        "<int:board_id>/lists/<int:list_id>/",
        board_list_detail_api,
        name="board-list-detail",
    ),

    # =====================================================
    # WORKSPACES
    # =====================================================

    path(
        "workspaces/",
        workspace_list_api,
        name="workspace-list-api",
    ),

    path(
        "workspaces/<int:workspace_id>/",
        workspace_update_api,
        name="workspace-update",
    ),

    path(
        "workspaces/<int:workspace_id>/sidebar/",
        board_workspace_sidebar_api,
        name="board-workspace-sidebar",
    ),

    # =====================================================
    # BOARD UPDATE AND DELETION
    # =====================================================

    path(
        "<int:board_id>/update/",
        update_board,
        name="board-update",
    ),

    path(
        "<int:board_id>/visibility/",
        update_board_visibility,
        name="board-visibility-update",
    ),

    path(
        "<int:board_id>/background/",
        board_background,
        name="board-background",
    ),

    path(
        "<int:board_id>/delete/",
        delete_board,
        name="board-delete",
    ),

    # =====================================================
    # BOARD DETAIL
    # Keep the generic route last.
    # =====================================================

    path(
        "<int:board_id>/",
        retrieve_board,
        name="board-detail",
    ),
]
