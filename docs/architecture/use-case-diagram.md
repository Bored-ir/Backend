# KarBoard use case diagram

This diagram shows the main actors and the use cases they can perform against the KarBoard backend. The backend boundary contains the use cases exposed through the REST API and Django admin.

```mermaid
flowchart LR
    guest([Guest])
    member([Registered User])
    owner([Board Owner])
    admin([Board Admin])
    operator([Site Operator])

    subgraph AUTH["Authentication"]
        direction TB
        register((Register with phone OTP))
        login((Login))
        reset((Reset password))
        refresh((Refresh access token))
        logout((Logout))
    end

    subgraph ACCOUNT["Account"]
        direction TB
        profile((Manage profile and files))
        notify((Receive notifications and reminders))
    end

    subgraph WORK["Workspaces and boards"]
        direction TB
        workspace((Manage workspaces))
        board((Manage boards))
        members((Manage members and invitations))
        lists((Manage lists))
    end

    subgraph CONTENT["Cards and collaboration"]
        direction TB
        cards((Manage cards))
        search((Search cards semantically))
        retro((Run retrospectives))
        burndown((Track sprints and burndown))
    end

    subgraph ADMIN["Administration"]
        direction TB
        adminpanel((Administer data via Django admin))
    end

    sms[[SMS.IR]]
    embed[[Embedding API]]

    guest --> register
    guest --> login
    guest --> reset
    member --> refresh
    member --> logout
    member --> profile
    member --> search
    member --> notify
    member --> retro
    member --> cards
    owner --> workspace
    owner --> board
    owner --> members
    owner --> lists
    owner --> cards
    owner --> burndown
    admin --> board
    admin --> members
    admin --> lists
    admin --> cards
    admin --> burndown
    operator --> adminpanel
    register -.-> sms
    reset -.-> sms
    search -.-> embed
```

## Actors

- **Guest** — an unauthenticated caller who can register with a phone OTP, log in, or start a password reset.
- **Registered User** — an authenticated account that can refresh or log out, manage its profile and files, search cards, receive notifications, and participate in retrospectives and cards.
- **Board Owner** — a user who owns a board and can manage workspaces, boards, members and invitations, lists, cards, and sprint/burndown data.
- **Board Admin** — a board member with elevated permissions to manage boards, members and invitations, lists, cards, and burndown data.
- **Site Operator** — a staff/superuser who administers data through Django admin.

## External systems

- **SMS.IR** — delivers registration and password-reset OTP codes.
- **Embedding API** — an OpenAI-compatible endpoint used for semantic card search.
