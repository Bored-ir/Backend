# Notifications and card reminders

## Notification ownership and delivery

Notifications are in-app database rows owned by one recipient. Supported types are board invitation, invitation accepted/rejected, member role changed, card assigned, comment on an assigned card, card reminder, and general. The API returns only the authenticated user's rows, newest first; `?type=` accepts one of those stored type values. Mark-read is idempotent: it sets `read_at` once and returns success on later calls. A notification ID belonging to another user is treated as not found.

The notification service suppresses self-notifications and missing recipients. Assignment notifications are emitted after an assignee is added to a card; comment notifications go to the card's other assignees, excluding the author. Invitation creation and response paths produce invitation-related notifications, and role changes notify the affected member. These notifications do not send email or push messages in this repository.

Notifications reference board, invitation, card, and actor where relevant. Deleting a board, invitation, or card cascades to notifications attached to it; deleting the actor sets the actor link to null. A daily Celery task deletes read notifications after 30 days and unread notifications after 90 days. No user-level notification preferences or per-notification delivery channels are modeled beyond card-reminder settings.

## Reminder settings and precedence

`NotificationPreference` is one row per user, created when preference or reminder handling needs it. It stores a default number of days before due date (default 1) and a global enabled flag (default true). The preference API accepts a partial update with at least one field; days must be between 1 and 365.

Each `CardReminder` belongs to one card and one user and records scheduled time, days-before value, whether it is a default or custom reminder, enabled state, status (`pending`, `sent`, `cancelled`), and send time. Only a card assignee can read or change their reminder. The card must be active, incomplete, and have a future due date. A custom row takes precedence over the default, including when the custom row is disabled. `GET` ensures a default reminder exists when global reminders are enabled and no pending/sent reminder already covers that user/card.

`PUT` configures the custom reminder; it accepts `days_before_due`, `is_enabled`, or both. It cancels prior pending/sent custom reminders before enabling a new pending one. Disabling stores a cancelled custom reminder, which continues to override the default. `DELETE` cancels pending/sent reminders for the card/user and creates a new default reminder using the user's current defaults; it does not delete the history rows.

Updating global preferences reconciles the user's reminder rows. Turning reminders off disables configured rows and cancels pending rows. Turning them on recalculates enabled reminders for eligible cards, reopens cancelled rows as pending, and creates defaults for eligible assigned cards that have no reminder row. Updating the default days changes existing default reminders; custom per-card day values remain individual. Signal handlers also cancel reminders when assignees are removed and synchronize eligible assignee reminders when assignment, due date, completion, or archive state changes.

## Scheduled delivery

Celery Beat runs `send_due_card_reminders` every minute: Beat publishes the task message to the Redis broker, and a Celery worker consumes it and executes the task. The task locks up to 500 due pending reminders per run. Before sending, it rechecks that the user is still assigned, the card still has a future due date, and the card remains incomplete and unarchived. Invalid reminders are cancelled. Eligible reminders create an in-app `card_reminder` notification, then move to `sent` with `sent_at` set. The scheduled message includes the card title, board name, and due time in Django's local timezone. A short-lived Redis outage or worker failure can delay delivery until a later run; the query continues to select pending reminders due by then.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Reminder API
    participant DB as PostgreSQL
    participant Beat as Celery Beat
    participant Broker as Redis Broker
    participant Worker as Celery Worker
    participant Task as send_due_card_reminders
    participant Notify as notify_user

    User->>Frontend: Configure global defaults or per-card override
    Frontend->>API: PUT/POST reminder preference or card reminder
    API->>DB: Save preference/reminder rows
    API-->>Frontend: 200 saved settings

    Beat->>Beat: Schedule tick every 60 seconds
    Beat-)Broker: Publish send_due_card_reminders task (async)
    Broker-)Worker: Deliver scheduled task (async)
    Worker->>Task: Execute task
    Task->>DB: Query due card reminders (SELECT FOR UPDATE, pending, enabled, remind_at <= now, limit 500)
    DB-->>Task: Return due cards and related data
    alt No due reminders
        Task-->>Worker: Task completed (0 sent)
    else Due reminders found
        loop Each due reminder (up to 500)
            Task->>Task: Recheck assignee, due date, completion and archive state
            alt Still eligible
                Task->>Notify: Create reminder notification
                Notify->>DB: INSERT Notification
                DB-->>Notify: Notification created
                Notify-->>Task: Notification result
                Task->>DB: Mark reminder sent and set sent_at
            else No longer eligible
                Task->>DB: Mark reminder cancelled
            end
        end
        Task-->>Worker: Task completed
    end
    Note over Task,DB: The run executes inside transaction.atomic() and an exception rolls back the batch
```

See the [API inventory](../architecture/08-api-surface.md) for routes and the [background processing guide](../architecture/06-background-processing-and-caching.md) for Beat and Redis topology.
