# ADR 001: Django domain apps with selective service-layer use

- **Status:** Observed in current source
- **Decision evidence:** `config/settings.py`, URL modules, app `services/`, views, and models

## Context

The backend groups user/account, board, retrospective, burndown, and cross-cutting concerns into Django apps. Business logic sometimes sits in service modules and sometimes remains in views or serializers.

## Observed decision

Use Django and DRF as one API application, with domain apps and a service layer for reusable/domain-heavy operations. Keep persistence in Django models and PostgreSQL. Authentication and common request behavior are configured centrally.

## Consequences

Board and burndown access logic can be reused in services; views often remain thin for those paths. The boundary is not consistently enforced: invitation, profile, and some retrospective/burndown handlers query or mutate ORM objects directly. New documentation should describe actual call paths and should not assume all API actions follow a strict layer sequence.
