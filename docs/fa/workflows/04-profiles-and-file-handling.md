# پروفایل و مدیریت فایل

## به‌روزرسانی پروفایل

برای هر `accounts.User` تازه، signal `post_save` که در `AccountsConfig.ready()` ثبت شده `Profile` می‌سازد. endpoint پروفایل فعلی، نام نمایشی، شمارهٔ تلفن، تاریخ عضویت، bio، مهارت‌ها، پوسته، حالت پوسته و URL فایل‌ها را در صورت وجود رسانه برمی‌گرداند. به‌روزرسانی پروفایل فقط `display_name`، `bio`، `skills`، `theme` و `theme_mode` را می‌پذیرد؛ فیلد ناشناخته و PATCH خالی رد می‌شوند. endpoint پوسته جداگانه فقط `theme` و `theme_mode` می‌پذیرد. پوسته‌های مجاز `theme_1` تا `theme_3` و حالت‌ها `light` و `dark` هستند.

`ProfileService.update_profile()` نام نمایشی کاربر و فیلدهای پروفایل را در transaction پایگاه داده به‌روز می‌کند. دادهٔ فایل از endpointهای مجزا عبور می‌کند. پاسخ پروفایل عضو مشترک عمداً `user_phone_number` را حذف می‌کند و فقط وقتی مشاهده‌کننده و صاحب پروفایل حداقل یک برد مشترک داشته باشند در دسترس است؛ پاسخ، بردهای مشترک و بردهای عمومی صاحب پروفایل را نیز شامل می‌شود. پروفایل خود کاربر endpoint دیگری دارد.

## جریان بارگذاری/دریافت

```mermaid
sequenceDiagram
    actor Client as کلاینت
    participant API as endpoint احراز‌شدهٔ DRF
    participant Validator as Serializer و ProfileService
    participant Storage as ذخیره‌سازی رسانهٔ Django
    participant DB as ردیف Profile در PostgreSQL

    Client->>API: PUT فایل multipart
    API->>Validator: بررسی فیلد، اندازه، پسوند و محتوای فایل
    alt بارگذاری نامعتبر
        API-->>Client: پاسخ اعتبارسنجی 400
    else معتبر
        Validator->>Storage: ذخیرهٔ فایل تازه
        Validator->>DB: به‌روزرسانی مسیر فایل Profile
        Validator->>Storage: حذف فایل جایگزین‌شده در صورت تغییر مسیر
        API-->>Client: نام فایل/تأیید با 200
    end
    Client->>API: GET endpoint فایل احراز‌شده
    API->>DB: خواندن مسیر فایل Profile
    API->>Storage: بازکردن و خواندن بایت فایل
    API-->>Client: پاسخ باینری یا 404
```

قالب پاسخ بسته به نوع فایل متفاوت است: serializer پروفایل/پروفایل عضو URL می‌دهد، اما serializer پیوست کارت metadata و endpoint دانلود محافظت‌شده می‌دهد. محدودیت بارگذاری و دسترسی:

| دارایی | مسیر بارگذاری | نوع و محدودیت | رفتار خواندن/حذف |
|---|---|---|---|
| آواتار | `PUT /api/accounts/profile/avatar/` | serializer پسوند JPG/JPEG/PNG/GIF/WEBP و ۵ MB را بررسی می‌کند؛ service بایت و format واقعی تصویر را با Pillow می‌سنجد. | `GET /profile/avatar/file/` کاربر فعلی باینری را با `Cache-Control: private, no-store` می‌دهد. خواندن آواتار عضو نیازمند برد مشترک است. حذف با `DELETE /profile/avatar/`. |
| رزومه | `PUT /api/accounts/profile/resume/` | پسوند PDF/DOC/DOCX و ۱۰ MB. | endpoint دریافت کاربر فعلی و عضو مشترک، فایل را به شکل attachment می‌دهد. حذف با `DELETE /profile/resume/`. |
| پس‌زمینهٔ برد | `PUT /api/boards/{board_id}/background/` | JPEG/PNG/GIF/WEBP تا ۱۰ MB. | نوشتن برای مالک/مدیر؛ GET برای کاربر دارای دسترسی برد؛ DELETE پس‌زمینهٔ فعلی را حذف می‌کند. |
| پیوست کارت | `POST /api/boards/cards/{card_id}/attachments/` | فیلدهای تکرارشوندهٔ multipart `files`؛ ۱–۱۰ فایل، هرکدام تا ۱۰ MB و کل درخواست ۵۰ MB. | کاربر احراز‌شدهٔ دارای دسترسی برد metadata می‌خواند و از API دانلود می‌کند؛ بارگذار یا مدیر می‌تواند حذف کند. |

در Compose ارائه‌شده فایل رسانه در volume `media_data` که روی `/app/media` mount شده نگه‌داری می‌شود. پایگاه داده مسیر/metadata را نگه می‌دارد و بایت فایل را در خود ندارد. بررسی آواتار از بایت تصویر با Pillow استفاده می‌کند، اما اعتبارسنجی رزومه در service/serializer بررسی‌شده بر اساس پسوند/اندازه است. helper پاسخ فایل، محتوای فایل پروفایل را پیش از ساخت پاسخ در حافظه می‌خواند. حذف پیوست کارت پاک‌کردن فایل media را به callback `on_commit` موکول می‌کند تا حذف rollbackشدهٔ ردیف، فایل را پاک نکند.

## خطا و دسترسی

پروفایل/فایل مفقود 404 می‌دهد. بارگذاری نامعتبر آواتار/رزومه/پس‌زمینه 400 است. endpointهای فایل پروفایل احراز هویت می‌خواهند. دریافت فایل عضو مشترک به برد مشترک نیاز دارد؛ در غیر این صورت 403 برمی‌گردد. در این مخزن قرارداد URL عمومی برای فایل ایستا وجود ندارد؛ URL پروفایل به endpoint احراز‌شدهٔ API اشاره می‌کند. بدون کد فرانت‌اند نمی‌توان تأیید کرد که این URLها با credential دریافت، تصویر نمایش یا فایل دانلود می‌شوند.
