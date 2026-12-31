# KarBoard use case diagram

This diagram shows the main actors and the use cases they can perform against the KarBoard backend. The backend boundary contains the use cases exposed through the REST API and Django admin. The source below is PlantUML (rendered to [use-case.png](../diagrams/use-case.png)); render it with `plantuml -tpng use-case-diagram.md` or `java -jar plantuml.jar -tpng -charset UTF-8 use-case-diagram.md`.

```plantuml
@startuml
left to right direction
skinparam shadowing false
skinparam packageStyle rectangle
skinparam usecase {
  BackgroundColor #F8FAFC
  BorderColor #334155
}
skinparam actor {
  BackgroundColor #FFFFFF
  BorderColor #334155
}

actor "Guest" as guest
actor "Registered User" as member
actor "Board Owner" as owner
actor "Board Admin" as admin
actor "Site Operator" as operator
actor "Celery Worker" as worker <<background worker>>
actor "SMS.IR" as sms <<external system>>
actor "Embedding API" as embed <<external system>>

rectangle "KarBoard backend" {
  package "Authentication" {
    usecase "Register with phone OTP" as register
    usecase "Login" as login
    usecase "Reset password" as reset
    usecase "Refresh access token" as refresh
    usecase "Logout" as logout
    usecase "Send OTP via SMS" as sendotp
  }
  package "Account" {
    usecase "Manage profile and files" as profile
    usecase "Receive notifications and reminders" as notify
  }
  package "Workspaces and boards" {
    usecase "Manage workspaces" as workspace
    usecase "Manage boards" as board
    usecase "Manage members and invitations" as members
    usecase "Manage lists" as lists
  }
  package "Cards and collaboration" {
    usecase "Manage cards" as cards
    usecase "Search cards semantically" as search
    usecase "Generate query embedding" as queryembed
    usecase "Run retrospectives" as retro
    usecase "Track sprints and burndown" as burndown
  }
  package "Background processing" {
    usecase "Generate card embeddings" as embeddings
  }
  package "Administration" {
    usecase "Administer data via Django admin" as adminpanel
  }
}

guest -- register
guest -- login
guest -- reset
member -- refresh
member -- logout
member -- profile
member -- search
member -- notify
member -- retro
member -- cards
owner -- workspace
owner -- board
owner -- members
owner -- lists
owner -- cards
owner -- burndown
admin -- board
admin -- members
admin -- lists
admin -- cards
admin -- burndown
operator -- adminpanel

owner --|> member
admin --|> member

register ..> sendotp : <<include>>
reset ..> sendotp : <<include>>
search ..> queryembed : <<include>>

worker -- embeddings
queryembed -- embed
sendotp -- sms
embeddings -- embed
@enduml
```

## Notation

- **Actors** are rounded shapes outside the system boundary: primary actors (Guest, Registered User, Board Owner, Board Admin, Site Operator), the background actor (Celery Worker), and secondary actors (SMS.IR, Embedding API).
- **Use cases** are ellipses inside the system boundary.
- **Association** (actor to use case) is a solid line without an arrowhead.
- **«include»** is a dashed arrow from the base use case to the included use case, which the base use case always performs.
- **Generalization** is a solid line with a hollow triangle pointing to the more general actor (Board Owner and Board Admin are Registered Users).

## Actors

- **Guest** — an unauthenticated caller who can register with a phone OTP, log in, or start a password reset.
- **Registered User** — an authenticated account that can refresh or log out, manage its profile and files, search cards, receive notifications, and participate in retrospectives and cards.
- **Board Owner** — a Registered User who owns a board and can manage workspaces, boards, members and invitations, lists, cards, and sprint/burndown data.
- **Board Admin** — a Registered User with elevated board permissions to manage boards, members and invitations, lists, cards, and burndown data.
- **Site Operator** — a staff/superuser who administers data through Django admin.
- **Celery Worker** — a background actor that runs the asynchronous card-embedding task after a card is created or its title/description changes.

## External systems

- **SMS.IR** — a secondary actor that delivers the OTP codes sent by the included "Send OTP via SMS" use case (registration and password reset).
- **Embedding API** — a secondary actor (OpenAI-compatible endpoint). It is called synchronously for the "Generate query embedding" use case (included by semantic card search) and asynchronously by the Celery Worker for the "Generate card embeddings" use case.
