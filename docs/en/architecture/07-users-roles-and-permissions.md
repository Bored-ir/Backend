# Users, roles, and permissions

## Identity and authorization layers

`accounts.User` is the custom Django auth user, with phone number as `USERNAME_FIELD`. It inherits Django's `is_active`, `is_staff`, `is_superuser`, and group/permission machinery, but product endpoints mostly authorize through board ownership and membership. DRF defaults require an authenticated request using JWT. Public auth endpoints explicitly use `AllowAny`.

Board-specific role values are `BoardMember.Role.ADMIN` and `BoardMember.Role.OBSERVER` (display label “Member”). The board owner is a separate foreign-key relationship and is treated as an administrator by relevant service checks. A retrospective's `list_managers` many-to-many field grants selected retrospective operations; it is not a global account role.

## Practical permission matrix

This matrix summarizes common domain paths, not every per-view exception. A “yes” indicates the behavior is present in the named implementation area; individual endpoints can impose narrower rules.

| Action | Owner | Board admin | Observer/member | Authenticated nonmember |
|---|---|---|---|---|
| Read a private board | Yes | Yes | Yes | No |
| Read a public board/card/list data | Yes | Yes | Yes | Yes for paths that explicitly use accessible-board/public checks |
| Change board settings | Yes | Yes, with limits | No | No |
| Change board name/description or public visibility | Yes | No | No | No |
| Invite/remove members | Yes | Yes | No | No |
| Promote/demote admin role | Yes | No | No | No |
| Leave board | Cannot leave own board | Yes | Yes | Not applicable |
| View board activity | Yes | Yes | Yes | No (membership check) |
| View burndown | Yes | Yes | Yes unless disabled | No |
| Edit burndown entries | Yes | Yes | Yes while sprint access is editable | No |
| Change burndown access | Yes | Yes | No | No |
| Contribute to published editable retrospective | Yes | Yes | Yes; new entries are pending | No |
| Review retrospective entries/settings | Yes | Yes | No | No |
| Manage retrospective lists | Yes | Yes | Assigned list managers, while editable | No |

For board settings, `BoardService.get_editable_board` accepts owner/admin; `update_board` further restricts name, description, and public visibility to the owner. For card/list operations, views and services have their own access checks, and some public-board reads are allowed to authenticated nonmembers. Do not interpret the matrix as permission to mutate public boards.

### Endpoint-level qualifications

- A public board makes selected board/card/list reads available to authenticated nonmembers; it does not make every route public. Activity, burndown, and retrospective handlers require owner/member status. The card view helper also rejects non-GET operations on a public board for nonmembers.
- Board-list create/update/delete is owner/admin-only in `BoardListService`. Card create/update/delete uses accessible-board checks and blocks public nonmembers, but the common card path does not generally require the admin role. This means observers can perform some card changes. More restrictive paths exist: card-label/checklist management uses editable-board checks; comments can be edited/deleted by their author or an admin; attachment deletion allows uploader or admin; reminder settings require the assigned user.
- Board members may read member profile basics and media through member profile endpoints; check the corresponding member-profile view for its specific board relationship conditions. These endpoints are not equivalent to general public profile access.
- Workspace listing includes workspaces the user owns or that contain boards they own or belong to. Workspace detail GET uses the same broad visibility, but update/delete operations are owner-only. Deletion returns 409 while boards remain.
- Some views return 404 for both nonexistent and inaccessible resources; others return 403. The status code is part of each route's implementation, not a single global policy.

## Enforcement locations

- Global authentication and default permission: `config/settings.py` (`REST_FRAMEWORK`) and `core/authentication.py`.
- Board access/edit roles: `boards/services/board_service.py`; invitation management and role changes in `boards/views/invitation_views.py`; endpoint-specific list/card rules in their views/services.
- Burndown membership/admin checks: `burndown/services/burndown_service.py` and `burndown/views/burndown_views.py`. Public-board status does not bypass this membership requirement.
- Retrospective membership/admin checks and visibility: `retrospectives/services/retrospective_service.py`, then direct guards in `retrospectives/views/`.
- Django administrative access: Django admin and inherited staff/superuser checks; this is separate from board role checks.

## Role assignment and transitions

New board members are created as `observer` when accepting either invitation type. `get_or_create_board_member` serializes creation by locking the board and chooses an available avatar color when possible. The board owner or an admin may invite and remove members. Only the owner may assign or remove the `admin` role; an admin can change a non-admin member only to `observer`. The owner cannot be removed or leave their own board.

Removal and voluntary leave also clear the departing user's card assignments and write activity records for the board and affected cards. This happens in the membership deletion transaction. Removing the assignee cancels pending card reminders through the assignee-change signal. Role-change activity and notification are emitted only when the value actually changes; removal/leave do not emit a dedicated notification to the departing member. See the detailed [invitation and membership workflow](../workflows/02-invitation-acceptance-flow.md).

Retrospective admins can publish/hide retrospectives and configure editability and list managers. Members may add entries once a retrospective is visible and editable; those entries start `pending`, while admin-created entries are accepted immediately. Admins review entries. A list manager can manage selected list-level operations while the retrospective remains editable.

## UI versus server authority

The frontend is a separate repository (`Bored-ir/Frontend`). Any UI visibility or client-side role interpretation is not a security boundary. Backend view/service checks remain the enforceable authorization boundary; a hidden button is not evidence of server authorization.
