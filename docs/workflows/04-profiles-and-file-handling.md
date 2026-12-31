# Profiles and file handling

## Profile update

Every new `accounts.User` gets a `Profile` through a `post_save` signal registered in `AccountsConfig.ready()`. The current-user profile endpoint returns display name, phone number, member-since date, bio, skills, theme, theme mode, and file URLs when media exists. Profile update accepts only `display_name`, `bio`, `skills`, `theme`, and `theme_mode`; unknown fields and empty patches are rejected. The separate theme endpoint accepts only `theme` and `theme_mode`. Valid themes are `theme_1` through `theme_3`; modes are `light` or `dark`.

`ProfileService.update_profile()` updates the user display name and profile fields in a database transaction. File data is handled through distinct endpoints. A shared-member profile response intentionally removes `user_phone_number`, and is available only when viewer and subject share at least one board; it includes shared boards and the subject's public boards. The user's own profile uses a different endpoint.

## Upload/download flow

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Authenticated DRF endpoint
    participant Validator as Serializer and ProfileService
    participant Storage as Django media storage
    participant DB as PostgreSQL Profile row

    User->>Frontend: Choose a file to upload
    Frontend->>API: PUT multipart file
    API->>Validator: Check field, size, extension and file contents
    alt invalid upload
        API-->>Frontend: 400 validation response
    else valid
        Validator->>Storage: Save new file
        Validator->>DB: Update Profile file path
        Validator->>Storage: Delete replaced file when path changed
        API-->>Frontend: 200 filename/confirmation
    end
    User->>Frontend: Request file download
    Frontend->>API: GET authenticated file endpoint
    API->>DB: Read Profile file path
    API->>Storage: Open and read file bytes
    API-->>Frontend: Binary response or 404
```

The response formats differ by file type: profile and member profile serializers expose URLs, while card attachment serializers expose metadata and a protected download endpoint. Upload constraints and access behavior are summarized below.

| Asset | Upload route | Accepted types and limits | Read/delete behavior |
|---|---|---|---|
| Avatar | `PUT /api/accounts/profile/avatar/` | Serializer checks JPG/JPEG/PNG/GIF/WEBP extension and 5 MB; service checks actual Pillow image bytes and format. | Current-user `GET /profile/avatar/file/` returns binary and sets `Cache-Control: private, no-store`. Member avatar read requires a shared board. Delete uses `DELETE /profile/avatar/`. |
| Resume | `PUT /api/accounts/profile/resume/` | PDF/DOC/DOCX extension and 10 MB. | Current-user and shared-member download endpoints return attachment responses. Delete uses `DELETE /profile/resume/`. |
| Board background | `PUT /api/boards/{board_id}/background/` | JPEG/PNG/GIF/WEBP, up to 10 MB. | Owner/admin write; GET for board access; DELETE removes current background. |
| Card attachment | `POST /api/boards/cards/{card_id}/attachments/` | Multipart repeated `files`; 1–10 files, up to 10 MB each and 50 MB request aggregate. | Authenticated accessible board reads metadata and downloads through API; uploader or admin can delete. |

In the provided Compose setup, Django media files live on the `media_data` volume mounted at `/app/media`. The relational database stores file paths/metadata; it does not contain uploaded bytes. Avatar replacement checks the image bytes with Pillow, but resume validation is extension/size-based in the shown service and serializer. The file response helper reads profile file contents into memory before constructing a response. Card attachment deletion removes the media file in an `on_commit` callback so a rolled-back row deletion does not remove the file.

## Error and access behavior

Missing profile/file returns 404. Invalid avatar/resume/background upload returns 400. Profile file endpoints require authentication. Shared-member media requires a shared board; otherwise it returns 403. The API has no public static-file URL convention in this repository; profile URLs point to authenticated API endpoints. The frontend (`Bored-ir/Frontend`) fetches these URLs with credentials, renders images, and downloads files.
