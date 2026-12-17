# System context (C4 level 1)

KarBoard is a project and team collaboration API. This context view shows external actors and providers only; Django applications and databases belong in the [container view](02-container-diagram.md).

```mermaid
flowchart LR
    owner[Board owner]
    admin[Board admin]
    member[Board observer/member]
    public[Authenticated public-board viewer]
    operator[Site operator / Django admin]
    system[KarBoard]
    sms[SMS.IR verification provider]
    ai[OpenAI-compatible embedding provider]
    owner -->|HTTPS JSON API: workspaces, boards, members| system
    admin -->|HTTPS JSON API: board operations, invitations| system
    member -->|HTTPS JSON API: cards, comments, retrospectives| system
    public -->|HTTPS JSON API: public board reads| system
    operator -->|Django admin and deployment operations| system
    system -->|OTP verification SMS request| sms
    system -->|Card/query embedding request| ai
```

## People

- **Board owner** creates a board and workspace, manages board settings and membership, and has owner-only operations such as assigning or removing the board-admin role.
- **Board admin** is a board-scoped membership role. Admins can manage many board operations and invitations, but cannot change another admin's role or promote/demote an admin; those actions are owner-only.
- **Observer/member** is the other stored board role. Some features give members read or contribution access, while board settings and selected operations are restricted. “Observer” is the stored role label; it does not imply read-only access everywhere.
- **Authenticated public-board viewer** is an authenticated user without membership who can read certain public board data. Public visibility does not grant the member-only burndown, retrospective, or activity paths.
- **Site operator** uses Django's administration and deployment mechanisms. Django `is_staff`/`is_superuser` are inherited account flags; the product's board checks generally use ownership and board membership instead.

The backend uses `accounts.User` authenticated by phone number. It does not define distinct account subclasses or a global product role enum.

## External systems and boundaries

- **SMS.IR** is called by `accounts.services.otp_service.send_otp_sms` for registration, password recovery, and password-change OTP messages. The code requires `SMS_IR_API_KEY`; it does not contain provider-side delivery guarantees.
- **Embedding API** is configured through `AI_API_BASE_URL`, `AI_API_KEY`, and `AI_EMBEDDING_MODEL`. Card title/description and semantic-search query text are sent to an OpenAI-compatible embeddings endpoint. This is external content processing, not an in-repository service.
- **Frontend** is an expected HTTP client, and `FRONTEND_URL` is used to form invite links. No frontend source or deployable frontend is present in the inspected workspace, so its implementation is outside the verified system boundary. See [integration](04-frontend-backend-integration.md).

No payment, email delivery, realtime socket, or cloud file-storage provider is configured in the inspected backend. Email is configured to Django's console backend; user avatars, resumes, card attachments, and board backgrounds use Django media storage.
